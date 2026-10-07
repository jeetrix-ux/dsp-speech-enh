/* C6748_se.cmd -- se_live memory map.
 * Code and data in the 256 KB L2 RAM (all of L2 is RAM after reset; L1P/L1D are cache).
 * If your GEL turns part of L2 into cache and the load fails, change DSPL2RAM to SHRAM
 * below (slower L3 memory, so cycle counts rise) and say so next to any number you report.
 * Stack (16 KB) and heap (32 KB, for CIO file buffers) are set in the project linker options.
 */

MEMORY
{
    DSPL2RAM     o = 0x00800000  l = 0x00040000   /* 256 KB L2 RAM      */
    SHRAM        o = 0x80000000  l = 0x00020000   /* 128 KB shared RAM  */
    DDR2         o = 0xC0000000  l = 0x08000000   /* 128 MB DDR2        */
}

SECTIONS
{
    .vecs          >  DSPL2RAM
    .text          >  DSPL2RAM
    .stack         >  DSPL2RAM
    .bss           >  DSPL2RAM
    .cio           >  DSPL2RAM
    .const         >  DSPL2RAM
    .data          >  DSPL2RAM
    .switch        >  DSPL2RAM
    .sysmem        >  DSPL2RAM
    .far           >  DSPL2RAM
    .args          >  DSPL2RAM
    .ppinfo        >  DSPL2RAM
    .ppdata        >  DSPL2RAM
    .cinit         >  DSPL2RAM
    .binit         >  DSPL2RAM
    .init_array    >  DSPL2RAM
    .neardata      >  DSPL2RAM
    .fardata       >  DSPL2RAM
    .rodata        >  DSPL2RAM
    .c6xabi.exidx  >  DSPL2RAM
    .c6xabi.extab  >  DSPL2RAM
}
