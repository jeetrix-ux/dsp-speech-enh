; vectors.asm -- C674x interrupt vector table for se_live (EABI: C symbols have no underscore; the RTS boot entry is _c_int00).
; Each entry is one 32-byte fetch packet: save B0, branch through it, restore B0.

        .global vectors
        .ref    _c_int00
        .ref    mcasp_isr
        .ref    unused_isr

VEC_ENTRY .macro addr
        STW     B0, *--B15
        MVKL    addr, B0
        MVKH    addr, B0
        B       B0
        LDW     *B15++, B0
        NOP     2
        NOP
        NOP
        .endm

        .sect   ".vecs"
        .align  1024
vectors:
vector0:  VEC_ENTRY _c_int00       ; RESET
vector1:  VEC_ENTRY unused_isr     ; NMI
vector2:  VEC_ENTRY unused_isr     ; reserved
vector3:  VEC_ENTRY unused_isr     ; reserved
vector4:  VEC_ENTRY mcasp_isr      ; INT4  <- McASP0 (event 61)
vector5:  VEC_ENTRY unused_isr
vector6:  VEC_ENTRY unused_isr
vector7:  VEC_ENTRY unused_isr
vector8:  VEC_ENTRY unused_isr
vector9:  VEC_ENTRY unused_isr
vector10: VEC_ENTRY unused_isr
vector11: VEC_ENTRY unused_isr
vector12: VEC_ENTRY unused_isr
vector13: VEC_ENTRY unused_isr
vector14: VEC_ENTRY unused_isr
vector15: VEC_ENTRY unused_isr
