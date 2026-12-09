#!/usr/bin/env python3
"""
inject_exe.py - replace a file inside a PS1 MODE2/2352 disc image, in place, same size.

  python inject_exe.py ORIG.cue OUT_DIR ISO_PATH NEW_FILE

Copies every track of the cue to OUT_DIR, rewrites the file's sectors in the data track and
recomputes EDC/ECC (Mode 2 Form 1) for each of them. Before touching anything it recomputes
EDC/ECC for the file's original sectors and checks they match what is on the disc.
"""
import os
import re
import shutil
import struct
import sys

RAW = 2352

# ---------------- EDC / ECC (same algorithm as ecm / mkpsxiso) ----------------
EDC_LUT = []
for i in range(256):
    e = i
    for _ in range(8):
        e = (e >> 1) ^ (0xD8018001 if e & 1 else 0)
    EDC_LUT.append(e)

ECC_F = [0] * 256
ECC_B = [0] * 256
for i in range(256):
    j = ((i << 1) ^ (0x11D if i & 0x80 else 0)) & 0xFF
    ECC_F[i] = j
    ECC_B[i ^ j] = i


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
    """sector: bytearray(2352) with sync/header/subheader/data set; fills EDC and ECC."""
    struct.pack_into("<I", sector, 0x818, edc(sector[0x10:0x818]))
    addr = bytes(sector[12:16])
    sector[12:16] = b"\0\0\0\0"                    # Mode 2: address excluded from ECC
    p = ecc_block(sector[0x0C:0x0C + 2340], 86, 24, 2, 86)
    sector[0x81C:0x81C + 172] = p
    q = ecc_block(sector[0x0C:0x0C + 2340 + 172], 52, 43, 86, 88)
    sector[0x8C8:0x8C8 + 104] = q
    sector[12:16] = addr
    return sector


# ---------------- disc helpers ----------------
def parse_cue(path):
    base = os.path.dirname(os.path.abspath(path))
    files = []
    for line in open(path, encoding="latin-1"):
        m = re.match(r'\s*FILE "(.+)" BINARY', line)
        if m:
            files.append(os.path.join(base, m.group(1)))
    return files


def find_file(f, iso_path):
    def form1(lba):
        f.seek(lba * RAW + 24)
        return f.read(2048)

    pvd = form1(16)
    assert pvd[1:6] == b"CD001"
    root = pvd[156:190]
    lba, size = struct.unpack_from("<I", root, 2)[0], struct.unpack_from("<I", root, 10)[0]
    parts = [p for p in iso_path.upper().split("/") if p]
    for depth, part in enumerate(parts):
        data = b"".join(form1(lba + i) for i in range((size + 2047) // 2048))
        pos, found = 0, None
        while pos < len(data):
            ln = data[pos]
            if ln == 0:
                pos = (pos // 2048 + 1) * 2048
                continue
            rec = data[pos:pos + ln]
            nlen = rec[32]
            name = rec[33:33 + nlen].decode("latin-1").split(";")[0].upper()
            if name == part:
                found = (struct.unpack_from("<I", rec, 2)[0], struct.unpack_from("<I", rec, 10)[0], rec[25])
                break
            pos += ln
        if not found:
            raise SystemExit("not found: " + part)
        lba, size, flags = found
    return lba, size


def main():
    cue, out_dir, iso_path, new_file = sys.argv[1:5]
    tracks = parse_cue(cue)
    new = open(new_file, "rb").read()

    with open(tracks[0], "rb") as f:
        lba, size = find_file(f, iso_path)
        print("%s: LBA %d, %d bytes (%d sectors)" % (iso_path, lba, size, (size + 2047) // 2048))
        if len(new) != size:
            raise SystemExit("size differs: new %d vs disc %d (in-place only)" % (len(new), size))
        # self-test on the original sectors
        bad = 0
        for i in range((size + 2047) // 2048):
            f.seek((lba + i) * RAW)
            raw = f.read(RAW)
            if raw[0x12] & 0x20:
                raise SystemExit("sector %d is Form 2, not supported" % (lba + i))
            if bytes(fix_mode2_form1(bytearray(raw))) != raw:
                bad += 1
        if bad:
            raise SystemExit("EDC/ECC self-test failed on %d original sectors" % bad)
        print("EDC/ECC self-test: all original sectors reproduce exactly")

    os.makedirs(out_dir, exist_ok=True)
    for t in tracks:
        dst = os.path.join(out_dir, os.path.basename(t))
        if os.path.abspath(dst) != os.path.abspath(t):
            print("copy", os.path.basename(t))
            shutil.copyfile(t, dst)
    shutil.copyfile(cue, os.path.join(out_dir, os.path.basename(cue)))

    data_track = os.path.join(out_dir, os.path.basename(tracks[0]))
    changed = 0
    with open(data_track, "r+b") as f:
        for i in range((size + 2047) // 2048):
            f.seek((lba + i) * RAW)
            sec = bytearray(f.read(RAW))
            chunk = new[i * 2048:(i + 1) * 2048]
            chunk = chunk + bytes(2048 - len(chunk))
            if sec[24:24 + 2048] == chunk:
                continue
            sec[24:24 + 2048] = chunk
            fix_mode2_form1(sec)
            f.seek((lba + i) * RAW)
            f.write(sec)
            changed += 1
    print("rewrote %d sectors in %s" % (changed, data_track))

    # verify by reading the file back
    with open(data_track, "rb") as f:
        back = b"".join((f.seek((lba + i) * RAW + 24), f.read(2048))[1] for i in range((size + 2047) // 2048))[:size]
    print("read-back matches new file:", back == new)


if __name__ == "__main__":
    main()
