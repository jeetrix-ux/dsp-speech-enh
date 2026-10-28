/* lcdk_audio.c -- bare-metal LINE IN / LINE OUT for the TMDSLCDK6748 at 8 kHz, mono, per-sample
 * McASP interrupt with a ping-pong hop buffer.
 *
 * Register values follow TI's C6748 StarterWare 1.20 LCDK McASP loopback example
 * (examples/lcdkC6748/mcasp/mcaspPlayBk.c, drivers/mcasp.c, drivers/i2c.c, platform pinmux,
 * aic31.c; BSD-3-Clause, Copyright (C) 2010-2012 Texas Instruments Incorporated), re-expressed
 * as direct register writes, with the codec rate changed to 8 kHz and the EDMA replaced by a
 * CPU interrupt. The AIC3106 is the clock master (BCLK, WCLK); McASP0 is a slave.
 *
 * Data format follows the Chassaing/Reay L138_LCDK_aic3106_init.c that is known to work on the
 * LCDK: codec in DSP mode with 16-bit words, seen by McASP as ONE 32-bit slot per frame
 * (left sample in bits 31:16, right in 15:0), bit-wide frame sync, no data delay. The first
 * version used 2-slot I2S framing: the codec powered up and clocked correctly but nothing reached
 * LINE OUT and the input never carried signal (RSTAT showed RSYNCERR). Fixed on the board 15 Oct.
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
#define ICDRR 0x18
#define ICDXR 0x20
#define ICMDR 0x24
#define ICPSC 0x30
#define ICSTR_BB          0x1000u
#define ICSTR_SCD         0x0020u
#define ICSTR_ICXRDY      0x0010u
#define ICSTR_ICRRDY      0x0008u
#define ICSTR_ARDY        0x0004u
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
#define XINTCTL_XDATA     0x0020u

/* DSP interrupt controller */
#define INTMUX1           (INTC + 0x104)       /* INTSEL4..7 */
#define EVT_MCASP0        61

/* ------------------------------------------------------------------------------------------ */
volatile int   la_ready = -1;          /* index of the hop buffer just filled, -1 = none   */
volatile long  la_hops;                /* hops captured since start                         */
volatile long  la_overruns;            /* McASP receive overruns                            */
volatile long  la_frames;              /* McASP interrupts (frames) since start             */
volatile long  la_restarts;            /* McASP restarts by the stall watchdog in la_poll() */
volatile int   la_raw;                 /* 1 = copy input straight to output, skip the hop,
                                          2 = 500 Hz test tone at -12 dBFS (output-path check),
                                          3 = click out, find it on the input (LINE OUT cabled to LINE IN),
                                          4 = click in place of the input, find it on the output */
volatile int   la_lat_loop = -1;       /* la_raw 3: frames from click written to XBUF to its peak in RBUF */
volatile int   la_lat_dig = -1;        /* la_raw 4: frames from click into la_in to its peak in la_out    */
volatile int   la_lat_peak;            /* |peak| of the last measured click, in 16-bit counts             */
volatile long  la_lat_n;               /* clicks measured                                                 */
volatile int   la_input = LA_INPUT_MIC;  /* read by la_init(): LA_INPUT_LINE or LA_INPUT_MIC  */

float la_in[2][LA_HOP];
float la_out[2][LA_HOP];
static int  cur, idx;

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

/* L138_init_aic3106_registers(FS_8000_HZ, gain, 0 dB, input) of Chassaing/Reay, in order. */
static int codec_init(void)
{
    static const unsigned char head[][2] = {
        {0, 0x00}, {1, 0x80},                       /* page 0, soft reset                     */
        {2, 0xAA}, {7, 0x0A},                       /* fs = fsref / 6 = 8 kHz; L, R DAC paths */
        {3, 0x22},                                  /* PLL off, Q = 4: fsref = MCLK/512 = 48k */
        {4, 0x20}, {5, 0x6E}, {6, 0x23},
        {8, 0xC0},                                  /* codec masters BCLK and WCLK            */
        {9, 0x40},                                  /* DSP mode, 16-bit words                 */
        {12, 0x00}, {10, 0x00},                     /* no data offset                         */
    };
    static const unsigned char line_in[][2] = {
        {15, 0x00}, {16, 0x00},                     /* ADC PGA 0 dB                           */
        {19, 0x04}, {22, 0x04},                     /* LINE1L/R -> ADC, ADCs powered          */
    };
    static const unsigned char mic_in[][2] = {
        {15, 0x28}, {16, 0x28},                     /* ADC PGA +20 dB for an electret mic     */
        {19, 0x7C}, {22, 0x7C},                     /* ADCs powered, LINE1 not connected      */
        {17, 0x0F}, {18, 0xF0},                     /* MIC3L -> left ADC, MIC3R -> right ADC  */
        {25, 0x40},                                 /* MICBIAS 2.0 V                          */
    };
    static const unsigned char tail[][2] = {
        {37, 0xE0},                                 /* both DACs on, HPLCOM single-ended      */
        {43, 0x00}, {44, 0x00},                     /* DAC volume 0 dB, unmuted               */
        {82, 0x80}, {86, 0x09},                     /* DAC_L1 -> LEFT_LOP (LINE OUT), on      */
        {92, 0x80}, {93, 0x09},                     /* DAC_R1 -> RIGHT_LOP, on                */
        {101, 0x01}, {102, 0x00},                   /* CODEC_CLKIN = CLKDIV_OUT               */
    };
    const unsigned char (*in)[2] = la_input == LA_INPUT_LINE ? line_in : mic_in;
    unsigned int nin = la_input == LA_INPUT_LINE ? sizeof line_in / 2 : sizeof mic_in / 2;
    unsigned int i, n = 0;
    for (i = 0; i < sizeof head / 2; i++, n++) {
        if (codec_write(head[i][0], head[i][1]) != 0) return -(int)(n + 1);
        if (i == 1) delay(100000);                  /* let the reset settle */
    }
    for (i = 0; i < nin; i++, n++)
        if (codec_write(in[i][0], in[i][1]) != 0) return -(int)(n + 1);
    for (i = 0; i < sizeof tail / 2; i++, n++)
        if (codec_write(tail[i][0], tail[i][1]) != 0) return -(int)(n + 1);
    return 0;
}

