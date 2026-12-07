// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"encoding/binary"
	"fmt"
)

const progressUIOff = 0x900
const progressDone = 6
const progressFailed = 7
const progressRejected = 8
const progressTimeout = 9
const progressFinalMismatch = 10
const progressCheckDone = 11
const progressPrecheck = 12
const progressPrecheckDone = 17

// A small original 5x7 Latin font: no calls into OS text services after
// transferring control to the private RAM stack.
var progressFont = map[byte][7]byte{
	'A': {14, 17, 17, 31, 17, 17, 17}, 'B': {30, 17, 17, 30, 17, 17, 30},
	'C': {14, 17, 16, 16, 16, 17, 14}, 'D': {30, 17, 17, 17, 17, 17, 30},
	'E': {31, 16, 16, 30, 16, 16, 31}, 'F': {31, 16, 16, 30, 16, 16, 16},
	'G': {14, 17, 16, 23, 17, 17, 14}, 'H': {17, 17, 17, 31, 17, 17, 17},
	'I': {31, 4, 4, 4, 4, 4, 31}, 'J': {7, 2, 2, 2, 2, 18, 12},
	'K': {17, 18, 20, 24, 20, 18, 17}, 'L': {16, 16, 16, 16, 16, 16, 31},
	'M': {17, 27, 21, 21, 17, 17, 17}, 'N': {17, 25, 21, 19, 17, 17, 17},
	'O': {14, 17, 17, 17, 17, 17, 14}, 'P': {30, 17, 17, 30, 16, 16, 16},
	'Q': {14, 17, 17, 17, 21, 18, 13}, 'R': {30, 17, 17, 30, 20, 18, 17},
	'S': {15, 16, 16, 14, 1, 1, 30}, 'T': {31, 4, 4, 4, 4, 4, 4},
	'U': {17, 17, 17, 17, 17, 17, 14}, 'V': {17, 17, 17, 17, 17, 10, 4},
	'W': {17, 17, 17, 21, 21, 21, 10}, 'X': {17, 17, 10, 4, 10, 17, 17},
	'Y': {17, 17, 10, 4, 4, 4, 4}, 'Z': {31, 1, 2, 4, 8, 16, 31},
	'0': {14, 17, 19, 21, 25, 17, 14}, '1': {4, 12, 4, 4, 4, 4, 14},
	'2': {14, 17, 1, 2, 4, 8, 31}, '3': {30, 1, 1, 14, 1, 1, 30},
	'4': {2, 6, 10, 18, 31, 2, 2}, '5': {31, 16, 16, 30, 1, 1, 30},
	'/': {1, 1, 2, 4, 8, 16, 16}, '-': {0, 0, 0, 31, 0, 0, 0},
	'6': {14, 16, 16, 30, 17, 17, 14}, '8': {14, 17, 17, 14, 17, 17, 14},
	'%': {25, 25, 2, 4, 8, 19, 19},
	'.': {0, 0, 0, 0, 0, 0, 4}, '7': {31, 1, 2, 4, 8, 8, 8}, '9': {14, 17, 17, 15, 1, 1, 14}, ' ': {}, '!': {4, 4, 4, 4, 4, 0, 4},
}

