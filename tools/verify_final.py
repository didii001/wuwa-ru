import glob
import hashlib
import os
import sqlite3

src_dir = r"c:\rusif\work\built_dbs_4.0\Client\Content\Aki\ConfigDB\en"
rt_dir = r"c:\rusif\work\verify_rt\Client\Content\Aki\ConfigDB\en"

for p in sorted(glob.glob(os.path.join(src_dir, "*.db"))):
    name = os.path.basename(p)
    rt = os.path.join(rt_dir, name)
    assert os.path.exists(rt), f"Missing {name}"
    h1 = hashlib.sha256(open(p, "rb").read()).digest()
    h2 = hashlib.sha256(open(rt, "rb").read()).digest()
    assert h1 == h2, f"Hash mismatch {name}"
    con = sqlite3.connect(rt)
    assert con.execute("PRAGMA integrity_check;").fetchall() == [("ok",)], f"Corrupt {name}"
    con.close()

print("VERIFIED: 15/15 DBs SHA-256 identical + PRAGMA integrity_check=ok!")

checks = [
    ("lang_multi_text.db", "SELECT Id, Content, RedirectDbIndex FROM MultiText WHERE Id IN ('LevelPlay_159000000_LevelPlayName_159_1','LevelPlay_178000011_ChildQuestTip_178_1','POI_FSSYHY_1_1')"),
    ("lang_multi_text_1sthalf.db", "SELECT Id, Content FROM MultiText LIMIT 3"),
    ("lang_multi_text_2ndhalf.db", "SELECT Id, Content FROM MultiText LIMIT 3"),
    ("lang_hot_patch.db", "SELECT Id, Content FROM HotPatchText ORDER BY rowid DESC LIMIT 3"),
    ("lang_menu.db", "SELECT Id, Content FROM MenuConfig LIMIT 3"),
]
for db, q in checks:
    con = sqlite3.connect(os.path.join(rt_dir, db))
    print(f"--- {db} ---")
    for r in con.execute(q).fetchall():
        print(" ", r)
    con.close()
