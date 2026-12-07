// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"bytes"
	"encoding/binary"
	"hash/crc32"
)

func firmwareWordDigest(b []byte) uint32 {
	if len(b)%4 != 0 {
		panic("unaligned firmware fingerprint")
	}
	v := uint32(2166136261)
	for i := 0; i < len(b); i += 4 {
		v = (v ^ binary.BigEndian.Uint32(b[i:])) * 16777619
	}
	return v
}
func makeTransaction(before, after []byte, progress bool) (code, payload []byte, halt uint32) {
	descOff, workerOff, mapOff, logicalOff := 0x400, 0x530, 0x464, 0xb00
	tableOff, alloc := pagedTableOff, pagedAlloc
	if progress {
		descOff, workerOff, mapOff, logicalOff = 0x500, 0x630, 0x564, 0x1b00
		tableOff, alloc = int(installerPageLayout.tableOff), int(installerPageLayout.alloc)
	}
	const descSize = 20
	if len(before) != 0x400000 || len(after) != len(before) {
		panic("wrong image length")
	}
	var descriptors []uint32
	var index []byte
	unique := map[string]byte{}
	worker := makeSectorWorker(progress)
	for _, off := range installOrder {
		b, c := before[off:off+norSector], after[off:off+norSector]
		if bytes.Equal(b, c) {
			panic("empty patch sector")
		}
		for _, sector := range [][]byte{b, c} {
			for i := 0; i < len(sector); i += 4096 {
				page := sector[i : i+4096]
				k := string(page)
				v, ok := unique[k]
				if !ok {
					if len(unique) >= 192 {
						panic("too many unique pages")
					}
					v = byte(len(unique))
					unique[k] = v
					payload = append(payload, page...)
				}
				index = append(index, v)
			}
		}
		flag := func(v bool) uint32 {
			if v {
				return 1
			}
			return 0
		}
		descriptors = append(descriptors, 0xa0000000+uint32(off), flag(needErase(b, c)), flag(needErase(c, b)), crc32.ChecksumIEEE(b), crc32.ChecksumIEEE(c))
	}
	var a assembler
	// R8 base, R9 page table, R10 descriptor, R11 count, R12 mode.
	// The complete table and the RAM worker are prepared by real G1A code.
	a.mov(8, 3)
	a.mov(9, 4)
	if progress {
		// Establish private stack before any report, even on early rejection.
		a.mov(15, 8)
		a.lit(0, uint32(alloc-16))
		a.add(15, 0)
		a.lit(0, 0x500000f0)
		a.op(0x400e)
		// Action must be explicitly authorized by the keypad wrapper. Store
		// in the private allocation, outside the code, maps, and stack.
		a.mov(1, 8)
		a.lit(0, 0x1d90)
		a.add(1, 0)
		a.wr(1, 6, 2)
		a.imm(0, 1)
		a.cmp(6, 0)
		a.branch(0x8900, "action-valid")
		a.imm(0, 2)
		a.cmp(6, 0)
		a.guard(true, "reject", "action-valid")
	}
	a.lit(0, uint32(len(payload)/4096))
	a.cmp(5, 0)
	a.guard(true, "reject", "page-count")
	a.mov(0, 8)
	a.lit(1, uint32(tableOff))
	a.add(0, 1)
	a.cmp(0, 9)
	a.guard(true, "reject", "table-address")
	if !progress {
		a.mov(15, 8)
		a.lit(0, uint32(alloc-16))
		a.add(15, 0)
		a.lit(0, 0x500000f0)
		a.op(0x400e)
	}
	if progress {
		a.imm(4, progressPrecheck)
		a.bsr("draw")
	}
	// Expand the embedded logical page indices into a distinct RAM table.
	// Indices must be within the actual number of pages mapped by the stock loader.
	a.mov(1, 8)
	a.lit(0, uint32(mapOff))
	a.add(1, 0)
	a.mov(2, 8)
	a.lit(0, uint32(logicalOff))
	a.add(2, 0)
	a.lit(3, 160)
	a.lit(6, uint32(len(payload)/4096))
	a.label("expand")
	a.ld(0, 1, 0, true)
	a.op(0x600c) // extu.b r0,r0
	a.op(0x3062) // cmp/hs r6,r0
	a.guard(false, "reject", "map-bound")
	a.op(0x4008) // shll2
	a.mov(4, 9)
	a.add(4, 0)
	a.ld(0, 4, 2, false)
	a.wr(2, 0, 2)
	a.addi(2, 4)
	a.dt(3)
	a.branch(0x8b00, "expand")
	a.mov(9, 8)
	a.lit(0, uint32(logicalOff))
	a.add(9, 0)
	// Determine which complete expected image to verify, starting with the
	// extension sector. Distinguish the original and installed firmware.
	a.lit(1, 0xa0220000)
	a.mov(2, 9)
	a.bsr("compare")
	a.tst(0, 0)
	a.branch(0x8900, "install")
	a.lit(1, 0xa0220000)
	a.mov(2, 9)
	a.addi(2, 64)
	a.bsr("compare")
	a.tst(0, 0)
	a.guard(true, "reject", "installed")
	a.imm(12, 1)
	a.bra("mode-ready")
	a.label("install")
	a.imm(12, 0)
	a.label("mode-ready")
	// Fingerprint the entire immutable Bootcode + OS span. The per-sector
	// byte/CRC checks below remain mandatory. This inexpensive word digest is
	// an accidental-mismatch guard, NOT cryptographic authentication.
	emitFirmwareHash := func() {
		a.lit(1, 0xa0000000)
		a.lit(2, 0x250000/4)
		a.lit(0, 2166136261)
		a.lit(3, 16777619)
		a.label("firmware-hash")
		a.ld(4, 1, 2, true)
		a.op(0x204a) // xor r4,r0
		a.op(0x0037) // mul.l r3,r0
		a.op(0x001a) // sts MACL,r0
		a.dt(2)
		a.branch(0x8b00, "firmware-hash")
	}
	if progress {
		a.bsr("digest")
	} else {
		emitFirmwareHash()
	}
	a.lit(1, firmwareWordDigest(before[:0x250000]))
	a.tst(12, 12)
	a.branch(0x8900, "firmware-compare")
	a.lit(1, firmwareWordDigest(after[:0x250000]))
	a.label("firmware-compare")
	a.cmp(0, 1)
	a.guard(true, "reject", "firmware-ok")
	// Compare ALL current sectors and CRC-check ALL before/after sources
	// before a single command. CRC32 detects accidental corruption, not an
	// authenticity claim; the audited target is independently checked by Go.
	a.mov(10, 8)
	a.lit(0, uint32(descOff))
	a.add(10, 0)
	a.imm(11, 5)
	a.label("preflight")
	a.mov(6, 9)
	a.mov(7, 9)
	a.addi(7, 64)
	a.mov(1, 6)
	a.bsr("crc")
	a.mov(2, 10)
	a.addi(2, 12)
	a.ld(2, 2, 2, false)
	a.cmp(0, 2)
	a.guard(true, "reject", "crc-before")
	a.mov(1, 7)
	a.bsr("crc")
	a.mov(2, 10)
	a.addi(2, 16)
	a.ld(2, 2, 2, false)
	a.cmp(0, 2)
	a.guard(true, "reject", "crc-after")
	a.tst(12, 12)
	a.branch(0x8900, "compare-current")
	a.mov(0, 6)
	a.mov(6, 7)
	a.mov(7, 0)
	a.label("compare-current")
	a.ld(1, 10, 2, false)
	a.mov(2, 6)
	a.bsr("compare")
	a.tst(0, 0)
	a.guard(true, "reject", "current-ok")
	// If no erase planned, also validate all target bits against current.
	a.mov(1, 10)
	a.addi(1, 4)
	a.tst(12, 12)
	a.branch(0x8900, "flag")
	a.addi(1, 4)
	a.label("flag")
	a.ld(0, 1, 2, false)
	a.tst(0, 0)
	a.branch(0x8b00, "next")
	a.mov(1, 6)
	a.mov(2, 7)
	a.imm(3, 16)
	a.label("bits-page")
	a.ld(5, 1, 2, true)
	a.ld(13, 2, 2, true)
	a.lit(4, 1024)
	a.label("bits")
	a.ld(0, 5, 2, true)
	a.ld(14, 13, 2, true)
	a.and(0, 14)
	a.cmp(0, 14)
	a.guard(true, "reject", "bits-ok")
	a.dt(4)
	a.branch(0x8b00, "bits")
	a.dt(3)
	a.branch(0x8b00, "bits-page")
	a.label("next")
	a.addi(9, 64)
	a.addi(9, 64)
	a.addi(10, descSize)
	a.dt(11)
	if progress {
		a.imm(4, progressPrecheckDone)
		a.op(0x34b8)
		a.bsr("draw")
		a.tst(11, 11)
	} // state = 17 - remaining
	a.branch(0x8b00, "preflight")
	// Execute approved order; return only into the private RAM wrapper.
	if progress {
		// Recheck at the last safe point, after all page and sector checks
		// and after SR.BL has been set. No watchdog writes are ever issued.
		a.lit(1, 0xa4520004)
		a.ld(0, 1, 0, false)
		a.op(0xc880)
		a.guard(true, "reject", "ram-watchdog-off")
		// F2 takes the exact same source and target preflight, but no NOR
		// command is reachable. Display the RAM-rendered check screen.
		a.mov(1, 8)
		a.lit(0, 0x1d90)
		a.add(1, 0)
		a.ld(0, 1, 2, false)
		a.imm(2, 2)
		a.cmp(0, 2)
		a.branch(0x8b00, "write-requested")
		a.imm(4, progressCheckDone)
		a.bsr("draw")
		a.imm(0, 1)
		a.bra("halt")
		a.label("write-requested")
		a.imm(2, 1)
		a.cmp(0, 2)
		a.guard(true, "reject", "write-authorized")
		a.imm(11, 0) // completed, fully read-back-verified sectors
		a.mov(4, 11)
		a.bsr("draw")
	}
	a.tst(12, 12)
	a.branch(0x8b00, "undo")
	for i := 0; i < 5; i++ {
		a.imm(4, i)
		a.bsr("sector")
	}
	a.bra("success")
	a.label("undo")
	for _, off := range uninstallOrder {
		for i, v := range installOrder {
			if v == off {
				a.imm(4, i)
				a.bsr("sector")
			}
		}
	}
	a.label("success")
	if progress {
		// Progress=5 is not success until the final complete immutable
		// fingerprint has also been read back from Flash.
		a.bsr("digest")
		a.lit(1, firmwareWordDigest(after[:0x250000]))
		a.tst(12, 12)
		a.branch(0x8900, "final-compare")
		a.lit(1, firmwareWordDigest(before[:0x250000]))
		a.label("final-compare")
		a.cmp(0, 1)
		a.guard(true, "final-failure", "final-verified")
		a.imm(4, progressDone)
		a.bsr("draw")
	}
	a.imm(0, 0)
	a.bra("halt")
	a.label("reject")
	if progress {
		a.imm(4, progressRejected)
		a.bsr("draw")
	}
	a.imm(0, -1)
	a.bra("halt")
	if progress {
		a.label("final-failure")
		a.imm(0, -4)
		a.label("sector-failure")
		a.mov(13, 0)
		a.imm(4, progressFailed)
		a.imm(1, -3)
		a.cmp(0, 1)
		a.branch(0x8b00, "failure-not-timeout")
		a.imm(4, progressTimeout)
		a.bra("failure-draw")
		a.label("failure-not-timeout")
		a.imm(1, -4)
		a.cmp(0, 1)
		a.branch(0x8b00, "failure-draw")
		a.imm(4, progressFinalMismatch)
		a.label("failure-draw")
		a.bsr("draw")
		a.mov(0, 13)
		a.bra("halt")
		a.label("draw")
		a.mov(0, 8)
		a.lit(1, progressUIOff)
		a.add(0, 1)
		a.op(0x402b) // tail call to independent, RAM-only LCD renderer
		a.op(9)
		a.label("digest")
		emitFirmwareHash()
		a.op(0xb)
		a.op(9)
	}
	// R1 = contiguous OS array, R2 = logical page table. Compare exact bytes.
	a.label("compare")
	a.imm(3, 16)
	a.label("cmp-page")
	a.ld(4, 2, 2, true)
	a.lit(5, 1024)
	a.label("cmp-loop")
	a.ld(0, 1, 2, true)
	a.ld(13, 4, 2, true)
	a.cmp(0, 13)
	a.branch(0x8b00, "cmp-no")
	a.dt(5)
	a.branch(0x8b00, "cmp-loop")
	a.dt(3)
	a.branch(0x8b00, "cmp-page")
	a.imm(0, 0)
	a.op(0xb)
	a.op(9)
	a.label("cmp-no")
	a.imm(0, -1)
	a.op(0xb)
	a.op(9)
	// CRC32 across sixteen independently mapped physical pages.
	a.label("crc")
	a.imm(0, -1)
	a.imm(13, 16)
	a.lit(3, 0xedb88320)
	a.label("crc-page")
	a.ld(2, 1, 2, true)
	a.lit(14, 4096)
	a.label("byte")
	a.ld(4, 2, 0, true)
	a.op(0x644c)
	a.op(0x204a)
	a.imm(5, 8)
	a.label("bit")
	a.op(0x4001)
	a.branch(0x8b00, "no-xor")
	a.op(0x203a)
	a.label("no-xor")
	a.dt(5)
	a.branch(0x8b00, "bit")
	a.dt(14)
	a.branch(0x8b00, "byte")
	a.dt(13)
	a.branch(0x8b00, "crc-page")
	a.op(0x6007)
	a.op(0xb)
	a.op(9)
	// R4 index. Resolve descriptor and two contiguous source arrays from
	// guest table. Existing, tested worker's buffer guards are relocated
	// to these physical NOR addresses. The worker's opcode/loop is unchanged.
	a.label("sector")
	a.op(0x4f22)
	a.mov(0, 4)
	a.op(0x4018)
	a.op(0x4001)
	a.mov(9, 8)
	a.lit(1, uint32(logicalOff))
	a.add(9, 1)
	a.add(9, 0)
	a.mov(0, 4)
	a.op(0x4008)
	a.op(0x4008)
	a.mov(1, 4)
	a.op(0x4108)
	a.add(0, 1)
	a.mov(10, 8)
	a.lit(1, uint32(descOff))
	a.add(10, 1)
	a.add(10, 0)
	a.ld(4, 10, 2, false)
	a.mov(5, 9)
	a.mov(6, 9)
	a.addi(6, 64)
	a.mov(1, 10)
	a.addi(1, 4)
	a.tst(12, 12)
	a.branch(0x8900, "sector-flag")
	a.mov(0, 5)
	a.mov(5, 6)
	a.mov(6, 0)
	a.addi(1, 4)
	a.label("sector-flag")
	a.ld(7, 1, 2, false)
	for i := 8; i <= 14; i++ {
		a.op(uint16(0x2f06 | i<<4))
	}
	a.mov(0, 8)
	a.lit(1, uint32(workerOff))
	a.add(0, 1)
	a.op(0x400b)
	a.op(9)
	for i := 14; i >= 8; i-- {
		a.op(uint16(0x60f6 | i<<8))
	}
	a.tst(0, 0)
	if progress {
		a.guard(true, "sector-failure", "sector-verified")
		a.addi(11, 1)
		a.mov(4, 11)
		a.bsr("draw")
	} else {
		a.branch(0x8b00, "halt")
	}
	a.op(0x4f26)
	a.op(0xb)
	a.op(9)
	a.label("halt")
	halt = uint32(len(a.words) * 2)
	a.bra("halt")
	code = a.finish()
	if len(code) > descOff {
		panic("transaction code exceeds descriptor offset")
	}
	code = append(code, make([]byte, descOff-len(code))...)
	for _, v := range descriptors {
		code = binary.BigEndian.AppendUint32(code, v)
	}
	if len(code) != mapOff {
		panic("descriptor overlap")
	}
	code = append(code, index...)
	code = append(code, make([]byte, workerOff-len(code))...)
	code = append(code, worker...)
	if progress {
		if len(code) > progressUIOff {
			panic("sector worker overlaps progress renderer")
		}
		code = append(code, make([]byte, progressUIOff-len(code))...)
		code = append(code, makeProgressLCD()...)
		if len(code) > tableOff || logicalOff+160*4+128 > alloc {
			panic("progress RAM layout overlap")
		}
	}
	return code, payload, halt
}

