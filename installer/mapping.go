// SPDX-License-Identifier: GPL-3.0-only
package main

const pagedAlloc = 0x1000
const pagedTableOff = 0x800

type pageLayout struct {
	alloc, tableOff, ramOff, dataOff uint32
}

var compactPageLayout = pageLayout{pagedAlloc, pagedTableOff, 0x600, 0xe00}
var installerPageLayout = pageLayout{0x2000, 0x1800, 0x600, 0x1e00}

func makePagedStream(payload, code []byte, entry, report uint32, cfg pageLayout) ([]byte, uint32, uint32) {
	dataVA := entry + cfg.dataOff
	ramOff, alloc, tableOff := cfg.ramOff, cfg.alloc, cfg.tableOff
	if dataVA%4096 != 0 || tableOff+192*4 > alloc || alloc%32 != 0 {
		panic("invalid installer allocation")
	}
	pages := len(payload) / 4096
	if len(payload)%4096 != 0 || pages < 1 || pages > 192 {
		panic("bad page count")
	}
	var a assembler
	for i := 8; i <= 14; i++ {
		a.op(uint16(0x2f06 | i<<4))
	}
	a.op(0x4f22)
	if cfg == installerPageLayout {
		a.op(0x2f76)
	} // preserve explicit action selector across OS services
	a.lit(4, alloc)
	a.lit(2, 0x80010070)
	a.lit(0, 0xacd)
	a.op(0x420b)
	a.op(9)
	a.tst(0, 0)
	a.guard(false, "reject", "alloc-ok")
	a.mov(8, 0)
	a.lit(1, 0x88000000)
	a.op(0x3012)
	a.guard(true, "free-reject", "ram-low")
	a.lit(1, 0x88080000-alloc)
	a.op(0x3016)
	a.guard(false, "free-reject", "ram-high")
	a.op(0xc803)
	a.guard(true, "free-reject", "ram-align")
	// Drain/invalidate the cached alias of the allocated RAM before
	// writing any P2 code or physical page table. SH4 cache line=32 B.
	// The current emulator has no cache timing; OCBP is a no-op there.
	a.mov(1, 8)
	a.lit(0, 0xffffffe0)
	a.and(1, 0)
	a.lit(3, alloc/32+1)
	a.cmp(1, 8)
	a.branch(0x8b00, "flush-heap")
	a.addi(3, -1)
	a.label("flush-heap")
	a.op(0x01a3)
	a.addi(1, 32)
	a.dt(3)
	a.branch(0x8b00, "flush-heap")
	a.mov(9, 8)
	a.lit(0, 0x20000000)
	a.or(9, 0)
	a.lit(0, tableOff)
	a.add(9, 0)
	a.lit(4, dataVA)
	a.lit(5, 4096)
	a.lit(6, uint32(pages))
	a.lit(11, 0xfffffc00)
	a.lit(12, 0x100)
	a.lit(13, 0x190)
	a.label("page")
	a.ld(0, 4, 2, false) // native demand paging
	a.lit(7, 0xf6000000)
	a.lit(10, 0xf7000000)
	a.imm(14, 64)
	a.label("slot")
	a.ld(0, 7, 2, false)
	a.mov(1, 0)
	a.and(0, 11)
	a.cmp(0, 4)
	a.branch(0x8b00, "next-slot")
	a.tst(1, 12)
	a.branch(0x8900, "next-slot")
	a.ld(0, 10, 2, false)
	a.mov(2, 0)
	a.and(2, 13)
	a.lit(3, 0x110)
	a.cmp(2, 3)
	a.guard(true, "free-reject", "size-ok")
	// ASID or shared entry. Read the live PTEH rather than relying on ASID 0.
	a.imm(2, 2)
	a.tst(0, 2)
	a.branch(0x8b00, "asid-ok")
	a.lit(2, 0xff000000)
	a.ld(2, 2, 2, false)
	a.imm(3, -1)
	a.op(0x633c)
	a.and(1, 3)
	a.and(2, 3)
	a.cmp(1, 2)
	a.branch(0x8b00, "next-slot")
	a.label("asid-ok")
	a.lit(1, 0x1ffff000)
	a.and(0, 1)
	a.lit(1, 0x250000)
	a.op(0x3012)
	a.guard(true, "free-reject", "low-ok")
	a.lit(1, 0x3ff000)
	a.op(0x3016)
	a.guard(false, "free-reject", "high-ok")
	a.lit(1, 0xa0000000)
	a.or(0, 1)
	a.wr(9, 0, 2)
	a.addi(9, 4)
	a.bra("mapped")
	a.label("next-slot")
	a.lit(0, 0x100)
	a.add(7, 0)
	a.add(10, 0)
	a.dt(14)
	a.branch(0x8b00, "slot")
	a.bra("free-reject")
	a.label("mapped")
	a.add(4, 5)
	a.dt(6)
	a.branch(0x8b00, "page")
	if cfg == installerPageLayout && entry == guardTransaction {
		a.imm(4, 9)
		a.lit(0, guardUI)
		a.op(0x400b)
		a.op(9)
	}
	a.mov(2, 8)
	a.lit(0, 0x20000000)
	a.or(2, 0)
	a.mov(3, 2)
	a.lit(1, entry+ramOff)
	a.lit(4, uint32(len(code)/4))
	a.label("copy")
	a.ld(0, 1, 2, true)
	a.wr(2, 0, 2)
	a.addi(2, 4)
	a.dt(4)
	a.branch(0x8b00, "copy")
	a.mov(4, 3)
	a.lit(0, tableOff)
	a.add(4, 0)
	a.lit(5, uint32(pages))
	if cfg == installerPageLayout {
		a.ld(6, 15, 2, false)
	}
	a.op(0x430b)
	a.op(9)
	done := entry + uint32(2*len(a.words))
	a.mov(9, 0)
	a.mov(4, 8)
	a.lit(2, 0x80010070)
	a.lit(0, 0xacc)
	a.op(0x420b)
	a.op(9)
	a.mov(0, 9)
	if report != 0 {
		a.mov(4, 9)
		a.lit(0, report)
		a.op(0x400b)
		a.op(9)
	}
	a.bra("return")
	a.label("free-reject")
	a.mov(4, 8)
	a.lit(2, 0x80010070)
	a.lit(0, 0xacc)
	a.op(0x420b)
	a.op(9)
	a.label("reject")
	reject := entry + uint32(2*len(a.words))
	a.imm(0, -1)
	if report != 0 {
		a.mov(4, 0)
		a.lit(0, report)
		a.op(0x400b)
		a.op(9)
	}
	a.label("return")
	if cfg == installerPageLayout {
		a.addi(15, 4)
	}
	a.op(0x4f26)
	for i := 14; i >= 8; i-- {
		a.op(uint16(0x60f6 | i<<8))
	}
	a.op(0xb)
	a.op(9)
	head := a.finish()
	if len(head) > int(ramOff) || len(code) == 0 || len(code)%4 != 0 || len(code) > int(tableOff) || int(ramOff)+len(code) > int(dataVA-entry) {
		panic("paged installer code overlap")
	}
	body := make([]byte, int(dataVA-entry)+len(payload))
	copy(body, head)
	copy(body[ramOff:], code)
	copy(body[dataVA-entry:], payload)
	return packG1A(body), done, reject
}
