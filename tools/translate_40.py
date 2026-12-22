import concurrent.futures as cf
import json
import os
import re
import sqlite3
import threading
import time

import requests

EN_ROOT = r"c:\rusif\work\arikatsu\Textmaps\en"
RU_38_DIR = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"
CACHE_PATH = r"c:\rusif\work\tr_cache.json"

LAT = re.compile(r"[A-Za-z]")
TOKEN_RE = re.compile(r"\{<[^>]+>\}|\{[^{}]+\}|<[^>]+>")
TAG_STRIP_RE = re.compile(r"\{<[^>]+>\}|\{[^{}]+\}|<[^>]+>|\[[^\]]+\]")

PLACEHOLDER_RU = {
    "{Cus:Ipt,Touch=Tap PC=Click Gamepad=Press}": "{Cus:Ipt,Touch=Нажмите PC=Кликните Gamepad=Нажмите}",
    "{Cus:Ipt,Touch=Tap PC=Click Gamepad=Select}": "{Cus:Ipt,Touch=Нажмите PC=Кликните Gamepad=Выберите}",
    "{Cus:Ipt,Touch=Tap PC=Press Gamepad=Press}": "{Cus:Ipt,Touch=Нажмите PC=Нажмите Gamepad=Нажмите}",
    "{Cus:Ipt,Touch=Tap anywhere PC=Click anywhere Gamepad=Press any button}": "{Cus:Ipt,Touch=Коснитесь любого места PC=Кликните в любом месте Gamepad=Нажмите любую кнопку}",
    "{Cus:Ipt,Touch=Tap on PC=Click on Gamepad=Select}": "{Cus:Ipt,Touch=Нажмите на PC=Кликните на Gamepad=Выберите}",
    "{Cus:Ipt,Touch=Tap the blank area PC=Click the blank area Gamepad=Press any button}": "{Cus:Ipt,Touch=Коснитесь пустой области PC=Кликните по пустой области Gamepad=Нажмите любую кнопку}",
    "{Cus:Ipt,Touch=Tapping PC=Pressing Gamepad=Pressing}": "{Cus:Ipt,Touch=Касание PC=Нажатие Gamepad=Нажатие}",
    "{Cus:Ipt,Touch=stick PC=directional keys Gamepad=stick}": "{Cus:Ipt,Touch=стик PC=клавиши направления Gamepad=стик}",
    "{Cus:Ipt,Touch=tap PC=click Gamepad=press}": "{Cus:Ipt,Touch=коснитесь PC=кликните Gamepad=нажмите}",
    "{Cus:Ipt,Touch=tap PC=click Gamepad=select}": "{Cus:Ipt,Touch=коснитесь PC=кликните Gamepad=выберите}",
    "{Cus:Ipt,Touch=tap PC=press Gamepad=press}": "{Cus:Ipt,Touch=коснитесь PC=нажмите Gamepad=нажмите}",
    "{Male=He;Female=She}": "{Male=Он;Female=Она}",
    "{Male=Man;Female=Woman}": "{Male=Мужчина;Female=Женщина}",
    "{Male=Mr.;Female=Ms.}": "{Male=Г-н;Female=Г-жа}",
    "{Male=Sir;Female=Miss}": "{Male=Господин;Female=Госпожа}",
    "{Male=brother;Female=sister}": "{Male=брат;Female=сестра}",
    "{Male=he's;Female=she's}": "{Male=он;Female=она}",
    "{Male=he;Female=she}": "{Male=он;Female=она}",
    "{Male=him;Female=her}": "{Male=его;Female=её}",
    "{Male=his;Female=her}": "{Male=его;Female=её}",
    "{Male=man;Female=lady}": "{Male=господин;Female=леди}",
    "{Male=my good sir;Female=my lovely lady}": "{Male=сударь;Female=сударыня}",
    "{Male=sir;Female=ma'am}": "{Male=сэр;Female=мэм}",
    "{Male=sir;Female=miss}": "{Male=сэр;Female=мисс}",
}

SAP_RU = {
    "Combo": ("комбо", "комбо"),
    "Mark": ("метка", "меток"),
    "Single Square": ("одиночная клетка", "одиночных клеток"),
    "Square": ("клетка", "клеток"),
    "chance": ("шанс", "шансов"),
    "consecutive keep": ("последовательное удержание", "последовательных удержаний"),
    "extra Pale Square": ("доп. бледная клетка", "доп. бледных клеток"),
    "is": ("—", "—"),
    "keep": ("удержание", "удержаний"),
    "point": ("очко", "очков"),
    "roll": ("бросок", "бросков"),
    "stack": ("стак", "стаков"),
    "time": ("раз", "раз"),
}

