/* lcdk_audio.c -- bare-metal LINE IN / LINE OUT for the TMDSLCDK6748 at 8 kHz, mono, per-sample
 * McASP interrupt with a ping-pong hop buffer.
 *
 * Register values follow TI's C6748 StarterWare 1.20 LCDK McASP loopback example
 * (examples/lcdkC6748/mcasp/mcaspPlayBk.c, drivers/mcasp.c, drivers/i2c.c, platform pinmux,
 * aic31.c; BSD-3-Clause, Copyright (C) 2010-2012 Texas Instruments Incorporated), re-expressed
 * as direct register writes, with the codec rate changed to 8 kHz and the EDMA replaced by a
 * CPU interrupt. The AIC3106 is the clock master (BCLK, WCLK); McASP0 is a slave.
 */
#include <c6x.h>
#include "lcdk_audio.h"

#define REG(a)            (*(volatile unsigned int *)(a))

/* base addresses (soc_C6748.h) */
#define SYSCFG0           0x01C14000u
#define PSC1              0x01E27000u
#define I2C0              0x01C22000u
#define MCASP0            0x01D00000u
#define INTC              0x01800000u

/* SYSCFG */
#define KICK0R            (SYSCFG0 + 0x38)
#define KICK1R            (SYSCFG0 + 0x3C)
#define PINMUX(n)         (SYSCFG0 + 0x120 + 4 * (n))

/* PSC */
#define PSC_PTCMD         0x120
#define PSC_PTSTAT        0x128
#define PSC_MDSTAT(n)     (0x800 + 4 * (n))
#define PSC_MDCTL(n)      (0xA00 + 4 * (n))
#define LPSC_MCASP0       7

/* I2C */
#define ICOAR 0x00
#define ICSTR 0x08
#define ICCLKL 0x0C
#define ICCLKH 0x10
#define ICCNT 0x14
#define ICSAR 0x1C
#define ICDXR 0x20
#define ICMDR 0x24
#define ICPSC 0x30
#define ICSTR_BB          0x1000u
#define ICSTR_SCD         0x0020u
#define ICSTR_ICXRDY      0x0010u
#define ICSTR_NACK        0x0002u
#define ICMDR_FREE        0x4000u
#define ICMDR_STT         0x2000u
#define ICMDR_STP         0x0800u
#define ICMDR_MST         0x0400u
#define ICMDR_TRX         0x0200u
#define ICMDR_IRS         0x0020u
#define AIC3106_ADDR      0x18u

/* McASP (hw_mcasp.h) */
#define PFUNC 0x10
#define PDIR 0x14
#define GBLCTL 0x44
#define RGBLCTL 0x60
#define RMASK 0x64
#define RFMT 0x68
#define AFSRCTL 0x6C
#define ACLKRCTL 0x70
#define AHCLKRCTL 0x74
#define RTDM 0x78
#define RINTCTL 0x7C
#define RSTAT 0x80
#define RCLKCHK 0x88
#define XGBLCTL 0xA0
#define XMASK 0xA4
#define XFMT 0xA8
#define AFSXCTL 0xAC
#define ACLKXCTL 0xB0
#define AHCLKXCTL 0xB4
#define XTDM 0xB8
#define XINTCTL 0xBC
#define XSTAT 0xC0
#define XCLKCHK 0xC8
#define SRCTL(n)          (0x180 + 4 * (n))
#define XBUF(n)           (0x200 + 4 * (n))
#define RBUF(n)           (0x280 + 4 * (n))
#define SER_TX            13            /* AXR0[13] -> codec DIN  */
#define SER_RX            14            /* AXR0[14] <- codec DOUT */
#define GBL_XFRST 0x1000u
#define GBL_XSMRST 0x0800u
#define GBL_XSRCLR 0x0400u
#define GBL_XHCLKRST 0x0200u
#define GBL_RFRST 0x0010u
#define GBL_RSMRST 0x0008u
#define GBL_RSRCLR 0x0004u
#define GBL_RHCLKRST 0x0002u
#define RSTAT_ROVRN       0x0001u
#define RINTCTL_RDATA     0x0020u

/* DSP interrupt controller */
#define INTMUX1           (INTC + 0x104)       /* INTSEL4..7 */
#define EVT_MCASP0        61

