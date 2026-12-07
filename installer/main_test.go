// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"encoding/binary"
	"os"
	"path/filepath"
	"testing"
)

func TestG1AContainer(t *testing.T) {
	body := make([]byte, 0x200)
	body[0x100] = 0x12
	body[0x101] = 0x34
	got := packG1A(body)
	if len(got) != 0x400 || ^binary.BigEndian.Uint32(got[0x10:]) != uint32(len(got)) || binary.BigEndian.Uint32(got[0x1f0:]) != uint32(len(got)) {
		t.Fatal("invalid G1A length fields")
	}
	if ^binary.BigEndian.Uint16(got[0x16:]) != 0x1234 {
		t.Fatal("invalid G1A checksum")
	}
}

func TestWrongROM(t *testing.T) {
	for _, data := range [][]byte{nil, make([]byte, romSize)} {
		if _, err := buildInstaller(data, nil, nil, nil); err == nil {
			t.Fatal("accepted an unknown ROM")
		}
	}
}

func TestEraseRequirement(t *testing.T) {
	if !needErase([]byte{0x00}, []byte{0x01}) || needErase([]byte{0xff}, []byte{0x00}) {
		t.Fatal("incorrect NOR transition check")
	}
}

func TestOwnedROMReproduction(t *testing.T) {
	romPath, dir := os.Getenv("CASIOWIN_TEST_ROM"), os.Getenv("CASIOWIN_TEST_RESOURCES")
	if romPath == "" || dir == "" {
		t.Skip("set CASIOWIN_TEST_ROM and CASIOWIN_TEST_RESOURCES for local verification")
	}
	read := func(path string) []byte {
		t.Helper()
		data, err := os.ReadFile(path)
		if err != nil {
			t.Fatal(err)
		}
		return data
	}
	rom, lang, menu, manifest := read(romPath), read(filepath.Join(dir, "ZH_CN.G1L")), read(filepath.Join(dir, "ZH_MENU.G1N")), read(filepath.Join(dir, "simulation-overlay.json"))
	out, err := buildInstaller(rom, lang, menu, manifest)
	if err != nil {
		t.Fatal(err)
	}
	if digest(out) != installerHash {
		t.Fatal("installer digest changed")
	}
	changed := append([]byte(nil), menu...)
	changed[0] ^= 1
	if _, err := buildInstaller(rom, lang, changed, manifest); err == nil {
		t.Fatal("accepted modified resource")
	}
	if digest(read(romPath)) != originalROM {
		t.Fatal("input ROM changed")
	}
}
