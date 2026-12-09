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

VERSION = "@@VERSION@@"
ISO_PATH = "SLUS_003.55"
ORIG_SHA256 = "@@ORIG_SHA256@@"
ORIG_SIZE = @@ORIG_SIZE@@
# variant -> (descricao, sha256 do resultado, diff comprimido)
VARIANTS = @@VARIANTS@@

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
