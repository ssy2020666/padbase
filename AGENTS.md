# PADBASE · 给 AI 协作者的说明

70 名 Apex 职业手柄选手的设置与设备数据，每日核查、保留历史与原始出处。
完整规则见 README.md 与 data/PADBASE-seed-2026-12-30.md 的「每日任务」一节。

## 结构

- `data/players.json` 70 名选手结构化基线，每字段 `{value, date, source}`；空格（字段缺失）= 未记录，
  不能视为关闭、默认或从未记录。
- `data/leads.json` 待核线索；`data/state.json` 轮查状态（next_index 每天推进 5 人、watch、unresolved）。
- `data/observations/<日期>.json` 每日原始观测；`data/changes-<日期>.json` 与上次观测的 diff。
- `data/history.jsonl` 变更历史，只追加，永不改写或删除旧行。
- `reports/<日期>.md` 每日中文日报。
- `collector/collect.py` 采集（StreamElements API + BestGamers 页 + Nightbot 元数据，标准库无依赖）；
  `collector/validate.py` 校验；`collector/build_site.py` 生成 `site/index.html`。
- `.github/workflows/daily.yml` 每天 02:00 UTC（北京时间 10:00）云端采集→校验→建站→提交。

## 铁律

- 只报告能追溯的变化；网站更新时间变动、推广链接、试用预告不能单独证实换设备。
- 冲突并列、未知留空，不删除旧资料；逐镜倍率仅看到已保存值不能证明生效；
  残留倍率（bleedthrough）单独记录是否实际生效；换手柄后不得沿用旧驱动值。
- 证据日期分开记：设置展示日、指令更新日、查阅日；视频精确到时间码；保留原始 URL。
- Nightbot 指令页无公开 API，自动采集只有频道元数据，指令内容需浏览器读渲染页人工核查。
- 改数据后跑 `python3 collector/validate.py` 与 `python3 collector/build_site.py`。
- 不要手动推进 state.json 的 next_index，除非当天采集确实已完成；不要重复跑同一天的采集。
