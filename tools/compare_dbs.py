import glob
import hashlib
import os
import re
import sqlite3

en_base_dir = r"c:\rusif\work\extracted_en_4.0\Client\Content\Aki\ConfigDB\en"
en_patch_dir = r"c:\rusif\work\extracted_en_4.0_patch\Client\Content\Aki\ConfigDB\en"
ru_off_dir = r"c:\rusif\work\extracted_ru_official_4.0\Client\Content\Aki\ConfigDB\ru"
ru_38_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"

CYR = re.compile(r"[\u0400-\u04FF]")
LAT = re.compile(r"[A-Za-z]")


def read_db(path):
    """Returns {table: (schema_sql, cols, pk_idx, {key: row_tuple})}"""
    con = sqlite3.connect(path)
    cur = con.cursor()
    out = {}
    for (tbl, sql) in cur.execute(
        "SELECT name, sql FROM sqlite_master WHERE type='table'"
    ).fetchall():
        info = cur.execute(f'PRAGMA table_info("{tbl}")').fetchall()
        cols = [r[1] for r in info]
        pk_idx = 0
        for i, r in enumerate(info):
            if r[5] == 1:
                pk_idx = i
                break
        rows = {}
        for row in cur.execute(f'SELECT * FROM "{tbl}"').fetchall():
            rows[str(row[pk_idx])] = row
        out[tbl] = (sql, cols, pk_idx, rows)
    con.close()
    return out


print("=== Patch vs Base SHA256 ===")
for p in sorted(glob.glob(os.path.join(en_patch_dir, "*.db"))):
    name = os.path.basename(p)
    bp = os.path.join(en_base_dir, name)
    h1 = hashlib.sha256(open(p, "rb").read()).hexdigest()[:12]
    h2 = hashlib.sha256(open(bp, "rb").read()).hexdigest()[:12] if os.path.exists(bp) else "MISSING"
    print(f"  {name}: patch={h1} ({os.path.getsize(p):,} B) vs base={h2} ({os.path.getsize(bp) if os.path.exists(bp) else 0:,} B)")

print("\n=== Official 4.0.8 RU DB check ===")
for p in sorted(glob.glob(os.path.join(ru_off_dir, "*.db"))):
    db = read_db(p)
    print(f"  {os.path.basename(p)} ({os.path.getsize(p):,} B):")
    for tbl, (sql, cols, pk, rows) in db.items():
        sample = list(rows.values())[:5]
        cyr_cnt = sum(1 for r in rows.values() if len(r) > 1 and isinstance(r[1], str) and CYR.search(r[1]))
        non_empty = sum(1 for r in rows.values() if len(r) > 1 and isinstance(r[1], str) and r[1].strip())
        print(f"    {tbl}: total={len(rows):,}, non_empty={non_empty:,}, has_cyrillic={cyr_cnt:,}")
        for s in sample[:3]:
            print(f"      sample: {s[:2]}")

print("\n=== 4.0.8 EN (merged) vs 3.8.0 RU comparison ===")
en_files = sorted(glob.glob(os.path.join(en_base_dir, "*.db")))
total_en_rows = 0
total_matched_keys = 0
total_new_keys = 0
total_new_nonempty = 0
total_new_chars = 0
new_by_db = []

for bp in en_files:
    name = os.path.basename(bp)
    pp = os.path.join(en_patch_dir, name)
    en_path = pp if os.path.exists(pp) else bp
    en_db = read_db(en_path)
    ru_path = os.path.join(ru_38_dir, name)
    ru_db = read_db(ru_path) if os.path.exists(ru_path) else {}

    db_en_rows = 0
    db_matched = 0
    db_new = 0
    db_new_nonempty = 0
    db_new_chars = 0
    db_empty_ru = 0
    db_en_in_ru = 0

    for tbl, (sql, cols, pk, rows) in en_db.items():
        ru_rows = ru_db[tbl][3] if tbl in ru_db else {}
        content_idx = cols.index("Content") if "Content" in cols else (1 if len(cols) > 1 else 0)
        for k, row in rows.items():
            db_en_rows += 1
            val = row[content_idx] if content_idx < len(row) else None
            val_s = val if isinstance(val, str) else ""
            if k in ru_rows:
                db_matched += 1
                ru_val = ru_rows[k][content_idx] if content_idx < len(ru_rows[k]) else ""
                if (not ru_val or not str(ru_val).strip()) and val_s.strip():
                    db_empty_ru += 1
                elif isinstance(ru_val, str) and not CYR.search(ru_val) and LAT.search(ru_val) and len(ru_val.strip()) > 2:
                    db_en_in_ru += 1
            else:
                db_new += 1
                if val_s.strip():
                    db_new_nonempty += 1
                    db_new_chars += len(val_s)

    total_en_rows += db_en_rows
    total_matched_keys += db_matched
    total_new_keys += db_new
    total_new_nonempty += db_new_nonempty
    total_new_chars += db_new_chars

    if db_new_nonempty > 0 or ru_db:
        tag = "3.8_HAS_RU" if ru_db else "NO_3.8_RU "
        new_by_db.append((db_new_nonempty, db_new_chars, name, tag, db_en_rows, db_matched, db_empty_ru, db_en_in_ru))

print(f"\nSUMMARY across {len(en_files)} EN DBs:")
print(f"  Total 4.0.8 EN rows:       {total_en_rows:,}")
print(f"  Matched keys in 3.8.0 RU:  {total_matched_keys:,}")
print(f"  New keys (not in 3.8.0):   {total_new_keys:,} (non-empty: {total_new_nonempty:,}, chars: {total_new_chars:,})")
print("\nBreakdown (top 40 by new non-empty rows):")
for item in sorted(new_by_db, reverse=True)[:40]:
    ne, ch, name, tag, tot, mat, emp, enru = item
    print(f"  [{tag}] {name:<34} | total={tot:>7,} | matched={mat:>7,} | new={ne:>6,} ({ch:>9,} ch) | ru_empty={emp:>4} | ru_latin={enru:>5}")
