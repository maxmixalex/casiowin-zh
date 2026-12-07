/* SPDX-License-Identifier: GPL-3.0-only */
/* Virtual RAM test image only. All code and literal pools share one span. */
ENTRY(csw_ram_worker)
SECTIONS {
    . = 0xa8001000;
    .worker : {
        KEEP(*(.text.entry))
        *(.text .text.*)
        *(.rodata .rodata.*)
        /* Include room for the fetch audit at the final instruction. */
        SHORT(0x0009)
        SHORT(0x0009)
    }
    .forbidden : { *(.data .data.* .bss .bss.* COMMON .got .got.* .plt .plt.*) }
    /DISCARD/ : { *(.comment .note* .eh_frame* .gcc_except_table*) }
    ASSERT(csw_ram_worker == 0xa8001000, "RAM worker entry drift")
    ASSERT(SIZEOF(.worker) <= 0x6000, "RAM worker exceeds its allocation")
    ASSERT(SIZEOF(.forbidden) == 0, "RAM worker must not depend on mutable globals")
}