func progressFrame(state int) []byte {
	b := make([]byte, 1024)
	pixel := func(x, y int, on bool) {
		if x < 0 || x >= 128 || y < 0 || y >= 64 {
			panic("pixel out of range")
		}
		m := byte(128 >> uint(x%8))
		if on {
			b[y*16+x/8] |= m
		} else {
			b[y*16+x/8] &^= m
		}
	}
	text := func(y int, s string, inverse bool) {
		x := (128 - (len(s)*6 - 1)) / 2
		if x < 0 {
			panic("text too long: " + s)
		}
		if inverse {
			for i := 0; i < 128; i++ {
				for j := y - 2; j < y+9; j++ {
					pixel(i, j, true)
				}
			}
		}
		for i := range s {
			g, ok := progressFont[s[i]]
			if !ok {
				panic("unsupported glyph")
			}
			for j, r := range g {
				for k := 0; k < 5; k++ {
					if r&(16>>uint(k)) != 0 {
						pixel(x+i*6+k, y+j, !inverse)
					}
				}
			}
		}
	}
	precheck := state >= progressPrecheck && state <= progressPrecheckDone
	if precheck {
		state -= progressPrecheck
	}
	switch state {
	case progressCheckDone:
		text(3, "CHECK COMPLETE", true)
		text(17, "NO OS WRITE", false)
		text(32, "RESTART REQUIRED", false)
		text(47, "USE RESTART BUTTON", false)
	case progressDone:
		text(3, "WRITE COMPLETE", true)
		text(17, "5/5 VERIFIED 100%", false)
		text(32, "RESTART REQUIRED", false)
		text(47, "USE RESTART BUTTON", false)
	case progressFailed, progressTimeout, progressFinalMismatch:
		text(3, "WRITE STOPPED", true)
		text(17, "DO NOT RESET", false)
		text(29, "DO NOT REMOVE POWER", false)
		switch state {
		case progressTimeout:
			text(42, "NOR TIMEOUT", false)
		case progressFinalMismatch:
			text(42, "FINAL CHECK FAILED", false)
		default:
			text(42, "READBACK ERROR", false)
		}
		text(54, "CONTACT SUPPORT", false)
	case progressRejected:
		text(3, "CHECK FAILED", true)
		text(18, "NO OS WRITE", false)
		text(32, "DO NOT RETRY", false)
		text(48, "CONTACT SUPPORT", false)
	default:
		if state < 0 || state > 5 {
			panic("invalid progress state")
		}
		if precheck {
			text(3, "PRECHECK - NO RESET", true)
		} else {
			text(3, "DO NOT RESET", true)
		}
		text(17, "DO NOT REMOVE POWER", false)
		text(29, fmt.Sprintf("%d/5 VERIFIED %d%%", state, state*20), false)
		for n := 0; n < 5; n++ {
			x0 := 5 + n*24
			for y := 40; y <= 50; y++ {
				for x := x0; x < x0+22; x++ {
					pixel(x, y, n < state || y == 40 || y == 50 || x == x0 || x == x0+21)
				}
			}
		}
		if state == 5 {
			text(55, "FINAL CHECK", false)
		} else {
			text(55, "PLEASE WAIT", false)
		}
	}
	return b
}

