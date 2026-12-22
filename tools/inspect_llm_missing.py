import json
import os
import re
import sys

sys.path.insert(0, r"c:\rusif\tools")
import translate_40_llm as tl

all_s = tl.collect_strings()
cache = json.load(open(tl.CACHE_PATH, encoding="utf-8"))
missing = [s for s in all_s if s not in cache]
print(f"Missing ({len(missing)}):")
for i, s in enumerate(missing):
    print(f"--- [{i}] ---")
    print(repr(s))

# Also run full audit on cache
CYR = re.compile(r"[\u0400-\u04FF]")
empty = [k for k, v in cache.items() if not v or not v.strip()]
tag_bad = []
for k, v in cache.items():
    if sorted(tl.PH_EXACT_RE.findall(k)) != sorted(tl.PH_EXACT_RE.findall(v)):
        tag_bad.append(("PH", k, v))
    if sorted(tl.HTML_TAG_RE.findall(k)) != sorted(tl.HTML_TAG_RE.findall(v)):
        tag_bad.append(("HTML", k, v))
    if len(tl.CUS_RE.findall(k)) != len(tl.CUS_RE.findall(v)):
        tag_bad.append(("CUS", k, v))
    if len(tl.MALE_FEMALE_RE.findall(k)) != len(tl.MALE_FEMALE_RE.findall(v)):
        tag_bad.append(("MF", k, v))
no_cyr = [k for k, v in cache.items() if not CYR.search(v)]
print(f"\nAudit of {len(cache):,} LLM entries:")
print(f"  empty:    {len(empty)}")
print(f"  tag_bad:  {len(tag_bad)}")
print(f"  no_cyr:   {len(no_cyr)}")
for t, k, v in tag_bad[:5]:
    print(f"  [{t}] {k[:80]!r} -> {v[:80]!r}")

# Side-by-side comparison vs GT backup
gt = json.load(open(r"c:\rusif\work\tr_cache_gt_backup.json", encoding="utf-8"))
print("\n=== Side-by-side GT vs DeepSeek v4.1 Flash ===")
for k in [
    "Control a Bud to <color=#ffd12f>assimilate</color> the Stray Bud Bioform's <color=#ffd12f>Frequency Noise Nodes</color>. Fire Resonance Waves to turn the Bioform's consciousness from red to gold. Once all Nodes are assimilated, the Stray Bud Bioform will return to Mama Kubella.",
    "\"But everyone knows that it was thanks to {Male=him;Female=her} that the protagonist finally had a chance at a better life.\"",
    "...Ghost Hounds. Didn't their captain, Calcharo, sell out the Lawless Zone and run off to the city ages ago?",
    "Enter the Goldfall Hollow",
    "Defeat Satoris",
    "\"Loschmidt's power can't affect human desire.\"",
]:
    # find exact or substring match
    match = k if k in cache else next((x for x in cache if k[:35] in x), None)
    if match:
        print(f"  EN: {match[:110]!r}")
        print(f"  GT: {gt.get(match, '')[:110]!r}")
        print(f"  DS: {cache[match][:110]!r}")
