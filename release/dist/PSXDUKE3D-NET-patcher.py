#!/usr/bin/env python3
"""
PSXDUKE3D-NET patcher - Duke Nukem: Total Meltdown (USA, SLUS-00355)

Aplica o patch de jogo online numa COPIA do seu CD (bin/cue). O CD original nao e alterado.

  python PSXDUKE3D-NET-patcher.py "Duke Nukem - Total Meltdown (USA).cue"
  python PSXDUKE3D-NET-patcher.py JOGO.cue --variant dualshock --out PASTA

Tambem funciona arrastando o .cue para cima do patcher.
Este arquivo nao contem dados do jogo: so as diferencas do patch.
"""
import argparse
import base64
import hashlib
import os
import re
import shutil
import struct
import sys
import zlib

VERSION = "v1.0"
ISO_PATH = "SLUS_003.55"
ORIG_SHA256 = "be4ef8e039dfba617b86425ef06385989561f04ecc3b03212961671535e185e5"
ORIG_SIZE = 673792
# variant -> (descricao, sha256 do resultado, diff comprimido)
VARIANTS = {
    "link": ("Online com controle original", "1babc39f2a5a14ec2a065d345650225d1c95f8fa9f8b62cf4080803b25c4cd66",
        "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"
        "/d9//wXmVp16"),
    "dualshock": ("Online + controle DualShock (MODERN/NUKEM2)", "5373ccbe60f48fa907fbd3f8ca418e206327745eb535f907cd479625d8c83689",
        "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"
        "m7bS3eh976EtodAdtdY/R/Y8kOjct/c/0u+ePw=="),
}

RAW = 2352

# ---------------- EDC / ECC (Mode 2 Form 1) ----------------
EDC_LUT = []
for _i in range(256):
    _e = _i
    for _ in range(8):
        _e = (_e >> 1) ^ (0xD8018001 if _e & 1 else 0)
    EDC_LUT.append(_e)
ECC_F = [0] * 256
ECC_B = [0] * 256
for _i in range(256):
    _j = ((_i << 1) ^ (0x11D if _i & 0x80 else 0)) & 0xFF
    ECC_F[_i] = _j
    ECC_B[_i ^ _j] = _i


def edc(data):
    e = 0
    for b in data:
        e = (e >> 8) ^ EDC_LUT[(e ^ b) & 0xFF]
    return e


def ecc_block(src, major_count, minor_count, major_mult, minor_inc):
    size = major_count * minor_count
    out = bytearray(major_count * 2)
    for major in range(major_count):
        index = (major >> 1) * major_mult + (major & 1)
        a = b = 0
        for _ in range(minor_count):
            t = src[index]
            index += minor_inc
            if index >= size:
                index -= size
            a ^= t
            b ^= t
            a = ECC_F[a]
        a = ECC_B[ECC_F[a] ^ b]
        out[major] = a
        out[major + major_count] = a ^ b
    return out


def fix_mode2_form1(sector):
    struct.pack_into("<I", sector, 0x818, edc(sector[0x10:0x818]))
    addr = bytes(sector[12:16])
    sector[12:16] = b"\0\0\0\0"
    sector[0x81C:0x81C + 172] = ecc_block(sector[0x0C:0x0C + 2340], 86, 24, 2, 86)
    sector[0x8C8:0x8C8 + 104] = ecc_block(sector[0x0C:0x0C + 2340 + 172], 52, 43, 86, 88)
    sector[12:16] = addr
    return sector


# ---------------- disco ----------------
def parse_cue(path):
    base = os.path.dirname(os.path.abspath(path))
    files = []
    for line in open(path, encoding="latin-1"):
        m = re.match(r'\s*FILE\s+"(.+)"\s+BINARY', line, re.I)
        if m:
            files.append(os.path.join(base, m.group(1)))
    if not files:
        raise SystemExit("Nenhum arquivo BINARY no .cue")
    for f in files:
        if not os.path.isfile(f):
            raise SystemExit("Arquivo do .cue nao encontrado: " + f)
    return files