// Palette of unique 16-byte scanlines. Each state is 64 row indices. This
// shares warning text across all states without allocating a frame buffer.
func makeProgressLCD() []byte {
	var palette, indices []byte
	seen := map[string]byte{}
	for state := 0; state <= progressCheckDone; state++ {
		b := progressFrame(state)
		for y := 0; y < 64; y++ {
			row := b[y*16 : (y+1)*16]
			k := string(row)
			v, ok := seen[k]
			if !ok {
				if len(seen) >= 256 {
					panic("LCD row palette overflow")
				}
				v = byte(len(seen))
				seen[k] = v
				palette = append(palette, row...)
			}
			indices = append(indices, v)
		}
	}
	// Precheck shares every scanline of write progress except its title.
	const headerRows = 11
	b := progressFrame(progressPrecheck)
	for y := 0; y < headerRows; y++ {
		row := b[y*16 : (y+1)*16]
		k := string(row)
		v, ok := seen[k]
		if !ok {
			if len(seen) >= 256 {
				panic("LCD row palette overflow")
			}
			v = byte(len(seen))
			seen[k] = v
			palette = append(palette, row...)
		}
		indices = append(indices, v)
	}
	// Align the palette; the header index block may be unaligned.
	for len(indices)%4 != 0 {
		indices = append(indices, 0)
	}
	const rowsOff = 0x100
	paletteOff := progressUIOff + rowsOff + len(indices)
	var a assembler
	// R8 = private RAM block; R4 = screen state. Only volatile registers
	// touched, no stack, no calls, no Flash reads.
	a.op(0x2f96) // save R9 (logical page table)
	a.imm(9, 0)
	a.imm(0, progressPrecheck)
	a.op(0x3402) // CMP/HS R0,R4
	a.branch(0x8b00, "ordinary")
	a.addi(4, -progressPrecheck)
	a.mov(9, 8)
	a.lit(0, progressUIOff+rowsOff+(progressCheckDone+1)*64)
	a.add(9, 0)
	a.label("ordinary")
	a.mov(5, 4)
	for i := 0; i < 3; i++ {
		a.op(0x4508)
	} // state*64
	a.lit(0, progressUIOff+rowsOff)
	a.add(5, 0)
	a.add(5, 8)
	a.mov(6, 8)
	a.lit(0, uint32(paletteOff))
	a.add(6, 0)
	a.lit(1, 0xb4000000)
	a.lit(2, 0xb4010000)
	a.imm(0, 1)
	a.wr(1, 0, 0)
	a.wr(2, 0, 0) // counter = horizontal increment
	a.imm(3, 0)
	a.label("row")
	a.imm(0, 4)
	a.wr(1, 0, 0)
	a.mov(0, 3)
	a.op(0xcbc0)
	a.wr(2, 0, 0)
	a.imm(0, 4)
	a.wr(1, 0, 0)
	a.imm(0, 0)
	a.wr(2, 0, 0)
	a.imm(0, 7)
	a.wr(1, 0, 0)
	a.ld(0, 5, 0, true)
	a.tst(9, 9)
	a.branch(0x8900, "row-index")
	a.imm(7, headerRows)
	a.op(0x3372) // CMP/HS R7,R3
	a.branch(0x8900, "row-index")
	a.ld(0, 9, 0, true)
	a.label("row-index")
	a.op(0x600c)
	a.op(0x4008)
	a.op(0x4008)
	a.add(0, 6)
	a.mov(4, 0)
	a.imm(7, 16)
	a.label("pixels")
	a.ld(0, 4, 0, true)
	a.wr(2, 0, 0)
	a.dt(7)
	a.branch(0x8b00, "pixels")
	a.addi(3, 1)
	a.imm(0, 64)
	a.cmp(3, 0)
	a.branch(0x8b00, "row")
	a.op(0x69f6) // restore R9
	a.op(0xb)
	a.op(9)
	code := a.finish()
	if len(code) > rowsOff {
		panic("LCD renderer overlaps rows")
	}
	code = append(code, make([]byte, rowsOff-len(code))...)
	code = append(code, indices...)
	code = append(code, palette...)
	if len(code)%4 != 0 || progressUIOff+len(code) > int(installerPageLayout.tableOff) {
		panic(fmt.Sprintf("LCD assets exceed private code area: %d", len(code)))
	}
	return code
}

const guardUI uint32 = guardEntry + 0x2000
const uiFrames uint32 = guardUI + 0x200
const uiFrameCount = 12

