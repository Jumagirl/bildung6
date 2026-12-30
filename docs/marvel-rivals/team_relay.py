#!/usr/bin/env python3
"""Team-Stände zwischen der Freundesversion und der privaten App umkopieren.

Der geplante Sync-Helfer liest Dokumente mit den Artifact-Werkzeugen als Datei
(db_list / db_get mit as_file). Dieses Skript macht daraus die Dateien, die er
zurückschreibt. Es übernimmt nur Team-Codes (RC1...) und Plan-Codes (RCP1...),
also Kürzel und Zahlen. Die App prüft beim Einlesen jeden Code noch einmal.

  team_relay.py inbox <liste_team.txt> <team-inbox.json>
      Freundesversion «team/*» -> private App «data/users/<id>/team-inbox».
      Gibt die version von «team/coach» aus (für if_version), falls vorhanden.

  team_relay.py coach <team-out.txt> <team-coach.json>
      Private App «team-out» -> Freundesversion «team/coach».
      Schreibt nichts (Exit 3), wenn team-out fehlt oder leer ist.
"""
import hashlib
import json
import re
import sys
import time

CODE = re.compile(r"^RC1z?\.[A-Za-z0-9_-]{8,400000}$")
PLAN = re.compile(r"^RCP1z?\.[A-Za-z0-9_-]{8,400000}$")


def read_objects(path):
    """Jede Zeile, die ein JSON-Objekt enthält, als dict (Hinweise davor werden übersprungen)."""
    out = []
    with open(path, encoding="utf8") as f:
        for line in f:
            i = line.find("{")
            if i < 0:
                continue
            try:
                o = json.loads(line[i:])
            except ValueError:
                continue
            if isinstance(o, dict):
                out.append(o)
    return out


def clean(d):
    if not isinstance(d, dict):
        return None
    code = d.get("code") if isinstance(d.get("code"), str) else ""
    plan = d.get("plan") if isinstance(d.get("plan"), str) else ""
    code = code if CODE.match(code) else ""
    plan = plan if PLAN.match(plan) else ""
    if not code and not plan:
        return None
    at = d.get("at") if isinstance(d.get("at"), (int, float)) else 0
    return {"code": code, "plan": plan, "at": at}


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("inbox", "coach"):
        print(__doc__)
        sys.exit(2)
    mode, src, dst = sys.argv[1:]
    objs = read_objects(src)
    if mode == "inbox":
        items, coach_version = [], None
        for o in objs:
            if "data" not in o or "id" not in o:
                continue
            if o["id"] == "coach":
                coach_version = o.get("version")
                continue
            x = clean(o["data"])
            if x:
                # Quelle als kurzer Prüfwert der Dokument-Id (keine Id im Klartext): so erkennt die App ein geändertes Kürzel
                x["src"] = "s" + hashlib.sha1(str(o["id"]).encode()).hexdigest()[:10]
                items.append(x)
        items = items[:40]
        with open(dst, "w", encoding="utf8") as f:
            json.dump({"items": items, "at": int(time.time() * 1000)}, f)
        print(f"team-inbox: {len(items)} Stände")
        print(f"coach_version={coach_version if coach_version is not None else 'keine'}")
    else:
        x = None
        for o in objs:
            x = clean(o.get("data")) if isinstance(o.get("data"), dict) else clean(o)
            if x:
                break
        if not x:
            print("team-out fehlt oder ist leer: nichts zu schreiben")
            sys.exit(3)
        with open(dst, "w", encoding="utf8") as f:
            json.dump(x, f)
        print("team/coach: bereit")


if __name__ == "__main__":
    main()
