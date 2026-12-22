import glob
import json
import os
import re
import sqlite3

en_root = r"c:\rusif\work\arikatsu\Textmaps\en"
ru_off_root = r"c:\rusif\work\arikatsu\Textmaps\ru"
ru_38_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"

CYR = re.compile(r"[\u0400-\u04FF]")
LAT = re.compile(r"[A-Za-z]")

# 1. Check official 4.0.8 Textmaps/ru
print("=== Official 4.0.8 Textmaps/ru ===")
for jpath in sorted(glob.glob(os.path.join(ru_off_root, "**", "*.json"), recursive=True)):
    rel = os.path.relpath(jpath, ru_off_root)
    with open(jpath, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, list):
        items = data
        cyr = sum(1 for r in items if isinstance(r, dict) and CYR.search(str(r.get("Content", ""))))
        sample = items[0] if items else None
    elif isinstance(data, dict):
        items = list(data.items())
        cyr = sum(1 for k, v in items if CYR.search(str(v)))
        sample = items[0] if items else None
    else:
        continue
    print(f"  {rel:<48} | rows={len(items):>7,} | cyr={cyr:>6,} | sample={str(sample)[:90]}")

# 2. Load 3.8.0 RU DBs
ru_38 = {}  # db_stem -> {table: {str(id): content}}
for db_path in sorted(glob.glob(os.path.join(ru_38_dir, "*.db"))):
    stem = os.path.splitext(os.path.basename(db_path))[0].replace("lang_", "", 1)
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    tbls = {}
    for (t,) in cur.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        cols = [r[1] for r in cur.execute(f'PRAGMA table_info("{t}")').fetchall()]
        c_idx = cols.index("Content") if "Content" in cols else 1
        d = {}
        for row in cur.execute(f'SELECT * FROM "{t}"').fetchall():
            d[str(row[0])] = "" if row[c_idx] is None else str(row[c_idx])
        tbls[t] = d
    con.close()
    ru_38[stem] = tbls

# 3. Walk all 4.0.8 Textmaps/en JSONs
print("\n=== 4.0.8 EN vs 3.8.0 RU ===")
stats = []
tot_rows = 0
tot_matched = 0
tot_new_ne = 0
tot_new_chars = 0
tot_ru38_not_ru = 0
tot_other_dbs_rows = 0
tot_other_dbs_chars = 0

for jpath in sorted(glob.glob(os.path.join(en_root, "**", "*.json"), recursive=True)):
    rel = os.path.relpath(jpath, en_root)
    parts = rel.split(os.sep)
    if len(parts) == 2:
        stem, fname = parts
        tbl = os.path.splitext(fname)[0]
    else:
        stem = os.path.splitext(parts[0])[0]
        tbl = stem

    with open(jpath, "r", encoding="utf-8") as f:
        data = json.load(f)

    rows = []
    if isinstance(data, list):
        for r in data:
            if isinstance(r, dict) and "Id" in r:
                rows.append((str(r["Id"]), "" if r.get("Content") is None else str(r.get("Content"))))
    elif isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, dict) and "Content" in v:
                rows.append((str(k), "" if v["Content"] is None else str(v["Content"])))
            else:
                rows.append((str(k), "" if v is None else str(v)))

    has_38 = stem in ru_38 and tbl in ru_38[stem]
    ru_tbl = ru_38[stem][tbl] if has_38 else {}

    matched = 0
    new_ne = 0
    new_chars = 0
    ru_latin = 0
    nonempty = 0
    for k, val in rows:
        if val.strip():
            nonempty += 1
        if k in ru_tbl:
            matched += 1
            rv = ru_tbl[k]
            if val.strip() and not CYR.search(rv) and LAT.search(rv) and len(val.strip()) > 2:
                ru_latin += 1
        elif val.strip():
            new_ne += 1
            new_chars += len(val)

    tot_rows += len(rows)
    tot_matched += matched
    if has_38:
        tot_new_ne += new_ne
        tot_new_chars += new_chars
        tot_ru38_not_ru += ru_latin
    else:
        tot_other_dbs_rows += nonempty
        tot_other_dbs_chars += new_chars

    stats.append((has_38, new_ne, new_chars, rel, len(rows), matched, nonempty, ru_latin))

print(f"\nSUMMARY:")
print(f"  Total EN JSON rows across all 111 dirs: {tot_rows:,}")
print(f"  Matched in 3.8.0 RU (13 DBs):           {tot_matched:,}")
print(f"  NEW non-empty in those 13 DBs:          {tot_new_ne:,} rows ({tot_new_chars:,} chars)")
print(f"  In 3.8.0 RU but no Cyrillic (latin):    {tot_ru38_not_ru:,} rows")
print(f"  Non-empty in OTHER 98 DBs (no 3.8 RU):  {tot_other_dbs_rows:,} rows ({tot_other_dbs_chars:,} chars)")

print("\n--- 13 DBs that 3.8.0 RU replaced ---")
for has_38, new_ne, new_chars, rel, total, matched, nonempty, ru_latin in sorted(
    [s for s in stats if s[0]], key=lambda x: -x[1]
):
    print(f"  {rel:<44} | tot={total:>7,} | mat={matched:>7,} | NEW={new_ne:>6,} ({new_chars:>9,} ch) | ru_lat={ru_latin:>5}")

print("\n--- Top 20 OTHER DBs (no 3.8.0 RU) ---")
for has_38, new_ne, new_chars, rel, total, matched, nonempty, ru_latin in sorted(
    [s for s in stats if not s[0] and s[6] > 0], key=lambda x: -x[6]
)[:20]:
    print(f"  {rel:<44} | tot={total:>7,} | non_empty={nonempty:>6,} ({new_chars:>9,} ch)")

# Show 10 sample NEW rows from multi_text/MultiText.json
with open(os.path.join(en_root, "multi_text", "MultiText.json"), "r", encoding="utf-8") as f:
    mt = json.load(f)
ru_mt = ru_38["multi_text"]["MultiText"]
print("\n--- Sample NEW keys in multi_text/MultiText.json ---")
shown = 0
for k, v in (mt.items() if isinstance(mt, dict) else ((str(r["Id"]), r.get("Content", "")) for r in mt)):
    k = str(k)
    vs = str(v)
    if k not in ru_mt and vs.strip():
        print(f"  [{k}] {vs[:120]!r}")
        shown += 1
        if shown >= 12:
            break

# Show sample of multi_text_1sthalf and multi_text_2ndhalf
for extra in ["multi_text_1sthalf", "multi_text_2ndhalf"]:
    for jp in glob.glob(os.path.join(en_root, extra, "*.json")):
        with open(jp, "r", encoding="utf-8") as f:
            d = json.load(f)
        items = list(d.items()) if isinstance(d, dict) else [(str(r.get("Id")), r.get("Content")) for r in d]
        print(f"\n--- Sample {extra}/{os.path.basename(jp)} (total={len(items)}) ---")
        for k, v in items[:5]:
            print(f"  [{k}] {str(v)[:120]!r}  (in 3.8 multi_text? {str(k) in ru_mt})")
