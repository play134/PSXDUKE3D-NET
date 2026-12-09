"""Apply the modern controls to the current DUKE-NET EXE, never in place.

Compile modern.c and axis.c with Psy-Q -O2 -G0 and their .lnk files first.
"""
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(ROOT / 'patch'))
from coop_monsters import apply_coop_monsters
from coop_progression import apply_coop_progression
REGIONS = [(0x80093B00, 0x80093DF4, 'modern'),
           (0x80093E54, 0x80094034, 'axis')]
SITES = [0x8001F018, 0x8002B80C, 0x8005CEDC]
PITCH_HOOK = 0x80061130
PITCH_CODE = 0x80093FB0
ENCODE_HOOK = 0x80013178
ENCODE_CODE = 0x80094020
DEFAULT_CODE = 0x8005D330

def checked_words(result, source, addr, expected, replacement):
    found = struct.unpack_from('<%dI' % len(expected), source, offset(addr))
    if tuple(expected) != found:
        raise SystemExit('unexpected instructions at ' + hex(addr))
    struct.pack_into('<%dI' % len(replacement), result, offset(addr), *replacement)

def offset(addr):
    return 0x800 + addr - 0x80010000

def jal(addr):
    return 0x0C000000 | ((addr >> 2) & 0x3FFFFFF)

def jump(addr):
    return 0x08000000 | ((addr >> 2) & 0x3FFFFFF)

def pitch_code():
    # At processinput: s1=player, sp+50=player index, sp+68=synchronized buttons.
    # Gate on each player's input bit 23; no dependency on the local pad type.
    return [
        0x8FAC0068,             # lw t4,104(sp)
        0x3C020080,             # lui v0,0x80 (free-look marker)
        0x01821024,             # and v0,t4,v0
        0x10400011,             # beq v0,zero,native (index 21)
        0x00000000,
        0x97AC0050,             # lhu t4,80(sp), player index
        0x00000000,
        0x000C1040,             # sll v0,t4,1
        0x004C1021,             # addu v0,v0,t4
        0x00021080,             # sll v0,v0,2 (12-byte input stride)
        0x3C01800B,
        0x00220821,             # addu at,at,v0
        0x80225E39,             # lb v0,0x5e39(at), signed synchronized pitch
        0x8E230220,             # lw v1,544(s1), player horizon
        0x00000000,
        0x00621823,             # subu v1,v1,v0 (stick up raises horizon)
        0xAE230220,
        jump(0x80061198),       # retain native tilt handling and horizon limits
        0x00000000,
        0x00000000,
        0x00000000,
        0x3C02800B,             # native: displaced original instructions
        0x8C4249F0,
        jump(0x80061138),
        0x00000000,
    ]

def symbols(name):
    return symbols_from(HERE / (name + '.map'))

def symbols_from(path):
    result = {}
    for line in path.read_text(encoding='latin-1').splitlines():
        m = re.match(r'\s*([\da-fA-F]{8})\s+(\w+)\s*$', line)
        if m:
            result[m[2]] = int(m[1], 16)
    return result

