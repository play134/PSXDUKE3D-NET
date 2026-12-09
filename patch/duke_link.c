/*
 * duke_link.c - replacement link-cable transport for Duke Nukem: Total Meltdown (SLUS-00355).
 *
 * Linked at 0x8009E634, over the game's libcomb/libsio code (dead once these hooks are in).
 * Build: ccpsx -G0 (the game owns $gp) - see build_patch.py.
 *
 * The game's own packet protocol assumes a lossless byte stream (libcomb gave it one with
 * per-byte flow control). This driver keeps that promise over lossy paths - a PS1 SIO FIFO
 * overrun, an emulator, a serial<->UDP bridge - with a small reliable link layer underneath:
 *
 *   frame  := 7E  type  body...  crc16(type,body)  7E      (7E/7D inside escaped: 7D, b^20)
 *   'D'    := seq(1) payload(n)    one frame per game write(), go-back-N, 15-frame window
 *   'A'    := next expected seq    sent after every received data frame
 *   'P'    := 1 = inside multiplayer, 0 = menu (presence; also lights the MULTIPLAYER item)
 *
 * Received payload is written straight into the game's RX ring but only published (write index
 * advanced) when the frame's CRC and sequence check out. Retransmission and presence beacons
 * run from the game's VSync callback, so they continue while the game waits for data.
 */

typedef unsigned char  u8;
typedef unsigned short u16;
typedef unsigned int   u32;

/* ---- game state used by the original read callback (addresses from SLUS_003.55) ---- */
#define DK_RXBUF   ((volatile u8 *)0x800B62E0)   /* 2048-byte RX ring                 */
#define DK_RXW     (*(volatile int *)0x800CD160) /* write index (advanced per byte)   */
#define DK_RXR     (*(volatile int *)0x800CCED0) /* read index (game consumer)        */
#define DK_RXIDLE  (*(volatile int *)0x8009F9F8) /* 1 = no read armed (ring was full) */
#define DK_RXSIZE  2048

/* ---- game libetc ---- */
typedef void *(*intcb_fn)(int irq, void (*func)(void));
typedef void *(*vcb_fn)(void (*func)(void));
typedef void (*void_fn)(void);
#define InterruptCallback ((intcb_fn)0x80094504)
#define VSyncCallback     ((vcb_fn)0x80094564)
#define ResetCallback     ((void_fn)0x800944D4)
#define VCOUNT            (*(volatile u32 *)0x800B0A78)   /* vblank counter (VSync(-1)) */

/* ---- SIO1 registers ---- */
#define SIO1_DATA   (*(volatile u8  *)0x1F801050)
#define SIO1_STAT   (*(volatile u32 *)0x1F801054)
#define SIO1_MODE   (*(volatile u16 *)0x1F801058)
#define SIO1_CTRL   (*(volatile u16 *)0x1F80105A)
#define SIO1_BAUD   (*(volatile u16 *)0x1F80105E)
#define I_MASK      (*(volatile u32 *)0x1F801074)

#define ST_TXRDY    0x0001
#define ST_RXNE     0x0002
#define ST_ERRS     0x0038

#define CT_TXEN     0x0001
#define CT_DTR      0x0002
#define CT_RXEN     0x0004
#define CT_ACK      0x0010
#define CT_RTS      0x0020
#define CT_RESET    0x0040
#define CT_TXIEN    0x0400
#define CT_RXIEN    0x0800

/* 33868800 / (16 * reload); 18 -> 117600 baud (bridge: 115200 or 117647 on FTDI) */
#ifndef DK_BAUD_RELOAD
#define DK_BAUD_RELOAD 18
#endif

#define FLAG        0x7E
#define ESC         0x7D
#define T_DATA      'D'
#define T_ACK       'A'
#define T_PRES      'P'

#define TXSIZE      512         /* encoded frames: unacknowledged + not yet sent */
#define CHUNK       128         /* max payload per data frame (worst case 2*128+12 encoded) */
#define WINDOW      15          /* max frames in flight (fstart has 16 slots) */
#define RTO         20          /* vblanks without ack progress before go-back-N */
#define PEER_TIMEOUT 120        /* MULTIPLAYER lit while the peer was heard this recently */
#define BEACON      30          /* vblanks between presence frames */