GLOSSARY_FIXES = [
    (re.compile(r"\bЭхо-сигнал(?:ы|а|ов)?\b"), "Эхо"),
    (re.compile(r"\bТасет[- ]дискорд(ов|а|у|ы|ом|ами)?\b", re.I), lambda m: "Тасет-Дискорд" + (m.group(1) or "")),
    (re.compile(r"\bБродяга\b"), "Ровер"),
    (re.compile(r"\bБродяги\b"), "Ровера"),
    (re.compile(r"\bБродяге\b"), "Роверу"),
    (re.compile(r"\bБродягу\b"), "Ровера"),
    (re.compile(r"\bБродягой\b"), "Ровером"),
    (re.compile(r"\bОсвобождение резонанса\b", re.I), "Освобождение Резонанса"),
    (re.compile(r"\bНавык резонанса\b", re.I), "Навык Резонанса"),
    (re.compile(r"\bАстриты\b"), "Астрит"),
    (re.compile(r"\bАстритов\b"), "Астрит"),
]

SAP_RE = re.compile(r"^\{Cus:Sap,S=([^=]+?) P=(.+?) SapTag=([^}]+)\}$")


def localize_token(tok: str) -> str:
    if tok in PLACEHOLDER_RU:
        return PLACEHOLDER_RU[tok]
    m = SAP_RE.match(tok)
    if m:
        s_word, _, tag = m.group(1), m.group(2), m.group(3)
        if s_word in SAP_RU:
            rs, rp = SAP_RU[s_word]
            return f"{{Cus:Sap,S={rs} P={rp} SapTag={tag}}}"
    return tok


def needs_translation(text: str) -> bool:
    if not text or not text.strip():
        return False
    t = text.strip()
    if set(t) <= set("* -_.,!?:;/\\()[]{}0123456789%+#@"):
        return False
    if t in ("{KeepOrigin}", "test/", "test", "TBA_MATERIAL"):
        return False
    return bool(LAT.search(TAG_STRIP_RE.sub("", t)))


def mask_text(text: str):
    tokens = []

    def repl(m):
        idx = len(tokens)
        tokens.append(localize_token(m.group(0)))
        return f"ZXQ{idx}QXZ"

    masked = TOKEN_RE.sub(repl, text)
    masked = masked.replace("\r\n", " ZXNLXZ ").replace("\n", " ZXNLXZ ").replace("\r", " ZXNLXZ ")
    return masked, tokens


def unmask_text(translated: str, tokens: list[str], fallback_src: str) -> tuple[str, bool]:
    ok = True
    out = re.sub(r"ZXQ\s*(\d+)\s*QXZ", r"ZXQ\1QXZ", translated, flags=re.I)
    for i, tok in enumerate(tokens):
        marker = f"ZXQ{i}QXZ"
        if marker in out:
            out = out.replace(marker, tok, 1)
        else:
            ok = False
    out = re.sub(r"\s*ZXNLXZ\s*", "\n", out, flags=re.I)
    out = re.sub(r" {2,}", " ", out)
    if ok:
        for pat, rep in GLOSSARY_FIXES:
            out = pat.sub(rep, out)
    res = out if (fallback_src.startswith(" ") or fallback_src.endswith(" ")) else out.strip()
    return res, ok


def collect_strings() -> list[str]:
    con = sqlite3.connect(os.path.join(RU_38_DIR, "lang_multi_text.db"))
    ru38_mt = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM MultiText").fetchall()}
    con.close()

    con = sqlite3.connect(os.path.join(RU_38_DIR, "lang_hot_patch.db"))
    ru38_hp = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM HotPatchText").fetchall()}
    con.close()

    unique = set()
    en_mt = json.load(open(os.path.join(EN_ROOT, "multi_text", "MultiText.json"), "r", encoding="utf-8"))
    for r in en_mt:
        k = str(r["Id"])
        v = "" if r.get("Content") is None else str(r["Content"])
        if (r.get("RedirectDbIndex") or 0) != 0:
            continue
        if not needs_translation(v):
            continue
        if k not in ru38_mt:
            unique.add(v)
        else:
            rv = ru38_mt[k].strip()
            if not rv or (set(rv) <= set("* ") and len(rv) >= 3):
                unique.add(v)

    for sub in ("multi_text_1sthalf", "multi_text_2ndhalf"):
        data = json.load(open(os.path.join(EN_ROOT, sub, "MultiText.json"), "r", encoding="utf-8"))
        for r in data:
            v = "" if r.get("Content") is None else str(r["Content"])
            if needs_translation(v):
                unique.add(v)

    en_hp = json.load(open(os.path.join(EN_ROOT, "hot_patch", "HotPatchText.json"), "r", encoding="utf-8"))
    for r in en_hp:
        k = str(r["Id"])
        v = "" if r.get("Content") is None else str(r["Content"])
        if k not in ru38_hp and needs_translation(v):
            unique.add(v)

    return sorted(unique)


_tls = threading.local()


