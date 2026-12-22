import json
import os
import re
import sqlite3
from urllib.parse import quote
import urllib.request

# 1. Check hostnames of configured env endpoints (NEVER print API keys!)
for k in ["OPENAI_BASE_URL", "OPENAI_API_BASE", "ANTHROPIC_BASE_URL"]:
    v = os.environ.get(k)
    if v:
        print(f"ENV {k} = {v}")
for k in ["GEMINI_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_AUTH_TOKEN", "TOKENHARBOR_API_KEY"]:
    print(f"ENV {k} set? {bool(os.environ.get(k))}")

# 2. Test free Google Translate endpoint with 1 short WuWa phrase
try:
    q = quote("Enter the Goldfall Hollow")
    url = f"https://translate.googleapis.com/translate_a/single?client=gtx&sl=en&tl=ru&dt=t&q={q}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))
        tr = "".join(seg[0] for seg in data[0] if seg and seg[0])
        print("Google Translate test OK:", tr)
except Exception as e:
    print("Google Translate test ERR:", e)

# 3. Exact breakdown of translatable unique strings in 4.0.8
en_root = r"c:\rusif\work\arikatsu\Textmaps\en"
ru_38_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"
LAT = re.compile(r"[A-Za-z]")
# Strip rich tags and placeholders to check if there is actual English text to translate
TAG_STRIP = re.compile(r"<[^>]+>|\{[^}]+\}|\[[^\]]+\]")

def needs_translation(text):
    if not text or not text.strip():
        return False
    t = text.strip()
    if set(t) <= set("* -_.,!?:;/\\()[]{}"):
        return False
    if t in ("{KeepOrigin}", "test/", "test", "TBA_MATERIAL"):
        return False
    stripped = TAG_STRIP.sub("", t)
    return bool(LAT.search(stripped))

con = sqlite3.connect(os.path.join(ru_38_dir, "lang_multi_text.db"))
ru38_mt = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM MultiText").fetchall()}
con.close()

con = sqlite3.connect(os.path.join(ru_38_dir, "lang_hot_patch.db"))
ru38_hp = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM HotPatchText").fetchall()}
con.close()

en_mt = json.load(open(os.path.join(en_root, "multi_text", "MultiText.json"), "r", encoding="utf-8"))
en_1st = json.load(open(os.path.join(en_root, "multi_text_1sthalf", "MultiText.json"), "r", encoding="utf-8"))
en_2nd = json.load(open(os.path.join(en_root, "multi_text_2ndhalf", "MultiText.json"), "r", encoding="utf-8"))
en_hp = json.load(open(os.path.join(en_root, "hot_patch", "HotPatchText.json"), "r", encoding="utf-8"))

new_unique = set()
new_mt_cnt = 0
for r in en_mt:
    k = str(r["Id"])
    v = "" if r.get("Content") is None else str(r["Content"])
    redir = r.get("RedirectDbIndex") or 0
    if redir != 0:
        continue
    if k not in ru38_mt and needs_translation(v):
        new_mt_cnt += 1
        new_unique.add(v)

# 1sthalf and 2ndhalf
h1_cnt = 0
for r in en_1st:
    v = "" if r.get("Content") is None else str(r["Content"])
    if needs_translation(v):
        h1_cnt += 1
        new_unique.add(v)

h2_cnt = 0
for r in en_2nd:
    v = "" if r.get("Content") is None else str(r["Content"])
    if needs_translation(v):
        h2_cnt += 1
        new_unique.add(v)

hp_cnt = 0
for r in en_hp:
    k = str(r["Id"])
    v = "" if r.get("Content") is None else str(r["Content"])
    if k not in ru38_hp and needs_translation(v):
        hp_cnt += 1
        new_unique.add(v)

# Also check if any row in 3.8.0 RU multi_text had "****" or empty where EN 4.0.8 has RedirectDbIndex==0 real text
empty_in_38 = 0
for r in en_mt:
    k = str(r["Id"])
    v = "" if r.get("Content") is None else str(r["Content"])
    redir = r.get("RedirectDbIndex") or 0
    if redir == 0 and k in ru38_mt and needs_translation(v):
        rv = ru38_mt[k].strip()
        if not rv or (set(rv) <= set("* ") and len(rv) >= 3):
            empty_in_38 += 1
            new_unique.add(v)

print(f"\nEXACT TRANSLATION WORKLOAD:")
print(f"  multi_text new rows (Redirect=0):  {new_mt_cnt:,}")
print(f"  multi_text empty/**** in 3.8 RU:   {empty_in_38:,}")
print(f"  multi_text_1sthalf rows:           {h1_cnt:,}")
print(f"  multi_text_2ndhalf rows:           {h2_cnt:,}")
print(f"  hot_patch new rows:                {hp_cnt:,}")
print(f"  TOTAL UNIQUE English strings:      {len(new_unique):,}")
print(f"  TOTAL UNIQUE chars:                {sum(len(s) for s in new_unique):,}")
print(f"  Est. tokens (chars/3.5):           ~{sum(len(s) for s in new_unique)/3.5:,.0f}")