/* ------------------------------------------------------------------------------------------ */
volatile int   la_ready = -1;          /* index of the hop buffer just filled, -1 = none   */
volatile long  la_hops;                /* hops captured since start                         */
volatile long  la_overruns;            /* McASP receive overruns                            */
volatile int   la_raw;                 /* 1 = copy input straight to output, skip the hop   */

float la_in[2][LA_HOP];
float la_out[2][LA_HOP];
static int  cur, idx, phase;
static short last_in;

static void delay(volatile int n) { while (n-- > 0) ; }

static void psc_enable(unsigned int psc, int lpsc)
{
    while (REG(psc + PSC_PTSTAT) & 1u) ;
    REG(psc + PSC_MDCTL(lpsc)) = (REG(psc + PSC_MDCTL(lpsc)) & ~0x1Fu) | 0x3u;   /* enable */
    REG(psc + PSC_PTCMD) = 1u;                                                  /* GO0    */
    while (REG(psc + PSC_PTSTAT) & 1u) ;
    while ((REG(psc + PSC_MDSTAT(lpsc)) & 0x3Fu) != 0x3u) ;
}

static void pinmux(void)
{
    REG(KICK0R) = 0x83E70B13u;                     /* unlock SYSCFG */
    REG(KICK1R) = 0x95A4F1E0u;
    /* McASP0 ACLKR, ACLKX, AFSR, AFSX, AHCLKR, AHCLKX, AMUTE */
    REG(PINMUX(0)) = (REG(PINMUX(0)) & ~0x0FFFFFFFu) | 0x01111111u;
    /* McASP0 AXR13 (bits 11:8) and AXR14 (bits 7:4) */
    REG(PINMUX(1)) = (REG(PINMUX(1)) & ~0x00000FF0u) | 0x00000110u;
    /* I2C0 SDA (15:12) and SCL (11:8) */
    REG(PINMUX(4)) = (REG(PINMUX(4)) & ~0x0000FF00u) | 0x00002200u;
}

static void i2c_init(void)
{
    REG(I2C0 + ICMDR) = 0;                         /* hold in reset                    */
    REG(I2C0 + ICPSC) = 2;                         /* 24 MHz / 3 = 8 MHz module clock  */
    REG(I2C0 + ICCLKL) = 35;                       /* (35+5)+(35+5) = 80 -> 100 kHz    */
    REG(I2C0 + ICCLKH) = 35;
    REG(I2C0 + ICOAR) = 0x10;
    REG(I2C0 + ICMDR) = ICMDR_IRS;                 /* out of reset                     */
}

/* stage << 16 | ICSTR of the last failed codec write (0 = none); read it from the debugger */
volatile unsigned int la_i2c_fail;

static int i2c_fail(unsigned int stage)
{
    la_i2c_fail = (stage << 16) | (REG(I2C0 + ICSTR) & 0xFFFFu);
    return -1;
}

/* write one AIC3106 register; returns 0 on success, -1 on NACK or timeout.
   SCD rises before the module has finished its own STOP: a new START issued then is lost
   (MST is cleared under it, STT stays pending; seen on the board on the second write).
   So wait for ICMDR.STP and BB to clear first, and load the first byte before START. */
static int codec_write(unsigned char reg, unsigned char val)
{
    long t;
    for (t = 0; (REG(I2C0 + ICMDR) & ICMDR_STP) || (REG(I2C0 + ICSTR) & ICSTR_BB); )
        if (++t > 1000000) return i2c_fail(1);
    REG(I2C0 + ICSTR) = ICSTR_SCD | ICSTR_NACK;    /* clear stale flags */
    REG(I2C0 + ICSAR) = AIC3106_ADDR;
    REG(I2C0 + ICCNT) = 2;
    REG(I2C0 + ICDXR) = reg;
    REG(I2C0 + ICMDR) = ICMDR_IRS | ICMDR_MST | ICMDR_TRX | ICMDR_STT | ICMDR_STP | ICMDR_FREE;
    for (t = 0; !(REG(I2C0 + ICSTR) & ICSTR_ICXRDY); )
        if ((REG(I2C0 + ICSTR) & ICSTR_NACK) || ++t > 1000000) return i2c_fail(2);
    REG(I2C0 + ICDXR) = val;
    for (t = 0; !(REG(I2C0 + ICSTR) & ICSTR_SCD); )
        if (++t > 1000000) return i2c_fail(3);
    if (REG(I2C0 + ICSTR) & ICSTR_NACK) return i2c_fail(4);
    REG(I2C0 + ICSTR) = ICSTR_SCD;
    return 0;
}

