"""Restore cooperative campaign progression without closing the link.

The four legacy BIOS PAD stubs at 80093df4..80093e34 are referenced only by
the unused InitPAD routines (80093b00..80093df4). InitTAP's live stubs at
80093e34 and 80093e44 remain intact. No new BSS or protocol fields are used.
"""
import struct
from coop_monsters import apply_coop_monsters

DECISION = 0x80020694
ORIGINAL_DECISION = (0x3C02800B, 0x8C4253E4, 0x3C01800B, 0xA02062CC,
                     0x28420002, 0x14400012, 0)
NEW_DECISION = (
    0x8F823B6C,  # lw v0,ud.multimode(gp): native PS1 supports 1 or 2 players
    0x8F833AB4,  # lw v1,ud.coop(gp): 0/2 Dukematch, 1 cooperative
    0xA3804A54,  # sb zero,ready2send(gp); also respects both load delays
    0x00431025,  # or v0,v0,v1
    0x30420001,  # bit 0: single player OR cooperative
    0x14400012,  # bne v0,zero,800206f4: native enterlevel path
    0,
)
MAP_HOOK = 0x8002D060
MAP_CODE = 0x80093DF4
MAP_TABLE = MAP_CODE + 48
MAP_HOOK_WORDS = (0x08024F7D, 0x8C2453DC)
# Canonical campaign counterparts of the 10 multiplayer menu entries.
# Quirk of Fate is an exclusive arena and retains its original map (44).
CAMPAIGN_MAPS = bytes((44, 0, 5, 25, 22, 1, 21, 2, 11, 39))
MAP_WORDS = (
    0x14400008,  # bne v0,zero,return: v0 is monsters_off, nonzero in Dukematch
    0x2483FFD4,  # addiu v1,a0,-44: menu map index
    0x2C65000A,  # sltiu a1,v1,10: only normalize multiplayer copies
    0x10A00005,  # beq a1,zero,return
    0x3C058009,  # lui a1,0x8009
    0x24A53E24,  # addiu a1,a1,0x3e24: canonical map table
    0x00A31821,  # addu v1,a1,v1
    0x90640000,  # lbu a0,0(v1)
    0,           # load delay
    0x3C022E8B,  # return: displaced division setup
    0x0800B41A,  # j 8002d068
    0,
)
MAP_BLOB = (struct.pack('<12I', *MAP_WORDS) + CAMPAIGN_MAPS).ljust(64, b'\0')
ORIGINAL_STUBS = b''.join(struct.pack('<4I', 0x240A00B0, 0x01400008,
                                     0x24090012 + i, 0) for i in range(4))


def apply_coop_progression(data):
    apply_coop_monsters(data)
    base = struct.unpack_from('<I', data, 0x18)[0]

    def put(addr, old, new):
        offset = 0x800 + addr - base
        if not 0x800 <= offset <= len(data) - len(new):
            raise ValueError('progression patch outside EXE')
        found = data[offset:offset+len(old)]
        if found not in (old, new):
            raise ValueError(f'unexpected progression instructions at {addr:08x}')
        data[offset:offset+len(new)] = new

    put(DECISION, struct.pack('<7I', *ORIGINAL_DECISION), struct.pack('<7I', *NEW_DECISION))
    put(MAP_CODE, ORIGINAL_STUBS, MAP_BLOB)
    put(MAP_HOOK, struct.pack('<2I', 0x3C022E8B, 0x8C2453DC), struct.pack('<2I', *MAP_HOOK_WORDS))
