/* lcdk_audio.h -- LINE IN / LINE OUT on the LCDK6748 at 8 kHz, one hop at a time. */
#ifndef LCDK_AUDIO_H
#define LCDK_AUDIO_H

#define LA_HOP 128                  /* must equal SE_M */

extern volatile int  la_ready;     /* buffer index the ISR just filled, -1 = none */
extern volatile long la_hops;
extern volatile long la_overruns;
extern volatile int  la_raw;       /* 1 = raw pass-through inside the ISR (bring-up test) */
extern float la_in[2][LA_HOP];     /* input hop being captured / just captured */
extern float la_out[2][LA_HOP];    /* output hop being played  / to be filled  */

/* Configure pinmux, I2C, AIC3106 (8 kHz, LINE IN -> ADC, DAC -> LINE OUT/HP), McASP0 and the
   interrupt, then start. Returns 0, or -(n) if codec register write number n failed. */
int la_init(void);

#endif
