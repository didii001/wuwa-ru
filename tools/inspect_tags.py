import json
import os
import re
import sqlite3
from collections import Counter

en_root = r"c:\rusif\work\arikatsu\Textmaps\en"
ru_38_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"

# 1. Inspect schemas of 1sthalf, 2ndhalf, hot_patch, speaker
for sub, fn in [
    ("multi_text_1sthalf", "MultiText.json"),
    ("multi_text_2ndhalf", "MultiText.json"),
    ("hot_patch", "HotPatchText.json"),
    ("speaker", "Speaker.json"),
]:
    d = json.load(open(os.path.join(en_root, sub, fn), "r", encoding="utf-8"))
    print(f"=== {sub}/{fn} ({len(d)} rows) keys={list(d[0].keys()) if d else []} ===")
    ne = [r for r in d if str(r.get("Content", "")).strip()]
    print(f"  non-empty={len(ne)}, sample={ne[:2]}")

# 2. Check all unique curly-brace placeholders in new multi_text + 1sthalf + 2ndhalf + hot_patch
con = sqlite3.connect(os.path.join(ru_38_dir, "lang_multi_text.db"))
ru38_mt = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM MultiText").fetchall()}
con.close()

en_mt = json.load(open(os.path.join(en_root, "multi_text", "MultiText.json"), "r", encoding="utf-8"))
en_1st = json.load(open(os.path.join(en_root, "multi_text_1sthalf", "MultiText.json"), "r", encoding="utf-8"))
en_2nd = json.load(open(os.path.join(en_root, "multi_text_2ndhalf", "MultiText.json"), "r", encoding="utf-8"))
en_hp = json.load(open(os.path.join(en_root, "hot_patch", "HotPatchText.json"), "r", encoding="utf-8"))

texts = [str(r.get("Content") or "") for r in en_mt if str(r["Id"]) not in ru38_mt and (r.get("RedirectDbIndex") or 0) == 0]
texts += [str(r.get("Content") or "") for r in en_1st]
texts += [str(r.get("Content") or "") for r in en_2nd]
texts += [str(r.get("Content") or "") for r in en_hp]

braces = Counter(m for t in texts for m in re.findall(r"\{[^{}]+\}", t))
print(f"\n=== Top 30 {{...}} placeholders ({len(braces)} unique) ===")
for k, v in braces.most_common(30):
    print(f"  {v:>4} | {k!r}")

angles = Counter(m.split("=")[0].split(" ")[0].rstrip(">") + ">" for t in texts for m in re.findall(r"<[^>]+>", t))
print(f"\n=== Top 25 <...> tag types ===")
for k, v in angles.most_common(25):
    print(f"  {v:>4} | {k!r}")

# Check if any string has literal "|||" or "⟦"
print("\nContains '|||'?", sum(1 for t in texts if "|||" in t))
print("Contains '⟦'?", sum(1 for t in texts if "⟦" in t))
print("Contains newline?", sum(1 for t in texts if "\n" in t))
print("Contains literal \\n?", sum(1 for t in texts if "\\n" in t))
# Check speaker unmatched non-empty
con = sqlite3.connect(os.path.join(ru_38_dir, "lang_speaker.db"))
ru38_sp = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM Speaker").fetchall()}
con.close()
en_sp = json.load(open(os.path.join(en_root, "speaker", "Speaker.json"), "r", encoding="utf-8"))
sp_new = [r for r in en_sp if str(r["Id"]) not in ru38_sp and str(r.get("Content") or "").strip()]
print(f"\nSpeaker new non-empty: {len(sp_new)}")
# Check if 3.8.0 RU MultiText has RedirectDbIndex column and its counts
con = sqlite3.connect(os.path.join(ru_38_dir, "lang_multi_text.db"))
print("3.8.0 RU MultiText RedirectDbIndex counts:", con.execute("SELECT RedirectDbIndex, COUNT(*) FROM MultiText GROUP BY RedirectDbIndex").fetchall())
con.close()
