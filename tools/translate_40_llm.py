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
CACHE_PATH = r"c:\rusif\work\tr_cache_llm.json"
API_URL = "https://tokenharbor.ai/v1/chat/completions"
MODEL = "deepseek-v4.1-flash:free"

LAT = re.compile(r"[A-Za-z]")
TAG_STRIP_RE = re.compile(r"\{<[^>]+>\}|\{[^{}]+\}|<[^>]+>|\[[^\]]+\]")
PH_EXACT_RE = re.compile(r"\{(?:\d+|PlayerName|q_count|q_countMax|message|KeepOrigin|击杀怪物数|怪物单日上限数|<ActionId=\d+>)\}")
HTML_TAG_RE = re.compile(r"</?(?:color|size|te|SapTag|ano|word|i|b|s)(?:=[^>]*)?>|<alignmid/>|<texture=[^>]+>")
CUS_RE = re.compile(r"\{Cus:[^}]+\}")
MALE_FEMALE_RE = re.compile(r"\{Male=[^;{}]+;Female=[^{}]+\}")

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
SAP_RE = re.compile(r"^\{Cus:Sap,S=([^=]+?) P=(.+?) SapTag=([^}]+)\}$")

SYSTEM_PROMPT = """Ты — ведущий локализатор экшен-RPG Wuthering Waves на русский язык (версия 4.0).
Переводи английские игровые строки на живой, естественный, литературный русский язык, соответствующий тону игры (диалоги, UI, задания, лор, описания механик).

Строгий формат ответа:
- Верни ТОЛЬКО валидный JSON-объект вида {"0": "перевод", "1": "перевод", ...} с теми же строковыми ключами, что во входном JSON.
- Никакого markdown, никаких комментариев, никаких пояснений вне JSON.

Глоссарий (обязательно соблюдай, чтобы совпадать с уже переведённой базой 3.8):
- Rover -> Скиталец
- Resonator -> Резонатор
- Echo -> Эхо (не склоняй как «эхами», обычно «Эхо»)
- Tacet Discord -> Тень Реверберации (мн. ч. Тени Ревербераций)
- Tacet Field -> Поле Тацета
- Resonance Liberation -> Высвобождение Резонанса
- Resonance Skill -> Навык Резонанса
- Resonance Mode / Resonance Chain -> Цепь Резонанса
- Intro Skill / Outro Skill -> Навык Интро / Навык Аутро
- Forte -> Форте
- Astrite -> Астрит
- Solaris -> Солярис
- Black Shores -> Черные Берега
- New Federation -> Новая Федерация
- Lawless Zone -> Зона Беззакония
- Ghost Hounds -> Призрачные Гончие
- Calcharo -> Кальхаро
- Yangyang -> Ян-Ян
- Baizhi -> Байчжи
- Encore -> Энкор
- Taoqi -> Таоци
- Sanhua -> Саньхуа
- Danjin -> Даньцзинь
- Chixia -> Чися
- Aalto -> Аальто
- Mortefi -> Мортефи
- Scar -> Шрам
- Crownless -> Некоронованный
- Loschmidt -> Лошмидт
- Goldfall Hollow -> Золотая лощина (или Златопадная лощина — будь последователен)
- Используй букву «е» вместо «ё» (как в базе 3.8: Черные Берега, вернется, еще).

Технические правила сохранения тегов (КРИТИЧНО):
1. Сохраняй ВСЕ теги форматирования (<color=...>, </color>, <size=...>, </size>, <te ...>, </te>, <SapTag=...>, </SapTag>, <ano=...>, </ano>, <word=...>, </word>, <i>, </i>, <b>, </b>, <s>, </s>, <alignmid/>, <texture=...>) в точности без изменений и в правильных парах!
2. Сохраняй ВСЕ плейсхолдеры ({0}, {1}, ..., {PlayerName}, {q_count}, {q_countMax}, {message}, {KeepOrigin}, {<ActionId=...>}, {击杀怪物数}, {怪物单日上限数}) в точности без изменений!
3. Сохраняй все переносы строк \\n.
4. Для тегов пола {Male=...;Female=...} сохраняй структуру {Male=мужской вариант;Female=женский вариант}, переводя и склоняя оба варианта точно по падежу и грамматике русской фразы! Например: "thanks to {Male=him;Female=her}" -> "благодаря {Male=нему;Female=ней}"; "{Male=He;Female=She} is" -> "{Male=Он;Female=Она}".
5. Теги {Cus:...} оставляй ровно как пришли (не меняй их — скрипт сам их локализует, если они ещё на английском)."""


