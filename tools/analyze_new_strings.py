import json
import os
import re
import sqlite3
from collections import Counter

en_root = r"c:\rusif\work\arikatsu\Textmaps\en"
ru_off_mt = r"c:\rusif\work\arikatsu\Textmaps\ru\multi_text\MultiText.json"
ru_38_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"
CYR = re.compile(r"[\u0400-\u04FF]")
LAT = re.compile(r"[A-Za-z]")

# 1. Inspect the 176 Cyrillic rows in official 4.0.8 Textmaps/ru
with open(ru_off_mt, "r", encoding="utf-8") as f:
    ru_off = json.load(f)
cyr_rows = [r for r in ru_off if CYR.search(str(r.get("Content", "")))]
print(f"=== Official 4.0.8 ru MultiText Cyrillic rows ({len(cyr_rows)}) ===")
for r in cyr_rows[:20]:
    print(f"  {r}")

# 2. Inspect RedirectDbIndex distribution in EN 4.0.8 MultiText.json
with open(os.path.join(en_root, "multi_text", "MultiText.json"), "r", encoding="utf-8") as f:
    en_mt = json.load(f)
redir_counts = Counter(r.get("RedirectDbIndex") for r in en_mt)
print(f"\n=== EN 4.0.8 MultiText RedirectDbIndex counts ===")
print(" ", dict(redir_counts))
print("  Total rows:", len(en_mt))
print("  Sample keys with RedirectDbIndex != 0:")
for r in en_mt:
    if r.get("RedirectDbIndex"):
        print("   ", r)
        break
# Check how many rows in 1sthalf/2ndhalf have keys in en_mt!
en_mt_ids = {str(r["Id"]) for r in en_mt}
for sub in ["multi_text_1sthalf", "multi_text_2ndhalf"]:
    with open(os.path.join(en_root, sub, "MultiText.json"), "r", encoding="utf-8") as f:
        sub_mt = json.load(f)
    overlap = sum(1 for r in sub_mt if str(r["Id"]) in en_mt_ids)
    print(f"  {sub}: {len(sub_mt)} rows, overlap with MultiText.json: {overlap}")

# 3. Check uniqueness and placeholder tags of NEW strings in multi_text + 1sthalf + 2ndhalf + hot_patch
con = sqlite3.connect(os.path.join(ru_38_dir, "lang_multi_text.db"))
ru38_mt = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM MultiText").fetchall()}
con.close()

con = sqlite3.connect(os.path.join(ru_38_dir, "lang_hot_patch.db"))
ru38_hp = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM HotPatchText").fetchall()}
con.close()

# Collect new strings that contain Latin letters (skip pure punctuation/numbers/empty)
new_mt_rows = [r for r in en_mt if str(r["Id"]) not in ru38_mt and str(r.get("Content", "")).strip() and LAT.search(str(r.get("Content", "")))]
unique_new_mt = set(str(r["Content"]) for r in new_mt_rows)
print(f"\n=== New translatable rows in MultiText.json ===")
print(f"  Rows with Latin text: {len(new_mt_rows):,}")
print(f"  UNIQUE English strings: {len(unique_new_mt):,}")
print(f"  UNIQUE total chars: {sum(len(s) for s in unique_new_mt):,}")

# Also count rows in 3.8.0 RU where Content is pure Latin (maybe untranslated or proper names/tags)
ru_lat_samples = []
en_mt_map = {str(r["Id"]): str(r.get("Content", "")) for r in en_mt}
for k, rv in ru38_mt.items():
    ev = en_mt_map.get(k, "")
    if ev.strip() and not CYR.search(rv) and LAT.search(rv) and len(ev.strip()) > 3:
        ru_lat_samples.append((k, ev, rv))
print(f"\n=== 3.8.0 RU rows without Cyrillic (len>3): {len(ru_lat_samples)} ===")
for k, ev, rv in ru_lat_samples[:15]:
    print(f"  [{k}] EN={ev[:50]!r} | RU={rv[:50]!r}")

# Check tags/placeholders in new_mt_rows
tag_re = re.compile(r"<[^>]+>|\{[^}]+\}")
tags = Counter()
for s in unique_new_mt:
    for m in tag_re.findall(s):
        tags[m[:30]] += 1
print(f"\n=== Top 15 tags/placeholders in new MultiText ===")
for t, c in tags.most_common(15):
    print(f"  {c:>5} | {t!r}")

# Sample 3 "other" DBs (weapon, role, monster_Info)
for sub, fn in [("weapon", "WeaponConf.json"), ("role", "RoleInfo.json"), ("monster_Info", "MonsterInfo.json")]:
    p = os.path.join(en_root, sub, fn)
    d = json.load(open(p, "r", encoding="utf-8"))
    ne = [r for r in d if str(r.get("Content", "")).strip()]
    print(f"\n=== Sample {sub}/{fn} (non-empty={len(ne)}) ===")
    for r in ne[:4]:
        print(f"  {str(r)[:120]}")
