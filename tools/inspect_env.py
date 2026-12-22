import glob
import json
import os
import sqlite3

res_json = r"E:\SteamLibrary\steamapps\common\Wuthering Waves\Wuthering Waves Game\LocalGameResources.json"
with open(res_json, "r", encoding="utf-8") as f:
    d = json.load(f)

items = d["resource"]
print(f"Total items in LocalGameResources.json: {len(items)}")
for it in items:
    dest = it["dest"]
    low = dest.lower()
    if any(k in low for k in ["configdb", "lang_", "pakchunk0", "pakchunk1-", "pakchunk10", "mount"]):
        print(f"  {it['size']:>12} | {dest}")

print("\n=== 3.8.0 Extracted RU DBs ===")
db_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"
total_rows = 0
for p in sorted(glob.glob(os.path.join(db_dir, "*.db"))):
    con = sqlite3.connect(p)
    cur = con.cursor()
    tbls = [r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
    parts = []
    for t in tbls:
        cnt = cur.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0]
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{t}")').fetchall()]
        total_rows += cnt
        parts.append(f"{t}({','.join(cols)})={cnt}")
    print(f"  {os.path.basename(p)} ({os.path.getsize(p):,} B): " + "; ".join(parts))
    con.close()
print(f"Total rows across 3.8.0 RU DBs: {total_rows:,}")
