#!/usr/bin/env python3
"""PADBASE daily collector (stdlib only).

Fetches machine-readable sources for today's target players:
  - StreamElements public commands API (full command list + updatedAt)
  - BestGamers player page (visible text hash + page date + keyword lines)
  - Nightbot channel metadata API (commands themselves need a rendered page;
    the daily Muse run reads those with a browser and records findings)
Twitch clips / X / prosettings / setup.gg are recorded as manual-check sources.

Targets = open leads' players + rotation window (state.next_index, 5 players)
+ state.watch (players changed last run). Writes:
  data/observations/<date>.json   raw snapshot of everything fetched
  data/changes-<date>.json        diff vs previous observation (commands, page hash)
  data/history.jsonl              append-only change log (never rewritten)
Advances state.next_index only when run with --advance (the daily pipeline does;
a manual verification run does not, so the rotation is not consumed twice).
"""
import argparse, hashlib, html, json, re, sys, time, urllib.request
from datetime import datetime, timezone, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
UA = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36"}
KEYWORDS = ["感度", "設定", "コントローラー", "モニター", "解像度", "FOV", "視野角",
            "controller", "sensitivity", "deadzone", "response curve", "ALC", "Hz", "ポーリング"]

def fetch(url, timeout=25):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "ignore")

def fetch_json(url):
    _, body = fetch(url)
    return json.loads(body)

def se_commands(name):
    ch = fetch_json(f"https://api.streamelements.com/kappa/v2/channels/{name}")
    cmds = fetch_json(f"https://api.streamelements.com/kappa/v2/bot/commands/{ch['_id']}")
    return {"channel_id": ch["_id"], "display_name": ch.get("displayName"),
            "commands": {c["command"]: {"reply": c.get("reply", ""), "updated_at": c.get("updatedAt"),
                                        "enabled": c.get("enabled")} for c in cmds}}

def nightbot_meta(name):
    d = fetch_json(f"https://api.nightbot.tv/1/channels/t/{name}")
    c = d.get("channel", {})
    return {"channel_id": c.get("_id"), "display_name": c.get("displayName"),
            "provider_id": c.get("providerId"), "channel_updated_at": c.get("updatedAt"),
            "commands": "needs-rendered-page"}

def bgamers_page(url):
    _, body = fetch(url)
    text = re.sub(r"<script.*?</script>|<style.*?</style>", "", body, flags=re.S)
    text = html.unescape(re.sub(r"<[^>]+>", " ", text))
    text = re.sub(r"\s+", " ", text).strip()
    date_m = re.search(r"(20\d\d)年(\d{1,2})月(\d{1,2})日", text)
    lines = [s.strip() for s in re.split(r"(?<=[。！？])\s*", text)
             if any(k in s for k in KEYWORDS) and 4 < len(s) < 300][:40]
    return {"page_date": f"{date_m.group(1)}-{int(date_m.group(2)):02d}-{int(date_m.group(3)):02d}" if date_m else None,
            "text_sha256": hashlib.sha256(text.encode()).hexdigest(),
            "keyword_lines": lines}

def collect_player(p):
    out = {"index": p["index"], "id": p["id"], "name": p["name"], "sources": []}
    for url in p["sources"]:
        entry = {"url": url}
        try:
            if "streamelements.com/" in url:
                entry["type"] = "streamelements"
                entry["data"] = se_commands(url.rstrip("/").split("/")[-2])
            elif "nightbot.tv/t/" in url:
                entry["type"] = "nightbot"
                entry["data"] = nightbot_meta(url.rstrip("/").split("/")[-2])
            elif "b-gamers.net/" in url:
                entry["type"] = "bestgamers"
                entry["data"] = bgamers_page(url)
            else:
                entry["type"] = "manual"
                entry["data"] = {"note": "clip/page checked by daily Muse run, not auto-fetched"}
            entry["status"] = "ok"
        except Exception as e:  # access failure is data, not a crash
            entry["status"] = "failed"
            entry["error"] = f"{type(e).__name__}: {e}"
        out["sources"].append(entry)
        time.sleep(0.4)
    return out