/* AIC31Reset + AIC31DataConfig(I2S, 16-bit) + AIC31SampleRateConfig(BOTH, 8000)
   + AIC31ADCInit + AIC31DACInit from StarterWare aic31.c, in the same order. */
static int codec_init(void)
{
    static const unsigned char seq[][2] = {
        {0, 0x00}, {1, 0x80},                       /* page 0, soft reset                */
        {9, 0x00}, {10, 0x00},                      /* I2S, 16-bit slots, no offset      */
        {2, 0xAA},                                  /* ADC and DAC fs = fsref / 6 = 8 kHz */
        {3, 0x84},                                  /* PLL on, P = 4                     */
        {102, 0x08},                                /* PLL_CLKIN = MCLK                  */
        {101, 0x00},                                /* CODEC_CLKIN = PLLDIV_OUT (bit 0)  */
        {98, 0x20},                                 /* GPIO1 = divided PLL IN            */
        {4, 16 << 2},                               /* J = 16                            */
        {5, 0x00}, {6, 0x00},                       /* D = 0                             */
        {11, 0x01},                                 /* R = 1                             */
        {8, 0xD0},                                  /* codec masters BCLK and WCLK       */
        {7, 0x0A},                                  /* fsref 48 kHz, left/right DAC paths */
        {15, 0x00}, {16, 0x00},                     /* ADC PGA 0 dB, unmuted             */
        {17, 0x00}, {18, 0x00},                     /* MIC3L/R to ADC PGA                */
        {25, 0x80},                                 /* MICBIAS 2.5 V                     */
        {19, 0x04}, {22, 0x04},                     /* LINE1L/R to ADC, powered          */
        {37, 0xE0},                                 /* power up both DACs                */
        {41, 0x02}, {42, 0x6C},                     /* DAC L1/R1 paths                   */
        {47, 0x80}, {51, 0x09},                     /* DAC_L1 -> HPLOUT                  */
        {64, 0x80}, {65, 0x09},                     /* DAC_R1 -> HPROUT                  */
        {82, 0x80}, {86, 0x09},                     /* DAC_L1 -> LEFT_LOP (LINE OUT)     */
        {92, 0x80}, {93, 0x09},                     /* DAC_R1 -> RIGHT_LOP               */
        {43, 0x00}, {44, 0x00},                     /* unmute DACs                       */
    };
    unsigned int i;
    for (i = 0; i < sizeof seq / sizeof seq[0]; i++) {
        if (codec_write(seq[i][0], seq[i][1]) != 0) return -(int)(i + 1);
        if (i == 1) delay(100000);                  /* let the reset settle */
    }
    return 0;
}

static void mcasp_init(void)
{
    REG(MCASP0 + RGBLCTL) = 0;
    REG(MCASP0 + XGBLCTL) = 0;
    REG(MCASP0 + RMASK) = 0xFFFF;
    REG(MCASP0 + XMASK) = 0xFFFF;
    /* MSB first, 1-bit delay, 16-bit slot, CPU (config-port) access; TX rotate 16 */
    REG(MCASP0 + RFMT) = 0x00018078u;
    REG(MCASP0 + XFMT) = 0x0001807Cu;
    /* 2-slot TDM (I2S), word-wide frame sync, external; RX on falling, TX on rising edge */
    REG(MCASP0 + AFSRCTL) = 0x111;
    REG(MCASP0 + AFSXCTL) = 0x110;
    /* external bit clocks: RX samples on rising edge, TX shifts on falling edge; synchronous */
    REG(MCASP0 + ACLKRCTL) = 0x80;
    REG(MCASP0 + AHCLKRCTL) = 0x0;
    REG(MCASP0 + ACLKXCTL) = 0x80;
    REG(MCASP0 + AHCLKXCTL) = 0x0;
    REG(MCASP0 + RCLKCHK) = 0x00FF0005u;
    REG(MCASP0 + XCLKCHK) = 0x00FF0005u;
    REG(MCASP0 + RTDM) = 0x3;
    REG(MCASP0 + XTDM) = 0x3;
    REG(MCASP0 + SRCTL(SER_RX)) = 0x2;            /* receiver    */
    REG(MCASP0 + SRCTL(SER_TX)) = 0x1;            /* transmitter */
    REG(MCASP0 + PFUNC) = 0;                       /* all pins are McASP */
    REG(MCASP0 + PDIR) = 1u << SER_TX;             /* only AXR13 drives  */
    REG(MCASP0 + RINTCTL) = RINTCTL_RDATA;         /* one interrupt per received slot */
    REG(MCASP0 + XINTCTL) = 0;
}

