import json
import os
import re
import sys
import time
import requests

sys.path.insert(0, r"c:\rusif\tools")
import translate_40_llm as tl

all_s = tl.collect_strings()
cache = json.load(open(tl.CACHE_PATH, encoding="utf-8"))
api_key = os.environ["TH_KEY"]

# 1. Fix the 5 {Male=...;...} missing Female= in cache
mf_fixed = 0
for k, v in list(cache.items()):
    if len(tl.MALE_FEMALE_RE.findall(k)) != len(tl.MALE_FEMALE_RE.findall(v)):
        new_v = re.sub(r"\{Male=([^;{}]+);(?!Female=)([^{}]+)\}", r"{Male=\1;Female=\2}", v)
        if len(tl.MALE_FEMALE_RE.findall(k)) == len(tl.MALE_FEMALE_RE.findall(new_v)):
            cache[k] = new_v
            mf_fixed += 1
    if "благодаря {Male=ему;Female=ей}" in cache[k]:
        cache[k] = cache[k].replace("благодаря {Male=ему;Female=ей}", "благодаря {Male=нему;Female=ней}")
print(f"Fixed {mf_fixed} MF tags.", flush=True)

# 2. Collect unique lines across all 9 missing strings
missing = [s for s in all_s if s not in cache]
short_missing = [s for s in missing if len(s) <= 500]
long_missing = [s for s in missing if len(s) > 500]

# Handle short <ano=...> strings by masking attribute inside <ano=...> AND translating attribute separately!
ANO_RE = re.compile(r"<ano=([^>]+)>([^<]+)</ano>")

def call_ds(mapping: dict[str, str], extra_sys: str = "") -> dict[str, str]:
    payload = {
        "model": tl.MODEL,
        "temperature": 0.15,
        "enable_thinking": False,
        "messages": [
            {"role": "system", "content": tl.SYSTEM_PROMPT + extra_sys},
            {"role": "user", "content": json.dumps(mapping, ensure_ascii=False)},
        ],
    }
    for attempt in range(4):
        try:
            r = requests.post(
                tl.API_URL,
                headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=45,
            )
            if r.status_code == 200:
                content = r.json()["choices"][0]["message"]["content"]
                return json.loads(tl.strip_fences(content))
            print(f"  HTTP {r.status_code}, retrying...", flush=True)
            time.sleep(3 * (attempt + 1))
        except Exception as e:
            print(f"  ERR {e}, retrying...", flush=True)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError("call_ds failed")

# 2a. Translate the 6 short <ano=...> strings (keeping exact original <ano=attr> so game markup validates)
short_inp = {}
short_anos = {}
for i, s in enumerate(short_missing):
    anos = []
    def repl(m):
        anos.append(m.group(1))
        return f"<ano=__ANO{len(anos)-1}__>{m.group(2)}</ano>"
    short_inp[str(i)] = ANO_RE.sub(repl, s)
    short_anos[i] = anos

print(f"Translating {len(short_missing)} short <ano=...> strings...", flush=True)
short_out = call_ds(short_inp, "\nВАЖНО: тег <ano=__ANO0__> и </ano> оставь символ в символ без изменений!")
for i, s in enumerate(short_missing):
    tr = short_out[str(i)]
    for idx, attr in enumerate(short_anos[i]):
        tr = tr.replace(f"<ano=__ANO{idx}__>", f"<ano={attr}>")
    cleaned, ok = tl.validate_and_fix(s, tr)
    print(f"  short[{i}] ok={ok} -> {cleaned!r}", flush=True)
    if ok:
        cache[s] = cleaned

# 2b. Collect all unique non-empty lines from the 3 long Anna skill descriptions
unique_lines = sorted({ln for s in long_missing for ln in s.split("\n") if ln.strip() and tl.needs_translation(ln)})
print(f"Translating {len(unique_lines)} unique lines across 3 long descriptions...", flush=True)
line_tr = {}
for start in range(0, len(unique_lines), 15):
    chunk = unique_lines[start : start + 15]
    inp = {str(i): ln for i, ln in enumerate(chunk)}
    print(f"  chunk {start}..{start+len(chunk)}...", flush=True)
    out = call_ds(inp, "\nВАЖНО: НЕ меняй и НЕ удаляй теги <size=...>, </size>, <color=...>, </color>, <te ...>, </te>, <SapTag=...>, </SapTag>, {0}..{99}, {Cus:...}!")
    for i, ln in enumerate(chunk):
        raw = out.get(str(i), "")
        # Fix any missing/broken tags carefully using validate_and_fix
        cleaned, ok = tl.validate_and_fix(ln, raw)
        if not ok:
            # Keep raw if only {Cus:Sap,...} differed and re-apply exact {Cus:...}
            c2 = raw.strip()
            src_cus = tl.CUS_RE.findall(ln)
            tr_cus = tl.CUS_RE.findall(c2)
            if len(src_cus) == len(tr_cus):
                for sc, tc in zip(src_cus, tr_cus):
                    c2 = c2.replace(tc, tl.localize_cus(sc), 1)
            print(f"    [WARN line] ok=False: {ln[:70]!r} -> {c2[:70]!r}", flush=True)
            line_tr[ln] = c2
        else:
            line_tr[ln] = cleaned

# Reassemble the 3 long descriptions
for i, s in enumerate(long_missing):
    rebuilt = "\n".join(line_tr.get(ln, ln) for ln in s.split("\n"))
    cleaned, ok = tl.validate_and_fix(s, rebuilt)
    print(f"  long[{i}] ok={ok} len={len(cleaned)}", flush=True)
    if not ok:
        print(f"    PH diff: {sorted(tl.PH_EXACT_RE.findall(s))} vs {sorted(tl.PH_EXACT_RE.findall(rebuilt))}", flush=True)
        print(f"    HTML diff: {len(tl.HTML_TAG_RE.findall(s))} vs {len(tl.HTML_TAG_RE.findall(rebuilt))}", flush=True)
        print(f"    CUS diff: {len(tl.CUS_RE.findall(s))} vs {len(tl.CUS_RE.findall(rebuilt))}", flush=True)
    cache[s] = cleaned if ok else rebuilt

with open(tl.CACHE_PATH, "w", encoding="utf-8") as f:
    json.dump(cache, f, ensure_ascii=False)
rem = [s for s in all_s if s not in cache]
print(f"DONE! Cache={len(cache):,} / {len(all_s):,} (remaining={len(rem)})", flush=True)