def find_file(f, iso_path):
    def form1(lba):
        f.seek(lba * RAW + 24)
        return f.read(2048)

    pvd = form1(16)
    if pvd[1:6] != b"CD001":
        raise SystemExit("A primeira faixa nao e uma imagem MODE2/2352 de PS1")
    root = pvd[156:190]
    lba, size = struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0]
    for part in [p for p in iso_path.upper().split("/") if p]:
        data = b"".join(form1(lba + i) for i in range((size + 2047) // 2048))
        pos, found = 0, None
        while pos < len(data):
            ln = data[pos]
            if ln == 0:
                pos = (pos // 2048 + 1) * 2048
                continue
            rec = data[pos:pos + ln]
            name = rec[33:33 + rec[32]].decode("latin-1").split(";")[0].upper()
            if name == part:
                found = (struct.unpack_from("<I", rec, 2)[0], struct.unpack_from("<I", rec, 10)[0])
                break
            pos += ln
        if not found:
            raise SystemExit("%s nao esta no CD. Este e o Duke Nukem: Total Meltdown (USA)?" % iso_path)
        lba, size = found
    return lba, size


def read_file(f, lba, size):
    out = bytearray()
    for i in range((size + 2047) // 2048):
        f.seek((lba + i) * RAW + 24)
        out += f.read(2048)
    return bytes(out[:size])


def apply_diff(orig, packed):
    data = zlib.decompress(base64.b64decode(packed))
    out = bytearray(orig)
    pos = 0
    while pos < len(data):
        off, ln = struct.unpack_from("<II", data, pos)
        pos += 8
        out[off:off + ln] = data[pos:pos + ln]
        pos += ln
    return bytes(out)


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def choose_variant():
    names = list(VARIANTS)
    print("\nQual versao?")
    for i, n in enumerate(names, 1):
        print("  %d) %s" % (i, VARIANTS[n][0]))
    while True:
        c = input("Escolha [1]: ").strip() or "1"
        if c.isdigit() and 1 <= int(c) <= len(names):
            return names[int(c) - 1]


def main():
    ap = argparse.ArgumentParser(description="PSXDUKE3D-NET patcher " + VERSION)
    ap.add_argument("cue", nargs="?", help="o .cue do seu CD original")
    ap.add_argument("--variant", choices=list(VARIANTS), help="versao do patch")
    ap.add_argument("--out", help="pasta de saida (padrao: ao lado do .cue)")
    a = ap.parse_args()
    interactive = a.cue is None or a.variant is None

    print("PSXDUKE3D-NET patcher %s" % VERSION)
    cue = a.cue or input("Caminho do .cue do CD original: ").strip().strip('"')
    variant = a.variant or choose_variant()
    desc, target_sha, packed = VARIANTS[variant]

    tracks = parse_cue(cue)
    with open(tracks[0], "rb") as f:
        lba, size = find_file(f, ISO_PATH)
        orig = read_file(f, lba, size)
        if size != ORIG_SIZE or sha256(orig) != ORIG_SHA256:
            raise SystemExit("O %s deste CD nao e o esperado (versao/regiao diferente ou ja tem patch).\n"
                             "Use o Duke Nukem: Total Meltdown (USA), SLUS-00355, sem modificacao." % ISO_PATH)
        for i in range((size + 2047) // 2048):
            f.seek((lba + i) * RAW)
            raw = f.read(RAW)
            if raw[0x12] & 0x20 or bytes(fix_mode2_form1(bytearray(raw))) != raw:
                raise SystemExit("Setores do executavel com EDC/ECC inesperado. A imagem esta em MODE2/2352 sem alteracoes?")
    print("CD reconhecido: %s OK" % ISO_PATH)

    new = apply_diff(orig, packed)
    if sha256(new) != target_sha:
        raise SystemExit("Falha interna: o resultado do patch nao confere")

    base = os.path.splitext(os.path.basename(cue))[0]
    out_dir = a.out or os.path.join(os.path.dirname(os.path.abspath(cue)), "%s (PSXDUKE3D-NET %s)" % (base, variant))
    os.makedirs(out_dir, exist_ok=True)
    if os.path.abspath(out_dir) == os.path.dirname(os.path.abspath(cue)):
        raise SystemExit("A pasta de saida precisa ser diferente da pasta do CD original")
    for t in tracks:
        print("Copiando", os.path.basename(t))
        shutil.copyfile(t, os.path.join(out_dir, os.path.basename(t)))
    shutil.copyfile(cue, os.path.join(out_dir, os.path.basename(cue)))

    data_track = os.path.join(out_dir, os.path.basename(tracks[0]))
    changed = 0
    with open(data_track, "r+b") as f:
        for i in range((size + 2047) // 2048):
            chunk = new[i * 2048:(i + 1) * 2048]
            if chunk == orig[i * 2048:(i + 1) * 2048]:
                continue
            chunk += bytes(2048 - len(chunk))
            f.seek((lba + i) * RAW)
            sec = bytearray(f.read(RAW))
            sec[24:24 + 2048] = chunk
            fix_mode2_form1(sec)
            f.seek((lba + i) * RAW)
            f.write(sec)
            changed += 1
        if sha256(read_file(f, lba, size)) != target_sha:
            raise SystemExit("A verificacao depois de gravar falhou")
    print("\nPronto: %d setores alterados, verificado." % changed)
    print("CD com patch: %s" % os.path.join(out_dir, os.path.basename(cue)))
    if interactive:
        input("\nEnter para sair...")


if __name__ == "__main__":
    try:
        main()
    except SystemExit as e:
        if e.code not in (None, 0):
            print("\nERRO:", e.code)
            if len(sys.argv) < 3:
                input("\nEnter para sair...")
            sys.exit(1)
        raise
