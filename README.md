# GitHub 淘金日报（每天 07:00 自动跑）

每天早 7 点自动扫 GitHub，按 **AI 工具 / 视频创作 / 效率神器** 三个方向挑 5 个最值得看的项目，
每个用三句大白话写清楚「它是干什么的 / 对我有什么用 / 安不安全」，
写进 Obsidian 的 `每日呈报` 文件夹。

> **纯本地脚本生成，不调用任何 AI、不消耗 token。** 三句大白话由 `daily_report.py` 里的规则表生成。

## 产出位置

- 日报：`/home/thomas/Documents/Obsidian Vault/每日呈报/YYYY-MM-DD-GitHub淘金日报.md`
- 运行日志：`logs/cron.log`、`logs/run-YYYY-MM-DD.json`
- 涨星历史快照：`data/star_history.json`（用于第二天算真实 24h 涨星）
- 流程全记录：`WORKFLOW.md`

## 定时任务

```
0 7 * * * /home/thomas/projects/github-treasure-hunter/run_daily.sh >> /home/thomas/projects/github-treasure-hunter/logs/cron.log 2>&1
```

系统时区 Asia/Kuala_Lumpur (+08)，即本地时间每天早上 7:00。`run_daily.sh` 里用 `flock` 防重入。

## 手动运行

```bash
cd /home/thomas/projects/github-treasure-hunter
./run_daily.sh                # 正常生成今天的日报（写文件，约 10 秒）
./run_daily.sh --dry-run      # 只在终端打印，不写文件
./run_daily.sh --fresh        # 忽略本地缓存，重新抓 GitHub
./run_daily.sh --date 2026-12-27   # 指定日报日期
```

## 流程

1. **抓取**：GitHub Trending（daily，带 “stars today”）+ GitHub Search API
   - 近 7 天新建高星项目（`created:>7天前 stars:>=30`）
   - 三个方向近 30 天新项目补充搜索（AI / video / 视频 / productivity / 效率）
2. **硬过滤**（`daily_report.py` 顶部正则/关键词，可自行调整）：
   - 成人/色情内容 → `ADULT_RE`
   - 黑客/破解/渗透/外挂/逆向工具 → `HACKER_RE`
   - 刷星、广告、盗版软件下载站（批量伪造仓库）→ `SPAM_RE` / `is_warez_spam`
   - 视频合集/资源列表等非工具仓库 → `IRRELEVANT_RE`
   - 空壳无内容 → 没简介的会先抓 README 再判，README 也没实质内容才剔
3. **方向匹配**：名称/描述/topics 关键词打分，主方向需 >= 1.0；按「今日涨星 + 日均涨星 + 总星数 + 匹配度」排序
4. **精筛**：每方向取前 4 个抓 README 再查一遍，提取安全信号（一键安装脚本、无许可证、新仓库暴涨等）；有安全警示的仓库排序降权
5. **规则选品 + 大白话（零 token）**：
   - 选品：每个方向先保底 1 个，再按综合分补满 5 个（每方向最多 2 个）
   - 第一句 `what`：中文描述直接用；英文描述走 `WHAT_RULES` 规则表（UI/UX、代码审查、AI 智能体、视频剪辑、笔记、桌面工具等）；都不匹配则用「一个用 X 写的 XX 工具：简介」
   - 第二句 `useful`：`USE_RULES` 按子类型给具体用处，否则用方向通用话术
   - 第三句 `safe`：按许可证、一键安装脚本、创建时间、星数、是否刚暴涨等信号自动生成
6. **写日报**：Obsidian 一页 Markdown，含「今日精选 5 个」+「今日过滤记录」+ 前后一天双链

## 依赖

- `python3`（仅标准库）、`flock`
- 不需要任何 AI CLI / API key；不需要 `curl`/`jq`/`gh`
- 可选：环境变量 `GITHUB_TOKEN` / `GH_TOKEN`（无 token 也能跑，未登录 GitHub API 限速 60 次/小时、搜索 10 次/分钟，本脚本每天约 20 次，够用）

## 调整口味

- 想换方向/关键词：改 `AI_TERMS`、`VIDEO_TERMS`、`PROD_TERMS`
- 想换剔除规则：改 `ADULT_RE`、`HACKER_RE`、`SPAM_RE`、`is_warez_spam()`
- 想换大白话措辞：改 `WHAT_RULES`、`USE_RULES`、`USEFUL_CAT_FALLBACK`
- 想换报告目录：设环境变量 `GTH_REPORT_DIR` 或改 `VAULT_REPORT_DIR`
- 想改时间：`crontab -e` 改 `0 7 * * *` 即可
