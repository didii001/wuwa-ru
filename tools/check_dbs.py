import os
import sqlite3

paths = [
    r"c:\rusif\work\extracted_ru_official_4.0\Client\Content\Aki\ConfigDB\ru\lang_speaker.db",
    r"c:\rusif\work\extracted_ru_official_4.0\Client\Content\Aki\ConfigDB\ru\lang_multi_text.db",
    r"c:\rusif\work\extracted_en_4.0_patch\Client\Content\Aki\ConfigDB\en\lang_speaker.db",
    r"c:\rusif\work\extracted_en_4.0_patch\Client\Content\Aki\ConfigDB\en\lang_multi_text.db",
    r"c:\rusif\work\extracted_en_4.0_patch\Client\Content\Aki\ConfigDB\en\lang_multi_text_1sthalf.db",
    r"c:\rusif\work\extracted_en_4.0_patch\Client\Content\Aki\ConfigDB\en\lang_multi_text_2ndhalf.db",
    r"c:\rusif\work\extracted_en_4.0\Client\Content\Aki\ConfigDB\en\lang_menu.db",
]

for p in paths:
    print("CHECK", os.path.basename(p), f"{os.path.getsize(p):,} B", "->", p.split("ConfigDB")[1])
    try:
        con = sqlite3.connect(p)
        tbls = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
        print("  tables:", tbls)
        for t in tbls[:2]:
            cnt = con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
            samp = con.execute(f'SELECT * FROM "{t}" LIMIT 3').fetchall()
            print(f"  {t}: {cnt:,} rows | sample={samp[:2]}")
        con.close()
    except Exception as e:
        print("  ERR:", e)
