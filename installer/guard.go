// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"encoding/binary"
	"fmt"
)

const guardEntry uint32 = 0x00300200
const guardResource1 uint32 = guardEntry + 0x600
const guardResource2 uint32 = guardEntry + 0xa00
const guardQuery uint32 = guardEntry + 0x1000
const guardTransaction uint32 = guardEntry + 0x6000
const guardMessages uint32 = guardEntry + 0xe00

func guardDigestBytes(b []byte) uint32 {
	v := uint32(2166136261)
	for _, x := range b {
		v = (v ^ uint32(x)) * 16777619
	}
	return v
}

// R4=OS malloc block (P1). Use the actual Bfile API, not host-side import
// metadata. The pathname is copied to RAM and each returned byte is hashed.
func makeGuardResourceCheck(base uint32, name string, data []byte) []byte {
	var a assembler
	for i := 8; i <= 14; i++ {
		a.op(uint16(0x2f06 | i<<4))
	}
	a.op(0x4f22)
	a.mov(8, 4)
	a.lit(1, base+0x300)
	a.mov(2, 8)
	a.imm(3, 16)
	a.label("path-copy")
	a.ld(0, 1, 2, true)
	a.wr(2, 0, 2)
	a.addi(2, 4)
	a.dt(3)
	a.branch(0x8b00, "path-copy")
	syscall := func(n uint32) { a.lit(0, n); a.lit(2, 0x80010070); a.op(0x420b); a.op(9) }
	a.mov(4, 8)
	a.imm(5, 1)
	a.imm(6, 0)
	syscall(0x42c)
	a.op(0x4011)
	a.guard(true, "reject", "open-ok") // signed handle >= 0
	a.mov(9, 0)
	a.mov(4, 9)
	syscall(0x42f)
	a.lit(11, uint32(len(data)))
	a.cmp(0, 11)
	a.guard(true, "close-reject", "size-ok")
	a.imm(10, 0)
	a.lit(12, 2166136261)
	a.label("read-chunk")
	a.lit(13, 1024)
	a.op(0x3bd6) // CMP/HI R13,R11: remaining > 1024
	a.branch(0x8900, "chunk-size")
	a.mov(13, 11)
	a.label("chunk-size")
	a.mov(4, 9)
	a.mov(5, 8)
	a.lit(0, 0x100)
	a.add(5, 0)
	a.mov(6, 13)
	a.mov(7, 10)
	syscall(0x432)
	a.cmp(0, 13)
	a.guard(true, "close-reject", "read-ok")
	a.mov(1, 8)
	a.lit(0, 0x100)
	a.add(1, 0)
	a.mov(14, 13)
	a.lit(3, 16777619)
	a.label("hash-byte")
	a.ld(0, 1, 0, true)
	a.op(0x600c)
	a.op(0x2c0a)
	a.op(0x0c37)
	a.op(0x0c1a)
	a.dt(14)
	a.branch(0x8b00, "hash-byte")
	a.add(10, 13)
	a.op(0x3bd8)
	a.tst(11, 11)
	a.branch(0x8b00, "read-chunk")
	a.lit(0, guardDigestBytes(data))
	a.cmp(0, 12)
	a.guard(true, "close-reject", "digest-ok")
	a.mov(4, 9)
	syscall(0x42d)
	a.tst(0, 0)
	a.guard(true, "reject", "close-ok")
	a.imm(0, 0)
	a.bra("return")
	a.label("close-reject")
	a.mov(4, 9)
	syscall(0x42d)
	a.label("reject")
	a.imm(0, -1)
	a.label("return")
	a.op(0x4f26)
	for i := 14; i >= 8; i-- {
		a.op(uint16(0x60f6 | i<<8))
	}
	a.op(0xb)
	a.op(9)
	code := a.finish()
	if len(code) > 0x300 {
		panic("resource checker overlaps path")
	}
	out := make([]byte, 0x400)
	copy(out, code)
	for i, ch := range `\\fls0\` + name + "\x00" {
		binary.BigEndian.PutUint16(out[0x300+i*2:], uint16(ch))
	}
	return out
}

type guardedLayout struct{ confirm, denied, canceled, handoff, transactionHalt uint32 }

func makeGuardedInstaller(before, after, language, menu, txCode, payload []byte, halt uint32, cfg pageLayout) ([]byte, guardedLayout) {
	// Keep the established transaction RAM layout; move its mapped wrapper
	// and source pages to the next aligned virtual region.
	var report uint32
	tx, _, _ := makePagedStream(payload, txCode, guardTransaction, report, cfg)
	raw := make([]byte, hwcheckAlloc)
	worker := makeHWCheckWorkerDigest(0, true)
	if len(worker) > hwcheckRaw {
		panic("query too long")
	}
	copy(raw, worker)
	for i := hwcheckRaw; i < hwcheckRaw+0x60; i++ {
		raw[i] = 255
	}
	raw[hwcheckRaw+50] = 0
	for i, off := range installOrder {
		binary.BigEndian.PutUint32(raw[hwcheckRaw+0x60+i*4:], 0xa0000000+uint32(off))
	}
	var a assembler
	var layout guardedLayout
	layout.transactionHalt = halt
	for i := 8; i <= 14; i++ {
		a.op(uint16(0x2f06 | i<<4))
	}
	a.op(0x4f22)
	// Stack word: -1 before confirmation; bit 0 locks install/undo, bit 1 requests check-only.
	a.addi(15, -4)
	a.imm(0, -1)
	a.wr(15, 0, 2)
	a.label("recheck")
	stage := func(n int) {
		if cfg == installerPageLayout {
			a.imm(4, n)
			a.bsr("stage")
		}
	}
	stage(0)
	if cfg == installerPageLayout {
		// Same read-only RWDT TME check as the physically exercised 0.22
		// storage calibration. Never change watchdog configuration.
		a.lit(1, 0xa4520004)
		a.ld(0, 1, 0, false)
		a.op(0xc880)
		a.guard(true, "bad-wdt", "watchdog-off")
	}
	// Determine mode from the full firmware fingerprint, not a UI toggle.
	hwCheckDigest(&a, "immutable-digest")
	a.mov(10, 0)
	a.lit(1, firmwareWordDigest(before[:hwcheckFirmwareLen]))
	a.cmp(0, 1)
	a.branch(0x8900, "stock")
	a.lit(1, firmwareWordDigest(after[:hwcheckFirmwareLen]))
	a.cmp(0, 1)
	a.guard(true, "bad-rom", "patched")
	a.imm(11, 1)
	a.bra("alloc")
	a.label("stock")
	a.imm(11, 0)
	a.label("alloc")
	a.ld(0, 15, 2, false)
	a.imm(1, -1)
	a.cmp(0, 1)
	a.branch(0x8900, "mode-locked")
	if cfg == installerPageLayout {
		a.op(0xc901)
	} // AND #1,R0: preserve mode lock for F2 check
	a.cmp(0, 11)
	a.guard(true, "bad-rom", "mode-locked")
	stage(1)
	a.lit(4, hwcheckAlloc)
	a.lit(0, 0xacd)
	a.lit(2, 0x80010070)
	a.op(0x420b)
	a.op(9)
	a.tst(0, 0)
	a.guard(false, "bad-ram", "allocated")
	a.mov(8, 0)
	a.lit(1, 0x88000000)
	a.op(0x3012)
	a.guard(true, "bad-free", "ram-low")
	a.lit(1, 0x88080000-hwcheckAlloc)
	a.op(0x3016)
	a.guard(false, "bad-free", "ram-high")
	a.op(0xc803)
	a.guard(true, "bad-free", "aligned")
	// An uninstall must remain possible if the user deleted the language pack.
	a.tst(11, 11)
	a.branch(0x8b00, "resources-ok")
	{
		for i, addr := range []uint32{guardResource1, guardResource2} {
			stage(2 + i)
			a.mov(4, 8)
			a.lit(0, addr)
			a.op(0x400b)
			a.op(9)
			a.tst(0, 0)
			a.guard(true, "bad-resource", fmt.Sprintf("resource-%d-ok", i))
		}
	}
	a.label("resources-ok")
	stage(4)
	// Flush cached resource scratch before using the uncached alias. The
	// emulator treats OCBP as a NOP; physical cache behavior is unverified.
	a.mov(1, 8)
	a.lit(0, 0xffffffe0)
	a.and(1, 0)
	a.lit(3, hwcheckAlloc/32+1)
	a.cmp(1, 8)
	a.branch(0x8b00, "flush")
	a.addi(3, -1)
	a.label("flush")
	a.op(0x01a3)
	a.addi(1, 32)
	a.dt(3)
	a.branch(0x8b00, "flush")
	a.mov(9, 8)
	a.lit(0, 0x20000000)
	a.or(9, 0)
	a.mov(2, 9)
	a.lit(1, guardQuery)
	a.lit(3, hwcheckAlloc/4)
	a.label("copy")
	a.ld(0, 1, 2, true)
	a.wr(2, 0, 2)
	a.addi(2, 4)
	a.dt(3)
	a.branch(0x8b00, "copy")
	a.mov(4, 9)
	a.lit(0, hwcheckRaw)
	a.add(4, 0)
	a.mov(1, 4)
	a.addi(1, 0x74)
	a.wr(1, 10, 2)
	// Preserve selected mode across the existing RAM identification leaf.
	a.op(0x2fb6)
	a.op(0x490b)
	a.op(9)
	a.op(0x6bf6)
	a.mov(4, 9)
	a.lit(0, hwcheckRaw)
	a.add(4, 0)
	// ST=03 is merely completed query. Enforce Macronix, exact bus/ID and
	// every protection byte separately before offering confirmation.
	hwRawCheck(&a, 50, 3, false, "bad-chip", "status-ok")
	hwRawCheck(&a, 40, 0xc2, false, "bad-chip", "vendor-ok")
	hwRawCheck(&a, 41, 0x22, false, "bad-chip", "id-high-ok")
	hwRawCheck(&a, 42, 0xa8, false, "bad-chip", "id-low-ok")
	hwRawCheck(&a, 0x18, 2, false, "bad-chip", "iface-exact")
	for i := 45; i < 50; i++ {
		hwRawCheck(&a, i, 0, false, "bad-chip", fmt.Sprintf("protect-%d", i))
	}
	a.bsr("free")
	a.ld(0, 15, 2, false)
	a.imm(1, -1)
	a.cmp(0, 1)
	a.branch(0x8b00, "commit")
	if cfg == installerPageLayout {
		a.imm(4, 5)
		a.tst(11, 11)
		a.branch(0x8900, "confirm-stage")
		a.imm(4, 6)
		a.label("confirm-stage")
		a.bsr("stage")
	} else {
		a.bsr("clear")
		a.tst(11, 11)
		a.branch(0x8900, "install-title")
		a.lit(6, guardMessages+32)
		a.bra("title")
		a.label("install-title")
		a.lit(6, guardMessages)
		a.label("title")
		a.imm(4, 0)
		a.imm(5, 0)
		a.imm(7, 0x10)
		a.bsr("print")
		for i, line := range []int{2, 3, 4, 5} {
			a.imm(4, 0)
			a.imm(5, 12+i*10)
			a.lit(6, guardMessages+uint32(line*32))
			a.imm(7, 0x10)
			a.bsr("print")
		}
		a.bsr("display")
	}
	layout.confirm = guardEntry + uint32(2*len(a.words))
	a.bsr("key")
	// GetKey is observed in the actual stock OS. 30009 is F1, not EXE
	// (the key that launched the Add-in). F2 selects a zero-write rehearsal.
	a.lit(1, 30009)
	a.cmp(0, 1)
	if cfg == installerPageLayout {
		a.branch(0x8900, "confirmed")
		a.lit(1, 30010)
		a.cmp(0, 1)
		a.guard(true, "cancel", "check-confirmed")
		a.imm(0, 2)
		a.or(11, 0)
		a.label("confirmed")
	} else {
		a.guard(true, "cancel", "confirmed")
	}
	a.wr(15, 11, 2)
	// Validate actual files and chip again after the confirmation wait.
	a.bra("recheck")
	a.label("commit")
	if cfg == installerPageLayout {
		stage(8)
	} else {
		a.bsr("clear")
		a.imm(4, 0)
		a.imm(5, 0)
		a.lit(6, guardMessages+6*32)
		a.imm(7, 0x10)
		a.bsr("print")
		if cfg == installerPageLayout {
			for i, line := range []int{11, 12, 13} {
				a.imm(4, 0)
				a.imm(5, 12+i*12)
				a.lit(6, guardMessages+uint32(line*32))
				a.imm(7, 0x10)
				a.bsr("print")
			}
		}
		a.bsr("display")
	}
	// Restore original ABI and tail-transfer to stock-loader paged installer.
	if cfg == installerPageLayout {
		// Explicit positive selector: 1=write, 2=check. Zero is invalid.
		a.ld(0, 15, 2, false)
		a.op(0xc802)
		a.imm(7, 1)
		a.branch(0x8900, "selector-ready")
		a.imm(7, 2)
		a.label("selector-ready")
	}
	a.addi(15, 4)
	a.op(0x4f26)
	for i := 14; i >= 8; i-- {
		a.op(uint16(0x60f6 | i<<8))
	}
	layout.handoff = guardEntry + uint32(2*len(a.words))
	a.lit(0, guardTransaction)
	a.op(0x402b)
	a.op(9)
	a.label("bad-resource")
	a.bsr("free")
	a.lit(6, guardMessages+7*32)
	a.bra("denied")
	a.label("bad-chip")
	a.bsr("free")
	a.lit(6, guardMessages+8*32)
	a.bra("denied")
	a.label("bad-free")
	a.bsr("free")
	a.label("bad-ram")
	a.lit(6, guardMessages+9*32)
	a.bra("denied")
	a.label("bad-rom")
	a.lit(6, guardMessages+10*32)
	if cfg == installerPageLayout {
		a.bra("denied")
		a.label("bad-wdt")
		a.lit(6, guardMessages+14*32)
	}
	a.label("denied")
	layout.denied = guardEntry + uint32(2*len(a.words))
	a.mov(8, 6)
	a.bsr("clear")
	a.imm(4, 0)
	a.imm(5, 0)
	a.mov(6, 8)
	a.imm(7, 0x10)
	a.bsr("print")
	a.bsr("display")
	a.bsr("key")
	a.bra("return")
	a.label("cancel")
	layout.canceled = guardEntry + uint32(2*len(a.words))
	a.label("return")
	a.addi(15, 4)
	a.imm(0, 1)
	a.op(0x4f26)
	for i := 14; i >= 8; i-- {
		a.op(uint16(0x60f6 | i<<8))
	}
	a.op(0xb)
	a.op(9)
	for _, s := range []struct {
		name string
		num  uint32
	}{{"clear", 0x143}, {"print", 0xc4f}, {"display", 0x28}} {
		a.label(s.name)
		a.lit(0, s.num)
		a.lit(2, 0x80010070)
		a.op(0x422b)
		a.op(9)
	}
	if cfg == installerPageLayout {
		a.label("stage")
		a.lit(0, guardUI)
		a.op(0x402b)
		a.op(9)
	}
	a.label("free")
	a.mov(4, 8)
	a.lit(0, 0xacc)
	a.lit(2, 0x80010070)
	a.op(0x422b)
	a.op(9)
	a.label("key")
	a.op(0x4f22)
	a.addi(15, -4)
	a.imm(0, 0)
	a.wr(15, 0, 2)
	a.mov(4, 15)
	a.lit(0, 0x90f)
	a.lit(2, 0x80010070)
	a.op(0x420b)
	a.op(9)
	a.ld(0, 15, 2, false)
	a.addi(15, 4)
	a.op(0x4f26)
	a.op(0xb)
	a.op(9)
	head := a.finish()
	if len(head) > int(guardResource1-guardEntry) {
		panic(fmt.Sprintf("guard entry %x too large", len(head)))
	}
	body := make([]byte, int(guardTransaction-guardEntry)+len(tx)-0x200)
	copy(body, head)
	{
		copy(body[guardResource1-guardEntry:], makeGuardResourceCheck(guardResource1, "ZH_CN.G1L", language))
		copy(body[guardResource2-guardEntry:], makeGuardResourceCheck(guardResource2, "ZH_MENU.G1N", menu))
	}
	messages := []string{"INSTALL zh-CN?", "UNINSTALL zh-CN?", "MX29LV320EB CHECK OK", "Backup main memory.", "Fresh batteries only.", "F1: YES  Other: NO", "Writing - DO NOT RESET", "LANGUAGE FILE ERROR", "NOR UNSUPPORTED/LOCKED", "NOT ENOUGH RAM", "ROM MISMATCH"}
	if cfg == installerPageLayout {
		messages[0] = "ZH-CN 0.25 | INSTALL"
		messages[1] = "ZH-CN 0.25 | UNINSTALL"
		messages[3] = "DO NOT RESET OR OFF"
		messages[4] = "Full batteries. EXIT cancel"
		messages[5] = "F1: WRITE F2: CHECK"
		messages[6] = "Preparing checks..."
		messages = append(messages, "DO NOT RESET OR OFF", "DO NOT REMOVE POWER", "Wait for completion.", "WATCHDOG ACTIVE")
	}
	for i, msg := range messages {
		copy(body[int(guardMessages-guardEntry)+i*32:], msg)
	}
	copy(body[guardQuery-guardEntry:], raw)
	if cfg == installerPageLayout {
		copy(body[guardUI-guardEntry:], guardUIData(before))
	}
	copy(body[guardTransaction-guardEntry:], tx[0x200:])
	g := packG1A(body)
	if cfg == installerPageLayout {
		clear(g[0x20:0x30])
		copy(g[0x20:], "@ZHINST")
		copy(g[0x30:], "00.26.0000")
		copy(g[0x4c:0x4c+68], installerIcon())
		clear(g[0x1d4:0x1e0])
		copy(g[0x1d4:], "ZHINST")
	}
	return g, layout
}

// Original 30x17 icon: 中 on the left, a download arrow into a chip on the right.
func installerIcon() []byte {
	b := make([]byte, 68)
	dot := func(x, y int) {
		if x < 0 || x >= 30 || y < 0 || y >= 17 {
			panic("icon bounds")
		}
		b[y*4+x/8] |= 0x80 >> uint(x%8)
	}
	for y := 1; y <= 15; y++ {
		for x := 1; x <= 14; x++ {
			if (x == 7 || x == 8) || ((x >= 2 && x <= 13) && (y == 4 || y == 11)) || ((x == 2 || x == 13) && y >= 4 && y <= 11) {
				dot(x, y)
			}
		}
	}
	for y := 2; y <= 8; y++ {
		dot(22, y)
		dot(23, y)
	}
	for i := 0; i <= 4; i++ {
		dot(18+i, 6+i)
		dot(27-i, 6+i)
	}
	for x := 17; x <= 28; x++ {
		dot(x, 14)
		dot(x, 15)
	}
	for y := 11; y <= 14; y++ {
		dot(17, y)
		dot(28, y)
	}
	return b
}
