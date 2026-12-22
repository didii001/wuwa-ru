import json
import os
import shutil
import sqlite3
import sys

EN_ROOT = r"c:\rusif\work\arikatsu\Textmaps\en"
RU_38_DIR = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"
CACHE_PATH = r"c:\rusif\work\tr_cache.json"
BY_ID_PATH = r"c:\rusif\work\tr_cache_40_by_id.json"
BY_CAT_PATH = r"c:\rusif\work\tr_cache_40_by_cat.json"
OUT_DIR = r"c:\rusif\work\built_dbs_4.0\Client\Content\Aki\ConfigDB\en"

TEXT_OVERRIDES = {
    "Text_ClickEnterGame_Text": "github.com/didii001/wuwa-ru",
    "Text_LogUploadConfirm_Text": (
        "Загрузите лог, чтобы помочь нам найти проблему.\n"
        "(ВНИМАНИЕ: Отключите русификатор и удалите все старые логи во избежание бана.\n"
        "Логи можно найти здесь: Wuthering Waves Game\\Client\\Saved\\Logs)"
    ),
}


def cat_for_id(rid: str) -> str:
    pfx = rid.split("_")[0]
    if pfx in ("Skill", "SkillDescription", "ComboTeaching"):
        return "UI:Навык/описание умения"
    if pfx in ("ItemInfo",):
        return "UI:Предмет"
    if pfx in ("Speaker",):
        return "UI:Имя персонажа/NPC"
    if pfx in ("LyricsText",):
        return "Песня (художественный перевод)"
    if pfx in ("Quest", "LevelPlay", "MapMark", "Achievement"):
        return "UI:Задание/карта/достижение"
    if pfx in ("Tutorial", "GuideTutorialPage", "GuideFocusNew"):
        return "UI:Обучение/подсказка"
    if pfx in ("FateDice",):
        return "Мини-игра:Кости судьбы"
    if pfx in ("MechaSync", "MechaColor"):
        return "UI:Мехакостюм"
    if pfx in ("PrefabTextItem", "AccessPath", "ConfirmBox", "Text"):
        return "UI:Интерфейс"
    return f"Игра:{pfx}"


def lookup_tr(rid: str, ev: str, by_id: dict, by_cat: dict, cache: dict):
    if rid in by_id and by_id[rid].strip():
        return by_id[rid]
    ckey = f"{cat_for_id(rid)}\t{ev}"
    if ckey in by_cat and by_cat[ckey].strip():
        return by_cat[ckey]
    if ev in cache and cache[ev].strip():
        return cache[ev]
    return None

# The 13 DBs from 3.8.0 RU (we copy untouched ones directly and update multi_text + hot_patch)
COPY_AS_IS = [
    "lang_error_code.db",
    "lang_generic_tips.db",
    "lang_handbook.db",
    "lang_infodisplay.db",
    "lang_item.db",
    "lang_map_mark.db",
    "lang_menu.db",
    "lang_phantom.db",
    "lang_skill.db",
    "lang_speaker.db",
    "lang_subtitle_text.db",
]


def verify_db(path: str):
    con = sqlite3.connect(path)
    res = con.execute("PRAGMA integrity_check;").fetchall()
    con.close()
    if res != [("ok",)]:
        raise RuntimeError(f"Integrity check failed for {path}: {res}")


