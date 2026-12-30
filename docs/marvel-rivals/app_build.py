#!/usr/bin/env python3
"""Baut die private Artifact-Version des Rivals Coach, optional mit Heldenbildern.

Die Heldenbilder gehören Marvel/NetEase. Deshalb stehen sie NICHT im öffentlichen Repo.
Dieses Skript holt sie bei Bedarf aus dem Marvel-Rivals-Wiki (wiki.gg) und setzt sie nur in die
Artifact-Datei ein. Ohne Bilder zeigt die App Initialen mit Rollenring.

  python3 app_build.py icons      # lädt die Heldenbilder nach hero_img.json (braucht Pillow)
  python3 app_build.py friends-split  # Freundesversion als mehrere Dateien (artifact/friends-split/)
  python3 app_build.py art        # lädt die grossen Heldenbilder (Oberkörper) nach hero_art.json (braucht Pillow)
  python3 app_build.py own "Jubilee" bild.png  # eigenes, freigestelltes Bild für einen Helden (geht vor Wiki-Bildern, braucht Pillow)
  python3 app_build.py artifact   # schreibt artifact/rivals-coach.html (mit Bildern und deinen privaten Werten)
  python3 app_build.py friends    # schreibt artifact/rivals-coach-friends.html (ohne Bilder, ohne private Werte)
  python3 app_build.py file       # schreibt artifact/rivals-coach-fuer-freunde.html: eigenständige Datei zum Weitergeben
                                  # (vollständige Seite, ohne Bilder, ohne private Werte, läuft direkt im Browser)

Die Ausgabedateien sind per .gitignore vom Repo ausgeschlossen. Private Werte (dein Artifact-Link, deine
Sync-Sitzung) stehen in private.json, die ebenfalls nicht ins Repo kommt:
  {"ONLINE_URL": "https://claude.ai/artifact/…", "SYNC_HELPER": "session_…"}
"""
import base64
import io
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

HERE = Path(__file__).resolve().parent
APP = HERE / "app" / "index.html"
IMG = HERE / "hero_img.json"
ART = HERE / "hero_art.json"
POSE = HERE / "hero_pose.json"
OWN = HERE / "hero_own.json"   # eigene Bilder der Nutzerin: {"Held": {"pose": …, "img": …}}; kommt nie ins Repo
PRIVATE = HERE / "private.json"
OUT = HERE / "artifact" / "rivals-coach.html"
OUT_FRIENDS = HERE / "artifact" / "rivals-coach-friends.html"
OUT_FILE = HERE / "artifact" / "rivals-coach-fuer-freunde.html"
OUT_SPLIT = HERE / "artifact" / "friends-split"
API = "https://marvelrivals.wiki.gg/api.php"
UA = {"User-Agent": "RivalsCoach/1.0 (persönliche Trainings-App; github.com/Jumagirl/bildung6)"}
ALT_ART = {"Angela": "Angela full body artwork.png", "Blade": "Blade full body artwork.png", "Jeff the Land Shark": "Jeff The Landshark Full Body Artwork.png"}
# Wiki-Dateinamen, die vom Muster „<Name> Icon.png“ abweichen
ALT = {"Cyclops": "Cyclops.png", "Black Cat": "Black Cat.png", "Devil Dinosaur": "Devil Dinosaur.png", "Jeff the Land Shark": "Jeff The Landshark Icon.png"}


def api(**kw):
    kw["format"] = "json"
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(kw), headers=UA)
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def hero_names():
    s = APP.read_text(encoding="utf-8")
    a = s.index("const DEFAULT_HEROES")
    b = s.index("];", a)
    names = [re.sub(r" \(.*\)", "", n) for n in re.findall(r'\{ name: "([^"]+)"', s[a:b])]
    return list(dict.fromkeys(names))


