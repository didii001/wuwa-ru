import struct

def inspect_pak(path):
    print(f"=== {path} ===")
    with open(path, "rb") as f:
        f.seek(0, 2)
        size = f.tell()
        f.seek(-204, 2)
        tail = f.read(204)
        magic, ver, idx_off, idx_sz = struct.unpack_from("<IIqq", tail, 0)
        idx_hash = tail[24:44].hex().upper()
        comp_names = tail[44:204]
        print(f"  size={size}, magic=0x{magic:08X}, ver={ver}, idxOff={idx_off}, idxSz={idx_sz}")
        print(f"  idxHash={idx_hash}")
        print(f"  encFlag(tail[-205]):", end=" ")
        f.seek(-221, 2)
        pre = f.read(17)
        print(f"guid={pre[:16].hex()}, bEncryptedIndex={pre[16]}")
        print(f"  compMethods non-zero: {comp_names.rstrip(bytes(1))!r}")
        f.seek(idx_off)
        idx = f.read(idx_sz)
        # read mount point
        mlen = struct.unpack_from("<i", idx, 0)[0]
        mount = idx[4:4+mlen-1].decode("utf-8")
        pos = 4 + mlen
        num_entries, seed = struct.unpack_from("<iQ", idx, pos); pos += 12
        has_ph = struct.unpack_from("<i", idx, pos)[0]; pos += 4
        if has_ph:
            ph_off, ph_sz = struct.unpack_from("<qq", idx, pos); pos += 16
            ph_hash = idx[pos:pos+20].hex().upper(); pos += 20
        else:
            ph_off = ph_sz = 0; ph_hash = ""
        has_fd = struct.unpack_from("<i", idx, pos)[0]; pos += 4
        if has_fd:
            fd_off, fd_sz = struct.unpack_from("<qq", idx, pos); pos += 16
            fd_hash = idx[pos:pos+20].hex().upper(); pos += 20
        else:
            fd_off = fd_sz = 0; fd_hash = ""
        enc_sz = struct.unpack_from("<i", idx, pos)[0]; pos += 4
        enc_bytes = idx[pos:pos+enc_sz]; pos += enc_sz
        print(f"  mount={mount!r}, numEntries={num_entries}, seed=0x{seed:016X}")
        print(f"  hasPathHash={has_ph} (off={ph_off}, sz={ph_sz}), hasFullDir={has_fd} (off={fd_off}, sz={fd_sz})")
        print(f"  encodedSize={enc_sz}, remaining={idx_sz - pos}")
        print(f"  first enc entry (13B?): {enc_bytes[:26].hex()}")
        # Inspect FPakEntry at offset 0
        f.seek(0)
        entry_hdr = f.read(53)
        epos, esz, eunc, ecomp = struct.unpack_from("<qqqi", entry_hdr, 0)
        ehash = entry_hdr[28:48].hex().upper()
        eflags, ebsz = struct.unpack_from("<BI", entry_hdr, 48)
        print(f"  entry[0]: pos={epos}, sz={esz}, uncomp={eunc}, comp={ecomp}, flags={eflags}, bsz={ebsz}, hash={ehash[:16]}...")
        # Check PathHashIndex layout
        if has_ph:
            f.seek(ph_off)
            ph = f.read(ph_sz)
            ph_cnt = struct.unpack_from("<i", ph, 0)[0]
            print(f"  pathHashIndex: cnt={ph_cnt}, bytes={ph_sz}, sample={ph[4:28].hex()}")
        # Check FullDirIndex layout
        if has_fd:
            f.seek(fd_off)
            fd = f.read(fd_sz)
            print(f"  fullDirIndex: bytes={fd_sz}, sample={fd[:64]!r}")

inspect_pak(r"c:\rusif\paks\pakchunk0-WindowsNoEditor_10000_P.pak")
inspect_pak(r"c:\rusif\paks\pakchunk0-WindowsNoEditor_10001_P.pak")
