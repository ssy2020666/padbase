"""Offline regression tests. All state writes are confined to a temporary fixture."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect


def snapshot(day, value, status="ok", channel="abc"):
    commands = {"!fov": {"reply": value, "updated_at": day + "T00:00:00Z"}}
    src = {"url": "https://nightbot.tv/t/test/commands", "status": status, "type": "nightbot",
           "data": {"channel_id": channel, "commands": commands}}
    return {"date": day, "players": [{"id": "p", "name": "P", "sources": [src]}]}


class CheckCollector(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data = Path(tmp.name)
        self.obs = self.data / "observations"
        self.obs.mkdir()
        self.state = self.data / "state.json"
        self.state.write_text(json.dumps({"last_run": "2026-01-01", "next_index": 1, "rotation_size": 1}))
        players = [{"id": k, "name": k.upper(), "index": i} for i, k in enumerate("pq", 1)]
        (self.data / "players.json").write_text(json.dumps({"players": players}))
        (self.data / "leads.json").write_text("[]")
        self.enterContext(patch.object(collect, "DATA", self.data))

    def save(self, doc):
        (self.obs / (doc["date"] + ".json")).write_text(json.dumps(doc))

    def test_gap_error_and_legacy(self):
        self.save(snapshot("2026-01-01", "110"))
        self.save({"date": "2026-01-02", "players": []})
        self.save(snapshot("2026-01-03", None, "failed"))
        old = snapshot("2026-01-04", None)
        old["players"][0]["sources"][0]["data"]["commands"] = "needs-rendered-page"
        self.save(old)
        cur = snapshot("2026-01-15", "120")
        prev = collect.baselines(self.obs, cur)
        change, = collect.diff(prev, cur)
        self.assertEqual((change["baseline"], change["command"], change["old"], change["new"]),
                         ("2026-01-01", "!fov", "110", "120"))
        other = snapshot("2026-01-15", "120", channel="xyz")
        self.assertEqual(collect.diff(prev, other)[0]["kind"], "identity-review")
        cur["players"][0]["sources"][0]["data"]["commands"] = {}
        self.assertIsNone(collect.diff(prev, cur)[0]["new"])

    def test_filter_and_channel(self):
        cmd = {"name": "!res", "message": "1920x1080", "updatedAt": "2026-01-01T12:00:00Z"}
        rows = [cmd, dict(cmd, name="!chat"), dict(cmd, name="!fov", hidden=True),
                dict(cmd, name="!sens", enabled=False)]
        channel = {"channel": {"name": "test", "_id": "a" * 24}}
        with patch.object(collect, "fetch_json", side_effect=[channel, {"commands": rows}]) as fetch:
            data = collect.nightbot_commands("test")
            self.assertEqual(list(data["commands"]), ["!res"])
            self.assertEqual(fetch.call_args.args[1]["Nightbot-Channel"], "a" * 24)
        with self.assertRaises(ValueError):
            collect.channel_id("other", channel["channel"], "name")

    def run_fake(self, args, status="ok"):
        rec = snapshot("2026-01-02", "120", status)["players"][0]
        with patch.object(collect.sys, "argv", ["collect", "--date", "2026-01-02"] + args), \
                patch.object(collect, "collect_player", return_value=rec) as fetch:
            collect.main()
            return fetch.call_count

    def test_preview_repeat_and_history(self):
        self.save(snapshot("2026-01-01", "110"))
        self.run_fake([])
        self.assertFalse((self.obs / "2026-01-02.json").exists())
        self.assertEqual(self.run_fake(["--advance"]), 1)
        self.assertEqual(self.run_fake(["--advance"]), 0)
        self.assertEqual(json.loads(self.state.read_text())["next_index"], 2)
        self.assertEqual(len((self.data / "history.jsonl").read_text().splitlines()), 1)

    def test_failure_preserves_state(self):
        before = self.state.read_bytes()
        with self.assertRaises(SystemExit):
            self.run_fake(["--advance"], "failed")
        self.assertEqual(self.state.read_bytes(), before)
        self.assertEqual(list(self.obs.iterdir()), [])
