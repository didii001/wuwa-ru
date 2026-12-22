import concurrent.futures as cf
import json
import os
import re
import sqlite3
import sys
import threading
import time
from collections import Counter, defaultdict
from pathlib import Path

import requests

EN_ROOT = Path(r"c:\rusif\work\arikatsu\Textmaps\en")
BD_ROOT = Path(r"c:\rusif\work\arikatsu\BinData")
RU_38_DIR = Path(r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en")
OUT_BY_ID = Path(r"c:\rusif\work\tr_cache_40_by_id.json")
OUT_BY_CAT = Path(r"c:\rusif\work\tr_cache_40_by_cat.json")
API_URL = "https://tokenharbor.ai/v1/chat/completions"
MODEL = "deepseek-v4.1-flash:free"

LAT = re.compile(r"[A-Za-z]")
TAG_STRIP_RE = re.compile(r"\{<[^>]+>\}|\{[^{}]+\}|<[^>]+>|\[[^\]]+\]")
PH_EXACT_RE = re.compile(
    r"\{(?:\d+|PlayerName|q_count|q_countMax|message|KeepOrigin|击杀怪物数|怪物单日上限数|<ActionId=\d+>)\}"
)
HTML_TAG_RE = re.compile(
    r"</?(?:color|size|te|SapTag|ano|word|i|b|s)(?:=[^>]*)?>|<alignmid/>|<texture=[^>]+>"
)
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

# Verified speaker genders from in-game texts / FavorRoleInfo / 3.8.0 RU
KNOWN_GENDER = {
    # Female
    "alligator": "F",
    "amy": "F",
    "anna": "F",
    "annalika": "F",
    "baizhi": "F",
    "bridget": "F",
    '"comeback" bridget': "F",
    "camellya": "F",
    "cantarella": "F",
    "changli": "F",
    "chixia": "F",
    "clara": "F",
    "danjin": "F",
    "encore": "F",
    "freya": "F",
    "jessica": "F",
    "jianxin": "F",
    "jinhsi": "F",
    "larabel": "F",
    "lily": "F",
    "lucielle": "F",
    "lucilla": "F",
    "lucy": "F",
    "maggie siringo": "F",
    "maggie": "F",
    "naya": "",
    "olivia": "F",
    "phrolova": "F",
    "roccia": "F",
    "sanhua": "F",
    "shorekeeper": "F",
    "sigrika": "F",
    "simra": "",
    "taoqi": "F",
    "verina": "F",
    "yangyang": "F",
    "yinlin": "F",
    "zhezhi": "F",
    "zani": "F",
    # Male
    "aalto": "M",
    "abby": "M",
    "ambrose": "M",
    "brammer": "M",
    "brody": "M",
    "calcharo": "M",
    "chase": "M",
    "dorran": "M",
    "falkor": "M",
    "finch": "M",
    "françois": "M",
    "old françois": "M",
    "gerald": "M",
    "jethro": "M",
    "joyce": "M",
    '"wild toss" joyce': "M",
    "jude": "M",
    "layter": "M",
    "lingyang": "M",
    "manfred": "M",
    "manfred's projection": "M",
    "mattick": "M",
    "milogo": "M",
    "mortefi": "M",
    "murilo": "M",
    "old sam": "M",
    "raffin": "M",
    "ryder": "M",
    "sam": "M",
    "scar": "M",
    "shawn": "M",
    "toby": "M",
    "tyler": "M",
    "xiangli yao": "M",
    "yuanwu": "M",
}

SYSTEM_PROMPT = """Ты — главный художественный локализатор видеоигры Wuthering Waves (экшен-RPG, версия 4.0) на русский язык.
Помни: ты переводишь ИГРУ — живые диалоги персонажей, реплики с характером и сленгом, описания умений, UI-кнопки, мини-игры, записки, песни, лор и названия.

Требования к переводу (ЛИТЕРАТУРНЫЙ СТИЛЬ):
- Переводи художественно и литературно, чтобы текст звучал естественно, как в качественной официальной локализации крупной AAA-игры.
- Избегай буквальных калек, дословного копирования английского синтаксиса, идиом и канцелярита. Подбирай живые русские выражения, точную интонацию и ритм.
- В диалогах передавай характер и манеру речи героя (разговорную, дерзкую, усталую, торжественную, научную и т. д.), держи единое «ты»/«вы» внутри одной сцены!
- В описаниях навыков, предметов и UI сохраняй ясность, краткость и точность игровых терминов.
- Безупречно следи за грамматикой, родом, числом и падежами («из обеих семей», «плюшевый Дух Солнца»).
- Вымышленные бренды, компании и названия транслитерируй или адаптируй на кириллицу (например, Ashridge Energy -> «Эшридж Энерджи», CoLynch -> «КоЛинч»), кроме общепринятых тех-аббревиатур и UI-сокращений (UID, PC, FPS, DLSS, HDR, FSR, C-MOSS, HP/ОЗ, ATK, DEF).
- Используй букву «е» вместо «ё» (единообразие с базой 3.8: еще, Черные Берега, вернется, наемник).

КРИТИЧЕСКИ ВАЖНО — РОД ГОВОРЯЩЕГО (Speaker Gender):
- Каждой реплике диалога передается поле `speaker` (и при наличии `scene` — название сцены, часто содержащее китайское имя NPC, например 艾莉盖特=Alligator/жен., 安布罗斯=Ambrose/муж.).
- Если `speaker` помечен как **(женщина)** — ВСЕ глаголы прошедшего времени, краткие прилагательные и причастия от 1-го лица ОБЯЗАНЫ быть в **женском роде** («я сказала», «я пошла», «я рада», «я готова», «я сама», «я увидела», «уверена», «благодарна»).
- Если `speaker` помечен как **(мужчина)** — от 1-го лица используй **мужской род** («я сказал», «я пошел», «я рад», «я готов», «я сам»).
- Если `speaker` помечен как **Скиталец (игрок — пол выбирается)** — это главный герой (мужчина или женщина!). Для любых родовых форм 1-го лица обязательно используй `{Male=мужской;Female=женский}` (например, `{Male=Я увидел;Female=Я увидела}`, `{Male=Я рад;Female=Я рада}`, `{Male=готов;Female=готова}`) либо естественную нейтральную форму без указания рода.
- Если `speaker` = `Actor No. 1` / `Actor No. 2` / неизвестный — внимательно определи пол по названию сцены (`scene`), соседним репликам в этом же пакете и имени говорящего!
- Для обращений к Скитальцу (`{PlayerName}` / `you`), если нужен род 2-го лица — используй `{Male=...;Female=...}` (или нейтральную форму).

Глоссарий Wuthering Waves (строго соблюдай):
- Rover -> Скиталец
- Resonator -> Резонатор
- Echo -> Эхо
- Tacet Discord -> Тень Реверберации (мн. ч. Тени Ревербераций)
- Tacet Field -> Поле Тацета
- Resonance Liberation -> Высвобождение Резонанса
- Resonance Skill -> Навык Резонанса
- Resonance Chain -> Цепь Резонанса
- Intro Skill / Outro Skill -> Навык Интро / Навык Аутро
- Forte -> Форте
- Astrite -> Астрит
- Shell Credits -> кредиты Шелл (или шеллы — будь последователен)
- Solaris -> Солярис
- Black Shores -> Черные Берега
- New Federation -> Новая Федерация
- Lawless Zone -> Зона Беззакония
- Ghost Hounds -> Призрачные Гончие
- Fisalias -> Физалии
- Montellis -> Монтелли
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
- Abby -> Эбби (муж. род)
- Scar -> Шрам
- Crownless -> Некоронованный
- Loschmidt -> Лошмидт
- Goldfall Hollow -> Золотая лощина
- Lucielle -> Люсиль (жен.)
- Lucilla -> Люсилла (жен.)
- Lily -> Лили (жен.)
- Lucy -> Люси (жен.)
- Alligator -> Аллигатор (жен.! девушка-резонатор с хвостом аллигатора)
- Anna -> Анна (жен.)
- Larabel -> Ларабель (жен.)
- Ambrose -> Амброз (муж.)
- Dorran -> Дорран (муж.)
- Toby -> Тоби (муж.)
- Shawn -> Шон (муж.)
- Maggie Siringo -> Мэгги Сиринго (жен.)

Строгий формат и сохранность разметки (КРИТИЧНО):
- Во входном JSON тебе приходят `scene` (необязательно) и `lines` — словарь `{"0": {"speaker": "...", "text": "..."}, ...}`.
- Верни ТОЛЬКО валидный JSON-объект вида `{"0": "перевод", "1": "перевод", ...}` с теми же строковыми ключами, что в `lines`. Никакого markdown, комментариев и пояснений!
- Сохраняй ВСЕ теги форматирования (`<color=...>`, `</color>`, `<size=...>`, `</size>`, `<te ...>`, `</te>`, `<SapTag=...>`, `</SapTag>`, `<ano=...>`, `</ano>`, `<word=...>`, `</word>`, `<i>`, `</i>`, `<b>`, `</b>`, `<s>`, `</s>`, `<alignmid/>`, `<texture=...>`) строго без изменений и в правильных парах!
- Сохраняй ВСЕ плейсхолдеры (`{0}`, `{1}`, ..., `{PlayerName}`, `{q_count}`, `{q_countMax}`, `{message}`, `{KeepOrigin}`, `{<ActionId=...>}`, `{击杀怪物数}`, `{怪物单日上限数}`) и переносы строк `\\n` строго без изменений!
- Сохраняй ВСЕ входные `{Male=...;Female=...}`, переводя и склоняя оба варианта точно по грамматике! Для реплик Скитальца (игрока) разрешается добавлять корректные `{Male=...;Female=...}` там, где по-русски иначе не согласуется род.
- Теги `{Cus:...}` оставляй ровно как пришли — скрипт локализует их автоматически."""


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


def normalize_yo(text: str) -> str:
    # Replace Russian yo outside <...> and {...} tags
    parts = re.split(r"(<[^>]+>|\{[^{}]+\})", text)
    for i in range(0, len(parts), 2):
        parts[i] = parts[i].replace("ё", "е").replace("Ё", "Е")
    return "".join(parts)


def needs_translation(text: str) -> bool:
    if not text or not text.strip():
        return False
    t = text.strip()
    if set(t) <= set("* -_.,!?:;/\\()[]{}0123456789%+#@"):
        return False
    if t in ("{KeepOrigin}", "test/", "test", "TBA_MATERIAL"):
        return False
    return bool(LAT.search(TAG_STRIP_RE.sub("", t)))


def infer_gender_map(en_all: dict[str, str]) -> tuple[dict[str, str], dict[int, tuple[str, str]]]:
    role_gender = {}
    role_name = {}
    for k, v in en_all.items():
        m = re.match(r"^FavorRoleInfo_(\d+)_Sex$", k)
        if m:
            role_gender[int(m.group(1))] = "F" if "female" in v.lower() else ("M" if "male" in v.lower() else "")
        m2 = re.match(r"^RoleInfo_(\d+)_Name$", k)
        if m2:
            role_name[int(m2.group(1))] = v.strip()

    name_gender = dict(KNOWN_GENDER)
    for rid, g in role_gender.items():
        nm = role_name.get(rid, "").lower()
        if nm and g:
            name_gender[nm] = g

    # Collect FavorWord ID -> (role_name, gender)
    favor_map = {}
    for fw in json.load(open(BD_ROOT / "favor" / "favorword.json", encoding="utf-8")):
        rid = fw.get("RoleId")
        rnm = role_name.get(rid, "")
        rg = role_gender.get(rid, "") or name_gender.get(rnm.lower(), "")
        for field in ("Title", "Content"):
            tid = fw.get(field)
            if tid:
                favor_map[tid] = (rnm, rg)

    # Also auto-infer from FateDice_Npc_Background_* and explicit Ms./Mr. titles in MultiText
    bg_texts = [v for k, v in en_all.items() if k.startswith("FateDice_Npc_Background_")]
    m_re = re.compile(r"\b(?:he|him|his|himself|guy|fella|gentleman|brother|father|son|uncle)\b", re.I)
    f_re = re.compile(r"\b(?:she|her|hers|herself|girl|woman|lady|sister|mother|daughter|aunt|mistress)\b", re.I)

    sp_tm = {
        int(r["Id"]): (r.get("Content") or "")
        for r in json.load(open(EN_ROOT / "speaker" / "Speaker.json", encoding="utf-8"))
    }
    speakers = {}
    for s in json.load(open(BD_ROOT / "speaker" / "speaker.json", encoding="utf-8")):
        sid = int(s["Id"])
        nm = (
            en_all.get(f"Speaker_{sid}_Name", "")
            or sp_tm.get(int(s.get("NameStringKey", -1)), "")
            or sp_tm.get(int(s.get("Name", -1)), "")
        ).strip()
        clean_nm = re.sub(r"\{message\}\s*", "", nm).strip()
        low = clean_nm.lower()
        g = name_gender.get(low, "")
        if not g and clean_nm:
            if re.search(r"\b(?:mr\.|sir|papa|old man|uncle|father|boy|brother|prince|king)\b", low):
                g = "M"
            elif re.search(r"\b(?:ms\.|mrs\.|miss|lady|mama|aunt|mother|girl|woman|sister|mistress|princess|queen)\b", low):
                g = "F"
        if not g and clean_nm and len(clean_nm) >= 4 and clean_nm.isalpha():
            mc = 0
            fc = 0
            pat_nm = re.compile(rf"\b{re.escape(clean_nm)}\b", re.I)
            for t in bg_texts:
                if pat_nm.search(t):
                    mc += len(m_re.findall(t))
                    fc += len(f_re.findall(t))
            if fc >= 2 and fc >= mc * 2:
                g = "F"
            elif mc >= 2 and mc >= fc * 2:
                g = "M"
        speakers[sid] = (nm, g)

    return favor_map, speakers


def format_speaker(who, speakers: dict[int, tuple[str, str]]) -> str:
    if who == "PLAYER_OPTION":
        return "Скиталец (игрок — пол выбирается, вариант ответа)"
    if isinstance(who, int):
        nm, g = speakers.get(who, ("", ""))
        low = nm.lower()
        if "{playername}" in low:
            return "Скиталец (игрок — пол выбирается)"
        if not nm:
            return f"Unknown (WhoId={who})"
        if g == "F":
            return f"{nm} (женщина)"
        if g == "M":
            return f"{nm} (мужчина)"
        if "actor no." in low:
            return f"{nm} (определи пол по названию scene и контексту диалога)"
        return f"{nm} (пол проверь по контексту сцены)"
    return str(who)


def collect_work_items():
    en_all = {}
    en_rows_by_id = {}
    for sub, fn in [
        ("multi_text", "MultiText.json"),
        ("multi_text_1sthalf", "MultiText.json"),
        ("multi_text_2ndhalf", "MultiText.json"),
        ("hot_patch", "HotPatchText.json"),
    ]:
        for r in json.load(open(EN_ROOT / sub / fn, encoding="utf-8")):
            rid = str(r["Id"])
            v = "" if r.get("Content") is None else str(r["Content"])
            en_all[rid] = v
            if sub == "multi_text" and (r.get("RedirectDbIndex") or 0) != 0:
                continue
            en_rows_by_id[rid] = v

    con = sqlite3.connect(RU_38_DIR / "lang_multi_text.db")
    ru38_mt = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM MultiText").fetchall()}
    con.close()
    con = sqlite3.connect(RU_38_DIR / "lang_hot_patch.db")
    ru38_hp = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM HotPatchText").fetchall()}
    con.close()

    # Exact new 4.0.8 IDs needing translation
    new_ids = {}
    for sub in ("multi_text", "multi_text_1sthalf", "multi_text_2ndhalf"):
        for r in json.load(open(EN_ROOT / sub / "MultiText.json", encoding="utf-8")):
            rid = str(r["Id"])
            v = "" if r.get("Content") is None else str(r["Content"])
            if sub == "multi_text" and (r.get("RedirectDbIndex") or 0) != 0:
                continue
            if not needs_translation(v):
                continue
            if sub == "multi_text" and rid in ru38_mt:
                rv = ru38_mt[rid].strip()
                if rv and not (set(rv) <= set("* ") and len(rv) >= 3):
                    continue
            new_ids[rid] = v
    for r in json.load(open(EN_ROOT / "hot_patch" / "HotPatchText.json", encoding="utf-8")):
        rid = str(r["Id"])
        v = "" if r.get("Content") is None else str(r["Content"])
        if rid not in ru38_hp and needs_translation(v):
            new_ids[rid] = v

    favor_map, speakers = infer_gender_map(en_all)

    # Scan flowstate.json in exact scene order
    scene_items = defaultdict(list)  # scene_key -> [(order, rid, speaker_label, text)]
    seen_flow_ids = set()
    states = json.load(open(BD_ROOT / "flowState" / "flowstate.json", encoding="utf-8"))

    def walk(acts, sk, counter):
        if not isinstance(acts, list):
            return
        for act in acts:
            if not isinstance(act, dict):
                continue
            p = act.get("Params") or {}
            talks = p.get("TalkItems")
            if isinstance(talks, list):
                for ti in talks:
                    tid = ti.get("TidTalk")
                    who = ti.get("WhoId")
                    if tid in new_ids and tid not in seen_flow_ids:
                        seen_flow_ids.add(tid)
                        counter[0] += 1
                        scene_items[sk].append((counter[0], tid, format_speaker(who, speakers), new_ids[tid]))
                    for opt in ti.get("Options") or []:
                        otid = opt.get("TidTalkOption")
                        if otid in new_ids and otid not in seen_flow_ids:
                            seen_flow_ids.add(otid)
                            counter[0] += 1
                            scene_items[sk].append((counter[0], otid, format_speaker("PLAYER_OPTION", speakers), new_ids[otid]))
                        walk(opt.get("Actions"), sk, counter)
            for k in ("Actions", "TrueActions", "FalseActions", "Branches"):
                sub = p.get(k)
                if isinstance(sub, list):
                    walk(sub, sk, counter)

    for st in states:
        raw = st.get("Actions")
        if not raw:
            continue
        try:
            acts = json.loads(raw) if isinstance(raw, str) else raw
        except Exception:
            continue
        walk(acts, st.get("StateKey", ""), [0])

    # FavorWord grouped by role
    favor_groups = defaultdict(list)
    seen_favor = set()
    for rid, txt in sorted(new_ids.items()):
        if rid in seen_flow_ids:
            continue
        if rid in favor_map:
            rnm, rg = favor_map[rid]
            glabel = "женщина" if rg == "F" else ("мужчина" if rg == "M" else "пол неизвестен")
            sp = f"{rnm} ({glabel}) — реплика персонажа в профиле"
            favor_groups[rnm or "Role"].append((rid, sp, txt))
            seen_favor.add(rid)

    # Everything else: deduplicate by (category, text) so UI buttons/stats don't repeat needlessly
    cat_map = {}  # (cat, text) -> [rid, ...]
    for rid, txt in sorted(new_ids.items()):
        if rid in seen_flow_ids or rid in seen_favor:
            continue
        pfx = rid.split("_")[0]
        if pfx in ("Skill", "SkillDescription", "ComboTeaching"):
            cat = "UI:Навык/описание умения"
        elif pfx in ("ItemInfo",):
            cat = "UI:Предмет"
        elif pfx in ("Speaker",):
            cat = "UI:Имя персонажа/NPC"
        elif pfx in ("LyricsText",):
            cat = "Песня (художественный перевод)"
        elif pfx in ("Quest", "LevelPlay", "MapMark", "Achievement"):
            cat = "UI:Задание/карта/достижение"
        elif pfx in ("Tutorial", "GuideTutorialPage", "GuideFocusNew"):
            cat = "UI:Обучение/подсказка"
        elif pfx in ("FateDice",):
            cat = "Мини-игра:Кости судьбы"
        elif pfx in ("MechaSync", "MechaColor"):
            cat = "UI:Мехакостюм"
        elif pfx in ("PrefabTextItem", "AccessPath", "ConfirmBox", "Text"):
            cat = "UI:Интерфейс"
        else:
            cat = f"Игра:{pfx}"
        cat_map.setdefault((cat, txt), []).append(rid)

    return new_ids, scene_items, favor_groups, cat_map


def validate_and_fix(src: str, tr: str, allow_extra_mf: bool) -> tuple[str, bool]:
    if not isinstance(tr, str):
        return "", False
    out = tr.strip()
    if not out:
        return "", False
    lead = src[: len(src) - len(src.lstrip(" "))]
    trail = src[len(src.rstrip(" ")) :]
    if lead or trail:
        out = lead + out + trail

    src_cus = CUS_RE.findall(src)
    tr_cus = CUS_RE.findall(out)
    if len(src_cus) != len(tr_cus):
        return out, False
    for sc, tc in zip(src_cus, tr_cus):
        out = out.replace(tc, localize_cus(sc), 1)

    if sorted(PH_EXACT_RE.findall(src)) != sorted(PH_EXACT_RE.findall(out)):
        return out, False
    if sorted(HTML_TAG_RE.findall(src)) != sorted(HTML_TAG_RE.findall(out)):
        return out, False

    src_mf = len(MALE_FEMALE_RE.findall(src))
    out_mf = len(MALE_FEMALE_RE.findall(out))
    if out_mf < src_mf:
        return out, False
    if not allow_extra_mf and out_mf != src_mf:
        # Allow adding Male/Female even in non-Rover only if well-formed? Check balance
        if out.count("{Male=") != out_mf:
            return out, False
    elif out.count("{Male=") != out_mf:
        return out, False

    out = normalize_yo(out)
    return out, True


def strip_fences(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = re.sub(r"^```(?:json)?\s*", "", t, flags=re.I)
        t = re.sub(r"\s*```$", "", t)
    if not t.startswith("{"):
        i = t.find("{")
        j = t.rfind("}")
        if i >= 0 and j > i:
            t = t[i : j + 1]
    return t


_tls = threading.local()
_quota_lock = threading.Lock()
_dead_keys: set[str] = set()
_key_pool: list[str] = []
_key_idx = 0


def next_key() -> str | None:
    global _key_idx
    with _quota_lock:
        alive = [k for k in _key_pool if k not in _dead_keys]
        if not alive:
            return None
        k = alive[_key_idx % len(alive)]
        _key_idx += 1
        return k


def mark_key_dead(k: str):
    with _quota_lock:
        _dead_keys.add(k)
        alive = len([x for x in _key_pool if x not in _dead_keys])
        print(f"  [KEY EXHAUSTED] remaining active keys={alive}", flush=True)


def all_keys_dead() -> bool:
    with _quota_lock:
        return len(_dead_keys) >= len(_key_pool) and bool(_key_pool)


def get_session() -> requests.Session:
    s = getattr(_tls, "session", None)
    if s is None:
        s = requests.Session()
        s.headers.update({"Content-Type": "application/json"})
        _tls.session = s
    return s


def call_llm(api_key: str, scene: str, lines: dict[str, dict], max_retries: int = 6) -> dict[str, str]:
    sess = get_session()
    user_obj = {"lines": lines}
    if scene:
        user_obj["scene"] = scene
    payload = {
        "model": MODEL,
        "temperature": 0.3,
        "enable_thinking": True,
        "reasoning_effort": "medium",
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": json.dumps(user_obj, ensure_ascii=False)},
        ],
    }
    for attempt in range(max_retries):
        cur_key = next_key() or api_key
        if all_keys_dead():
            raise RuntimeError("Quota exhausted")
        try:
            r = sess.post(
                API_URL,
                headers={"Authorization": f"Bearer {cur_key}", "Content-Type": "application/json"},
                json=payload,
                timeout=150,
            )
            if r.status_code == 200:
                data = r.json()
                ch = data["choices"][0]
                if ch.get("finish_reason") == "length":
                    raise RuntimeError("Truncated output (finish_reason=length)")
                content = ch["message"]["content"]
                parsed = json.loads(strip_fences(content))
                if isinstance(parsed, dict):
                    return parsed
                raise ValueError("Not a JSON dict")
            if r.status_code == 429:
                txt_low = r.text.lower()
                if any(k in txt_low for k in ("allowance", "quota", "used up", "exceeded your", "insufficient")):
                    mark_key_dead(cur_key)
                    if all_keys_dead():
                        raise RuntimeError("Quota exhausted")
                    continue
                wait = min(20.0, 2.5 * (2 ** min(attempt, 3)))
                time.sleep(wait)
                continue
            if r.status_code in (500, 502, 503, 504):
                wait = min(30.0, 2.5 * (2 ** attempt))
                time.sleep(wait)
                continue
            print(f"  [HTTP {r.status_code}] {r.text[:200]}", flush=True)
            time.sleep(2.0 * (attempt + 1))
        except json.JSONDecodeError:
            if attempt >= 1:
                raise
            time.sleep(1.0)
        except Exception as e:
            if attempt == max_retries - 1:
                print(f"  [ERR] scene={scene[:30]!r} sz={len(lines)}: {e}", flush=True)
                raise
            time.sleep(2.0 * (attempt + 1))
    raise RuntimeError("LLM failed after retries")


def process_batch(api_key: str, batch_tuple, depth: int = 0):
    kind, scene, items = batch_tuple
    # items: list of (key_id, speaker, text)
    lines = {str(i): {"speaker": sp, "text": txt} for i, (_, sp, txt) in enumerate(items)}
    try:
        resp = call_llm(api_key, scene, lines, max_retries=4 if depth == 0 else 2)
    except Exception:
        if len(items) > 1 and depth < 4:
            mid = len(items) // 2
            _, m1, f1 = process_batch(api_key, (kind, scene, items[:mid]), depth + 1)
            _, m2, f2 = process_batch(api_key, (kind, scene, items[mid:]), depth + 1)
            m1.update(m2)
            return kind, m1, f1 + f2
        return kind, {}, len(items)

    out_map = {}
    bad = []
    for i, (kid, sp, txt) in enumerate(items):
        raw_tr = resp.get(str(i))
        if raw_tr is None:
            bad.append((kid, sp, txt))
            continue
        allow_mf = "Скиталец" in sp
        cleaned, ok = validate_and_fix(txt, str(raw_tr), allow_mf)
        if ok:
            out_map[kid] = cleaned
        else:
            bad.append((kid, sp, txt))

    fail = 0
    if bad:
        if depth < 2 and len(bad) < len(items):
            _, retry_map, retry_fail = process_batch(api_key, (kind, scene, bad), depth + 1)
            out_map.update(retry_map)
            fail += retry_fail
        elif depth == 0 and len(bad) == len(items) and len(items) > 1:
            mid = len(items) // 2
            _, m1, f1 = process_batch(api_key, (kind, scene, items[:mid]), depth + 1)
            _, m2, f2 = process_batch(api_key, (kind, scene, items[mid:]), depth + 1)
            out_map.update(m1)
            out_map.update(m2)
            fail += f1 + f2
        else:
            fail += len(bad)

    return kind, out_map, fail


def chunk_items(items, max_items=12, max_chars=2200):
    chunks = []
    cur = []
    cur_len = 0
    for it in items:
        slen = len(it[2]) + len(it[1]) + 24
        if cur and (cur_len + slen > max_chars or len(cur) >= max_items):
            chunks.append(cur)
            cur = []
            cur_len = 0
        cur.append(it)
        cur_len += slen
    if cur:
        chunks.append(cur)
    return chunks


def main():
    dry = "--dry-run" in sys.argv
    new_ids, scene_items, favor_groups, cat_map = collect_work_items()

    by_id_cache = json.load(open(OUT_BY_ID, encoding="utf-8")) if OUT_BY_ID.exists() else {}
    by_cat_cache = json.load(open(OUT_BY_CAT, encoding="utf-8")) if OUT_BY_CAT.exists() else {}

    batches = []
    # 1. FlowState dialogue scenes grouped by quest prefix (strip trailing _<flowId>_<stateId>)
    # so consecutive short steps share quest context & cut total API calls roughly in half.
    flow_groups = defaultdict(list)
    for sk, lst in sorted(scene_items.items()):
        lst.sort(key=lambda x: x[0])
        m = re.match(r"^(.+)_(\d+)_(\d+)$", sk)
        if m:
            grp_key = m.group(1)
            f_num, st_num = int(m.group(2)), int(m.group(3))
        else:
            m2 = re.match(r"^(.+)_(\d+)$", sk)
            if m2:
                grp_key = m2.group(1)
                f_num, st_num = int(m2.group(2)), 0
            else:
                grp_key = sk
                f_num, st_num = 0, 0
        for ord_i, rid, sp, txt in lst:
            if rid not in by_id_cache:
                flow_groups[grp_key].append((f_num, st_num, ord_i, rid, sp, txt))

    flow_todo = 0
    for grp_key, lst in sorted(flow_groups.items()):
        lst.sort(key=lambda x: (x[0], x[1], x[2]))
        todo_lst = [(rid, sp, txt) for _, _, _, rid, sp, txt in lst]
        flow_todo += len(todo_lst)
        for ch in chunk_items(todo_lst, max_items=14, max_chars=2600):
            batches.append(("id", grp_key, ch))

    # 2. FavorWord grouped by role
    fav_todo = 0
    for rnm, lst in sorted(favor_groups.items()):
        todo_lst = [(rid, sp, txt) for rid, sp, txt in lst if rid not in by_id_cache]
        if not todo_lst:
            continue
        fav_todo += len(todo_lst)
        for ch in chunk_items(todo_lst, max_items=12, max_chars=2200):
            batches.append(("id", f"FavorWord:{rnm}", ch))

    # 3. Remaining UI / Quest / Item / Skill / Lyrics grouped by category (deduplicated)
    by_cat_groups = defaultdict(list)
    cat_todo = 0
    for (cat, txt), rids in sorted(cat_map.items()):
        ckey = f"{cat}\t{txt}"
        if ckey in by_cat_cache:
            continue
        cat_todo += 1
        by_cat_groups[cat].append((ckey, cat, txt))
    for cat, lst in sorted(by_cat_groups.items()):
        for ch in chunk_items(lst, max_items=16, max_chars=2600):
            batches.append(("cat", cat, ch))

    print(
        f"New 4.0.8 IDs={len(new_ids):,} | "
        f"flow_todo={flow_todo:,} | favor_todo={fav_todo:,} | cat_todo={cat_todo:,} | "
        f"batches={len(batches):,} | cached_id={len(by_id_cache):,} | cached_cat={len(by_cat_cache):,}",
        flush=True,
    )

    if dry:
        print("\n=== Sample 5 dialogue batches ===")
        for b in [x for x in batches if x[0] == "id"][:5]:
            print(f"Scene: {b[1]} ({len(b[2])} lines)")
            for rid, sp, txt in b[2][:3]:
                print(f"  [{rid}] {sp}: {txt[:90]!r}")
        return

    raw_keys = os.environ.get("TH_KEYS") or os.environ.get("TH_KEY") or ""
    keys = [k.strip() for k in raw_keys.split(",") if k.strip()]
    if not keys:
        raise RuntimeError("TH_KEYS / TH_KEY env variable is not set")
    _key_pool.clear()
    _key_pool.extend(keys)
    _dead_keys.clear()
    api_key = keys[0]

    def save_caches():
        t1 = str(OUT_BY_ID) + ".tmp"
        with open(t1, "w", encoding="utf-8") as f:
            json.dump(by_id_cache, f, ensure_ascii=False)
        os.replace(t1, OUT_BY_ID)
        t2 = str(OUT_BY_CAT) + ".tmp"
        with open(t2, "w", encoding="utf-8") as f:
            json.dump(by_cat_cache, f, ensure_ascii=False)
        os.replace(t2, OUT_BY_CAT)

    workers = int(os.environ.get("MAX_WORKERS", "16"))
    print(f"Running {len(batches):,} batches with {MODEL} (thinking=medium, workers={workers}, keys={len(keys)})...", flush=True)
    t0 = time.time()
    done_b = 0
    done_ok = 0
    done_fail = 0

    with cf.ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(process_batch, api_key, b) for b in batches]
        for fut in cf.as_completed(futs):
            if all_keys_dead():
                save_caches()
                for pending in futs:
                    pending.cancel()
                print(
                    f"STOPPED (all keys exhausted). Saved id_cache={len(by_id_cache):,}, cat_cache={len(by_cat_cache):,}",
                    flush=True,
                )
                return
            kind, out_map, fail = fut.result()
            if kind == "id":
                by_id_cache.update(out_map)
            else:
                by_cat_cache.update(out_map)
            done_ok += len(out_map)
            done_fail += fail
            done_b += 1
            if done_b % 15 == 0 or done_b == len(batches):
                el = time.time() - t0
                rate = done_b / el if el > 0 else 0
                eta = (len(batches) - done_b) / rate if rate > 0 else 0
                print(
                    f"  [{done_b:>4}/{len(batches)}] ok={done_ok:,} fail={done_fail:,} "
                    f"id_cache={len(by_id_cache):,} cat_cache={len(by_cat_cache):,} "
                    f"({el:.1f}s, {rate:.2f} batch/s, ETA {eta:.0f}s)",
                    flush=True,
                )
                save_caches()

    print(f"DONE in {time.time() - t0:.1f}s! ok={done_ok:,}, fail={done_fail:,}", flush=True)


if __name__ == "__main__":
    main()
