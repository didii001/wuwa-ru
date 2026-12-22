import json
import shutil
import sys

sys.path.insert(0, r"c:\rusif\tools")
import translate_40_llm as tl

p = tl.CACHE_PATH
c = json.load(open(p, encoding="utf-8"))

old = "позволяя использовать все ее заряды для повышения бонуса к урону"
new = "позволяя использовать все заряды <color=Highlight>Жажды крови</color> для повышения бонуса к урону"
fixed = 0
for k, v in list(c.items()):
    if old in v:
        c[k] = v.replace(old, new)
        fixed += 1
print(f"Fixed {fixed} occurrences of Bloodthirst highlight tag.")

# Final strict audit
empty = 0
html_bad = 0
ph_bad = 0
cus_bad = 0
for k, v in c.items():
    if not v or not v.strip():
        empty += 1
    if sorted(tl.PH_EXACT_RE.findall(k)) != sorted(tl.PH_EXACT_RE.findall(v)):
        ph_bad += 1
    if sorted(tl.HTML_TAG_RE.findall(k)) != sorted(tl.HTML_TAG_RE.findall(v)):
        html_bad += 1
    if len(tl.CUS_RE.findall(k)) != len(tl.CUS_RE.findall(v)):
        cus_bad += 1

print(f"FINAL LLM CACHE AUDIT ({len(c):,} entries): empty={empty}, ph_bad={ph_bad}, html_bad={html_bad}, cus_bad={cus_bad}")
assert empty == 0 and ph_bad == 0 and html_bad == 0 and cus_bad == 0

with open(p, "w", encoding="utf-8") as f:
    json.dump(c, f, ensure_ascii=False)

shutil.copy2(p, r"c:\rusif\work\tr_cache.json")
print("Copied tr_cache_llm.json -> tr_cache.json (GT backup preserved in tr_cache_gt_backup.json)")
