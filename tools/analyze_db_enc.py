import glob
import os

pat = bytes.fromhex("f95fb89757a4c1786fd210d59365da85")
for label, d in [
    ("4.0_EN_base", r"c:\rusif\work\extracted_en_4.0\Client\Content\Aki\ConfigDB\en"),
    ("4.0_EN_patch", r"c:\rusif\work\extracted_en_4.0_patch\Client\Content\Aki\ConfigDB\en"),
    ("4.0_RU_off", r"c:\rusif\work\extracted_ru_official_4.0\Client\Content\Aki\ConfigDB\ru"),
]:
    print(f"=== {label} ===")
    for name in ["lang_menu.db", "lang_item.db", "lang_speaker.db", "lang_multi_text.db", "lang_multi_text_1sthalf.db", "lang_multi_text_2ndhalf.db"]:
        p = os.path.join(d, name)
        if not os.path.exists(p):
            continue
        b = open(p, "rb").read()
        idx = b.find(pat)
        mt = b.find(b"MultiText")
        ct = b.find(b"CREATE TABLE")
        print(f"  {name:<28} len={len(b):>10,} | zero_blk=0x{idx:x} | MultiText=0x{mt:x} | CREATE=0x{ct:x} | hdr[0x10..0x20]={b[0x10:0x20].hex()}")
        if len(b) > 0x1000:
            # Find first byte >= 0x100 that differs from 0x00
            nz = next((i for i in range(0x100, min(len(b), 0x2000)) if b[i] != 0), -1)
            print(f"    first nonzero >= 0x100: 0x{nz:x} | bytes={b[nz:nz+16].hex()}")
