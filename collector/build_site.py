#!/usr/bin/env python3
"""Build site/index.html from players.json + history.jsonl. Static, no dependencies."""
import html, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA, SITE = ROOT / "data", ROOT / "site"
LABELS = [("hipfire", "腰射"), ("ads", "开镜"), ("curve", "曲线"), ("deadzone", "视角死区"),
          ("alc", "ALC"), ("alc_per_optic", "ALC逐镜"), ("bleedthrough", "残留生效"),
          ("resolution", "分辨率"), ("fov", "FOV"), ("monitor", "显示器"),
          ("controller", "手柄"), ("polling_rate", "回报率")]

def main():
    doc = json.loads((DATA / "players.json").read_text(encoding="utf-8"))
    state = json.loads((DATA / "state.json").read_text(encoding="utf-8"))
    history = []
    hist_path = DATA / "history.jsonl"
    if hist_path.exists():
        history = [json.loads(l) for l in hist_path.read_text(encoding="utf-8").splitlines() if l.strip()]

    rows = []
    for p in doc["players"]:
        cells = "".join(
            f"<td>{html.escape(p['fields'][k]['value'])}<small>{p['fields'][k]['date']}</small></td>"
            if k in p["fields"] else "<td class=empty>—</td>" for k, _ in LABELS)
        src = " ".join(f'<a href="{html.escape(u)}" rel="noopener">{i+1}</a>' for i, u in enumerate(p["sources"]))
        rows.append(f"<tr><td>{p['index']:02d}</td><td><b>{html.escape(p['name'])}</b><small>{html.escape(p['region'])}</small></td>{cells}<td>{src}</td></tr>")
    head = "".join(f"<th>{zh}</th>" for _, zh in LABELS)
    hist = "".join(f"<li>{html.escape(str(h.get('date')))} · {html.escape(str(h.get('player')))} · "
                   f"{html.escape(str(h.get('kind')))} {html.escape(str(h.get('command','')))}: "
                   f"{html.escape(str(h.get('old')))} → {html.escape(str(h.get('new')))}</li>"
                   for h in reversed(history[-50:])) or "<li>暂无记录</li>"

    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>PADBASE · Apex 手柄选手设置</title>
<style>body{{font-family:system-ui,sans-serif;margin:24px;background:#111;color:#eee}}
table{{border-collapse:collapse;font-size:13px}}th,td{{border:1px solid #333;padding:4px 6px;text-align:left}}
small{{display:block;color:#888;font-size:11px}}.empty{{color:#555}}a{{color:#7ab8ff}}</style></head>
<body><h1>PADBASE · Apex 手柄选手设置</h1>
<p>快照 {doc['snapshot_date']} · 上次核查 {state.get('last_run') or '未运行'} · 下次轮查起始编号 {state['next_index']:02d} · 空格表示未记录，不代表关闭或默认。</p>
<table><tr><th>#</th><th>选手</th>{head}<th>出处</th></tr>{''.join(rows)}</table>
<h2>变更历史（最近 50 条）</h2><ul>{hist}</ul></body></html>"""
    SITE.mkdir(exist_ok=True)
    (SITE / "index.html").write_text(page, encoding="utf-8")
    print(f"site built: {len(doc['players'])} players, {len(history)} history entries")

if __name__ == "__main__":
    main()
