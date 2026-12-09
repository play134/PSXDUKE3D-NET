/* Analog shaping, kept in a separate verified unused InitPAD code region. */
#ifndef DEADZONE
#define DEADZONE 16
#endif

int dk_axis(unsigned int raw, int maximum, int curve)
{
    /* Initialized data, not BSS: the game owns BSS clearing. */
    static int pitch_remainder = 1;
    int x = (int)raw - 128;
    int negative = x < 0;
    int extent = negative ? 128 - DEADZONE : 127 - DEADZONE;
    int level, denominator = 128;
    if (negative) x = -x;
    x -= DEADZONE;
    if (x <= 0) {
        if (curve == 2) pitch_remainder = 0;
        return 0;
    }
    /* Normalize first; aiming mixes linear and quadratic response. */
    x = x * 128 / extent;
    if (curve) x = (x * 64 + x * x / 2) / 128;
    if (negative) x = -x;
    if (curve) {
        level = *(volatile unsigned char *)0x800B5401;
        if (level > 9) level = 2;
        maximum *= level + 1;
        denominator = 1280;
    }
    x *= maximum;
    if (curve == 2) {
        /* Preserve sub-unit pitch at low sensitivity instead of creating a
           second dead zone through rounding. Only final commands go online. */
        x += pitch_remainder;
        pitch_remainder = x % denominator;
    }
    return x / denominator;
}