def localize_cus(tok: str) -> str:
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


def validate_and_fix(src: str, tr: str) -> tuple[str, bool]:
    if not isinstance(tr, str):
        return "", False
    out = tr.strip()
    if not out:
        return "", False
    # If original had leading/trailing spaces, preserve
    lead = src[: len(src) - len(src.lstrip(" "))]
    trail = src[len(src.rstrip(" ")) :]
    if lead or trail:
        out = lead + out + trail

    # Replace any {Cus:...} tokens deterministically with exact localized versions from src
    src_cus = CUS_RE.findall(src)
    tr_cus = CUS_RE.findall(out)
    if len(src_cus) != len(tr_cus):
        return out, False
    for sc, tc in zip(src_cus, tr_cus):
        out = out.replace(tc, localize_cus(sc), 1)

    # Verify exact placeholders preserved
    if sorted(PH_EXACT_RE.findall(src)) != sorted(PH_EXACT_RE.findall(out)):
        return out, False

    # Verify HTML/rich tags preserved (exact multiset match)
    if sorted(HTML_TAG_RE.findall(src)) != sorted(HTML_TAG_RE.findall(out)):
        return out, False

    # Verify Male/Female count matches
    if len(MALE_FEMALE_RE.findall(src)) != len(MALE_FEMALE_RE.findall(out)):
        return out, False

    return out, True


def strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.I)
        t = re.sub(r"\s*```$", "", t)
    # Extract outermost JSON object if extra text leaked
    if not t.startswith("{"):
        i = t.find("{")
        j = t.rfind("}")
        if i >= 0 and j > i:
            t = t[i : j + 1]
    return t


_tls = threading.local()


def get_session(api_key: str) -> requests.Session:
    s = getattr(_tls, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update(
            {
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            }
        )
        _tls.session = s
    return s


def call_llm(api_key: str, batch_dict: dict[str, str], max_retries: int = 4) -> dict[str, str]:
    sess = get_session(api_key)
    payload = {
        "model": MODEL,
        "temperature": 0.2,
        "enable_thinking": False,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(batch_dict, ensure_ascii=False)},
        ],
    }
    for attempt in range(max_retries):
        try:
            r = sess.post(API_URL, json=payload, timeout=90)
            if r.status_code == 200:
                data = r.json()
                content = data["choices"][0]["message"]["content"]
                parsed = json.loads(strip_fences(content))
                if isinstance(parsed, dict):
                    return parsed
                raise ValueError("Not a JSON dict")
            if r.status_code in (429, 500, 502, 503, 504):
                wait = min(30.0, 2.5 * (2 ** attempt))
                if r.status_code == 429:
                    print(f"  [429] sleeping {wait:.1f}s...", flush=True)
                time.sleep(wait)
                continue
            print(f"  [HTTP {r.status_code}] {r.text[:200]}", flush=True)
            time.sleep(2.0 * (attempt + 1))
        except json.JSONDecodeError:
            # Retry once or let caller split
            if attempt >= 1:
                raise
            time.sleep(1.0)
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"  [ERR] batch sz={len(batch_dict)}: {e}", flush=True)
                raise
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError("LLM failed after retries")


