// SPDX-License-Identifier: GPL-3.0-only
package main

const hwcheckAlloc = 0x1000
const hwcheckRaw = 0x800
const hwcheckReport = 0x900
const hwcheckMap = 0xb00
const hwcheckHex = 0xc00
const hwcheckWorkerOff = 0x700
const hwcheckEntry = 0x00300200
const hwcheckRow = 32
const hwcheckFirmwareLen = 0x250000

func hwCheckDigest(a *assembler, label string) {
	a.lit(1, 0xa0000000)
	a.lit(2, hwcheckFirmwareLen/4)
	a.lit(0, 2166136261)
	a.lit(3, 16777619)
	a.label(label)
	a.ld(5, 1, 2, true)
	a.op(0x205a) // xor r5,r0
	a.op(0x0037)
	a.op(0x001a) // mul.l r3,r0; sts MACL,r0
	a.dt(2)
	a.branch(0x8b00, label)
}
func hwReadByte(a *assembler, n, off int) {
	a.mov(1, 4)
	a.addi(1, off)
	a.ld(n, 1, 0, false)
	a.op(uint16(0x600c | n<<8 | n<<4)) // extu.b Rn,Rn
}
func hwReadLong(a *assembler, n, off int) {
	a.mov(1, 4)
	a.addi(1, off)
	a.ld(n, 1, 2, false)
}
func hwRawCheck(a *assembler, off int, val uint32, long bool, fail, label string) {
	if long {
		hwReadLong(a, 0, off)
	} else {
		hwReadByte(a, 0, off)
	}
	a.lit(2, val)
	a.cmp(0, 2)
	a.guard(true, fail, label)
}
func hwRawFlag(a *assembler, flag int) {
	a.mov(1, 4)
	a.addi(1, 50)
	a.imm(0, flag)
	a.wr(1, 0, 0)
}