// The NOR worker uses physical flash page addresses saved in RAM.
// The all-sector byte/CRC/erase preflight has already run with interrupts masked.
func makeSectorWorker(progress bool) []byte {
	var a assembler
	a.op(0x4f22)
	for _, off := range installOrder {
		a.lit(0, 0xa0000000+uint32(off))
		a.cmp(4, 0)
		a.branch(0x8900, "allowed")
	}
	a.bra("reject")
	a.label("allowed")
	a.imm(0, 1)
	a.cmp(7, 0)
	a.branch(0x8900, "args")
	a.tst(7, 7)
	a.guard(true, "reject", "flag-ok")
	a.label("args")
	a.mov(8, 4)
	a.mov(9, 6)
	a.mov(11, 7)
	a.lit(12, 0xa0000aaa)
	a.lit(13, 0xa0000554)
	cmd := func(reg, val int) {
		a.imm(0, val)
		if val >= 128 {
			a.op(0x600c)
		}
		a.wr(reg, 0, 1)
	}
	a.tst(11, 11)
	a.branch(0x8900, "program")
	cmd(12, 0xaa)
	cmd(13, 0x55)
	cmd(12, 0x80)
	cmd(12, 0xaa)
	cmd(13, 0x55)
	cmd(8, 0x30)
	a.mov(4, 8)
	if progress {
		a.lit(6, 0x08000000)
	}
	a.bsr("poll")
	a.mov(1, 8)
	a.lit(14, 0x4000)
	a.imm(3, -1)
	a.label("blank")
	a.ld(0, 1, 2, true)
	a.cmp(0, 3)
	a.guard(true, "verify-fail", "blank-ok")
	a.dt(14)
	a.branch(0x8b00, "blank")
	a.label("program")
	a.mov(10, 8)
	a.mov(11, 9)
	a.imm(2, 16)
	a.label("page")
	a.ld(3, 9, 2, true)
	a.lit(14, 2048)
	a.label("word")
	a.ld(7, 3, 1, true)
	a.ld(0, 10, 1, false)
	a.cmp(7, 0)
	a.branch(0x8900, "next")
	cmd(12, 0xaa)
	cmd(13, 0x55)
	cmd(12, 0xa0)
	a.wr(10, 7, 1)
	a.mov(4, 10)
	if progress {
		a.lit(6, 0x40000)
	}
	a.bsr("poll")
	a.ld(0, 10, 1, false)
	a.cmp(7, 0)
	a.guard(true, "verify-fail", "word-ok")
	a.label("next")
	a.addi(10, 2)
	a.dt(14)
	a.branch(0x8b00, "word")
	a.dt(2)
	a.branch(0x8b00, "page")
	a.mov(1, 8)
	a.mov(9, 11)
	a.imm(2, 16)
	a.label("verify-page")
	a.ld(3, 9, 2, true)
	a.lit(14, 1024)
	a.label("verify-word")
	a.ld(0, 1, 2, true)
	a.ld(4, 3, 2, true)
	a.cmp(0, 4)
	a.guard(true, "verify-fail", "verify-ok")
	a.dt(14)
	a.branch(0x8b00, "verify-word")
	a.dt(2)
	a.branch(0x8b00, "verify-page")
	a.imm(0, 0)
	a.bra("return")
	a.label("reject")
	a.imm(0, -1)
	a.bra("return")
	a.label("verify-fail")
	a.imm(0, -2)
	a.bra("return")
	a.label("poll")
	if !progress {
		a.lit(6, 0x100000)
	}
	a.imm(5, 64)
	a.label("poll-loop")
	a.ld(0, 4, 1, false)
	a.ld(1, 4, 1, false)
	a.op(0x201a)
	a.tst(0, 5)
	a.branch(0x8900, "ready")
	a.mov(0, 1)
	a.op(0xc820)
	a.branch(0x8b00, "poll-recheck")
	a.dt(6)
	a.branch(0x8b00, "poll-loop")
	a.bra("halt")
	a.label("poll-recheck")
	a.ld(0, 4, 1, false)
	a.ld(1, 4, 1, false)
	a.op(0x201a)
	a.tst(0, 5)
	a.branch(0x8900, "ready")
	a.label("halt")
	if progress {
		// The NOR may still be busy: return to the private RAM caller only,
		// which displays STOPPED and never attempts another write or OS call.
		a.imm(0, -3)
		a.bra("return")
	} else {
		a.bra("halt")
	}
	a.label("ready")
	a.op(0xb)
	a.op(9)
	a.label("return")
	a.op(0x4f26)
	a.op(0xb)
	a.op(9)
	return a.finish()
}
func needErase(before, after []byte) bool {
	for i, v := range before {
		if v&after[i] != after[i] {
			return true
		}
	}
	return false
}
