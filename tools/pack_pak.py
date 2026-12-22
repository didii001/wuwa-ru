import hashlib
import os
import struct
import sys
from collections import defaultdict


def fnv64_path_hash(path: str, seed: int = 0) -> int:
    data = path.lower().encode("utf-16-le")
    h = (0xCBF29CE484222325 + seed) & 0xFFFFFFFFFFFFFFFF
    for b in data:
        h ^= b
        h = (h * 0x00000100000001B3) & 0xFFFFFFFFFFFFFFFF
    return h


def write_fstring(buf: bytearray, s: str):
    enc = s.encode("utf-8") + b"\x00"
    buf += struct.pack("<i", len(enc))
    buf += enc


def pack_directory(src_root: str, out_pak: str, mount_point: str = "../../../"):
    """
    Packs all files under src_root into an uncompressed UE4 Pak v12 archive
    matching the exact structure accepted by Wuthering Waves (MountLang_en.txt).
    """
    files = []
    for root, _, fnames in os.walk(src_root):
        for fn in sorted(fnames):
            full = os.path.join(root, fn)
            rel = os.path.relpath(full, src_root).replace("\\", "/")
            files.append((rel, full))
    files.sort(key=lambda x: x[0])

    if not files:
        raise ValueError(f"No files found in {src_root}")

    os.makedirs(os.path.dirname(os.path.abspath(out_pak)), exist_ok=True)
    encoded_entries = bytearray()
    path_hash_entries = []
    dir_map = defaultdict(dict)  # dir_with_slash -> {filename: enc_offset}

    # Ensure every parent directory exists in FullDirectoryIndex (matches UE4 pak layout)
    def ensure_dirs(rel_path: str):
        parts = rel_path.split("/")[:-1]
        if "/" not in dir_map:
            dir_map["/"] = {}
        cur = ""
        for p in parts:
            cur += p + "/"
            if cur not in dir_map:
                dir_map[cur] = {}

    with open(out_pak, "wb") as f:
        for rel, full in files:
            data = open(full, "rb").read()
            size = len(data)
            sha1 = hashlib.sha1(data).digest()
            offset = f.tell()

            # FPakEntry header (uncompressed, unencrypted, 53 bytes)
            # Offset=0 inside inline entry header (UE4 standard)
            f.write(struct.pack("<qqqi", 0, size, size, 0))
            f.write(sha1)
            f.write(struct.pack("<BI", 0, 0))
            f.write(data)

            # Encode compact entry (WuWa Pak v12: flags=0xE0000000, 1 byte extra=0, uint32 uncompSize, uint32 offset)
            if offset > 0xFFFFFFFF or size > 0xFFFFFFFF:
                raise ValueError(f"File too large for 32-bit compact entry: {rel} (offset={offset}, size={size})")
            enc_off = len(encoded_entries)
            encoded_entries += struct.pack("<IBII", 0xE0000000, 0, size, offset)

            ph = fnv64_path_hash(rel, 0)
            path_hash_entries.append((ph, enc_off))

            ensure_dirs(rel)
            if "/" in rel:
                d_part, f_part = rel.rsplit("/", 1)
                dir_key = d_part + "/"
            else:
                dir_key = "/"
                f_part = rel
            dir_map[dir_key][f_part] = enc_off

        # Build PathHashIndex buffer
        ph_buf = bytearray()
        ph_buf += struct.pack("<i", len(path_hash_entries))
        for ph, enc_off in path_hash_entries:
            ph_buf += struct.pack("<Qi", ph, enc_off)
        ph_hash = hashlib.sha1(ph_buf).digest()

        # Build FullDirectoryIndex buffer
        fd_buf = bytearray()
        sorted_dirs = sorted(dir_map.keys())
        fd_buf += struct.pack("<i", len(sorted_dirs))
        for d in sorted_dirs:
            write_fstring(fd_buf, d)
            fmap = dir_map[d]
            fd_buf += struct.pack("<i", len(fmap))
            for fn in sorted(fmap.keys()):
                write_fstring(fd_buf, fn)
                fd_buf += struct.pack("<i", fmap[fn])
        fd_hash = hashlib.sha1(fd_buf).digest()

        # Write Index, then PathHashIndex, then FullDirectoryIndex
        idx_offset = f.tell()
        ph_offset = idx_offset  # placeholder
        fd_offset = idx_offset  # placeholder

        def build_index(p_off: int, f_off: int) -> bytearray:
            buf = bytearray()
            write_fstring(buf, mount_point)
            buf += struct.pack("<iQ", len(files), 0)
            # HasPathHashIndex = 1
            buf += struct.pack("<iqq", 1, p_off, len(ph_buf))
            buf += ph_hash
            # HasFullDirectoryIndex = 1
            buf += struct.pack("<iqq", 1, f_off, len(fd_buf))
            buf += fd_hash
            # EncodedEntries
            buf += struct.pack("<i", len(encoded_entries))
            buf += encoded_entries
            # NumNonEncodedEntries = 0
            buf += struct.pack("<i", 0)
            return buf

        # Calculate exact size first
        dummy_idx = build_index(0, 0)
        idx_size = len(dummy_idx)
        ph_offset = idx_offset + idx_size
        fd_offset = ph_offset + len(ph_buf)
        idx_buf = build_index(ph_offset, fd_offset)
        assert len(idx_buf) == idx_size
        idx_hash = hashlib.sha1(idx_buf).digest()

        f.write(idx_buf)
        f.write(ph_buf)
        f.write(fd_buf)

        # Write FPakInfo footer (16B GUID + 1B bEncryptedIndex + 204B info = 221B)
        footer = bytearray()
        footer += b"\x00" * 16  # EncryptionKeyGuid
        footer += b"\x00"       # bEncryptedIndex = 0
        footer += struct.pack("<IIqq", 0x5A6F12E1, 12, idx_offset, idx_size)
        footer += idx_hash
        footer += b"\x00" * 160  # CompressionMethods (none)
        assert len(footer) == 221
        f.write(footer)

    total_size = os.path.getsize(out_pak)
    print(f"Packed {len(files)} files -> {out_pak} ({total_size:,} B, idxOff={idx_offset}, idxSz={idx_size})")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: pack_pak.py <src_root> <out_pak>")
        sys.exit(1)
    pack_directory(sys.argv[1], sys.argv[2])