// All MOV.W stores to NOR in the worker are identification-mode commands.
// 0x98, 0x90, 0xaa, 0x55 and 0xf0 are the only possible command values.
func makeHWCheckWorkerDigest(digest uint32, dynamic bool) []byte {
	var a assembler
	a.op(0x0d2a) // sts PR,r13
	a.op(0x0e02) // stc SR,r14
	a.mov(0, 14)
	a.lit(1, 0x100000f0)
	a.or(0, 1)
	a.op(0x400e) // preserve SR, mask interrupts and exceptions
	// The original context is privileged, with RB=0; no other mode change.
	a.lit(1, 0xa00000aa)
	a.lit(0, 0x98)
	a.wr(1, 0, 1)
	a.lit(1, 0xa0000020)
	a.mov(2, 4)
	a.imm(3, 0x25)
	a.label("cfi-read")
	a.ld(0, 1, 1, true)
	a.wr(2, 0, 0)
	a.addi(2, 1)
	a.dt(3)
	a.branch(0x8b00, "cfi-read")
	a.lit(6, 0xa0000000)
	a.bsr("array-reset")
	hwRawCheck(&a, 0, 0x51525902, true, "restore-check", "qry")
	hwRawCheck(&a, 4, 0, false, "restore-check", "cmd-hi")
	hwRawCheck(&a, 0x17, 22, false, "restore-check", "size")
	hwRawCheck(&a, 0x19, 0, false, "restore-check", "iface-hi")
	hwReadByte(&a, 0, 0x18)
	a.imm(2, 1)
	a.cmp(0, 2)
	a.branch(0x8900, "iface-ok")
	a.imm(2, 2)
	a.cmp(0, 2)
	a.guard(true, "restore-check", "iface-ok")
	hwRawFlag(&a, 1)
	// Base-bank JEDEC identification. The upper byte of the manufacturer
	// word is unspecified; the full device word is meaningful in x16 mode.
	a.lit(5, 0xa0000aaa)
	a.bsr("autoselect")
	a.mov(1, 6)
	a.ld(0, 1, 1, true)
	a.mov(2, 4)
	a.addi(2, 40)
	a.wr(2, 0, 0)
	a.addi(2, 1)
	a.ld(0, 1, 1, false)
	a.mov(3, 0)
	a.op(0x4319) // shlr8 r3
	a.wr(2, 3, 0)
	a.addi(2, 1)
	a.wr(2, 0, 0)
	// Only extended Spansion ID 0x7e uses the additional two reads.
	hwReadByte(&a, 0, 40)
	a.imm(2, 1)
	a.cmp(0, 2)
	a.branch(0x8b00, "id-reset")
	hwReadByte(&a, 0, 42)
	a.imm(2, 0x7e)
	a.cmp(0, 2)
	a.branch(0x8b00, "id-reset")
	a.lit(1, 0xa000001c)
	a.mov(2, 4)
	a.addi(2, 43)
	a.ld(0, 1, 1, true)
	a.wr(2, 0, 0)
	a.addi(2, 1)
	a.ld(0, 1, 1, false)
	a.wr(2, 0, 0)
	a.label("id-reset")
	a.bsr("array-reset")
	hwRawFlag(&a, 2)
	// Require a recognized bottom-boot device AND exact CFI region geometry
	// before addressing any target-sector protection word. A different chip
	// remains a raw diagnostic report, not an installation authorization.
	hwRawCheck(&a, 0x1c, 0x02070020, true, "restore-check", "geometry-1")
	hwRawCheck(&a, 0x20, 0x003e0000, true, "restore-check", "geometry-2")
	hwRawCheck(&a, 0x24, 1, false, "restore-check", "geometry-3")
	hwRawCheck(&a, 41, 0x22, false, "restore-check", "word-id")
	hwReadByte(&a, 0, 40)
	a.imm(2, 1)
	a.cmp(0, 2)
	a.branch(0x8900, "spansion")
	hwRawCheck(&a, 40, 0xc2, false, "restore-check", "mx-vendor")
	hwRawCheck(&a, 42, 0xa8, false, "restore-check", "mx-id")
	a.bra("protection")
	a.label("spansion")
	hwRawCheck(&a, 42, 0x7e, false, "restore-check", "sp-id")
	hwRawCheck(&a, 43, 0x0a, false, "restore-check", "sp-model")
	hwRawCheck(&a, 44, 0, false, "restore-check", "sp-bottom")
	a.label("protection")
	a.mov(10, 4)
	a.addi(10, 0x60)
	a.mov(11, 4)
	a.addi(11, 45)
	a.imm(12, 5)
	a.label("protect-loop")
	a.ld(6, 10, 2, true)
	a.mov(5, 6)
	a.lit(0, 0xaaa)
	a.add(5, 0)
	a.bsr("autoselect")
	a.mov(1, 6)
	a.addi(1, 4)
	a.ld(0, 1, 1, false)
	a.wr(11, 0, 0)
	a.addi(11, 1)
	a.bsr("array-reset")
	a.dt(12)
	a.branch(0x8b00, "protect-loop")
	hwRawFlag(&a, 3)
	a.label("restore-check")
	// Do not return to mapped code while a NOR bank might still be in query
	// mode. Read the entire immutable span in uncached RAM before unmasking.
	hwCheckDigest(&a, "array-fingerprint")
	if dynamic {
		// Read the expected fingerprint from the query report, preserving
		// R0 (the freshly computed array fingerprint).
		hwReadLong(&a, 2, 0x74)
		a.cmp(0, 2)
	} else {
		a.lit(1, digest)
		a.cmp(0, 1)
	}
	a.branch(0x8b00, "halt-in-ram")
	a.op(0x4d2a)
	a.op(0x4e0e)
	a.op(0x000b)
	a.op(9)
	a.label("halt-in-ram")
	a.bra("halt-in-ram")
	// Leaf subroutines: r4=report, r5=third command address, r6=reset base.
	a.label("autoselect")
	a.lit(1, 0xa0000aaa)
	a.lit(0, 0xaa)
	a.wr(1, 0, 1)
	a.lit(1, 0xa0000554)
	a.imm(0, 0x55)
	a.wr(1, 0, 1)
	a.lit(0, 0x90)
	a.wr(5, 0, 1)
	a.op(0x000b)
	a.op(9)
	a.label("array-reset")
	a.lit(0, 0xf0)
	a.wr(6, 0, 1)
	a.op(0x000b)
	a.op(9)
	return a.finish()
}
