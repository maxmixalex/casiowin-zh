// SPDX-License-Identifier: GPL-3.0-only
// Command installer builds the audited, ROM-specific G1A locally. It never accesses a calculator.
package main

import (
	"bytes"
	"crypto/sha256"
	"encoding/binary"
	"encoding/hex"
	"encoding/json"
	"errors"
	"flag"
	"fmt"
	"os"
	"path/filepath"
)

const (
	romSize       = 0x400000
	firmwareEnd   = 0x250000
	norSector     = 0x10000
	vramAddress   = 0x880085e9
	originalROM   = "d1b3380c6b6df5952646df3e96861dd76f361e8eea36a16d5c2a0c5465cdd9ac"
	languageHash  = "3c687cd5a4a0889b00d4b3b69343b0db0784435fc6370500d5de0fa9d376160f"
	menuHash      = "60b9d2cab70fb08c8abf40a4639e5782bde7c336f52701683f94fc7c7e1d0aa9"
	manifestHash  = "cec2d035d38c788488565f4d6dc0e1f2b7e0bf0f5a1287f277865fc2a92e7523"
	patchedHash   = "4cb24bb65565659a0b3a031b1ea0e5f15459f08e85f81bc1bc3b1aa33d06b1f4"
	installerHash = "9a82d025ec8d44fec8022d4498c4c6ce8fa969613605a9c5a232fe949eed0d2b"
)

var installOrder = [...]int{0x220000, 0x60000, 0x80000, 0x140000, 0x240000}
var uninstallOrder = [...]int{0x60000, 0x80000, 0x140000, 0x220000, 0x240000}

type overlayRange struct {
	Offset int    `json:"offset"`
	Length int    `json:"length"`
	Before string `json:"before_sha256"`
	After  string `json:"after_hex"`
}

type overlay struct {
	Ranges     []overlayRange `json:"ranges"`
	Simulation bool           `json:"simulation_only"`
	Mini       bool           `json:"mini_experiment"`
}

func digest(data []byte) string { return fmt.Sprintf("%x", sha256.Sum256(data)) }

// buildInstaller accepts only the already-audited 0.26 inputs. A changed catalog
// needs full system regression before its new installer can be allowlisted.
func buildInstaller(rom, language, menu, manifest []byte) ([]byte, error) {
	if len(rom) != romSize || digest(rom) != originalROM {
		return nil, errors.New("the exact audited 4 MiB ROM is required")
	}
	if digest(language) != languageHash || digest(menu) != menuHash || digest(manifest) != manifestHash {
		return nil, errors.New("only the audited localization resources can build an installer")
	}
	var data overlay
	if err := json.Unmarshal(manifest, &data); err != nil {
		return nil, err
	}
	if !data.Simulation || data.Mini || len(data.Ranges) != 21 {
		return nil, errors.New("invalid overlay profile")
	}
	patched := bytes.Clone(rom)
	used := make([]bool, firmwareEnd)
	for _, r := range data.Ranges {
		if r.Offset < 0x10000 || r.Offset >= firmwareEnd || r.Length <= 0 || r.Length > firmwareEnd-r.Offset {
			return nil, errors.New("range outside OS")
		}
		end := r.Offset + r.Length
		if end > 0x231aa8 && !(r.Offset == 0x24fff8 && r.Length == 4) {
			return nil, errors.New("protected range")
		}
		payload, err := hex.DecodeString(r.After)
		if err != nil || len(payload) != r.Length || digest(rom[r.Offset:end]) != r.Before {
			return nil, errors.New("invalid source range")
		}
		for i := r.Offset; i < end; i++ {
			if used[i] {
				return nil, errors.New("overlapping ranges")
			}
			used[i] = true
		}
		copy(patched[r.Offset:end], payload)
	}
	for offset := 0; offset < len(rom); offset += norSector {
		allowed := false
		for _, a := range installOrder {
			if a == offset {
				allowed = true
				break
			}
		}
		if allowed == bytes.Equal(rom[offset:offset+norSector], patched[offset:offset+norSector]) {
			return nil, fmt.Errorf("unexpected change set at %06x", offset)
		}
	}
	var checksum uint32
	for _, v := range patched[0x10000:0x24fff8] {
		checksum += uint32(v)
	}
	if checksum != binary.BigEndian.Uint32(patched[0x24fff8:]) || digest(patched[:firmwareEnd]) != patchedHash {
		return nil, errors.New("patched firmware verification failed")
	}
	code, payload, halt := makeTransaction(rom, patched, true)
	g1a, _ := makeGuardedInstaller(rom, patched, language, menu, code, payload, halt, installerPageLayout)
	if digest(g1a) != installerHash {
		return nil, fmt.Errorf("installer digest mismatch: %s", digest(g1a))
	}
	return g1a, nil
}

func run(args []string) error {
	flags := flag.NewFlagSet("installer", flag.ContinueOnError)
	romPath := flags.String("rom", "", "locally owned audited ROM")
	dir := flags.String("resources", "", "directory containing locally built resources")
	if err := flags.Parse(args); err != nil {
		return err
	}
	if *romPath == "" || *dir == "" || flags.NArg() != 0 {
		return errors.New("usage: go run ./installer -rom ROM -resources DIR")
	}
	rom, err := os.ReadFile(*romPath)
	if err != nil {
		return err
	}
	lang, err := os.ReadFile(filepath.Join(*dir, "ZH_CN.G1L"))
	if err != nil {
		return err
	}
	menu, err := os.ReadFile(filepath.Join(*dir, "ZH_MENU.G1N"))
	if err != nil {
		return err
	}
	manifest, err := os.ReadFile(filepath.Join(*dir, "simulation-overlay.json"))
	if err != nil {
		return err
	}
	g1a, err := buildInstaller(rom, lang, menu, manifest)
	if err != nil {
		return err
	}
	current, err := os.ReadFile(*romPath)
	if err != nil {
		return err
	}
	if !bytes.Equal(current, rom) {
		return errors.New("ROM changed during build")
	}
	path := filepath.Join(*dir, "ZHINST.G1A")
	file, err := os.OpenFile(path, os.O_WRONLY|os.O_CREATE|os.O_EXCL, 0600)
	if err != nil {
		return err
	}
	if _, err = file.Write(g1a); err != nil {
		file.Close()
		os.Remove(path)
		return err
	}
	if err = file.Close(); err != nil {
		os.Remove(path)
		return err
	}
	fmt.Printf("%s: %d bytes SHA256 %s\n", path, len(g1a), digest(g1a))
	return nil
}

func main() {
	if err := run(os.Args[1:]); err != nil {
		fmt.Fprintln(os.Stderr, "installer:", err)
		os.Exit(1)
	}
}