def main():
    original = (ROOT / 'orig.exe').read_bytes()
    source = (ROOT / 'duke_net.exe').read_bytes()
    if source[:8] != b'PS-X EXE' or len(source) != len(original):
        raise SystemExit('wrong input EXE format/size')
    result = bytearray(source)
    apply_coop_monsters(result)
    apply_coop_progression(result)
    manifest = {'base_sha256': hashlib.sha256(source).hexdigest(), 'regions': [], 'hooks': SITES}
    manifest['cooperative_monsters'] = {'start_site':'0x8002d048',
                                       'monsters_off':'game_type != 1'}
    manifest['cooperative_progression'] = {'decision':'0x80020694',
                                           'map_hook':'0x8002d060',
                                           'map_code':'0x80093df4', 'bytes':64}
    for lo, hi, name in REGIONS:
        blob = (HERE / (name + '.bin')).read_bytes()
        syms = symbols(name)
        limit = hi if name == 'modern' else PITCH_CODE
        if syms['__text_org'] != lo or syms['__bss_orgend'] > limit or len(blob) > limit - lo:
            raise SystemExit('payload exceeds verified region: ' + name)
        if syms['__bss_orgend'] != syms['__bss_org']:
            raise SystemExit('payload must not depend on uninitialized BSS')
        if source[offset(lo):offset(hi)] != original[offset(lo):offset(hi)]:
            raise SystemExit('code cave already changed: ' + name)
        result[offset(lo):offset(lo) + len(blob)] = blob
        manifest['regions'].append({'start': hex(lo), 'end': hex(lo + len(blob)), 'bytes': len(blob)})
    pitch = struct.pack('<%dI' % len(pitch_code()), *pitch_code())
    assert PITCH_CODE + len(pitch) <= ENCODE_CODE
    result[offset(PITCH_CODE):offset(PITCH_CODE)+len(pitch)] = pitch
    if source[offset(PITCH_HOOK):offset(PITCH_HOOK)+8] != struct.pack('<II',0x3C02800B,0x8C4249F0):
        raise SystemExit('unexpected pitch hook instructions')
    struct.pack_into('<II',result,offset(PITCH_HOOK),jump(PITCH_CODE),0)
    manifest['pitch_hook'] = hex(PITCH_HOOK)
    manifest['pitch_code'] = {'start':hex(PITCH_CODE),'bytes':len(pitch)}
    # Original encoder omitted advancing its packet cursor after a changed pitch
    # byte. Previously hidden because normal gameplay never generated pitch.
    if source[offset(ENCODE_HOOK):offset(ENCODE_HOOK)+8] != struct.pack('<II',0xA0C40000,0x34E70080):
        raise SystemExit('unexpected pitch encoder instructions')
    encode=struct.pack('<5I',0xA0C40000,0x34E70080,0x24C60001,jump(0x80013180),0)
    assert ENCODE_CODE + len(encode) <= REGIONS[1][1]
    result[offset(ENCODE_CODE):offset(ENCODE_CODE)+len(encode)] = encode
    struct.pack_into('<II',result,offset(ENCODE_HOOK),jump(ENCODE_CODE),0)
    manifest['encoder_hook'] = hex(ENCODE_HOOK)
    manifest['encoder_code'] = {'start':hex(ENCODE_CODE),'bytes':len(encode)}
    # Reuse TURN SPEED's existing saved byte. Values 0..9 display as 1..10.
    checked_words(result, source, 0x8002C9F4, [0x2C420003], [0x2C42000A])
    checked_words(result, source, 0x8002EE7C,
                  [0x00021080,0x3C018001,0x00220821,0x8C2204CC],
                  [0x00021040,0x3C01800B,0x00221021,0x244220F4])
    labels = b''.join(str(n).encode()+b'\0' for n in range(1,11))
    if source[offset(0x800B20F4):offset(0x800B20F4)+5] != b'SLOW\0':
        raise SystemExit('unexpected speed string pool')
    result[offset(0x800B20F4):offset(0x800B20F4)+len(labels)] = labels
    # Make the digital turn accelerator use the same ascending scale, 12..30.
    # Its now-unreachable old branch block also holds the boot default helper.
    checked_words(result, source, 0x8005D31C,
                  [0x24020001,0x10620007,0x28620002,0x10400007],
                  [0x00032040,0x2484000C,jump(0x8005D34C),0])
    default = [0x24030002,0xA0435401,0x8C4226E4,jump(0x80092C90),0]
    assert DEFAULT_CODE + len(default)*4 <= 0x8005D34C
    struct.pack_into('<5I',result,offset(DEFAULT_CODE),*default)
    checked_words(result, source, 0x80092C88,
                  [0x3C02800B,0x8C4226E4],[jump(DEFAULT_CODE),0x3C02800B])
    manifest['sensitivity'] = {'saved_byte':'0x800b5401','range':[1,10],
                               'default':3,'menu':'TURN SPEED',
                               'fractional_vertical':True}
    entry = symbols('modern')['dk_modern_input']
    for addr in SITES:
        if struct.unpack_from('<I', source, offset(addr))[0] != jal(0x8008D608):
            raise SystemExit('unexpected input call at ' + hex(addr))
        struct.pack_into('<I', result, offset(addr), jal(entry))
    label = offset(0x800B2130)
    if source[label:label+7] != b'NUKEM1\0':
        raise SystemExit('unexpected control layout label')
    result[label:label+7] = b'MODERN\0'
    # The entire networking driver and its state stay byte-identical.
    assert result[offset(0x8009E634):offset(0x8009F9E4)] == source[offset(0x8009E634):offset(0x8009F9E4)]
    # Matchmaking tag for the bridge (bits 1-7 of the link presence byte): 4 = duke-ds,
    # so DualShock players queue apart from the original controls (tag 3 = duke).
    tag = symbols_from(ROOT / 'patch' / 'duke.map')['dk_tag']
    if result[offset(tag)] != 3 << 1:
        raise SystemExit('unexpected dk_tag value')
    result[offset(tag)] = 4 << 1
    manifest['game_tag'] = {'addr': hex(tag), 'value': 4}
    target = ROOT / 'duke_net_dualshock.exe'
    target.write_bytes(result)
    manifest['output_sha256'] = hashlib.sha256(result).hexdigest()
    (HERE / 'build.json').write_text(json.dumps(manifest, indent=2) + '\n')
    print(str(target))
    print(json.dumps(manifest, indent=2))

if __name__ == '__main__':
    main()
