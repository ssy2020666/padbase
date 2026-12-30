#!/usr/bin/env python3
"""Validate PADBASE structured data. Exits nonzero on any problem."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
KNOWN_FIELDS = {"hipfire", "ads", "curve", "deadzone", "alc", "alc_per_optic", "bleedthrough",
                "resolution", "fov", "monitor", "controller", "polling_rate",
                "per_optic", "alc_detail", "driver_mode", "stick_curve", "stick_deadzone"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

def main():
    errors = []
    players = json.loads((DATA / "players.json").read_text(encoding="utf-8"))["players"]
    if len(players) != 70:
        errors.append(f"players count {len(players)} != 70")
    ids = [p["id"] for p in players]
    if len(set(ids)) != len(ids):
        errors.append("duplicate player ids")
    if [p["index"] for p in players] != list(range(1, 71)):
        errors.append("player indexes not 1..70 in order")
    for p in players:
        for field, rec in p["fields"].items():
            if field not in KNOWN_FIELDS:
                errors.append(f"{p['id']}: unknown field {field}")
            if not rec.get("value") or not DATE.match(rec.get("date", "")):
                errors.append(f"{p['id']}.{field}: missing value or bad date {rec}")
        for url in p["sources"]:
            if not url.startswith("https://"):
                errors.append(f"{p['id']}: non-https source {url}")
    leads = json.loads((DATA / "leads.json").read_text(encoding="utf-8"))
    names = {p["name"].lower() for p in players}
    for lead in leads:
        if lead["player"].lower() not in names:
            errors.append(f"lead player not in roster: {lead['player']}")
    state = json.loads((DATA / "state.json").read_text(encoding="utf-8"))
    if not (1 <= state["next_index"] <= 70):
        errors.append(f"state.next_index out of range: {state['next_index']}")
    for obs in sorted((DATA / "observations").glob("*.json")):
        json.loads(obs.read_text(encoding="utf-8"))  # must parse
    if errors:
        print("VALIDATION FAILED"); [print(" -", e) for e in errors]; sys.exit(1)
    print(f"validation ok: 70 players, {len(leads)} leads, next_index={state['next_index']}")

if __name__ == "__main__":
    main()
