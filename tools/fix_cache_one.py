import json, re
p = r"c:\rusif\work\tr_cache.json"
c = json.load(open(p, encoding="utf-8"))
k = (
    "Control a Bud to <color=#ffd12f>assimilate</color> the Stray Bud Bioform's "
    "<color=#ffd12f>Frequency Noise Nodes</color>. Fire Resonance Waves to turn the "
    "Bioform's consciousness from red to gold. Once all Nodes are assimilated, the "
    "Stray Bud Bioform will return to Mama Kubella."
)
assert k in c, "key not found"
c[k] = (
    "Управляйте Бутоном, чтобы <color=#ffd12f>ассимилировать</color> "
    "<color=#ffd12f>узлы частотного шума</color> биоформы Бродячего Бутона. "
    "Выпускайте волны Резонанса, чтобы окрасить сознание биоформы из красного в золотой. "
    "Как только все узлы будут ассимилированы, биоформа Бродячего Бутона вернётся к Маме Кубелле."
)
# Also catch subtle 'благодаря {Male=его;Female=её}' -> 'благодаря {Male=нему;Female=ней}'
fixed_prep = 0
for kk, vv in list(c.items()):
    if "благодаря {Male=его;Female=её}" in vv:
        c[kk] = vv.replace("благодаря {Male=его;Female=её}", "благодаря {Male=нему;Female=ней}")
        fixed_prep += 1
print(f"Fixed 1 marker leak + {fixed_prep} preposition cases.")
with open(p, "w", encoding="utf-8") as f:
    json.dump(c, f, ensure_ascii=False)