def process_batch(api_key: str, batch: list[str], depth: int = 0) -> tuple[dict[str, str], int]:
    # Pre-mask {Cus:...} to exact localized form before sending so LLM won't mangle them
    # Actually keep original so LLM sees grammar context; validate_and_fix restores exact {Cus:...}
    inp = {str(i): s for i, s in enumerate(batch)}
    try:
        resp = call_llm(api_key, inp, max_retries=4 if depth == 0 else 2)
    except Exception:
        if len(batch) > 1 and depth < 4:
            mid = len(batch) // 2
            m1, f1 = process_batch(api_key, batch[:mid], depth + 1)
            m2, f2 = process_batch(api_key, batch[mid:], depth + 1)
            m1.update(m2)
            return m1, f1 + f2
        return {}, len(batch)

    out_map = {}
    bad = []
    for i, s in enumerate(batch):
        raw_tr = resp.get(str(i))
        if raw_tr is None:
            bad.append(s)
            continue
        cleaned, ok = validate_and_fix(s, str(raw_tr))
        if ok:
            out_map[s] = cleaned
        else:
            bad.append(s)

    fail = 0
    if bad:
        if depth < 2 and len(bad) < len(batch):
            # Retry failed items in smaller sub-batch
            retry_map, retry_fail = process_batch(api_key, bad, depth + 1)
            out_map.update(retry_map)
            fail += retry_fail
        elif depth == 0 and len(bad) == len(batch) and len(batch) > 1:
            mid = len(batch) // 2
            m1, f1 = process_batch(api_key, batch[:mid], depth + 1)
            m2, f2 = process_batch(api_key, batch[mid:], depth + 1)
            out_map.update(m1)
            out_map.update(m2)
            fail += f1 + f2
        else:
            # Best-effort repair for single stubborn item: accept if non-empty & Cyrillic
            for s in bad:
                idx = str(batch.index(s))
                raw_tr = resp.get(idx)
                if raw_tr and isinstance(raw_tr, str) and raw_tr.strip():
                    # Try to preserve missing exact tags/placeholders rather than dropping string
                    fixed = raw_tr.strip()
                    src_cus = CUS_RE.findall(s)
                    for sc in src_cus:
                        loc = localize_cus(sc)
                        if loc not in fixed and sc in fixed:
                            fixed = fixed.replace(sc, loc, 1)
                    if sorted(PH_EXACT_RE.findall(s)) == sorted(PH_EXACT_RE.findall(fixed)) and sorted(HTML_TAG_RE.findall(s)) == sorted(HTML_TAG_RE.findall(fixed)):
                        out_map[s] = fixed
                    else:
                        fail += 1
                else:
                    fail += 1

    return out_map, fail


def make_batches(items: list[str], max_chars: int = 3000, max_items: int = 25) -> list[list[str]]:
    batches = []
    cur = []
    cur_len = 0
    for s in items:
        slen = len(s) + 12
        if cur and (cur_len + slen > max_chars or len(cur) >= max_items):
            batches.append(cur)
            cur = []
            cur_len = 0
        cur.append(s)
        cur_len += slen
    if cur:
        batches.append(cur)
    return batches


def main():
    api_key = os.environ.get("TH_KEY")
    if not api_key:
        raise RuntimeError("TH_KEY env variable is not set")

    t0 = time.time()
    all_strings = collect_strings()
    print(f"Total unique strings: {len(all_strings):,}", flush=True)

    cache = {}
    if os.path.exists(CACHE_PATH):
        cache = json.load(open(CACHE_PATH, "r", encoding="utf-8"))
        print(f"Loaded LLM cache: {len(cache):,}", flush=True)

    todo = [s for s in all_strings if s not in cache]
    print(f"Remaining: {len(todo):,}", flush=True)
    if not todo:
        print("All strings already translated via LLM!", flush=True)
        return

    batches = make_batches(todo, max_chars=3000, max_items=25)
    print(f"Built {len(batches):,} batches for {MODEL}", flush=True)

    def save_cache():
        tmp = CACHE_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False)
        os.replace(tmp, CACHE_PATH)

    done_ok = 0
    done_fail = 0
    done_batches = 0

    with cf.ThreadPoolExecutor(max_workers=10) as ex:
        futs = [ex.submit(process_batch, api_key, b) for b in batches]
        for fut in cf.as_completed(futs):
            out_map, fail = fut.result()
            cache.update(out_map)
            done_ok += len(out_map)
            done_fail += fail
            done_batches += 1
            if done_batches % 15 == 0 or done_batches == len(batches):
                elapsed = time.time() - t0
                rate = done_ok / elapsed if elapsed > 0 else 0
                eta = (len(todo) - done_ok - done_fail) / rate if rate > 0 else 0
                print(
                    f"  [{done_batches:>3}/{len(batches)}] ok={done_ok:,} fail={done_fail:,} "
                    f"cache={len(cache):,} ({elapsed:.1f}s, {rate:.1f} str/s, ETA {eta:.0f}s)",
                    flush=True,
                )
                save_cache()

    print(
        f"DONE in {time.time() - t0:.1f}s! ok={done_ok:,}, fail={done_fail:,}, total_cache={len(cache):,}",
        flush=True,
    )


if __name__ == "__main__":
    main()