/* all driver state in one struct: one base address per function instead of one per variable */
static struct
{
    u32 tx_head;
    u32 tx_send;
    u32 tx_ack;
    u32 fstart[16];
    u8 tx_seq;
    u8 una;
    int in_frame;
    u32 last_progress;
    u8 ctl_buf[12];
    int ctl_len;
    int ctl_pos;
    int ack_pending;
    int pres_pending;
    u8 ack_val;
    int rx_state;
    int rx_esc;
    int rx_lag;
    int rx_cnt;
    int rx_ok;
    u8 rx_type;
    u8 rx_val;
    u8 l1;
    u8 l2;
    u16 rx_crc;
    int tw;
    u8 rx_expect;
    u16 ctrl;
    int installed;
    int linked;
    int armed;
    int peer_linked;
    int heard;
    u32 last_rx_vbl;
    void (*game_vcb)(void);
    int beacon_tick;
    int dupacks;
    u8 tx_ring[TXSIZE];
} S;
#define tx_ring S.tx_ring
#define tx_head S.tx_head
#define tx_send S.tx_send
#define tx_ack S.tx_ack
#define fstart S.fstart
#define tx_seq S.tx_seq
#define una S.una
#define in_frame S.in_frame
#define last_progress S.last_progress
#define ctl_buf S.ctl_buf
#define ctl_len S.ctl_len
#define ctl_pos S.ctl_pos
#define ack_pending S.ack_pending
#define pres_pending S.pres_pending
#define ack_val S.ack_val
#define rx_state S.rx_state
#define rx_esc S.rx_esc
#define rx_lag S.rx_lag
#define rx_cnt S.rx_cnt
#define rx_ok S.rx_ok
#define rx_type S.rx_type
#define rx_val S.rx_val
#define l1 S.l1
#define l2 S.l2
#define rx_crc S.rx_crc
#define tw S.tw
#define rx_expect S.rx_expect
#define ctrl S.ctrl
#define installed S.installed
#define linked S.linked
#define armed S.armed
#define peer_linked S.peer_linked
#define heard S.heard
#define last_rx_vbl S.last_rx_vbl
#define game_vcb S.game_vcb
#define beacon_tick S.beacon_tick
#define dupacks S.dupacks

/* 0 irq, 1 data frames accepted, 2 bad crc, 3 frames sent, 4 retransmits, 5 line errors,
   6 writes dropped (link stuck) */
u32 dk_stats[7];

/* The game's link read loop (80063e54) times out against this instead of its tick counter
   800b46d0: the same value, pushed far ahead while the peer is out of multiplayer (its
   presence frame said 0, e.g. it quit to the menu). A read then gives up at once instead of
   after the 300-vblank timeout, which the score screen otherwise sat through for minutes. */
/* game tag for the bridge's matchmaking queue, in bits 1-7 of the presence value (the peer
   only reads bit 0): 3 = duke, 4 = duke-ds. In .data so the DualShock build can set it. */
u8 dk_tag = 3 << 1;

#define GAME_TICK (*(volatile u32 *)0x800B46D0)
u32 dk_tick;

static u32 irq_off(void)
{
    u32 sr;
    __asm__ volatile ("mfc0 %0, $12" : "=r"(sr));
    __asm__ volatile ("mtc0 %0, $12; nop; nop" : : "r"(sr & ~0x401));
    return sr;
}

static void irq_restore(u32 sr)
{
    __asm__ volatile ("mtc0 %0, $12; nop" : : "r"(sr));
}

static u16 crc_step(u16 c, u8 b)
{
    int i;
    c ^= (u16)b << 8;
    for (i = 0; i < 8; i++)
        c = (c & 0x8000) ? (u16)((c << 1) ^ 0x1021) : (u16)(c << 1);
    return c;
}

/* ---------------- TX ---------------- */

static int ctl_put(int n, u8 b)
{
    if (b == FLAG || b == ESC)
    {
        ctl_buf[n++] = ESC;
        b ^= 0x20;
    }
    ctl_buf[n++] = b;
    return n;
}

