"""Generate assets/bankledger.ico (ink square, gold ledger lines). Pure stdlib."""
import struct, zlib, pathlib

def png(size):
    ink, gold, paper = (28, 25, 23, 255), (202, 150, 40, 255), (0, 0, 0, 0)
    r = size // 6
    rows = []
    for y in range(size):
        row = bytearray([0])
        for x in range(size):
            # rounded corners
            cx = min(x, size - 1 - x); cy = min(y, size - 1 - y)
            if cx < r and cy < r and (r - cx) ** 2 + (r - cy) ** 2 > r * r:
                row += bytes(paper); continue
            c = ink
            lx0, lx1 = size * 0.24, size * 0.76
            for i, yy in enumerate((0.30, 0.47, 0.64)):
                if lx0 <= x <= (lx1 if i < 2 else size * 0.58) and abs(y - size * yy) <= max(1, size * 0.045):
                    c = gold
            row += bytes(c)
        rows.append(bytes(row))
    raw = b"".join(rows)
    def chunk(t, d): return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xffffffff)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")

sizes = [16, 32, 48, 256]
imgs = [png(s) for s in sizes]
head = struct.pack("<HHH", 0, 1, len(sizes))
off = 6 + 16 * len(sizes)
entries = b""
for s, d in zip(sizes, imgs):
    entries += struct.pack("<BBBBHHII", s % 256, s % 256, 0, 0, 1, 32, len(d), off); off += len(d)
out = pathlib.Path(__file__).resolve().parent.parent / "assets" / "bankledger.ico"
out.parent.mkdir(exist_ok=True)
out.write_bytes(head + entries + b"".join(imgs))
print("wrote", out)