def icons():
    from PIL import Image
    names = hero_names()
    files = {n: ALT.get(n, f"{n} Icon.png") for n in names}
    out, missing = {}, []
    items = list(files.items())
    for i in range(0, len(items), 20):
        chunk = items[i:i + 20]
        d = api(action="query", titles="|".join("File:" + f for _, f in chunk), prop="imageinfo", iiprop="url")
        info = {p["title"]: (p.get("imageinfo") or [None])[0] for p in d["query"]["pages"].values()}
        for name, f in chunk:
            ii = info.get("File:" + f)
            if not ii:
                missing.append(name)
                continue
            data = urllib.request.urlopen(urllib.request.Request(ii["url"], headers=UA), timeout=30).read()
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            w, h = im.size
            m = min(w, h)
            im = im.crop(((w - m) // 2, (h - m) // 2, (w - m) // 2 + m, (h - m) // 2 + m)).resize((80, 80), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "WEBP", quality=82, method=6)
            out[name] = "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
            time.sleep(0.25)
    IMG.write_text(json.dumps(out), encoding="utf-8")
    print(f"{len(out)} Bilder gespeichert, ohne Bild: {', '.join(missing) or '–'}")


def art():
    """Grosse Heldenbilder für Karten wie bei Rivals Vision: «<Name> Full Body Artwork.png» aus dem Wiki,
    freigestellt, auf den Oberkörper zugeschnitten, 600 px hoch (scharf auf Handys mit doppelter Pixeldichte), WebP mit Transparenz. Nur für die eigene Version."""
    from PIL import Image
    names = hero_names()
    out, missing = {}, []
    for i in range(0, len(names), 20):
        chunk = names[i:i + 20]
        fn = {n: ALT_ART.get(n, f"{n} Full Body Artwork.png") for n in chunk}
        d = api(action="query", titles="|".join("File:" + fn[n] for n in chunk), prop="imageinfo", iiprop="url")
        norm = {x["to"]: x["from"] for x in d["query"].get("normalized", [])}
        info = {norm.get(p["title"], p["title"]): (p.get("imageinfo") or [None])[0] for p in d["query"]["pages"].values()}
        for name in chunk:
            ii = info.get("File:" + fn[name])
            if not ii:
                missing.append(name)
                continue
            data = urllib.request.urlopen(urllib.request.Request(ii["url"], headers=UA), timeout=60).read()
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            l, t, r, b = im.getbbox() or (0, 0, *im.size)
            h = b - t
            # Oberkörper: obere 58 % der Figur, in der Breite um die Mitte der Figur, Seitenverhältnis 4:5
            ch = int(h * 0.58)
            cw = int(ch * 0.8)
            # Mitte am Kopf ausrichten: Schwerpunkt der deckenden Pixel im oberen Fünftel der Figur
            # (Umhänge, Flügel und Waffen verschieben sonst die Mitte der ganzen Figur)
            band = im.crop((l, t, r, t + max(1, h // 5))).getchannel("A").point(lambda v: 255 if v > 128 else 0)
            cols = [sum(1 for y in range(0, band.size[1], 2) if band.getpixel((x, y))) for x in range(0, band.size[0], 2)]
            tot = sum(cols) or 1
            cx = l + int(sum(i * 2 * c for i, c in enumerate(cols)) / tot)
            x0 = max(0, min(im.size[0] - cw, cx - cw // 2))
            im = im.crop((x0, t, x0 + cw, t + ch)).resize((480, 600), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "WEBP", quality=74, method=6)
            out[name] = "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
            time.sleep(0.4)
    ART.write_text(json.dumps(out), encoding="utf-8")
    print(f"{len(out)} grosse Bilder gespeichert ({ART.stat().st_size // 1024} KB), ohne Bild: {', '.join(missing) or '–'}")


def pose():
    """Posen-Bilder («<Name> Prestige Artwork.png», offizielle Bilder aus dem Wiki) für Startseite und Kacheln, nur für die eigene Version.
    Freigestellt, auf die Figur zugeschnitten, höchstens 600 × 750 (schärfer am Handy, Wunsch der Nutzerin 30.12.2026), WebP mit Transparenz."""
    from PIL import Image
    names = hero_names()
    out, missing = {}, []
    for i in range(0, len(names), 20):
        chunk = names[i:i + 20]
        d = api(action="query", titles="|".join(f"File:{n} Prestige Artwork.png" for n in chunk), prop="imageinfo", iiprop="url")
        norm = {x["to"]: x["from"] for x in d["query"].get("normalized", [])}
        info = {norm.get(p["title"], p["title"]): (p.get("imageinfo") or [None])[0] for p in d["query"]["pages"].values()}
        for name in chunk:
            ii = info.get(f"File:{name} Prestige Artwork.png")
            if not ii:
                missing.append(name)
                continue
            data = urllib.request.urlopen(urllib.request.Request(ii["url"], headers=UA), timeout=60).read()
            im = Image.open(io.BytesIO(data)).convert("RGBA")
            bb = im.getchannel("A").point(lambda v: 255 if v > 24 else 0).getbbox()
            if bb:
                im = im.crop(bb)
            im.thumbnail((600, 750), Image.LANCZOS)
            buf = io.BytesIO()
            im.save(buf, "WEBP", quality=82, method=6)
            out[name] = "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
            time.sleep(0.4)
    POSE.write_text(json.dumps(out), encoding="utf-8")
    print(f"{len(out)} Posen-Bilder gespeichert ({POSE.stat().st_size // 1024} KB), ohne Bild: {', '.join(missing) or '–'}")


def own(name, path, face=None):
    """Eigenes Bild der Nutzerin für einen Helden. Freigestelltes PNG, wird auf die Figur zugeschnitten.
    face = "x0,y0,x1,y1" im Originalbild für das kleine Heldenbild; sonst das obere Quadrat der Figur."""
    from PIL import Image
    im = Image.open(path).convert("RGBA")
    im.putalpha(im.getchannel("A").point(lambda v: 0 if v < 14 else v))
    bb = im.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
    if face:
        ico = im.crop(tuple(int(v) for v in face.split(",")))
    else:
        m = (bb[2] - bb[0]) // 2
        cx = (bb[0] + bb[2]) // 2
        ico = im.crop((cx - m // 2, bb[1], cx - m // 2 + m, bb[1] + m))
    fig = im.crop((max(0, bb[0] - 6), max(0, bb[1] - 8), min(im.size[0], bb[2] + 6), bb[3]))

    def uri(i):
        buf = io.BytesIO()
        i.save(buf, "WEBP", quality=90, method=6)
        return "data:image/webp;base64," + base64.b64encode(buf.getvalue()).decode()
    data = json.loads(OWN.read_text(encoding="utf-8")) if OWN.exists() else {}
    data[name] = {"pose": uri(fig), "img": uri(ico.resize((80, 80), Image.LANCZOS))}
    OWN.write_text(json.dumps(data), encoding="utf-8")
    print(f"Eigenes Bild für {name} gespeichert: {fig.size}. Gesicht in HERO_FOCUS (app/index.html) prüfen.")


def strip_wrapper(s):
    a = s.index("<title>")
    b = s.rindex("</script>") + len("</script>")
    return s[a:b]


def artifact(friends=False, standalone=False):
    s = APP.read_text(encoding="utf-8")
    if IMG.exists():
        imgs = json.loads(IMG.read_text(encoding="utf-8"))
        eigene = json.loads(OWN.read_text(encoding="utf-8")) if OWN.exists() and not friends else {}   # nur in der eigenen Version
        imgs.update({n: v["img"] for n, v in eigene.items()})
        a, b = s.index("/* HERO-IMG:BEGIN */"), s.index("/* HERO-IMG:END */")
        s = s[:a] + "/* HERO-IMG:BEGIN */\nconst HERO_IMG = " + json.dumps(imgs, separators=(",", ":")) + ";\n" + s[b:]
        print(f"{len(imgs)} Heldenbilder eingesetzt")
        if ART.exists():
            arts = json.loads(ART.read_text(encoding="utf-8"))
            a, b = s.index("/* HERO-ART:BEGIN */"), s.index("/* HERO-ART:END */")
            s = s[:a] + "/* HERO-ART:BEGIN */\nconst HERO_ART = " + json.dumps(arts, separators=(",", ":")) + ";\n" + s[b:]
        if POSE.exists() and "/* HERO-POSE:BEGIN */" in s:
            poses = json.loads(POSE.read_text(encoding="utf-8"))
            poses.update({n: v["pose"] for n, v in eigene.items()})
            a, b = s.index("/* HERO-POSE:BEGIN */"), s.index("/* HERO-POSE:END */")
            s = s[:a] + "/* HERO-POSE:BEGIN */\nconst HERO_POSE = " + json.dumps(poses, separators=(",", ":")) + ";\n" + s[b:]
            print(f"{len(arts)} grosse Heldenbilder eingesetzt")
    else:
        print("Ohne Heldenbilder (erst `icons` ausführen)")
    if not friends and PRIVATE.exists():
        for key, value in json.loads(PRIVATE.read_text(encoding="utf-8")).items():
            old = f'const {key} = ""; /* PRIVATE:{key} */'
            if old not in s:
                print(f"Platzhalter für {key} fehlt")
                continue
            s = s.replace(old, f"const {key} = {json.dumps(value)};")
        print("Private Werte eingesetzt")
    elif not friends:
        print("Keine private.json: Online-Link und Sync-Helfer bleiben leer")
    stamp = datetime.now(ZoneInfo("Europe/Zurich")).strftime("%d.%m.%Y, %H:%M")
    s = s.replace('const BUILD_STAMP = ""; /* BUILD:STAMP */', f'const BUILD_STAMP = "{stamp}";')
    print(f"Versionsstempel: {stamp}")
    out = OUT_FILE if standalone else OUT_FRIENDS if friends else OUT
    out.parent.mkdir(exist_ok=True)
    out.write_text(s if standalone else strip_wrapper(s), encoding="utf-8")
    print(f"{out} geschrieben ({out.stat().st_size // 1024} KB)")


SKELETON = ('<!doctype html><html><head><meta charset=utf8><meta name=viewport content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<style>:root{color-scheme:light;box-sizing:border-box;padding-top:env(safe-area-inset-top,0px);padding-bottom:env(safe-area-inset-bottom,0px)}'
            'html{scroll-padding-top:env(safe-area-inset-top,0px)}body{margin:0;padding:0;font:14px -apple-system,BlinkMacSystemFont,sans-serif;background:#fff;color:#000}'
            'img{max-width:100%}[hidden]:not([hidden=until-found i]){display:none!important}</style></head><body>\n')
DATA_BLOCKS = ["MAPINFO", "SYS", "TU", "PROF", "TOPB", "META"]


def split_friends():
    """Freundesversion in mehrere Dateien: Bilder als WebP-Dateien, Datenblöcke in data.js, Code in app.js.
    Grund: Die Prüfung für Leute ausserhalb der Organisation scheiterte an der einen grossen Datei (Version 55 und 56).
    Top-level-const in klassischen Skripten gelten für alle Skripte der Seite; data.js lädt vor app.js."""
    import shutil
    artifact(friends=True)
    s = OUT_FRIENDS.read_text(encoding="utf-8")
    if OUT_SPLIT.exists():
        shutil.rmtree(OUT_SPLIT)
    (OUT_SPLIT / "img").mkdir(parents=True)
    (OUT_SPLIT / "art").mkdir()
    slug = lambda n: re.sub(r"[^a-z0-9]+", "-", n.lower()).strip("-")
    (OUT_SPLIT / "pose").mkdir()
    for marker, var, folder in (("HERO-IMG", "HERO_IMG", "img"), ("HERO-ART", "HERO_ART", "art"), ("HERO-POSE", "HERO_POSE", "pose")):
        a, b = s.index(f"/* {marker}:BEGIN */"), s.index(f"/* {marker}:END */")
        body = s[a:b]
        data = json.loads(body[body.index("=") + 1:].strip().rstrip(";"))
        paths = {}
        for name, uri in data.items():
            head, b64 = uri.split(",", 1)
            ext = "webp" if "webp" in head else "png"
            f = f"{folder}/{slug(name)}.{ext}"
            (OUT_SPLIT / f).write_bytes(base64.b64decode(b64))
            paths[name] = f
        s = s[:a] + f"/* {marker}:BEGIN */\nconst {var} = " + json.dumps(paths, ensure_ascii=False, separators=(",", ":")) + ";\n" + s[b:]
    m = re.search(r'<script>\n"use strict";\n(.*)</script>\s*$', s, re.S)
    if not m:
        raise SystemExit("Hauptskript nicht gefunden")
    code = m.group(1)
    data_js = []
    for name in DATA_BLOCKS:
        start = code.index(f"const {name} = /*{name}_START*/")
        end = code.index(f"/*{name}_END*/;", start) + len(f"/*{name}_END*/;")
        data_js.append(code[start:end])
        code = code[:start] + f"/* {name}: steht in data.js */" + code[end:]
    (OUT_SPLIT / "data.js").write_text('"use strict";\n' + "\n".join(data_js) + "\n", encoding="utf-8")
    (OUT_SPLIT / "app.js").write_text('"use strict";\n' + code, encoding="utf-8")
    html = s[:m.start()] + '<script src="data.js"></script>\n<script src="app.js"></script>\n'
    (OUT_SPLIT / "index.html").write_text(SKELETON + html + "</body></html>", encoding="utf-8")
    for f in sorted(OUT_SPLIT.rglob("*")):
        pass
    sizes = {f.name: f.stat().st_size // 1024 for f in OUT_SPLIT.iterdir() if f.is_file()}
    print(f"Aufgeteilt nach {OUT_SPLIT}: {sizes}, Bilder: {len(list((OUT_SPLIT / 'img').iterdir()))} + {len(list((OUT_SPLIT / 'art').iterdir()))} + {len(list((OUT_SPLIT / 'pose').iterdir()))}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "icons":
        icons()
    elif cmd == "art":
        art()
    elif cmd == "pose":
        pose()
    elif cmd == "own":
        own(*sys.argv[2:5])
    elif cmd == "artifact":
        artifact()
    elif cmd == "friends":
        artifact(friends=True)
    elif cmd == "friends-split":
        split_friends()
    elif cmd == "file":
        artifact(friends=True, standalone=True)
    else:
        print(__doc__)
