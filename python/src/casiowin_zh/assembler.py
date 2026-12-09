# SPDX-License-Identifier: GPL-3.0-only
"""Small checked assembler for the target's SH instruction sequences."""

import struct
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Literal

Branch = Literal["bra", "bt", "bf"]

# Optional linker audit: record actual literal-pool locations, never scan opcodes.
LITERAL_TRACE: ContextVar[dict[int, int] | None] = ContextVar("literal_trace", default=None)


@dataclass
class Assembler:
    start: int
    data: bytearray = field(default_factory=bytearray)
    labels: dict[str, int] = field(default_factory=dict)
    branches: list[tuple[int, Branch, str]] = field(default_factory=list)
    loads: list[tuple[int, int, int]] = field(default_factory=list)
    literals: dict[int, int] = field(default_factory=dict)

    @property
    def pc(self) -> int:
        return self.start + len(self.data)

    def op(self, word: int) -> None:
        self.data.extend(struct.pack(">H", word))

    def label(self, name: str) -> None:
        if name in self.labels:
            raise ValueError(f"Duplicate SH label {name}")
        self.labels[name] = self.pc

    def branch(self, kind: Branch, target: str) -> None:
        self.branches.append((self.pc, kind, target))
        self.op(0)

    def lit(self, register: int, value: int) -> None:
        if not 0 <= register < 16 or not 0 <= value <= 0xFFFFFFFF:
            raise ValueError("Invalid SH literal")
        self.loads.append((self.pc, register, value))
        self.literals.setdefault(value, 0)
        self.op(0)

    def finish(self) -> bytes:
        if self.pc % 4:
            self.op(0x0009)
        for value in self.literals:
            self.literals[value] = self.pc
            self.data.extend(struct.pack(">I", value))
        for pc, register, value in self.loads:
            distance = self.literals[value] - ((pc + 4) & ~3)
            if not 0 <= distance <= 1020 or distance % 4:
                raise ValueError("SH literal is outside the PC-relative range")
            struct.pack_into(
                ">H", self.data, pc - self.start, 0xD000 | (register << 8) | (distance // 4)
            )
        for pc, kind, target in self.branches:
            distance = (self.labels[target] - pc - 4) // 2
            if kind == "bra":
                if not -2048 <= distance < 2048:
                    raise ValueError("SH BRA is outside its displacement range")
                opcode = 0xA000 | (distance & 4095)
            else:
                if not -128 <= distance < 128:
                    raise ValueError("SH conditional branch is outside its displacement range")
                opcode = {"bt": 0x8900, "bf": 0x8B00}[kind] | (distance & 255)
            struct.pack_into(">H", self.data, pc - self.start, opcode)
        trace = LITERAL_TRACE.get()
        if trace is not None:
            for value, address in self.literals.items():
                if address in trace and trace[address] != value:
                    raise ValueError("Conflicting SH literal relocation")
                trace[address] = value
        return bytes(self.data)