func uiFrame(rom []byte, stage int) []byte {
	b := make([]byte, 1024)
	pixel := func(x, y int, on bool) {
		if x < 0 || x >= 128 || y < 0 || y >= 64 {
			panic("UI bounds")
		}
		m := byte(128 >> uint(x%8))
		if on {
			b[y*16+x/8] |= m
		} else {
			b[y*16+x/8] &^= m
		}
	}
	rect := func(x, y, w, h int, on bool) {
		for j := y; j < y+h; j++ {
			for i := x; i < x+w; i++ {
				pixel(i, j, on)
			}
		}
	}
	text := func(x, y int, s string, inv bool) {
		for i, c := range []byte(s) {
			g, ok := progressFont[c]
			if !ok {
				panic(fmt.Sprintf("glyph %q", c))
			}
			for j, row := range g {
				for k := 0; k < 5; k++ {
					if row&(16>>uint(k)) != 0 {
						pixel(x+i*6+k, y+j, !inv)
					}
				}
			}
		}
	}
	// Native resource entries are 24x8 with 19 visible pixels per key.
	nativeKey := func(slot, id int) {
		const start = 0x5f650
		count := int(binary.BigEndian.Uint16(rom[start+12:])) + 1
		off := int(binary.BigEndian.Uint16(rom[start+14+id*2:]))
		p := start + 14 + count*2 + off
		for y := 0; y < 8; y++ {
			for x := 0; x < 19; x++ {
				pixel(slot*21+x, y+56, rom[p+y*3+x/8]&(128>>uint(x%8)) != 0)
			}
		}
	}
	// CHECK has no dependency on the current language resource. Match stock
	// filled command key footprint; the original YES and EXIT cells remain intact.
	checkKey := func() {
		nativeKey(1, 11)
		// Preserve the original YES frame, clear just its interior label.
		rect(22, 57, 17, 7, false)
		tiny := map[byte][5]byte{'C': {7, 4, 4, 4, 7}, 'H': {5, 5, 7, 5, 5}, 'K': {5, 5, 6, 5, 5}}
		for i, c := range []byte("CHK") {
			for y, r := range tiny[c] {
				for x := 0; x < 3; x++ {
					if r&(4>>uint(x)) != 0 {
						pixel(25+i*4+x, 58+y, true)
					}
				}
			}
		}
	}

	heading := func(s string) { rect(0, 0, 128, 11, true); text(3, 2, s, true) }
	if stage == 5 || stage == 6 {
		title := "ZH-CN 0.26 INSTALL"
		if stage == 6 {
			title = "ZH-CN 0.26 REMOVE"
		}
		heading(title)
		// Checkmark and warning symbol are independent of the system font.
		rect(2, 14, 9, 9, true)
		rect(3, 15, 7, 7, false)
		for i := 0; i < 3; i++ {
			pixel(4+i, 18+i, true)
		}
		for i := 0; i < 4; i++ {
			pixel(6+i, 20-i, true)
		}
		label := "ROM/NOR/FILES OK"
		if stage == 6 {
			label = "ROM/NOR CHECK OK"
		}
		text(15, 15, label, false)
		rect(0, 26, 128, 21, true)
		rect(1, 27, 126, 19, false)
		text(4, 28, "! DO NOT RESET/OFF", false)
		text(4, 38, "FULL BATTERIES ONLY", false)
		text(3, 48, "YES WRITE / CHK TEST", false)
		nativeKey(0, 11)
		checkKey()
		nativeKey(5, 1019)
		return b
	}
	if stage == 11 {
		heading("CHECK FAILED")
		text(3, 19, "NO OS WRITE", false)
		text(3, 34, "EXIT AND CHECK FILES", false)
		nativeKey(5, 1019)
		return b
	}
	if stage >= 8 && stage <= 10 {
		heading("ZH-CN 0.26 PREP")
	} else {
		heading("ZH-CN 0.26 CHECK")
	}
	labels := []string{"FIRMWARE ID", "ALLOCATE RAM", "MESSAGE FILE", "MENU FILE", "NOR / PROTECT", "", "", "RECHECK FIRMWARE", "MAP SOURCE PAGES", "COPY RAM WORKER", "VERIFY PAYLOAD"}
	if stage < 0 || stage >= len(labels) {
		panic("stage")
	}
	text(3, 15, labels[stage], false)
	// Stage indicators, not elapsed-time estimates. Recheck is a distinct pass.
	step := stage
	if stage >= 7 {
		step = stage - 8
		if step < 0 {
			step = 0
		}
	}
	total := 5
	if stage >= 7 {
		total = 2
		if step >= total {
			step = total - 1
		}
	}
	text(3, 28, fmt.Sprintf("STAGE %d/%d", step+1, total), false)
	for i := 0; i < total; i++ {
		w := 120/total - 3
		x := 3 + i*(120/total)
		for y := 40; y < 49; y++ {
			for j := 0; j < w; j++ {
				pixel(x+j, y, i < step || y == 40 || y == 48 || j == 0 || j == w-1)
			}
		}
	}
	text(3, 54, "PLEASE WAIT", false)
	return b
}
func guardUIData(rom []byte) []byte {
	var a assembler
	a.op(0x4408)
	a.op(0x4408)
	a.op(0x4408)
	a.op(0x4408)
	a.op(0x4408) // index * 1024
	a.lit(1, uiFrames)
	a.add(1, 4)
	a.lit(2, vramAddress)
	a.lit(3, 1024)
	a.label("copy-frame")
	a.ld(0, 1, 0, true)
	a.wr(2, 0, 0)
	a.addi(2, 1)
	a.dt(3)
	a.branch(0x8b00, "copy-frame")
	a.lit(0, 0x28)
	a.lit(2, 0x80010070)
	a.op(0x422b)
	a.op(9)
	code := a.finish()
	if len(code) > 0x200 {
		panic("UI code")
	}
	data := make([]byte, 0x200)
	copy(data, code)
	for i := 0; i < uiFrameCount; i++ {
		data = append(data, uiFrame(rom, i)...)
	}
	return data
}
