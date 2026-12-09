"""Enable monsters only for cooperative new games (SLUS-00355).

Can also patch an existing DUKE-NET EXE without rebuilding its link driver:
    python coop_monsters.py INPUT_EXE OUTPUT_EXE
"""
import struct
import sys
from pathlib import Path

SITE = 0x8002D048
ORIGINAL = (0x24020001, 0x3C01800B, 0xAC2053D8, 0x3C01800B,
            0xAC2253C8, 0x3C022E8B, 0x3C04800B, 0x8C8453DC)
REPLACEMENT = (
    0x3C01800B,  # lui at,0x800b
    0x8C225328,  # lw v0,0x5328(at): pending game type
    0xAC2053D8,  # sw zero,0x53d8(at): native skill default; load delay
    0x38420001,  # xori v0,v0,1
    0x0002102B,  # sltu v0,zero,v0: monsters_off = (game type != 1)
    0xAC2253C8,  # sw v0,0x53c8(at): existing packet carries it to both peers
    0x3C022E8B,  # lui v0,0x2e8b: displaced level division setup
    0x8C2453DC,  # lw a0,0x53dc(at): at still holds 0x800b0000
)


def apply_coop_monsters(data):
    if data[:8] != b'PS-X EXE':
        raise ValueError('expected PS-X EXE')
    base, size = struct.unpack_from('<II', data, 0x18)
    offset = 0x800 + SITE - base
    if not 0x800 <= offset <= min(len(data), 0x800 + size) - 32:
        raise ValueError('cooperative start site outside EXE')
    found = struct.unpack_from('<8I', data, offset)
    # The progression patch redirects the final level-division setup to a
    # guarded map-normalization helper. Preserve it on subsequent builds.
    progression_hook = (0x08024F7D, 0x8C2453DC)  # j 80093df4; lw a0,53dc(at)
    if found == REPLACEMENT[:6] + progression_hook:
        return False
    if found not in (ORIGINAL, REPLACEMENT):
        raise ValueError('unexpected cooperative start instructions')
    struct.pack_into('<8I', data, offset, *REPLACEMENT)
    return found == ORIGINAL


if __name__ == '__main__':
    source, target = map(Path, sys.argv[1:])
    data = bytearray(source.read_bytes())
    changed = apply_coop_monsters(data)
    target.write_bytes(data)
    print(f'{target}: cooperative monsters ' + ('enabled' if changed else 'already enabled'))
