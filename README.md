# PADBASE · Apex 手柄选手设置每日核查

70 名 Apex 手柄选手的设置与设备数据，保留历史与原始出处。仓库公开，提交前请排除私人信息、账号凭据和无关聊天内容。流程只生成静态文件，未配置 Pages 部署。

## 流程

1. **云端采集**（GitHub Actions，每天 02:00 UTC = 北京时间 10:00）：
   `collector/collect.py` 按待查线索 + 轮查窗口（每天 5 人，编号顺序循环）+ 上次变化者，
   抓取 StreamElements 与 Nightbot 的公开设置指令和更新时间、BestGamers 选手页，
   按选手和网址对比最近一次成功读取的内容，写入 `data/observations/<日期>.json`、`data/changes-<日期>.json`，
   变化追加进 `data/history.jsonl`（只追加，不改写），并推进 `data/state.json` 的轮查编号。
2. **自动校验**：`collector/validate.py` 在采集前后各跑一次（人数、编号、字段名、日期格式、出处链接）。
3. **网站更新**：`collector/build_site.py` 由结构化数据生成 `site/index.html`。
   原始指令变化只作为复核线索。正式表格读取 `data/players.json`，不把原始观测直接转换为选手设置。
4. **人工核查与日报**（建议安排 Muse 在北京时间 10:30 核查，任务需在 Muse 内配置）：
   确认 main 上 `data/state.json` 的 last_run 与北京时间当天一致，再读当天的 changes 和 observations。
   如果采集延迟，标注“等待采集”，稍后再查，不使用前一天结果冒充当天记录。
   首次取得指令时没有历史差异，也需与选手摘要对照。逐项核对 Twitch 剪辑、X 原帖和频道指令，视频注明时间码。
   按字段与历史值比较，冲突并列、未知留空，生成 `reports/<日期>.md`。只将有证据的字段按现有结构写入选手表，保留来源和证据日期。执行校验和建站后再提交。

## 本地检查

使用 Python 3.12。在仓库根目录执行 `python -m unittest discover -s collector`、`python collector/validate.py` 和 `python collector/build_site.py`。
运行 `python collector/collect.py` 仅预览，不保存或推进。`--advance` 由云端使用，当天已完成则跳过。部分访问失败会进入下次重试，全部失败时任务报错并保留旧状态。
首份日报的 Nightbot 冲突见[补充核查](reports/2026-12-30-review.md)。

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