def diff(prev, cur):
    """Compare command replies and BestGamers hashes between two observation files."""
    changes = []
    prev_by_id = {p["id"]: p for p in (prev or {}).get("players", [])}
    for p in cur["players"]:
        old = prev_by_id.get(p["id"])
        if not old:
            continue
        old_src = {s["url"]: s for s in old["sources"]}
        for s in p["sources"]:
            o = old_src.get(s["url"])
            if not o or s["status"] != "ok" or o["status"] != "ok":
                continue
            if s["type"] == "streamelements":
                oc, nc = o["data"]["commands"], s["data"]["commands"]
                for cmd in sorted(set(oc) | set(nc)):
                    if oc.get(cmd, {}).get("reply") != nc.get(cmd, {}).get("reply"):
                        changes.append({"player_id": p["id"], "player": p["name"], "kind": "command",
                                        "command": "!" + cmd, "old": oc.get(cmd, {}).get("reply"),
                                        "new": nc.get(cmd, {}).get("reply"),
                                        "command_updated_at": nc.get(cmd, {}).get("updated_at"),
                                        "url": s["url"]})
            elif s["type"] == "bestgamers" and o["data"]["text_sha256"] != s["data"]["text_sha256"]:
                changes.append({"player_id": p["id"], "player": p["name"], "kind": "bestgamers-page",
                                "old_page_date": o["data"]["page_date"], "new_page_date": s["data"]["page_date"],
                                "url": s["url"],
                                "note": "page text changed; date bump alone does not prove a settings change"})
    return changes

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--advance", action="store_true", help="advance rotation in state.json")
    ap.add_argument("--date", default=None, help="Beijing date YYYY-MM-DD (default: today)")
    args = ap.parse_args()
    today = args.date or datetime.now(timezone(timedelta(hours=8))).strftime("%Y-%m-%d")

    players = json.loads((DATA / "players.json").read_text(encoding="utf-8"))["players"]
    leads = json.loads((DATA / "leads.json").read_text(encoding="utf-8"))
    state = json.loads((DATA / "state.json").read_text(encoding="utf-8"))
    by_name = {p["name"].lower(): p for p in players}
    by_index = {p["index"]: p for p in players}

    targets, seen = [], set()
    def add(p, why):
        if p and p["index"] not in seen:
            seen.add(p["index"]); targets.append((p, why))
    for lead in leads:
        if lead["status"] == "open":
            add(by_name.get(lead["player"].lower()), f"lead:{lead['command']}")
    start = state["next_index"]
    rotation = [((start - 1 + i) % len(players)) + 1 for i in range(state["rotation_size"])]
    for idx in rotation:
        add(by_index[idx], "rotation")
    for pid in state.get("watch", []):
        add(next((p for p in players if p["id"] == pid), None), "watch")

    obs = {"date": today, "collected_at_utc": datetime.now(timezone.utc).isoformat(),
           "rotation_window": rotation, "players": []}
    for p, why in targets:
        rec = collect_player(p); rec["why"] = why
        obs["players"].append(rec)
        print(f"{p['index']:02d} {p['name']}: " +
              ", ".join(f"{s['type']}={s['status']}" for s in rec["sources"]) or "no sources")

    obs_path = DATA / "observations" / f"{today}.json"
    prev_files = sorted((DATA / "observations").glob("*.json"))
    prev = json.loads(prev_files[-1].read_text(encoding="utf-8")) if prev_files and prev_files[-1] != obs_path else None
    obs_path.write_text(json.dumps(obs, ensure_ascii=False, indent=2), encoding="utf-8")

    changes = diff(prev, obs)
    (DATA / f"changes-{today}.json").write_text(json.dumps(
        {"date": today, "baseline": prev["date"] if prev else None, "changes": changes},
        ensure_ascii=False, indent=2), encoding="utf-8")
    with open(DATA / "history.jsonl", "a", encoding="utf-8") as f:
        for c in changes:
            f.write(json.dumps({"date": today, **c}, ensure_ascii=False) + "\n")

    if args.advance:
        state["next_index"] = (rotation[-1] % len(players)) + 1
        state["last_run"] = today
        state["watch"] = sorted({c["player_id"] for c in changes})
        (DATA / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"targets={len(targets)} rotation={rotation} changes={len(changes)} baseline={prev['date'] if prev else 'none'}")

if __name__ == "__main__":
    main()