/* read one AIC3106 register (write the address, repeated START, read one byte); value or -1 */
static int codec_read(unsigned char reg)
{
    long t;
    int v;
    for (t = 0; (REG(I2C0 + ICMDR) & ICMDR_STP) || (REG(I2C0 + ICSTR) & ICSTR_BB); )
        if (++t > 1000000) return i2c_fail(5);
    REG(I2C0 + ICSTR) = ICSTR_SCD | ICSTR_NACK | ICSTR_ARDY;
    REG(I2C0 + ICSAR) = AIC3106_ADDR;
    REG(I2C0 + ICCNT) = 1;
    REG(I2C0 + ICDXR) = reg;
    REG(I2C0 + ICMDR) = ICMDR_IRS | ICMDR_MST | ICMDR_TRX | ICMDR_STT | ICMDR_FREE;   /* no STOP */
    for (t = 0; !(REG(I2C0 + ICSTR) & ICSTR_ARDY); )
        if ((REG(I2C0 + ICSTR) & ICSTR_NACK) || ++t > 1000000) return i2c_fail(6);
    REG(I2C0 + ICCNT) = 1;
    REG(I2C0 + ICMDR) = ICMDR_IRS | ICMDR_MST | ICMDR_STT | ICMDR_STP | ICMDR_FREE;  /* receive */
    for (t = 0; !(REG(I2C0 + ICSTR) & ICSTR_ICRRDY); )
        if ((REG(I2C0 + ICSTR) & ICSTR_NACK) || ++t > 1000000) return i2c_fail(7);
    v = (int)(REG(I2C0 + ICDRR) & 0xFFu);
    for (t = 0; !(REG(I2C0 + ICSTR) & ICSTR_SCD); )
        if (++t > 1000000) return i2c_fail(8);
    REG(I2C0 + ICSTR) = ICSTR_SCD;
    return v;
}

volatile unsigned int la_codec_req;
volatile int          la_codec_rc;

static void mcasp_init(void);
static void mcasp_start(void);

/* Stall watchdog. A transmit underrun (any CPU halt longer than one frame: a CIO printf, a
   debugger halt) leaves this framing stuck: XBUF full, no XDATA, no more interrupts. If no frame
   arrives for ~4.4 ms (2,000,000 cycles at 456 MHz), reinitialise McASP0 with interrupts off. */
/* last 8 restarts: {TSCH, XSTAT, RSTAT, la_frames} at the moment the stall was detected */
volatile unsigned int la_rst_log[8][4];

static void stall_check(void)
{
    static long last_frames = -1;
    static unsigned int last_t;
    unsigned int now = TSCL;
    if (la_frames != last_frames) {
        last_frames = la_frames;
        last_t = now;
    } else if (now - last_t > 2000000u) {
        unsigned int gie = CSR & 1u;
        unsigned int k = (unsigned int)la_restarts & 7u;
        la_rst_log[k][0] = TSCH;                    /* when (upper 32 bits: ~9.4 s units) */
        la_rst_log[k][1] = REG(MCASP0 + XSTAT);
        la_rst_log[k][2] = REG(MCASP0 + RSTAT);
        la_rst_log[k][3] = (unsigned int)la_frames;
        CSR &= ~1u;
        mcasp_init();
        mcasp_start();
        /* The McASP event line may already be high, so no new edge would reach INT4 and the
           restart would sit idle (seen on the board: ~40 restarts per debugger halt). Set INT4
           by hand: the ISR services XBUF, the line drops, and normal edges resume. */
        ISR = 1u << 4;
        CSR |= gie;
        la_restarts++;
        last_t = TSCL;
    }
}