def main():
    if os.path.exists(OUT_DIR):
        shutil.rmtree(OUT_DIR)
    os.makedirs(OUT_DIR, exist_ok=True)

    cache = json.load(open(CACHE_PATH, "r", encoding="utf-8"))
    by_id = json.load(open(BY_ID_PATH, "r", encoding="utf-8")) if os.path.exists(BY_ID_PATH) else {}
    by_cat = json.load(open(BY_CAT_PATH, "r", encoding="utf-8")) if os.path.exists(BY_CAT_PATH) else {}
    print(f"Loaded caches: by_id={len(by_id):,}, by_cat={len(by_cat):,}, fallback={len(cache):,}")

    # 1. Copy the 11 unchanged DBs directly (already 100% key-covered vs 4.0.8)
    for name in COPY_AS_IS:
        src = os.path.join(RU_38_DIR, name)
        dst = os.path.join(OUT_DIR, name)
        shutil.copy2(src, dst)
        verify_db(dst)
        print(f"  [COPY] {name} ({os.path.getsize(dst):,} B)")

    # 2. Build lang_hot_patch.db (reuse 3.8.0 RU + add new 4.0.8 keys)
    hp_src = os.path.join(RU_38_DIR, "lang_hot_patch.db")
    con = sqlite3.connect(hp_src)
    ru38_hp = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM HotPatchText").fetchall()}
    con.close()

    en_hp = json.load(open(os.path.join(EN_ROOT, "hot_patch", "HotPatchText.json"), "r", encoding="utf-8"))
    hp_out = os.path.join(OUT_DIR, "lang_hot_patch.db")
    con = sqlite3.connect(hp_out)
    con.execute("PRAGMA journal_mode = MEMORY;")
    con.execute("PRAGMA synchronous = OFF;")
    con.execute("PRAGMA page_size = 4096;")
    con.execute("CREATE TABLE `HotPatchText` (`Id` TEXT UNIQUE PRIMARY KEY NOT NULL, `Content` TEXT);")
    hp_rows = []
    hp_new = 0
    for r in en_hp:
        k = str(r["Id"])
        ev = "" if r.get("Content") is None else str(r["Content"])
        if k in ru38_hp and ru38_hp[k].strip():
            rv = ru38_hp[k]
        else:
            tr = lookup_tr(k, ev, by_id, by_cat, cache)
            if tr is not None:
                rv = tr
                hp_new += 1
            else:
                rv = ev
                if ev.strip():
                    hp_new += 1
        hp_rows.append((k, rv))
    # Preserve any 3.8.0 keys not in 4.0.8? No harm adding them if missing
    en_hp_ids = {k for k, _ in hp_rows}
    for k, rv in ru38_hp.items():
        if k not in en_hp_ids:
            hp_rows.append((k, rv))
    con.executemany("INSERT OR REPLACE INTO `HotPatchText` (`Id`, `Content`) VALUES (?, ?)", hp_rows)
    con.commit()
    con.execute("VACUUM;")
    con.close()
    verify_db(hp_out)
    print(f"  [BUILD] lang_hot_patch.db: {len(hp_rows):,} rows ({hp_new} added/updated), {os.path.getsize(hp_out):,} B")

    # 3. Build lang_multi_text.db (with RedirectDbIndex!)
    mt_src = os.path.join(RU_38_DIR, "lang_multi_text.db")
    con = sqlite3.connect(mt_src)
    ru38_mt = {str(k): ("" if v is None else str(v)) for k, v in con.execute("SELECT Id, Content FROM MultiText").fetchall()}
    con.close()

    en_mt = json.load(open(os.path.join(EN_ROOT, "multi_text", "MultiText.json"), "r", encoding="utf-8"))
    mt_out = os.path.join(OUT_DIR, "lang_multi_text.db")
    con = sqlite3.connect(mt_out)
    con.execute("PRAGMA journal_mode = MEMORY;")
    con.execute("PRAGMA synchronous = OFF;")
    con.execute("PRAGMA page_size = 4096;")
    con.execute("CREATE TABLE `MultiText` (`Id` TEXT UNIQUE PRIMARY KEY NOT NULL, `Content` TEXT, `RedirectDbIndex` INT);")

    mt_rows = []
    reused = 0
    translated = 0
    fallback_en = 0
    redirected = 0
    en_mt_ids = set()

    for r in en_mt:
        k = str(r["Id"])
        en_mt_ids.add(k)
        ev = "" if r.get("Content") is None else str(r["Content"])
        redir = int(r.get("RedirectDbIndex") or 0)
        if redir != 0:
            # Must keep exact RedirectDbIndex so game loads from _1sthalf/_2ndhalf
            mt_rows.append((k, ev, redir))
            redirected += 1
            continue

        if k in ru38_mt:
            rv = ru38_mt[k]
            rv_s = rv.strip()
            # Replace empty/**** rows in 3.8.0 if we have a real translation
            tr = lookup_tr(k, ev, by_id, by_cat, cache)
            if (not rv_s or (set(rv_s) <= set("* ") and len(rv_s) >= 3)) and tr is not None:
                mt_rows.append((k, tr, 0))
                translated += 1
            else:
                mt_rows.append((k, rv, 0))
                reused += 1
        else:
            tr = lookup_tr(k, ev, by_id, by_cat, cache)
            if tr is not None:
                mt_rows.append((k, tr, 0))
                translated += 1
            else:
                mt_rows.append((k, ev, 0))
                if ev.strip():
                    fallback_en += 1

    # Also keep any legacy 3.8.0 keys that aren't in 4.0.8 just in case (optional — keeping them won't hurt)
    kept_legacy = 0
    for k, rv in ru38_mt.items():
        if k not in en_mt_ids:
            mt_rows.append((k, rv, 0))
            kept_legacy += 1

    con.executemany(
        "INSERT OR REPLACE INTO `MultiText` (`Id`, `Content`, `RedirectDbIndex`) VALUES (?, ?, ?)",
        mt_rows,
    )
    for oid, otext in TEXT_OVERRIDES.items():
        con.execute(
            "UPDATE `MultiText` SET `Content` = ? WHERE `Id` = ?",
            (otext, oid),
        )
    con.commit()
    con.execute("VACUUM;")
    con.close()
    verify_db(mt_out)
    print(
        f"  [BUILD] lang_multi_text.db: {len(mt_rows):,} rows "
        f"(reused={reused:,}, translated={translated:,}, redirected={redirected:,}, "
        f"fallback_raw={fallback_en:,}, kept_legacy={kept_legacy:,}), {os.path.getsize(mt_out):,} B"
    )

    # 4. Build lang_multi_text_1sthalf.db and lang_multi_text_2ndhalf.db
    for sub, db_name in [
        ("multi_text_1sthalf", "lang_multi_text_1sthalf.db"),
        ("multi_text_2ndhalf", "lang_multi_text_2ndhalf.db"),
    ]:
        data = json.load(open(os.path.join(EN_ROOT, sub, "MultiText.json"), "r", encoding="utf-8"))
        out_path = os.path.join(OUT_DIR, db_name)
        con = sqlite3.connect(out_path)
        con.execute("PRAGMA journal_mode = MEMORY;")
        con.execute("PRAGMA synchronous = OFF;")
        con.execute("PRAGMA page_size = 4096;")
        con.execute("CREATE TABLE `MultiText` (`Id` TEXT UNIQUE PRIMARY KEY NOT NULL, `Content` TEXT);")
        rows = []
        tr_cnt = 0
        for r in data:
            k = str(r["Id"])
            ev = "" if r.get("Content") is None else str(r["Content"])
            tr = lookup_tr(k, ev, by_id, by_cat, cache)
            if tr is not None:
                rows.append((k, tr))
                tr_cnt += 1
            else:
                rows.append((k, ev))
        con.executemany("INSERT OR REPLACE INTO `MultiText` (`Id`, `Content`) VALUES (?, ?)", rows)
        con.commit()
        con.execute("VACUUM;")
        con.close()
        verify_db(out_path)
        print(f"  [BUILD] {db_name}: {len(rows):,} rows (translated={tr_cnt:,}), {os.path.getsize(out_path):,} B")

    print("\nALL 15 DBs BUILT AND PASSED PRAGMA integrity_check!")


if __name__ == "__main__":
    main()
