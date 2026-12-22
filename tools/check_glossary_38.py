import sqlite3, os, re

db_dir = r"c:\rusif\extracted\Client\Content\Aki\ConfigDB\en"
# Check how 3.8.0 RU spells key terms and character names!
con_sp = sqlite3.connect(os.path.join(db_dir, "lang_speaker.db"))
sp = {str(k): str(v) for k, v in con_sp.execute("SELECT Id, Content FROM Speaker").fetchall()}
con_sp.close()

con_mt = sqlite3.connect(os.path.join(db_dir, "lang_multi_text.db"))
print("=== Sample 3.8.0 RU terminology ===")
for kw in ["Кальчаро", "Калькаро", "Ровер", "Эхо", "Резонатор", "Тасет", "Дискорд", "Беззвуч", "Астрит", "Освобожден", "Форте"]:
    cnt = con_mt.execute("SELECT COUNT(*) FROM MultiText WHERE Content LIKE ?", (f"%{kw}%",)).fetchone()[0]
    print(f"  {kw:<14}: {cnt:>6,}")

# Also check Speaker names (compare against 4.0.8 EN Speaker.json!)
import json
en_sp = json.load(open(r"c:\rusif\work\arikatsu\Textmaps\en\speaker\Speaker.json", encoding="utf-8"))
print("\n=== EN vs 3.8.0 RU Speaker names ===")
for r in en_sp:
    k = str(r["Id"])
    ev = str(r.get("Content") or "").strip()
    if ev and k in sp:
        print(f"  {ev:<22} -> {sp[k]}")
con_mt.close()
