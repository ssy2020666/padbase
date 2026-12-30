#!/usr/bin/env python3
"""Parse PADBASE seed markdown into structured JSON. Run once at setup; output is the baseline."""
import json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEED = ROOT / "data" / "PADBASE-seed-2026-12-30.md"

FIELDS = [
    ("ALC 逐镜", "alc_per_optic"), ("残留生效", "bleedthrough"),
    ("视角死区", "deadzone"), ("分辨率", "resolution"), ("回报率", "polling_rate"),
    ("显示器", "monitor"), ("腰射", "hipfire"), ("开镜", "ads"), ("曲线", "curve"),
    ("手柄", "controller"), ("ALC", "alc"), ("FOV", "fov"),
]

def parse_summary(line):
    fields = {}
    for raw, date in re.findall(r"([^，]+?)（(\d{4}-\d{2}-\d{2})）", line):
        raw = raw.strip()
        for zh, key in FIELDS:
            if raw.startswith(zh + " "):
                fields[key] = {"value": raw[len(zh):].strip(), "date": date, "source": "seed-snapshot"}
                break
        else:
            fields.setdefault("_unparsed", []).append({"raw": raw, "date": date})
    return fields

def main():
    text = SEED.read_text(encoding="utf-8")
    leads = []
    lead_block = text.split("## 初始待核线索")[1].split("##")[0]
    for m in re.finditer(r"- (\S+) · (\S+) · (\d{4}-\d{2}-\d{2}) · (\S+)", lead_block):
        leads.append({"player": m.group(1), "command": m.group(2), "date": m.group(3), "url": m.group(4), "status": "open"})

    players = []
    for m in re.finditer(r"### (\d+) · (\S+) · (\S+) · (.+?)\n(.*?)(?=\n### |\Z)", text, re.S):
        idx, name, pid, region, body = int(m.group(1)), m.group(2), m.group(3), m.group(4).strip(), m.group(5)
        lines = [l.strip() for l in body.strip().splitlines() if l.strip()]
        summary = next((l for l in lines if not l.startswith("- http")), "")
        sources = [l[2:].strip() for l in lines if l.startswith("- http")]
        players.append({
            "index": idx, "id": pid, "name": name, "region": region,
            "fields": {} if summary.startswith("摘要未收录") else parse_summary(summary),
            "summary_recorded": not summary.startswith("摘要未收录"),
            "sources": sources,
        })
    players.sort(key=lambda p: p["index"])
    assert len(players) == 70, len(players)
    assert [p["index"] for p in players] == list(range(1, 71))
    unparsed = [(p["id"], p["fields"].pop("_unparsed")) for p in players if "_unparsed" in p["fields"]]

    (ROOT / "data" / "players.json").write_text(json.dumps(
        {"snapshot_date": "2026-12-30", "players": players}, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "data" / "leads.json").write_text(json.dumps(leads, ensure_ascii=False, indent=2), encoding="utf-8")
    state = {"next_index": 1, "rotation_size": 5, "last_run": None, "unresolved": [], "snapshot_date": "2026-12-30"}
    (ROOT / "data" / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"players={len(players)} leads={len(leads)} unparsed={unparsed}")
    print("no-summary:", [p["index"] for p in players if not p["summary_recorded"]])
    print("no-sources:", [p["index"] for p in players if not p["sources"]])

if __name__ == "__main__":
    main()
