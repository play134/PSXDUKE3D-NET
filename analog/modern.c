/* Duke Total Meltdown SLUS-00355: CONTROL_GetInput wrapper, Psy-Q -G0. */
typedef unsigned char u8;
typedef unsigned int u32;
typedef int (*input_fn)(int *);
#define WORD(a) (*(volatile u32 *)(a))
#define BYTE(a) (*(volatile u8 *)(a))
#ifndef MOVE_SPEED
#define MOVE_SPEED 80
#endif
#ifndef YAW_SPEED
#define YAW_SPEED 80
#endif
#ifndef PITCH_SPEED
#define PITCH_SPEED 8
#endif
#ifndef INVERT_Y
#define INVERT_Y 0
#endif
typedef int (*axis_fn)(unsigned int, int, int);
#define dk_axis ((axis_fn)0x80093E54)

int dk_modern_input(int *out)
{
    int result = ((input_fn)0x8008D608)(out);
    int index = (int)WORD(0x800B5DF8); /* gp+4580, first valid local pad */
    volatile u8 *pad;
    u32 held, edge, flags, events;
    int layout = BYTE(0x800B5402);
    int vita = layout == 0;
    WORD(0x800B24C0) = 0; /* default native aim-mode flag for digital/classic */
    /* Analog: MODERN (0) is Vita; NUKEM2 (1) is the former MODERN map. */
    if (!out || index < 0 || index > 7 || layout > 1) return result;
    pad = (volatile u8 *)(0x800B61AC + index * 14);
    if (pad[0] != 0 || (pad[1] != 0x73 && pad[1] != 0x53)) return result;
    WORD(0x800B24C0) = 1; /* synchronized input bit 23: relative free look */
    held = (u32)pad[2] | ((u32)pad[3] << 8); /* libetc button order */
    edge = WORD(0x800B5D74); /* physical rising edges from native poll */
    out[0] = dk_axis(pad[6], MOVE_SPEED, 0); /* LX -> strafe */
    out[1] = 0;
    out[2] = dk_axis(pad[7], MOVE_SPEED, 0) * 64; /* LY -> forward */
    out[3] = dk_axis(pad[4], YAW_SPEED, 1) * 64;  /* RX -> yaw */
    out[4] = dk_axis(pad[5], PITCH_SPEED, 2) * (INVERT_Y ? -1 : 1);
    out[5] = 0;
    flags = 0;
    events = WORD(0x800B5BC8) & 0x40; /* native sticky menu event */
    if (vita) {
        if (held & 4) events |= 0x20000; /* L1: quick kick */
        /* Translate Vita buttons to the common mapper below. Keep original
           physical edges untouched in the native menu/pause handling. */
        held = (held & 0x02c0) | ((held & 8) >> 2) |
               ((held & 0x10) << 1) | ((held & 0x4000) >> 5);
        edge = (edge & 0xa400) | ((edge & 2) << 2) |
               ((edge & 1) << 4) | ((edge & 0x20) << 7) |
               ((edge & 0x1000) << 2);
    }
    if (held & 0x0002) flags |= 0x20;
    if (held & 0x0044) flags |= 0x200;
    if (held & 0x0021) flags |= 0x400;
    if (held & 0x0080) flags |= 0x40;    /* Square: open/use */
    if (held & 0x0200) flags |= 0x80;
    if (edge & 0x0008) events |= 0x40000;
    if (edge & 0x0010) events |= 0x80000;
    if (edge & 0x8000) flags |= 0x40000000; /* D-pad left: previous item */
    if (edge & 0x2000) flags |= 0x80000000; /* D-pad right: next item */
    if (edge & 0x1000) flags |= 0x20000000;
    if (edge & 0x4000) events |= 0x8;
    if (edge & 0x0400) events |= 0x200;  /* R3: center view */
    WORD(0x800B5BC4) = flags;
    WORD(0x800B5BC8) = events;
    return result;
}
