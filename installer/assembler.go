// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"encoding/binary"
	"fmt"
)

type assembler struct {
	words    []uint16
	literals []struct {
		at, reg int
		value   uint32
	}
	branches []struct {
		at    int
		op    uint16
		label string
	}
	labels map[string]int
}

func (a *assembler) op(w uint16) { a.words = append(a.words, w) }
func (a *assembler) lit(reg int, v uint32) {
	a.literals = append(a.literals, struct {
		at, reg int
		value   uint32
	}{len(a.words), reg, v})
	a.op(0)
}
func (a *assembler) label(s string) {
	if a.labels == nil {
		a.labels = map[string]int{}
	}
	if previous, exists := a.labels[s]; exists && previous != len(a.words) {
		panic("duplicate label: " + s)
	}
	a.labels[s] = len(a.words)
}
func (a *assembler) branch(op uint16, label string) {
	a.branches = append(a.branches, struct {
		at    int
		op    uint16
		label string
	}{len(a.words), op, label})
	a.op(0)
}
func (a *assembler) finish() []byte {
	p := make([]byte, (len(a.words)*2+3)&^3)
	for i, w := range a.words {
		binary.BigEndian.PutUint16(p[i*2:], w)
	}
	for _, f := range a.branches {
		l, ok := a.labels[f.label]
		d := l - f.at - 2
		if f.op == 0xa000 || f.op == 0xb000 {
			if !ok || d < -2048 || d > 2047 {
				panic("bad installer long branch")
			}
			binary.BigEndian.PutUint16(p[2*f.at:], f.op|uint16(d&4095))
		} else {
			if !ok || d < -128 || d > 127 {
				panic(fmt.Sprintf("bad installer branch to %s (displacement %d)", f.label, d))
			}
			binary.BigEndian.PutUint16(p[2*f.at:], f.op|uint16(d&255))
		}
	}
	for _, f := range a.literals {
		d := (len(p) - ((2*f.at + 4) &^ 3)) / 4
		if d < 0 || d > 255 {
			panic("bad installer literal")
		}
		binary.BigEndian.PutUint16(p[2*f.at:], 0xd000|uint16(f.reg<<8)|uint16(d))
		p = binary.BigEndian.AppendUint32(p, f.value)
	}
	return p
}
func (a *assembler) mov(n, m int)  { a.op(0x6003 | uint16(n<<8|m<<4)) }
func (a *assembler) imm(n, v int)  { a.op(0xe000 | uint16(n<<8|v&255)) }
func (a *assembler) addi(n, v int) { a.op(0x7000 | uint16(n<<8|v&255)) }
func (a *assembler) add(n, m int)  { a.op(0x300c | uint16(n<<8|m<<4)) }
func (a *assembler) and(n, m int)  { a.op(0x2009 | uint16(n<<8|m<<4)) }
func (a *assembler) or(n, m int)   { a.op(0x200b | uint16(n<<8|m<<4)) }
func (a *assembler) cmp(n, m int)  { a.op(0x3000 | uint16(n<<8|m<<4)) }
func (a *assembler) tst(n, m int)  { a.op(0x2008 | uint16(n<<8|m<<4)) }
func (a *assembler) ld(n, m, sz int, post bool) {
	op := 0x6000 | n<<8 | m<<4 | sz
	if post {
		op |= 4
	}
	a.op(uint16(op))
}
func (a *assembler) wr(n, m, sz int)  { a.op(uint16(0x2000 | n<<8 | m<<4 | sz)) }
func (a *assembler) dt(n int)         { a.op(uint16(0x4010 | n<<8)) }
func (a *assembler) bra(label string) { a.branch(0xa000, label); a.op(9) }
func (a *assembler) bsr(label string) { a.branch(0xb000, label); a.op(9) }
func (a *assembler) guard(eq bool, fail string, skip string) {
	if eq {
		a.branch(0x8900, skip)
	} else {
		a.branch(0x8b00, skip)
	}
	a.bra(fail)
	a.label(skip)
}