def get_session() -> requests.Session:
    s = getattr(_tls, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        _tls.session = s
    return s


def gt_batch_post(texts: list[str], max_retries: int = 4) -> list[str]:
    sess = get_session()
    url = "https://clients5.google.com/translate_a/t"
    params = {"client": "dict-chrome-ex", "sl": "en", "tl": "ru"}
    data = [("q", t) for t in texts]
    for attempt in range(max_retries):
        try:
            r = sess.post(url, params=params, data=data, timeout=15)
            if r.status_code == 200:
                arr = r.json()
                if isinstance(arr, list) and len(arr) == len(texts):
                    out = []
                    for item in arr:
                        if isinstance(item, list):
                            out.append(str(item[0]))
                        else:
                            out.append(str(item))
                    return out
            elif r.status_code in (429, 500, 502, 503, 504):
                time.sleep(1.5 * (attempt + 1))
                continue
            else:
                print(f"  [WARN] HTTP {r.status_code}: {r.text[:120]}", flush=True)
                time.sleep(1.5 * (attempt + 1))
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"  [ERR] batch len={len(texts)}: {e}", flush=True)
            time.sleep(1.0 * (attempt + 1))
    raise RuntimeError("Batch failed")


def translate_fallback_segments(src: str) -> str:
    parts = TOKEN_RE.split(src)
    toks = TOKEN_RE.findall(src)
    seg_indices = [i for i, seg in enumerate(parts) if needs_translation(seg)]
    tr_map = {}
    if seg_indices:
        to_tr = [parts[i].replace("\r\n", " ZXNLXZ ").replace("\n", " ZXNLXZ ") for i in seg_indices]
        try:
            res = gt_batch_post(to_tr, max_retries=3)
            for idx, tr_s in zip(seg_indices, res):
                tr_s = re.sub(r"\s*ZXNLXZ\s*", "\n", tr_s, flags=re.I)
                for pat, rep in GLOSSARY_FIXES:
                    tr_s = pat.sub(rep, tr_s)
                orig = parts[idx]
                lead = orig[: len(orig) - len(orig.lstrip(" "))]
                trail = orig[len(orig.rstrip(" ")) :]
                tr_map[idx] = lead + tr_s.strip() + trail
        except Exception:
            pass
    rebuilt = []
    for i, seg in enumerate(parts):
        rebuilt.append(tr_map.get(i, seg))
        if i < len(toks):
            rebuilt.append(localize_token(toks[i]))
    return "".join(rebuilt)


def run_batch(batch: list[str]) -> tuple[dict[str, str], int]:
    masked_list = [mask_text(s) for s in batch]
    masked_texts = [m for m, _ in masked_list]
    out_map = {}
    fail = 0
    try:
        translated = gt_batch_post(masked_texts)
    except Exception:
        # Fallback item-by-item segment translation
        for s in batch:
            try:
                out_map[s] = translate_fallback_segments(s)
            except Exception:
                fail += 1
        return out_map, fail

    for s, tr, (_, tokens) in zip(batch, translated, masked_list):
        res, ok = unmask_text(tr, tokens, s)
        if ok:
            out_map[s] = res
        else:
            out_map[s] = translate_fallback_segments(s)
    return out_map, fail


def make_batches(items: list[str], max_chars: int = 3800, max_items: int = 30) -> list[list[str]]:
    batches = []
    cur = []
    cur_len = 0
    for s in items:
        m, _ = mask_text(s)
        mlen = len(m)
        if cur and (cur_len + mlen > max_chars or len(cur) >= max_items):
            batches.append(cur)
            cur = []
            cur_len = 0
        cur.append(s)
        cur_len += mlen
    if cur:
        batches.append(cur)
    return batches


def main():
    t0 = time.time()
    all_strings = collect_strings()
    print(f"Total unique strings: {len(all_strings):,}", flush=True)

    cache = {}
    if os.path.exists(CACHE_PATH):
        cache = json.load(open(CACHE_PATH, "r", encoding="utf-8"))
        print(f"Loaded cache: {len(cache):,}", flush=True)

    todo = [s for s in all_strings if s not in cache]
    print(f"Remaining: {len(todo):,}", flush=True)
    if not todo:
        print("All done!", flush=True)
        return

    batches = make_batches(todo)
    print(f"Batches: {len(batches):,}", flush=True)

    def save_cache():
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        os.replace(tmp, CACHE_PATH)

    done_ok = 0
    done_fail = 0
    done_batches = 0

    with cf.ThreadPoolExecutor(max_workers=6) as ex:
        futs = [ex.submit(run_batch, b) for b in batches]
        for fut in cf.as_completed(futs):
            out_map, fail = fut.result()
            cache.update(out_map)
            done_ok += len(out_map)
            done_fail += fail
            done_batches += 1
            if done_batches % 25 == 0 or done_batches == len(batches):
                print(
                    f"  [{done_batches:>3}/{len(batches)}] ok={done_ok:,} fail={done_fail:,} "
                    f"cache={len(cache):,} ({time.time() - t0:.1f}s)",
                    flush=True,
                )
                save_cache()

    print(f"DONE in {time.time() - t0:.1f}s! ok={done_ok:,} fail={done_fail:,} total_cache={len(cache):,}", flush=True)


if __name__ == "__main__":
    main()