void la_poll(void)
{
    unsigned int r = la_codec_req;
    stall_check();
    if (r & 0x20000u) {
        la_codec_rc = codec_read((unsigned char)(r >> 8));
        la_codec_req = 0;
    } else if (r & 0x10000u) {
        la_codec_rc = codec_write((unsigned char)(r >> 8), (unsigned char)r);
        la_codec_req = 0;
    }
}

static void mcasp_init(void)
{
    REG(MCASP0 + GBLCTL) = 0;
    REG(MCASP0 + RMASK) = 0xFFFFFFFFu;
    REG(MCASP0 + XMASK) = 0xFFFFFFFFu;
    /* MSB first, 0-bit delay, one 32-bit slot, config-bus access, no rotation */
    REG(MCASP0 + RFMT) = 0x000080F8u;
    REG(MCASP0 + XFMT) = 0x000080F8u;
    /* external bit-wide frame sync and bit clocks, default edges, synchronous */
    REG(MCASP0 + AFSRCTL) = 0;
    REG(MCASP0 + AFSXCTL) = 0;
    REG(MCASP0 + ACLKRCTL) = 0;
    REG(MCASP0 + ACLKXCTL) = 0;
    REG(MCASP0 + AHCLKRCTL) = 0;
    REG(MCASP0 + AHCLKXCTL) = 0;
    REG(MCASP0 + RCLKCHK) = 0;
    REG(MCASP0 + XCLKCHK) = 0;
    REG(MCASP0 + RTDM) = 0x1;                      /* slot 0 only */
    REG(MCASP0 + XTDM) = 0x1;
    REG(MCASP0 + SRCTL(SER_RX)) = 0xE;             /* receiver    */
    REG(MCASP0 + SRCTL(SER_TX)) = 0xD;             /* transmitter */
    REG(MCASP0 + PFUNC) = 0;                       /* all pins are McASP */
    REG(MCASP0 + PDIR) = 1u << SER_TX;             /* only AXR13 drives  */
    REG(MCASP0 + RINTCTL) = 0;
    REG(MCASP0 + XINTCTL) = XINTCTL_XDATA;         /* one interrupt per frame, on transmit */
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

/* Latency click test (la_raw 3 and 4). One click every LAT_PERIOD frames, at k = 0; the peak of
   |v - baseline| over the next LAT_WIN frames gives the delay. The baseline is the mean of v over
   the 256 frames before the click (the ADC has a DC offset). Returns 1 on the click frame. */
#define LAT_PERIOD 2048
#define LAT_WIN    1024
static int   lat_k;
static float lat_acc, lat_dc, lat_max;
static int   lat_arg;

static int lat_step(float v, volatile int *result)
{
    int k = lat_k, click = k == 0;
    float d;
    if (++lat_k == LAT_PERIOD) lat_k = 0;
    if (click) { lat_dc = lat_acc * (1.0f / 256); lat_acc = 0; lat_max = 0; lat_arg = -1; }
    if (k < LAT_WIN) {
        d = v - lat_dc;
        if (d < 0) d = -d;
        if (d > lat_max) { lat_max = d; lat_arg = k; }
    } else if (k == LAT_WIN) {
        *result = lat_arg;
        la_lat_peak = (int)lat_max;
        la_lat_n++;
    }
    if (k >= LAT_PERIOD - 256) lat_acc += v;
    return click;
}

/* One interrupt per frame (8 kHz). RBUF holds left << 16 | right; the left channel is the input.
   Both output channels carry the same sample. */
interrupt void mcasp_isr(void)
{
    unsigned int st = REG(MCASP0 + RSTAT);
    short s = (short)(REG(MCASP0 + RBUF(SER_RX)) >> 16);
    float y;
    int out;

    if (st & RSTAT_ROVRN) { la_overruns++; REG(MCASP0 + RSTAT) = RSTAT_ROVRN; }
    la_frames++;
    la_in[cur][idx] = (float)s * (1.0f / 32768.0f);
    if (la_raw == 2) {
        static const short tone[16] = {      /* 8192 sin(2 pi k / 16): 500 Hz at 8 kHz */
            0, 3135, 5793, 7568, 8192, 7568, 5793, 3135,
            0, -3135, -5793, -7568, -8192, -7568, -5793, -3135 };
        static int k;
        out = tone[k];
        k = (k + 1) & 15;
    } else if (la_raw == 3) {
        out = lat_step((float)s, &la_lat_loop) ? 16384 : 0;
    } else if (la_raw == 1) {
        out = s;
    } else {
        y = la_out[cur][idx];
        if (la_raw == 4)                   /* watch the output in counts; inject after reading it */
            la_in[cur][idx] = lat_step(y * 32768.0f, &la_lat_dig) ? 0.5f : 0.0f;
        if (y > 0.99997f) y = 0.99997f;
        if (y < -1.0f) y = -1.0f;
        out = (int)(y * 32768.0f);
    }
    REG(MCASP0 + XBUF(SER_TX)) = ((unsigned int)out << 16) | ((unsigned int)out & 0xFFFFu);
    if (++idx == LA_HOP) {
        la_ready = cur;
        la_hops++;
        cur ^= 1;
        idx = 0;
    }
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