static void ctl_build(u8 type, u8 val)
{
    u16 c = crc_step(crc_step(0xFFFF, type), val);
    int n = 0;
    ctl_buf[n++] = FLAG;
    n = ctl_put(n, type);
    n = ctl_put(n, val);
    n = ctl_put(n, (u8)(c >> 8));
    n = ctl_put(n, (u8)c);
    ctl_buf[n++] = FLAG;
    ctl_len = n;
    ctl_pos = 0;
}

/* push bytes while the UART takes them; called with interrupts off (ISR or kick) */
static void tx_pump(void)
{
    u8 b;

    while (SIO1_STAT & ST_TXRDY)
    {
        if (!in_frame)
        {
            if (ctl_pos >= ctl_len)
            {
                if (ack_pending)
                {
                    ack_pending = 0;
                    ctl_build(T_ACK, ack_val);
                }
                else if (pres_pending)
                {
                    pres_pending = 0;
                    ctl_build(T_PRES, (u8)(linked | dk_tag));
                }
            }
            if (ctl_pos < ctl_len)
            {
                SIO1_DATA = ctl_buf[ctl_pos++];
                continue;
            }
        }
        if (tx_send < tx_ack)
        {
            tx_send = tx_ack;           /* already acknowledged: skip */
            in_frame = 0;
        }
        if (tx_send >= tx_head)
            break;
        b = tx_ring[tx_send & (TXSIZE - 1)];
        tx_send++;
        if (b == FLAG)
        {
            in_frame = !in_frame;
            if (!in_frame)
                dk_stats[3]++;
        }
        SIO1_DATA = b;
    }

    if (tx_send < tx_head || ctl_pos < ctl_len || ack_pending || pres_pending)
        ctrl |= CT_TXIEN;
    else
        ctrl &= ~CT_TXIEN;
    SIO1_CTRL = ctrl;
}

static void tx_kick(void)
{
    u32 sr = irq_off();
    tx_pump();
    irq_restore(sr);
}

static void tx_reset(void)
{
    u32 sr = irq_off();
    tx_head = tx_send = tx_ack = 0;
    tx_seq = una = 0;
    fstart[0] = 0;
    in_frame = 0;
    ack_pending = 0;
    rx_expect = 0;
    rx_state = 0;
    last_progress = VCOUNT;
    irq_restore(sr);
}

/* ---------------- RX ---------------- */

static void got_ack(u8 e)
{
    u8 inflight = (u8)(tx_seq - una);
    u8 adv = (u8)(e - una);

    if (adv == 0)
    {
        /* the peer keeps asking for una: a frame was lost, resend now instead of after RTO */
        if (inflight && ++dupacks >= 2)
        {
            dupacks = -(int)inflight - 2;   /* ignore the dups of frames already in flight */
            tx_send = tx_ack;
            in_frame = 0;
            last_progress = VCOUNT;
            dk_stats[4]++;
        }
        return;
    }
    if (adv > inflight)
        return;
    dupacks = 0;
    una = e;
    tx_ack = fstart[e & 15];
    last_progress = VCOUNT;
}

static void rx_commit(u8 b)
{
    int next;

    rx_crc = crc_step(rx_crc, b);
    if (rx_cnt++ == 0)
    {
        rx_val = b;                     /* seq for data, value for ack / presence */
        return;
    }
    if (rx_type != T_DATA)
        return;
    next = (tw + 1) & (DK_RXSIZE - 1);
    if (next == DK_RXR)
        rx_ok = 0;                      /* game ring full: drop, the peer resends */
    else
    {
        DK_RXBUF[tw] = b;
        tw = next;
    }
}

static void rx_end(void)
{
    if (rx_lag != 2 || rx_cnt == 0)
        return;
    if (rx_crc != (u16)((l1 << 8) | l2))
    {
        dk_stats[2]++;
        return;
    }
    last_rx_vbl = VCOUNT;
    heard = 1;
    if (rx_type == T_PRES)
        peer_linked = rx_val & 1;
    else if (rx_type == T_ACK)
        got_ack(rx_val);
    else if (rx_type == T_DATA && armed)
    {
        if (rx_val == rx_expect && rx_ok)
        {
            DK_RXW = tw;                /* publish the payload */
            DK_RXIDLE = 0;
            rx_expect++;
            dk_stats[1]++;
        }
        ack_val = rx_expect;            /* duplicates and gaps re-ack what we expect */
        ack_pending = 1;
    }
}

