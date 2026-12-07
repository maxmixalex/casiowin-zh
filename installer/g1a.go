// SPDX-License-Identifier: GPL-3.0-only
package main

import (
	"encoding/binary"
)

// packG1A wraps a native executable in the CASIO add-in container.
func packG1A(body []byte) []byte {
	if len(body) < 0x110 {
		panic("add-in body is too short for checksum")
	}
	b := make([]byte, 0x200+len(body))
	copy(b[0x200:], body)
	copy(b[:14], []byte("USBPower\xf3\x00\x10\x00\x10\x00"))
	b[0xf] = 1
	for i := 0; i < 0x20; i++ {
		b[i] = ^b[i]
	}
	b[0xe] = ^byte(len(b) + 0x41)
	b[0x14] = ^byte(len(b) + 0xb8)
	binary.BigEndian.PutUint32(b[0x10:], ^uint32(len(b)))
	binary.BigEndian.PutUint32(b[0x1f0:], uint32(len(b)))
	var sum uint16
	for i := 0x300; i < 0x310; i += 2 {
		sum += binary.BigEndian.Uint16(b[i:])
	}
	binary.BigEndian.PutUint16(b[0x16:], ^sum)
	copy(b[0x20:], "@ZHCHK")
	copy(b[0x30:], "01.00.0000")
	copy(b[0x3c:], "2026.1206.0000")
	copy(b[0x1d4:], "ZHCHK")
	for y := 0; y < 17; y++ {
		for x := 0; x < 30; x++ {
			if y == 0 || y == 16 || x == 0 || x == 29 || ((y == 4 || y == 12) && x >= 7 && x <= 22) || (y >= 4 && y <= 12 && x == 22-(y-4)*2) {
				b[0x4c+4*y+x/8] |= 0x80 >> uint(x%8)
			}
		}
	}
	return b
}