static void mcasp_start(void)
{
    REG(MCASP0 + GBLCTL) |= GBL_RHCLKRST;  while (!(REG(MCASP0 + GBLCTL) & GBL_RHCLKRST)) ;
    REG(MCASP0 + GBLCTL) |= GBL_XHCLKRST;  while (!(REG(MCASP0 + GBLCTL) & GBL_XHCLKRST)) ;
    REG(MCASP0 + RSTAT) = 0xFFFF;
    REG(MCASP0 + GBLCTL) |= GBL_RSRCLR;    while (!(REG(MCASP0 + GBLCTL) & GBL_RSRCLR)) ;
    REG(MCASP0 + XSTAT) = 0xFFFF;
    REG(MCASP0 + GBLCTL) |= GBL_XSRCLR;    while (!(REG(MCASP0 + GBLCTL) & GBL_XSRCLR)) ;
    REG(MCASP0 + XBUF(SER_TX)) = 0;                /* service XBUF before the state machine */
    REG(MCASP0 + GBLCTL) |= GBL_RSMRST;    while (!(REG(MCASP0 + GBLCTL) & GBL_RSMRST)) ;
    REG(MCASP0 + GBLCTL) |= GBL_XSMRST;    while (!(REG(MCASP0 + GBLCTL) & GBL_XSMRST)) ;
    REG(MCASP0 + GBLCTL) |= GBL_RFRST;     while (!(REG(MCASP0 + GBLCTL) & GBL_RFRST)) ;
    REG(MCASP0 + GBLCTL) |= GBL_XFRST;     while (!(REG(MCASP0 + GBLCTL) & GBL_XFRST)) ;
}

/* One interrupt per I2S slot (left, right): 16 kHz. The left slot is the mono input; both
   slots carry the same output sample. If the slot phase starts on the right channel instead,
   the input is simply the right channel, which is identical for a mono source. */
interrupt void mcasp_isr(void)
{
    unsigned int st = REG(MCASP0 + RSTAT);
    short s = (short)(REG(MCASP0 + RBUF(SER_RX)) & 0xFFFFu);
    float y;
    int out;

    if (st & RSTAT_ROVRN) { la_overruns++; REG(MCASP0 + RSTAT) = RSTAT_ROVRN; }
    if (phase == 0) {
        last_in = s;
        la_in[cur][idx] = (float)s * (1.0f / 32768.0f);
    }
    if (la_raw) {
        out = last_in;
    } else {
        y = la_out[cur][idx];
        if (y > 0.99997f) y = 0.99997f;
        if (y < -1.0f) y = -1.0f;
        out = (int)(y * 32768.0f);
    }
    REG(MCASP0 + XBUF(SER_TX)) = (unsigned int)out & 0xFFFFu;
    if (phase == 1 && ++idx == LA_HOP) {
        la_ready = cur;
        la_hops++;
        cur ^= 1;
        idx = 0;
    }
    phase ^= 1;
}

int la_init(void)
{
    extern void vectors(void);
    int rc;

    pinmux();
    psc_enable(PSC1, LPSC_MCASP0);                 /* I2C0 is always on */
    i2c_init();
    rc = codec_init();
    if (rc != 0) return rc;
    mcasp_init();

    /* McASP0 event 61 -> CPU INT4 */
    ISTP = (unsigned int)vectors;
    REG(INTMUX1) = (REG(INTMUX1) & ~0x7Fu) | EVT_MCASP0;
    ICR = 1u << 4;
    IER |= (1u << 4) | 2u;                         /* INT4 + NMIE */
    mcasp_start();
    CSR |= 1u;                                     /* GIE */
    return 0;
}
