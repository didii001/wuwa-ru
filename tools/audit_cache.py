import json
import re

CACHE_PATH = r"c:\rusif\work\tr_cache.json"
c = json.load(open(CACHE_PATH, "r", encoding="utf-8"))
print(f"Total cache entries: {len(c):,}")

leaks = []
tag_mismatch = []
empty_tr = []
no_cyr = []
CYR = re.compile(r"[\u0400-\u04FF]")
TAG_NAME_RE = re.compile(r"</?([A-Za-z]+)(?:=[^>]*)?>")
PH_RE = re.compile(r"\{(\d+|PlayerName|q_count|q_countMax|message)\}")

for k, v in c.items():
    if not v or not v.strip():
        empty_tr.append((k, v))
    if re.search(r"ZXQ|ЗXQ|ZXNL|<<<9999>>>", v, re.I):
        leaks.append((k, v))
    if not CYR.search(v):
        no_cyr.append((k, v))
    # Check placeholder preservation
    if sorted(PH_RE.findall(k)) != sorted(PH_RE.findall(v)):
        tag_mismatch.append((k, v))
    # Check open/close tag counts
    if len(re.findall(r"</color>", k)) != len(re.findall(r"</color>", v)):
        tag_mismatch.append((k, v))

print(f"  empty translations:  {len(empty_tr)}")
print(f"  marker leaks:        {len(leaks)}")
print(f"  tag/placeholder diff:{len(tag_mismatch)}")
print(f"  no Cyrillic (proper nouns/short): {len(no_cyr)}")

for label, arr in [("LEAK", leaks), ("MISMATCH", tag_mismatch), ("EMPTY", empty_tr)]:
    for k, v in arr[:8]:
        print(f"  [{label}] EN: {k[:90]!r}")
        print(f"           RU: {v[:90]!r}")

print("\n=== Sample 10 translated 4.0.8 strings ===")
samples = [
    k for k in c
    if ("Goldfall" in k or "Loschmidt" in k or "Calcharo" in k or "<color=Highlight>" in k or "{Male=" in k)
][:10]
for k in samples:
    print(f"  EN: {k[:110]!r}")
    print(f"  RU: {c[k][:110]!r}")
