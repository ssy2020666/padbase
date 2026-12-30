#!/usr/bin/env python3
"""PADBASE daily collector (stdlib only).

Fetches machine-readable sources for today's target players:
  - StreamElements settings commands and updatedAt
  - BestGamers player page (visible text hash + page date + keyword lines)
  - Nightbot public settings commands and updatedAt
Twitch clips / X / prosettings / setup.gg are recorded as manual-check sources.

Targets = open leads' players + rotation window (state.next_index, 5 players)
+ state.watch (players changed last run). Writes:
  data/observations/<date>.json   raw snapshot of everything fetched
  data/changes-<date>.json        diff vs last good observation per player/source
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

SETTINGS = re.compile(
    r"!?((sens(itivity|e|i)?|responsecurve|fov|res(olution)?|alcs?|settings?|roller|"
    r"controllers?(settings)?|sticks?|peroptics?|deadzone|ads|bleedthrough|monitor(settings)?|"
    r"layout|binds?|claw|grip|paddles?|hyperstrike|firebird|genesis|tarantula|gamesir(settings)?|"
    r"leadjoy|manette|mando|control|pad|config|video(settings|config)?|setup|input|感度|灵敏度|手柄|"
    r"設定|コントローラー|解像度|モニター|視野角|сенс|настройки|геймпад|разрешение))", re.I)

def fetch(url, timeout=25, headers=None):
    req = urllib.request.Request(url, headers={**UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read().decode("utf-8", "ignore")

def fetch_json(url, headers=None):
    _, body = fetch(url, headers=headers)
    return json.loads(body)

def channel_id(name, ch, field):
    if ch[field].lower() != name.lower() or not re.fullmatch("[0-9a-f]{24}", ch["_id"]):
        raise ValueError("channel identity mismatch")
    return ch["_id"]

def settings_commands(rows, key, body):
    commands = {}
    if not isinstance(rows, list):
        raise ValueError("expected a public command list")
    for row in rows:
        name = row[key]
        if row.get("hidden") or not row.get("enabled", True) or not SETTINGS.fullmatch(name):
            continue
        stamp = datetime.fromisoformat(row["updatedAt"].replace("Z", "+00:00"))
        if stamp.tzinfo is None or name in commands:
            raise ValueError("ambiguous command or timestamp")
        value = row[body].strip()
        if value:
            commands[name] = {"reply": value[:1800], "updated_at": row["updatedAt"], "enabled": True}
    return commands

def se_commands(name):
    ch = fetch_json(f"https://api.streamelements.com/kappa/v2/channels/{name}")
    cid = channel_id(name, ch, "username")
    cmds = fetch_json(f"https://api.streamelements.com/kappa/v2/bot/commands/{cid}")
    return {"channel_id": cid, "display_name": ch.get("displayName"),
            "commands": settings_commands(cmds, "command", "reply")}

def nightbot_commands(name):
    d = fetch_json(f"https://api.nightbot.tv/1/channels/t/{name}")
    c = d["channel"]
    cid = channel_id(name, c, "name")
    rows = fetch_json("https://api.nightbot.tv/1/commands", {"Nightbot-Channel": cid})
    return {"channel_id": cid, "display_name": c.get("displayName"),
            "commands": settings_commands(rows["commands"], "name", "message")}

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
            if re.fullmatch(r"https://streamelements\.com/[\w]+/commands/?", url):
                entry["type"] = "streamelements"
                entry["data"] = se_commands(url.rstrip("/").split("/")[-2])
            elif re.fullmatch(r"https://nightbot\.tv/t/[\w]+/commands/?", url):
                entry["type"] = "nightbot"
                entry["data"] = nightbot_commands(url.rstrip("/").split("/")[-2])
            elif re.fullmatch(r"https://b-gamers\.net/apex-[\w-]+/?", url):
                entry["type"] = "bestgamers"
                entry["data"] = bgamers_page(url)
            else:
                entry["type"] = "manual"
                entry["status"] = "pending"
                out["sources"].append(entry)
                continue
            entry["status"] = "ok"
        except Exception as e:  # access failure is data, not a crash
            entry["status"] = "failed"
            entry["error"] = f"{type(e).__name__}: {e}"
        out["sources"].append(entry)
        time.sleep(0.4)
    return out

def baselines(folder, cur):
    """Search backwards across gaps in the rotation and failed requests."""
    needed = {(p["id"], s["url"]) for p in cur["players"] for s in p["sources"]
              if s["status"] == "ok" and s["type"] != "manual"}
    found = {}
    for file in sorted(folder.glob("*.json"), reverse=True):
        if not needed:
            break
        if file.stem >= cur["date"]:
            continue
        past = json.loads(file.read_text(encoding="utf-8"))
        for p in past["players"]:
            for s in p["sources"]:
                key = (p["id"], s["url"])
                if key not in needed or s["status"] != "ok":
                    continue
                if s["type"] in ("nightbot","streamelements") and not isinstance(s["data"].get("commands"), dict):
                    continue  # legacy metadata only
                needed.remove(key)
                found[key] = {**s, "baseline": past["date"]}
    return found

def diff(prev, cur):
    """Compare command replies and BestGamers hashes between two observation files."""
    changes = []
    for p in cur["players"]:
        for s in p["sources"]:
            o = prev.get((p["id"], s["url"]))
            if not o or s["status"] != "ok":
                continue
            if s["type"] in ("streamelements","nightbot"):
                if o["data"]["channel_id"] != s["data"]["channel_id"]:
                    changes.append({"player_id": p["id"], "player": p["name"], "kind": "identity-review",
                                    "url": s["url"], "baseline": o["baseline"]})
                    continue
                oc, nc = o["data"]["commands"], s["data"]["commands"]
                for cmd in sorted(set(oc) | set(nc)):
                    if not SETTINGS.fullmatch(cmd) or not oc.get(cmd, {}).get("enabled", True) and cmd not in nc:
                        continue
                    if any(oc.get(cmd, {}).get(k) != nc.get(cmd, {}).get(k) for k in ("reply", "updated_at")):
                        changes.append({"player_id": p["id"], "player": p["name"], "kind": "command",
                                        "command": ("!" + cmd.lstrip("!")) if s["type"]=="streamelements" else cmd,
                                        "baseline": o["baseline"], "old": oc.get(cmd, {}).get("reply"),
                                        "previous_updated_at": oc.get(cmd, {}).get("updated_at"),
                                        "new": nc.get(cmd, {}).get("reply"),
                                        "command_updated_at": nc.get(cmd, {}).get("updated_at"),
                                        "url": s["url"]})
            elif s["type"] == "bestgamers" and o["data"]["text_sha256"] != s["data"]["text_sha256"]:
                changes.append({"player_id": p["id"], "player": p["name"], "kind": "bestgamers-page",
                                "old_page_date": o["data"]["page_date"], "new_page_date": s["data"]["page_date"],
                                "url": s["url"], "baseline": o["baseline"],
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
    if datetime.strptime(today, "%Y-%m-%d").date().isoformat() != today:
        raise ValueError("expected YYYY-MM-DD")
    if state.get("last_run") and today <= state["last_run"]:
        print(f"Skip {today}: already processed through {state['last_run']}")
        return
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
    auto = [s for p in obs["players"] for s in p["sources"] if s["type"] != "manual"]
    if auto and not any(s["status"] == "ok" for s in auto):
        sys.exit("All automated sources failed. No state or history changes.")
    prev = baselines(obs_path.parent, obs)
    changes = diff(prev, obs)
    baseline = max((s["baseline"] for s in prev.values()), default=None)
    print(f"targets={len(targets)} rotation={rotation} changes={len(changes)} baseline={baseline}")
    if not args.advance:
        print("Preview only. No files written.")
        return
    obs_path.write_text(json.dumps(obs, ensure_ascii=False, indent=2), encoding="utf-8")
    (DATA / f"changes-{today}.json").write_text(json.dumps(
        {"date": today, "baseline": baseline, "changes": changes},
        ensure_ascii=False, indent=2), encoding="utf-8")
    with open(DATA / "history.jsonl", "a", encoding="utf-8") as f:
        for c in changes:
            f.write(json.dumps({"date": today, **c}, ensure_ascii=False) + "\n")

    if args.advance:
        state["next_index"] = (rotation[-1] % len(players)) + 1
        state["last_run"] = today
        failed = {p["id"] for p in obs["players"] if any(s["status"] == "failed" for s in p["sources"])}
        state["watch"] = sorted({c["player_id"] for c in changes} | failed)
        (DATA / "state.json").write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")

if __name__ == "__main__":
    main()