static void rx_byte(u8 c)
{
    if (c == FLAG)
    {
        if (rx_state == 2)
            rx_end();
        rx_state = 1;
        rx_esc = 0;
        return;
    }
    if (rx_state == 0)
        return;
    if (c == ESC)
    {
        rx_esc = 1;
        return;
    }
    if (rx_esc)
    {
        c ^= 0x20;
        rx_esc = 0;
    }
    if (rx_state == 1)
    {
        rx_type = c;
        rx_crc = crc_step(0xFFFF, c);
        rx_lag = rx_cnt = 0;
        rx_ok = 1;
        tw = DK_RXW;
        rx_state = 2;
        return;
    }
    /* body: hold back the last two bytes, they are the CRC once the closing flag comes */
    if (rx_lag == 2)
    {
        rx_commit(l1);
        l1 = l2;
        l2 = c;
    }
    else if (rx_lag == 1)
    {
        l2 = c;
        rx_lag = 2;
    }
    else
    {
        l1 = c;
        rx_lag = 1;
    }
}

static void sio_isr(void)
{
    dk_stats[0]++;
    SIO1_CTRL = ctrl | CT_ACK;
    while (SIO1_STAT & ST_RXNE)
        rx_byte(SIO1_DATA);
    if (SIO1_STAT & ST_ERRS)
    {
        dk_stats[5]++;
        SIO1_CTRL = ctrl | CT_ACK;
    }
    tx_pump();
}

/* ---------------- timer (game VSync callback) ---------------- */

static void dk_vsync(void)
{
    if (game_vcb)
        game_vcb();
    dk_tick = GAME_TICK + ((u32)(peer_linked ^ 1) << 20);
    if (!installed)
        return;
    if (tx_seq != una && (u32)(VCOUNT - last_progress) > RTO)
    {
        tx_send = tx_ack;               /* go-back-N */
        in_frame = 0;
        last_progress = VCOUNT;
        dk_stats[4]++;
    }
    if (++beacon_tick >= BEACON)
    {
        beacon_tick = 0;
        pres_pending = 1;
    }
    tx_pump();
}

/* replaces the game's VSyncCallback(f): chain our timer behind it */
void *dk_vsynccallback(void (*f)(void))
{
    game_vcb = f;
    return VSyncCallback(dk_vsync);
}

/* ---------------- setup ---------------- */

static void hw_init(void)
{
    int i;

    SIO1_CTRL = CT_RESET;
    for (i = 0; i < 100; i++) { }
    SIO1_CTRL = 0;
    SIO1_MODE = 0x004E;                 /* 8N1, x16 */
    SIO1_BAUD = DK_BAUD_RELOAD;
    ctrl = CT_TXEN | CT_DTR | CT_RTS | CT_RXEN | CT_RXIEN;
    SIO1_CTRL = ctrl | CT_ACK;
    while (SIO1_STAT & ST_RXNE)
        (void)SIO1_DATA;
}

static void port_up(void)
{
    if (!installed)
    {
        tx_reset();
        hw_init();
        InterruptCallback(8, sio_isr);
        I_MASK |= (1 << 8);
        installed = 1;
    }
}

/* the game's ResetCallback() wipes libetc's table: hook IRQ8 and VSync again */
static void ensure_irq(void)
{
    if (installed)
        InterruptCallback(8, sio_isr);
    I_MASK |= (1 << 8);
}

/* libetc init flag: ResetCallback() is a no-op once it is set, so the game's callbacks
   (its VSync callback runs the sound engine) survive the later calls */
#define ETC_INITED (*(volatile u16 *)0x800AF9B0)

void dk_resetcallback(void)
{
    if (!ETC_INITED)
        game_vcb = 0;
    ResetCallback();
    VSyncCallback(dk_vsync);
    ensure_irq();
}

/* ---------------- game hooks ---------------- */

/* replaces AddCOMB(): entering multiplayer - new session, sequence numbers from 0 */
void dk_addcomb(void)
{
    port_up();
    tx_reset();
    armed = 0;
    linked = 1;
    pres_pending = 1;
    tx_kick();
}

