/* SPDX-License-Identifier: GPL-3.0-only */
/* Standard fx-9860G GlibGetOSVersionInfo syscall. Read-only; call in OS world.
   r4/r5: uint8_t* major/minor, r6/r7: uint16_t* release/build. */
    .text
    .balign 4
    .global _csw_os_version
    .type _csw_os_version,@function
_csw_os_version:
    mov #0x15,r0
    mov.l .Ldispatch,r1
    jmp @r1
    nop
    .balign 4
.Ldispatch:
    .long 0x80010070
    .size _csw_os_version,.-_csw_os_version

/* Native language API. Only verified target profiles may dispatch these
   syscalls, and only from the OS world, before any firmware write. */
    .balign 4
    .global _csw_language_call
    .type _csw_language_call,@function
_csw_language_call:
    mov r4,r0
    mov r5,r4
    mov.l .Llang_dispatch,r1
    jmp @r1
    nop
    .balign 4
.Llang_dispatch:
    .long 0x80010070
    .size _csw_language_call,.-_csw_language_call
