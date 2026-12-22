import struct, os

def parse_ttf_cmap_and_name(path):
    data = open(path, "rb").read()
    sfnt, num_tables = struct.unpack_from(">IH", data, 0)
    tables = {}
    for i in range(num_tables):
        tag = data[12 + i * 16 : 16 + i * 16].decode("ascii", "replace")
        _, offset, length = struct.unpack_from(">III", data, 16 + i * 16)
        tables[tag] = (offset, length)

    # Read font family name from 'name' table
    family = "?"
    if "name" in tables:
        off, _ = tables["name"]
        fmt, count, str_off = struct.unpack_from(">HHH", data, off)
        for i in range(count):
            pid, eid, lid, nid, length, s_off = struct.unpack_from(">HHHHHH", data, off + 6 + i * 12)
            if nid == 1 and pid == 3:
                raw = data[off + str_off + s_off : off + str_off + s_off + length]
                family = raw.decode("utf-16-be", "replace")
                break
            elif nid == 1 and pid == 1 and family == "?":
                raw = data[off + str_off + s_off : off + str_off + s_off + length]
                family = raw.decode("mac_roman", "replace")

    # Read supported Unicode codepoints from 'cmap' format 4 / 12
    cps = set()
    if "cmap" in tables:
        off, _ = tables["cmap"]
        _, n_sub = struct.unpack_from(">HH", data, off)
        best = []
        for i in range(n_sub):
            pid, eid, sub_off = struct.unpack_from(">HHI", data, off + 4 + i * 8)
            if (pid == 3 and eid in (1, 10)) or pid == 0:
                best.append((eid, off + sub_off))
        for _, sub in sorted(best, reverse=True):
            sub_fmt = struct.unpack_from(">H", data, sub)[0]
            if sub_fmt == 4:
                seg_count = struct.unpack_from(">H", data, sub + 6)[0] // 2
                ends = struct.unpack_from(f">{seg_count}H", data, sub + 14)
                starts = struct.unpack_from(f">{seg_count}H", data, sub + 16 + seg_count * 2)
                deltas = struct.unpack_from(f">{seg_count}h", data, sub + 16 + seg_count * 4)
                ro_pos = sub + 16 + seg_count * 6
                ros = struct.unpack_from(f">{seg_count}H", data, ro_pos)
                for idx in range(seg_count):
                    st, en, dl, ro = starts[idx], ends[idx], deltas[idx], ros[idx]
                    if st == 0xFFFF:
                        continue
                    for cp in range(st, en + 1):
                        if ro == 0:
                            gid = (cp + dl) & 0xFFFF
                        else:
                            g_addr = ro_pos + idx * 2 + ro + (cp - st) * 2
                            if g_addr + 2 <= len(data):
                                gid = struct.unpack_from(">H", data, g_addr)[0]
                                if gid != 0:
                                    gid = (gid + dl) & 0xFFFF
                            else:
                                gid = 0
                        if gid != 0:
                            cps.add(cp)
            elif sub_fmt == 12:
                n_grp = struct.unpack_from(">I", data, sub + 12)[0]
                for g in range(n_grp):
                    st, en, _ = struct.unpack_from(">III", data, sub + 16 + g * 12)
                    for cp in range(st, min(en + 1, 0x30000)):
                        cps.add(cp)

    check_chars = "АБВГДЕЁЖЗИЙКЛМНОПРСТУФХЦЧШЩЪЫЬЭЮЯабвгдеёжзийклмнопрстуфхцчшщъыьэюяABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789.,!?:;—–-«»„“”…№()[]{}+=*/%@#$&"
    missing = [ch for ch in check_chars if ord(ch) not in cps]
    return sfnt, family, len(cps), missing

for fn in sorted(os.listdir(r"c:\rusif\fonts")):
    p = os.path.join(r"c:\rusif\fonts", fn)
    sfnt, fam, n_cps, miss = parse_ttf_cmap_and_name(p)
    print(f"{fn} ({os.path.getsize(p):,} B): sfnt=0x{sfnt:08X} family={fam!r} glyphs={n_cps:,} missing={''.join(miss)!r}")