/* replaces DelCOMB(): leaving multiplayer */
void dk_delcomb(void)
{
    linked = 0;
    armed = 0;
    tx_reset();
    pres_pending = 1;
    tx_kick();
}

/*
 * replaces _comb_control(cmd, sub, arg)
 *   (0,0): status register. DSR and CTS both at 1 mean "no cable" to the game: report lines
 *          active only while the peer has been heard recently, so MULTIPLAYER lights up when
 *          the other console (cable or bridge) is really there.
 *   (3,1): CTS = the peer is inside multiplayer (presence frame), the handshake waits on it.
 */
int dk_comb_control(int cmd, int sub, int arg)
{
    (void)arg;
    if (!installed)
        port_up();
    ensure_irq();
    tx_kick();
    if (cmd == 3 && sub == 1)
        return peer_linked;
    if (cmd == 0 && sub == 0)
        return (heard && (u32)(VCOUNT - last_rx_vbl) < PEER_TIMEOUT) ? 0 : 0x180;
    return 0;
}

/* replaces _sio_control() (libsio, only used to set the mode at link init) */
int dk_sio_control(int cmd, int sub, int arg)
{
    (void)cmd; (void)sub; (void)arg;
    return 0;
}

/* replaces open("sio:") in the link module */
int dk_open(const char *name, int mode)
{
    (void)name;
    return (mode & 1) ? 6 : 5;
}

/* replaces read(fd_r, ...): the first one after link init means the game ring is reset */
int dk_read(int fd, void *buf, int n)
{
    (void)fd; (void)buf; (void)n;
    armed = 1;
    DK_RXIDLE = 0;
    ensure_irq();
    tx_kick();
    return 0;
}

static u32 enc(u32 p, u8 b)
{
    if (b == FLAG || b == ESC)
    {
        tx_ring[p++ & (TXSIZE - 1)] = ESC;
        b ^= 0x20;
    }
    tx_ring[p++ & (TXSIZE - 1)] = b;
    return p;
}

/* queue one data frame (n <= CHUNK); returns 0 if the link stayed stuck */
static int send_frame(const u8 *p, int n)
{
    u32 pos, t0;
    u16 c;
    u8 seq;
    int i;

    /* wait for window and buffer space (the old libcomb blocked per byte too) */
    t0 = VCOUNT;
    while ((u8)(tx_seq - una) >= WINDOW || (TXSIZE - (tx_head - tx_ack)) < (u32)(2 * n + 12))
    {
        tx_kick();
        if ((u32)(VCOUNT - t0) > 180)
            return 0;
    }

    seq = tx_seq;
    pos = tx_head;
    fstart[seq & 15] = pos;
    tx_ring[pos++ & (TXSIZE - 1)] = FLAG;
    c = crc_step(0xFFFF, T_DATA);
    pos = enc(pos, T_DATA);
    c = crc_step(c, seq);
    pos = enc(pos, seq);
    for (i = 0; i < n; i++)
    {
        c = crc_step(c, p[i]);
        pos = enc(pos, p[i]);
    }
    pos = enc(pos, (u8)(c >> 8));
    pos = enc(pos, (u8)c);
    tx_ring[pos++ & (TXSIZE - 1)] = FLAG;

    fstart[(seq + 1) & 15] = pos;
    if (seq == una && tx_head == tx_ack)
        last_progress = VCOUNT;     /* first frame in flight: start the RTO clock now */
    tx_head = pos;                  /* publish */
    tx_seq = (u8)(seq + 1);
    tx_kick();
    return 1;
}

/* replaces write(fd_w, buf, n): the bytes go out as one or more reliable data frames */
int dk_write(int fd, const void *buf, int n)
{
    const u8 *p = (const u8 *)buf;
    int off, k;

    (void)fd;
    if (!installed)
        port_up();
    ensure_irq();
    for (off = 0; off < n; off += k)
    {
        k = n - off;
        if (k > CHUNK)
            k = CHUNK;
        if (!send_frame(p + off, k))
        {
            dk_stats[6]++;          /* link dead: let the game's own timeout handle it */
            break;
        }
    }
    return n;
}
