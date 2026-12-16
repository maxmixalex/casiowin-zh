/* SPDX-License-Identifier: GPL-3.0-only */
/* SH ABI bridge. SDK caller masks interrupts before entry. No mapped RAM,
   ROM, or OS calls are needed between BL assertion and restoration. */
#ifdef CSW_UNIVERSAL
    .section .data.bridge,"awx"
#else
    .section .ilram,"ax"
#endif
    .balign 4
    .global _csw_ram_call
    .type _csw_ram_call,@function
_csw_ram_call:
    mov r15,r1
    mov r5,r15
    mov.l r1,@-r15
    sts.l pr,@-r15
    stc sr,r0
    mov.l r0,@-r15
    mov.l .Lmask,r1
    or r1,r0
    ldc r0,sr
    jsr @r6
    nop
    mov.l @r15+,r1
    ldc r1,sr
    lds.l @r15+,pr
    mov.l @r15+,r15
    rts
    nop
    .balign 4
.Lmask:
    .long 0x100000f0
    .size _csw_ram_call,.-_csw_ram_call
