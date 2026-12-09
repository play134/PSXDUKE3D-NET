#!/usr/bin/env python3
"""
make_release.py - gera o patcher do release a partir dos EXEs compilados.

  python release/make_release.py VERSAO

Le orig.exe, duke_net.exe e duke_net_dualshock.exe da raiz do projeto e grava
release/dist/PSXDUKE3D-NET-patcher.py, que contem so as diferencas (nenhum dado do jogo).
"""
import base64
import hashlib
import os
import struct
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
VARIANTS = [
    ("link", "duke_net.exe", "Online com controle original"),
    ("dualshock", "duke_net_dualshock.exe", "Online + controle DualShock (MODERN/NUKEM2)"),
]


def diff(orig, new):
    if len(orig) != len(new):
        raise SystemExit("tamanhos diferentes")
    out, i = bytearray(), 0
    while i < len(orig):
        if orig[i] == new[i]:
            i += 1
            continue
        j = i
        # junta trechos separados por menos de 8 bytes iguais
        while j < len(orig) and (orig[j] != new[j] or new[j + 1:j + 9] != orig[j + 1:j + 9]):
            j += 1
        out += struct.pack("<II", i, j - i) + new[i:j]
        i = j
    return base64.b64encode(zlib.compress(bytes(out), 9)).decode()


def main():
    version = sys.argv[1] if len(sys.argv) > 1 else "dev"
    orig = open(os.path.join(ROOT, "orig.exe"), "rb").read()
    variants = {}
    for key, exe, desc in VARIANTS:
        new = open(os.path.join(ROOT, exe), "rb").read()
        variants[key] = (desc, hashlib.sha256(new).hexdigest(), diff(orig, new))
        print("%-10s %s  diff %d bytes" % (key, exe, len(variants[key][2])))
    lines = ["{"]
    for k, (d, h, p) in variants.items():
        chunks = "\n".join('        "%s"' % p[i:i + 76] for i in range(0, len(p), 76))
        lines.append('    "%s": ("%s", "%s",\n%s),' % (k, d, h, chunks))
    lines.append("}")
    src = open(os.path.join(HERE, "patcher_template.py"), encoding="utf-8").read()
    src = (src.replace("@@VERSION@@", version)
              .replace("@@ORIG_SHA256@@", hashlib.sha256(orig).hexdigest())
              .replace("@@ORIG_SIZE@@", str(len(orig)))
              .replace("@@VARIANTS@@", "\n".join(lines)))
    os.makedirs(os.path.join(HERE, "dist"), exist_ok=True)
    out = os.path.join(HERE, "dist", "PSXDUKE3D-NET-patcher.py")
    open(out, "w", encoding="utf-8", newline="\n").write(src)
    print("gerado:", out)


if __name__ == "__main__":
    main()
