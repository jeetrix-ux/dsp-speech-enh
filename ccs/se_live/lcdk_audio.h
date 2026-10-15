/* lcdk_audio.h -- LINE IN / LINE OUT on the LCDK6748 at 8 kHz, one hop at a time. */
#ifndef LCDK_AUDIO_H
#define LCDK_AUDIO_H

#define LA_HOP 128                  /* must equal SE_M */

extern volatile int  la_ready;     /* buffer index the ISR just filled, -1 = none */
extern volatile long la_hops;
extern volatile long la_overruns;
extern volatile long la_frames;    /* McASP frames (interrupts) since start            */
extern volatile long la_restarts;  /* McASP restarts by the stall watchdog in la_poll() */
#define LA_INPUT_LINE 0             /* LINE IN jack -> LINE1L/R, ADC gain 0 dB          */
#define LA_INPUT_MIC  1             /* MIC jack -> MIC3L/R, 2 V bias, ADC gain +20 dB   */
extern volatile int  la_input;     /* set before la_init(); default LA_INPUT_MIC        */
extern volatile int  la_raw;       /* 1 = raw pass-through in the ISR, 2 = 500 Hz test tone */
extern float la_in[2][LA_HOP];     /* input hop being captured / just captured */
extern float la_out[2][LA_HOP];    /* output hop being played  / to be filled  */

/* Live codec access from the debugger: write 0x10000 | reg << 8 | val to la_codec_req (write) or
   0x20000 | reg << 8 (read); the main loop does the I2C transfer, stores the result (0 / value,
   or -1) in la_codec_rc and clears la_codec_req. */
extern volatile unsigned int la_codec_req;
extern volatile int          la_codec_rc;
void la_poll(void);

/* Configure pinmux, I2C, AIC3106 (8 kHz, LINE IN or MIC -> ADC, DAC -> LINE OUT), McASP0 and the
   interrupt, then start. Returns 0, or -(n) if codec register write number n failed. */
int la_init(void);

#endif
