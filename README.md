# PADBASE · Apex 手柄选手设置每日核查

70 名 Apex 职业手柄选手的设置与设备数据，保留历史与原始出处。私有仓库，不对外发布。

## 流程

1. **云端采集**（GitHub Actions，每天 02:00 UTC = 北京时间 10:00）：
   `collector/collect.py` 按待查线索 + 轮查窗口（每天 5 人，编号顺序循环）+ 上次变化者，
   抓取 StreamElements 公开指令 API、BestGamers 选手页、Nightbot 频道元数据，
   与上次观测 diff，写入 `data/observations/<日期>.json`、`data/changes-<日期>.json`，
   变化追加进 `data/history.jsonl`（只追加，不改写），并推进 `data/state.json` 的轮查编号。
2. **自动校验**：`collector/validate.py` 在采集前后各跑一次（人数、编号、字段名、日期格式、出处链接）。
3. **网站更新**：`collector/build_site.py` 由结构化数据生成 `site/index.html`。
   私有仓库的 GitHub Pages 需要付费计划，当前只生成文件、不发布。
4. **人工核查与日报**（Muse 每日任务，北京时间 10:00）：
   读取当天 `changes` 文件，补查 Nightbot 指令页（需渲染）、Twitch 剪辑（精确到时间码）、X 原帖，
   按字段与历史值比较，冲突并列、未知留空，生成 `reports/<日期>.md` 并发送中文日报。

## 数据规则

- 未列出的字段表示未记录，不能视为关闭、默认或从未记录。
- 只报告能追溯的变化；网站更新时间变动、推广链接、试用预告不能单独证实换设备。
- 逐镜倍率仅看到已保存值不能证明生效；残留倍率（bleedthrough）单独记录是否实际生效。
- 换手柄后不得沿用旧驱动值。
- 不删除旧资料；历史只追加。

## 目录

- `data/players.json` 70 名选手结构化基线（源自 2026-12-30 快照）
- `data/leads.json` 初始待核线索
- `data/state.json` 轮查状态（下次起始编号、watch 名单）
- `data/observations/` 每日原始观测
- `data/history.jsonl` 变更历史
- `reports/` 每日中文日报
- `collector/` 采集、校验、建站脚本（Python 标准库，无第三方依赖）
