#!/usr/bin/env python3
"""
build_patch.py - apply the link transport patch to Duke Nukem: Total Meltdown (SLUS_003.55).

  python build_patch.py ORIG_EXE OUT_EXE [--timeout TICKS]

Needs duke.bin / duke.map produced by:
  ccpsx -O2 -G0 -c -o duke_link.obj duke_link.c
  psylink /p /m /c /q @duke.lnk,duke.bin,duke.sym,duke.map
"""
import argparse
import os
import re
import struct
from coop_monsters import apply_coop_monsters
from coop_progression import apply_coop_progression

HERE = os.path.dirname(os.path.abspath(__file__))

REGION = (0x8009E634, 0x8009F9E4)        # libcomb + libsio, dead after the hooks

# call sites -> (original target, replacement symbol)
SITES = {
    "dk_comb_control": (0x8009EC2C, [0x8002C72C, 0x8002E0AC, 0x80062830, 0x80062854, 0x80062864, 0x80062874,
                                      0x80062884, 0x800628E4, 0x800629E0, 0x80062E40, 0x80062E50, 0x800639F0,
                                      0x80063A78, 0x80063A88, 0x80063A98, 0x80063AA8, 0x80063ABC, 0x80063ADC,
                                      0x80063CDC]),
    "dk_addcomb":      (0x8009E634, [0x800639DC]),
    "dk_delcomb":      (0x8009E678, [0x80062E9C]),
    "dk_sio_control":  (0x8009F784, [0x80062840]),
    "dk_open":         (0x80092A24, [0x80063A04, 0x80063A18]),
    "dk_read":         (0x80092A44, [0x80062934, 0x80063C44, 0x80063D68, 0x80063F20, 0x80064014, 0x8006413C,
                                      0x800642F0]),
    "dk_write":        (0x80092A54, [0x800627A4]),
    "dk_vsynccallback": (0x80094564, [0x800834F0]),
    "dk_resetcallback": (0x800944D4, [0x80020320, 0x800834B8, 0x8008F224, 0x80092E08, 0x800962B0, 0x8009B434,
                                      0x8009B4B4]),
}

# handshake / packet read timeout: addiu s4, a1, 20  (20 vblanks)
TIMEOUT_SITE = (0x80063DF0, 0x24B40014)
# MULTIPLAYER menu, GAME TYPE: the original steps by 2 (0 spawn -> 2 no spawn -> 0), skipping
# 1 = COOPERATIVE PLAY, which the menu text and the spawn code (800323cc) still handle
COOP_SITE = (0x8002CFFC, 0x24420002, 0x24420001)      # addiu v0,v0,2 -> addiu v0,v0,1
# the same read loop's tick load: lui v0,0x800b; lw v0,18128(v0) -> dk_tick
TICK_SITE = (0x80063E54, 0x3C02800B, 0x8C4246D0)


class Exe:
    def __init__(self, path):
        self.raw = bytearray(open(path, "rb").read())
        assert self.raw[:8] == b"PS-X EXE"
        self.base, self.size = struct.unpack_from("<II", self.raw, 0x18)

    def off(self, a):
        o = 0x800 + a - self.base
        assert 0x800 <= o < 0x800 + self.size, hex(a)
        return o

    def word(self, a):
        return struct.unpack_from("<I", self.raw, self.off(a))[0]

    def put(self, a, w):
        struct.pack_into("<I", self.raw, self.off(a), w)


def jal(target):
    return 0x0C000000 | ((target >> 2) & 0x3FFFFFF)


def load_map(path):
    syms = {}
    for line in open(path, encoding="latin-1"):
        m = re.match(r"\s*([0-9A-Fa-f]{8})\s+(\w+)\s*$", line)
        if m:
            syms[m.group(2)] = int(m.group(1), 16)
    return syms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("orig")
    ap.add_argument("out")
    ap.add_argument("--timeout", type=int, default=300, help="link read timeout in vblanks (orig 20)")
    a = ap.parse_args()

    exe = Exe(a.orig)
    blob = open(os.path.join(HERE, "duke.bin"), "rb").read()
    syms = load_map(os.path.join(HERE, "duke.map"))
    text_org, bss_org, bss_end = syms["__text_org"], syms["__bss_org"], syms["__bss_orgend"]

    assert text_org == REGION[0], hex(text_org)
    assert bss_end <= REGION[1], "patch too big: ends %08x > %08x" % (bss_end, REGION[1])

    # 1) verify every call site still calls what we expect (wrong game version -> stop)
    for name, (orig, sites) in SITES.items():
        for s in sites:
            if exe.word(s) != jal(orig):
                raise SystemExit("site %08x: expected jal %08x, found %08x" % (s, orig, exe.word(s)))
    if exe.word(TIMEOUT_SITE[0]) != TIMEOUT_SITE[1]:
        raise SystemExit("timeout site changed")
    if (exe.word(TICK_SITE[0]), exe.word(TICK_SITE[0] + 4)) != TICK_SITE[1:]:
        raise SystemExit("tick site changed")
    if exe.word(COOP_SITE[0]) != COOP_SITE[1]:
        raise SystemExit("game type site changed")

    # 2) code, then zeroed bss
    o = exe.off(text_org)
    exe.raw[o:o + len(blob)] = blob
    o = exe.off(bss_org)
    exe.raw[o:o + (bss_end - bss_org)] = bytes(bss_end - bss_org)

    # 3) redirect calls
    n = 0
    for name, (orig, sites) in SITES.items():
        for s in sites:
            exe.put(s, jal(syms[name]))
            n += 1

    # 4) longer link timeout
    exe.put(TIMEOUT_SITE[0], (TIMEOUT_SITE[1] & 0xFFFF0000) | (a.timeout & 0xFFFF))

    # 5) cooperative play in the game type menu
    exe.put(COOP_SITE[0], COOP_SITE[2])

    # 6) the read loop's timeout looks at dk_tick (gives up at once when the peer left)
    t = syms["dk_tick"]
    exe.put(TICK_SITE[0], 0x3C020000 | (((t + 0x8000) >> 16) & 0xFFFF))    # lui v0, hi
    exe.put(TICK_SITE[0] + 4, 0x8C420000 | (t & 0xFFFF))                    # lw v0, lo(v0)

    # Only cooperative play starts with enemies; retain both Dukematch modes.
    apply_coop_monsters(exe.raw)
    apply_coop_progression(exe.raw)
    open(a.out, "wb").write(exe.raw)
    print("patched %d call sites, code %08x-%08x, bss %08x-%08x, timeout %d vbl -> %s" % (
        n, text_org, text_org + len(blob), bss_org, bss_end, a.timeout, a.out))
    for k in sorted(syms):
        if k.startswith("dk_"):
            print("  %-16s %08x" % (k, syms[k]))


if __name__ == "__main__":
    main()
