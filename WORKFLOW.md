# GitHub 淘金日报 · 会话流程全记录

> 记录时间：2026-12-26
> 项目目录：`/home/thomas/projects/github-treasure-hunter`
> 产出目录：`/home/thomas/Documents/Obsidian Vault/每日呈报/`

---

## 一、需求

建一个每天早上 7 点运行的定时任务：

1. 去 GitHub 看**过去一天全球涨星最快的新项目**和**热门榜**；
2. 按方向筛：**AI 工具、视频创作、效率神器**；
3. 剔除：**成人内容、黑客工具、只刷星没内容（空壳）**的项目；
4. 挑 **5 个**，每个用**三句大白话**说明：它是干什么的、对我有什么用、安不安全；
5. 整理成**一页日报**，放进 Obsidian 的「每日呈报」文件夹。

---

## 二、环境勘察结论

| 项目 | 结论 |
|---|---|
| 工作目录 | `/home/thomas/projects/github-treasure-hunter`（原本只有一份通用 `SKILL.md`，未改动） |
| Obsidian 库 | `/home/thomas/Documents/Obsidian Vault`；**原本没有「每日呈报」文件夹** → 新建 `每日呈报/` |
| 定时服务 | `crond` 正在运行；系统时区 `Asia/Kuala_Lumpur`（+08），`0 7 * * *` 即本地早上 7 点 |
| GitHub 访问 | 无 `gh` CLI、无 token，但 `api.github.com` 和 `github.com/trending`、`raw.githubusercontent.com` 均可直连；未登录核心 API 限速 60 次/小时、搜索 10 次/分钟 |
| 摘要方式 | **最终方案：纯本地规则脚本，零 token**。勘察阶段曾用过 `claude` CLI 与 `freehand` CLI（均可用），后按用户要求全部移除 |
| 其他工具 | `python3`、`curl`、`jq`、`flock` 均可用；cron 环境变量极简，靠 `run_daily.sh` 自行补齐 PATH/HOME |

---

## 三、最终文件清单

| 文件 | 作用 |
|---|---|
| `daily_report.py` | 主脚本：抓取 → 过滤 → 匹配 → 排序 → 读 README → AI 选品写摘要 → 写 Obsidian 日报 |
| `run_daily.sh` | cron 入口：设置 `HOME`/`PATH`/locale，`flock` 防重入，调用 python（不加载任何 AI 环境） |
| `README.md` | 项目使用说明（产出位置、手动命令、流程、调整方法） |
| `WORKFLOW.md` | 本文档：会话流程全记录 |
| `data/star_history.json` | 每日星数快照（保留 30 天），第二次运行起可算真实 24h 涨星 |
| `data/cache/` | GitHub API / Trending 页面缓存（TTL 30–60 分钟） |
| `logs/run-YYYY-MM-DD.json` | 当日运行统计与入选名单 |
| `logs/cron.log` | cron 运行日志（由 crontab 重定向） |
| Obsidian 日报 | `.../每日呈报/YYYY-MM-DD-GitHub淘金日报.md` |

---

## 四、整体流程

```mermaid
flowchart TD
    A[cron 每天 07:00] --> B[run_daily.sh<br/>PATH/HOME/flock]
    B --> C[daily_report.py]
    C --> D[1. 抓取候选]
    D --> D1[GitHub Trending daily<br/>14 个 + stars today]
    D --> D2[Search API 6 条查询<br/>新建高星 + 三方向补充]
    D1 --> E[2. 硬过滤<br/>成人/黑客/刷星盗版/空壳/fork]
    D2 --> E
    E --> F[3. 方向匹配打分<br/>AI / 视频 / 效率]
    F --> G[4. 排序<br/>涨星速度 + 总量 + 匹配度]
    G --> H[5. 每方向前 4 名<br/>共约 12 个 → 抓 README 复核]
    H --> H2[5.5 安全警示降权]
    H2 --> I[6. 规则选品 + 规则生成三句大白话<br/>零 token、不调用 AI]
    I --> J[7. 写 Obsidian 一页日报<br/>+ 运行记录 + 更新星数快照]
```

### 1. 抓取候选

- **GitHub Trending 日榜**：抓 `https://github.com/trending?since=daily` HTML，解析仓库名、`N stars today`、描述、语言；再用 `/repos/{full_name}` 补全元数据（创建时间、许可证、fork 数等）。
- **GitHub Search API**（6 条查询，间隔 1.2s，避免触发 10 次/分钟限速）：

| 来源标签 | 查询 | 条数 |
|---|---|---|
| new | `created:>7天前 stars:>=30` 按 star 排序 | 100 |
| ai | `AI in:name,description,topics created:>30天前 stars:>=100` | 50 |
| video | `video in:name,description,topics created:>30天前 stars:>=50` | 50 |
| video | `视频 in:name,description created:>30天前 stars:>=20` | 30 |
| prod | `productivity in:name,description,topics created:>30天前 stars:>=50` | 50 |
| prod | `效率 in:name,description created:>30天前 stars:>=20` | 30 |

- 去重合并后约 280 个候选；同时读 `data/star_history.json`，有前一天快照的算出**真实 24h 涨星**。
- 可选：环境变量 `GITHUB_TOKEN` / `GH_TOKEN` 可提升 API 配额。

### 2. 硬过滤（命中即剔除，并计入「今日过滤记录」）

| 类别 | 规则常量 | 拦截内容 / 特征 |
|---|---|---|
| 成人内容 | `ADULT_RE`、`ADULT_CTX_RE` | porn/nsfw/hentai/uncensored/18+/ai girlfriend、成人/色情/福利姬 等 |
| 黑客/破解 | `HACKER_RE` | jailbreak/破甲/越狱/破解/渗透/pentest/exploit/keygen/bypass/外挂/木马/CVE-xxxx/逆向破解/反编译 等 |
| 刷星/广告/盗版 | `SPAM_RE`、`is_warez_spam()` | 互star/刷星/求star/USDT/VCC/airdrop/邀请码 等；**批量伪造的盗版软件下载站**（无许可证 + 0 fork + topic 堆砌 download/portable/tutorial 等，或 topic 含 patched/cracked/repack/keygen 等强特征） |
| 无关列表 | `IRRELEVANT_RE` | awesome list / roadmap / interview questions 等 |
| fork/归档 | 字段判断 | `fork == true` 或 `archived == true` |
| 空壳无内容 | 体积 + README 判定 | `size==0` 且描述极短直接剔；**没写描述的先抓 README**，README 也几乎没有实质文字才剔 |

> 2026-12-26 实测剔除：成人 10、黑客 16、刷星/盗版 63、空壳 1、方向不符 37（283 → 156 个相关候选）。

### 3. 方向匹配（`classify()`）

- 三套关键词表：`AI_TERMS`、`VIDEO_TERMS`、`PROD_TERMS`（中英文混合，带权重）；
- 打分 = 名称 ×2.0 + topics ×1.5 + 描述 ×1.0 + README（若已抓）×0.6；
- 最高分需 **≥ 1.0** 才算方向对口，取最高分作为主方向；
- 特殊修正：动态壁纸类（含 wallpaper/壁纸）不算视频创作，视频分 ×0.25；
- 完全没有方向分的归入「方向不符」。

### 4. 排序（`enrich_metrics()`）

```
rank_score = 1.2*log1p(max(今日涨星, 24h涨星))
           + 0.8*log1p(min(日均涨星, 5000))
           + 0.45*log1p(总星数)
           + 0.25*min(方向匹配分, 8)
           + 0.7*(是否在 Trending 榜)
```

- 今日涨星：Trending 的 `stars today`；或历史快照差值；都没有则用新建项目的「日均涨星」。
- 日报中涨星展示优先级：`今日 +N` → `近 24h +N` → `日均 +N`。

### 5. README 复核与安全信号

- 按主方向取前 4 名、合计最多 12 个，抓 `raw.githubusercontent.com` 的 README（按默认分支、main、master 依次尝试若干常见文件名）；
- README 再做一次成人/黑客/垃圾/空壳判定，不通过则剔除；
- 提取安全信号 `safety_flags`：
  - 出现 `curl ... | bash` / `wget ... | sh` / `iwr ... | iex` 一键安装脚本；
  - 没标开源许可证；
  - 创建 ≤3 天就 ≥300 星（热度可能有水分）；
  - 无语言且仓库极小（几乎没源码）；
- 合格候选不足 5 个时，会自动从剩余候选继续抓 README 补齐。

### 6. 规则选品 + 三句大白话（零 token，不调用任何 AI）

- **安全警示降权**：README 复核后有 `safety_flags` 的仓库，`rank_score -= 0.8 × flag 数`，避免「刚爆火 1 天 + 一键安装脚本」的仓库霸榜。
- **选品 `pick_projects()`**：每个方向先保底取第 1 名 → 再按综合分从高到低补满 5 个（每个方向最多 2 个）→ 某方向没候选时放宽上限。
- **第一句 `what`**：
  - 描述含中文 → 直接用描述（截断到约 95 字）；
  - 英文描述 → 按 `WHAT_RULES` 规则表匹配：UI/UX 设计技能、代码审查、新闻雷达、生成式 UI、游戏美术、Agent 技能/提示词、代码做电影短片、AI 画图/视频、无头浏览器、AI 智能体、聊天助手、文档解析、字幕、剪辑、动画、录屏、办公工作台、桌面灵动岛/任务栏、笔记、启动器、剪贴板、截图、自动化、下载 等；
  - 都不匹配 → `一个用 {语言} 写的{方向}工具：{英文简介}`。
- **第二句 `useful`**：按 `USE_RULES` 同套子类型给具体用处（如 UI/UX → 做网页小程序时 AI 把界面做得更专业），否则用方向通用话术 `USEFUL_CAT_FALLBACK`。
- **第三句 `safe`**：按许可证、`safety_flags`（curl|bash 一键脚本、无许可证、刚创建就暴涨、无源码）、开源年限、星数自动生成。
- 输出结构：`what / useful / safe / category`，直接对应日报三条 bullet。
- 不再有任何 LLM 调用、prompt、JSON 解析或降级链；`--no-llm`、`GTH_LLM_BACKEND`、`logs/llm-raw-*` 均已删除。

### 7. 写日报

- 路径：`/home/thomas/Documents/Obsidian Vault/每日呈报/{日期}-GitHub淘金日报.md`（目录不存在会自动创建）；
- 一页结构：
  - YAML frontmatter（date、类型、tags）
  - `# GitHub 淘金日报 · 日期`
  - `> [!info] 今日速览` callout
  - `## 今日精选 5 个`：每个含标题链接、`方向 · ⭐星数 · 涨星 · 语言 · 许可证 · owner/repo`、三句大白话
  - `## 今日过滤记录`：抓取量、各类剔除数、入选前候选数、摘要方式
  - 前后一天 Obsidian 双链（`[[YYYY-MM-DD-GitHub淘金日报|← 前一天]]`）与生成时间、安全免责声明
- 同时写 `logs/run-日期.json`，并更新 `data/star_history.json`（保留 30 天）。
- `--dry-run` 只打印不写文件；`--fresh` 忽略缓存重新抓；`--date YYYY-MM-DD` 可指定日期。

---

## 五、定时任务

### crontab（已安装）

```cron
MAILTO=""
0 7 * * * /home/thomas/projects/github-treasure-hunter/run_daily.sh >> /home/thomas/projects/github-treasure-hunter/logs/cron.log 2>&1
```

### `run_daily.sh` 内容要点

```bash
export HOME="/home/thomas"
export PATH="/usr/local/bin:/usr/bin:/bin"
export LANG="zh_CN.UTF-8"; export LC_ALL="C.UTF-8"
cd "$(dirname "$(readlink -f "$0")")"
mkdir -p logs data
exec /usr/bin/flock -n /tmp/github-treasure-hunter.lock /usr/bin/python3 daily_report.py "$@"
```

### 验证记录

1. **临时 cron 实测**：追加一条 1 分钟后的临时任务 → `logs/cron-test.log` 出现完整流程并成功写入日报 → 删除临时条目，只保留 7 点正式任务。
2. **干净环境实测**：`env -i HOME=/home/thomas PATH=/usr/bin:/bin ... run_daily.sh` 同样跑通（验证 wrapper 的 PATH/环境变量自给自足）。
3. **freehand 后端实测**（历史）：干净环境下日志显示 `AI 摘要来源：freehand CLI`，37.8 秒完成。
4. **2026-12-27 07:00 cron 自动运行成功**：生成 `2026-12-27-GitHub淘金日报.md`（当时仍为 freehand 版）。
5. **去 AI 化后实测**：改为纯规则脚本后 `--fresh` 约 15 秒、缓存模式约 9 秒完成，日报正常生成。

---

## 六、2026-12-26 首次运行结果

- 候选：Trending 14 + 搜索 289 条 → 去重 283 个
- 剔除：成人 10、黑客 16、刷星/盗版 63、空壳 1、方向不符 37
- 方向相关候选：156 个
- 入选 5 个：
  1. `ccch1mneyyy/dsh-Go`（AI 工具，⭐78,416，今日 +2,375）
  2. `nextlevelbuilder/ui-ux-pro-max-skill`（AI 工具，⭐172,061，今日 +1,962）
  3. `garycaogan/gary-hometown-3d`（视频创作，⭐363，日均 +177）
  4. `mrnote-ai/MRNote`（效率神器，⭐4,361，日均 +183）
  5. `Rover1218/PixelPerch`（效率神器，⭐2,238，日均 +118）
- 日报文件：`/home/thomas/Documents/Obsidian Vault/每日呈报/2026-12-26-GitHub淘金日报.md`

---

## 七、迭代与踩坑记录（按时间顺序）

1. **初版搭建**：确认 vault、时区、cron、GitHub 接口、AI CLI 后，写 `daily_report.py` + `run_daily.sh`，首次 `--fresh` 运行成功（44 秒，LLM 成功）。
2. **误伤修复**：
   - `sql injection` 把阿里的 `open-code-review`（检测 SQL 注入的功能）误判为黑客工具 → 从 `HACKER_RE` 移除该词；
   - 中文「逆向」把视频技能包 `GPT-code-video-skills`（“视频逆向拆解”）误判 → 改为只匹配「逆向破解/工程/协议/游戏/软件/app」；
   - `frame-rust`（动态壁纸）被 “video” 关键词归为视频创作 → 加 wallpaper 降权规则 + 主方向阈值 1.0。
3. **盗版软件刷星识别**：视频/效率搜索混入大量批量伪造仓库（Red Giant、VideoCopilot、Waves 等，星数 120~450，全是 Rust 标记、0 fork、无许可证、20 个堆砌 topic）→ 新增 `is_warez_spam()`（强特征 topic 直接判垃圾；或 无许可证+0 fork+≥8 topics 且 ≥3 个下载/教程/便携类 topic）；验证 54 个批量假仓库全中、litellm/PawMuse/PixelPerch 等正常项目零误伤。
4. **无描述仓库误判空壳**：MiniMax 等仓库因没写简介被直接判空壳 → 改为先抓 README，有实质内容且能分类就保留。
5. **LLM JSON 偶发解析失败**：一次 freehand/Claude 输出带代码围栏/额外文字导致解析失败、降级成模板 → 增强 `extract_json_array()`（去围栏、从任意 `[`/`{` 用 `raw_decode` 尝试）、AI 原文落盘 `logs/llm-raw-日期.txt`、提示词补“只输出 JSON”。
6. **前后日链接 bug**：文件名 `2026-12-26-...` 与日期 `2026-12-26` 比较时把自己当成“后一天” → 改为只比较前 10 位日期并排除自身。
7. **降级文案瑕疵**：模板句子自带标签导致重复「它是干什么的：它是干什么的：」；“创建才 0 天”；截断后「…。」 → 全部修正。
8. **AI 后端切换（用户提出）**：确认 `freehand -p - --json` 可用后，改为 freehand 首选、claude 备用、模板兜底；README/注释同步更新并复测通过。
9. **去 AI 化 / 零 token（用户提出）**：移除 freehand、claude、prompt、JSON 解析和降级链，改为 `WHAT_RULES` / `USE_RULES` / `generate_sentences()` 纯规则生成三句大白话；`pick_projects()` 确定性选品；新增安全警示降权；补过滤盗版仓库（topics 也参与 windows/desktop 判断，修复漏网）和视频合集类无关仓库；`run_daily.sh` 不再加载 `claude-env.sh`；重写 README、更新本文档；复测通过。

---

## 八、日常运维手册

```bash
cd /home/thomas/projects/github-treasure-hunter

./run_daily.sh                # 立刻生成今天的日报（会覆盖当天已有文件）
./run_daily.sh --dry-run      # 只打印，不写文件
./run_daily.sh --fresh        # 忽略本地缓存，重新抓 GitHub

crontab -l                    # 查看定时任务
crontab -e                    # 改时间（改 0 7 * * * 即可）
tail -f logs/cron.log         # 看 cron 运行日志
```

**常见调整位置（都在 `daily_report.py` 顶部）：**

| 想改什么 | 改哪里 |
|---|---|
| 方向关键词 | `AI_TERMS` / `VIDEO_TERMS` / `PROD_TERMS` |
| 成人/黑客/刷星/盗版规则 | `ADULT_RE` / `HACKER_RE` / `SPAM_RE` / `is_warez_spam()` |
| 报告目录 | 环境变量 `GTH_REPORT_DIR` 或 `VAULT_REPORT_DIR` |
| 搜索范围/阈值 | `fetch_all_candidates()` 里的 `queries` 列表 |
| 每方向送审数量 | `main()` 里的 `per_cat >= 4` / `len(shortlist) >= 12` |
| 大白话措辞 | `WHAT_RULES` / `USE_RULES` / `USEFUL_CAT_FALLBACK` |

**注意点**

- 无 GitHub token 时每天约 20 次 API 调用，在未登录限额内；若某天被限速，脚本会跳过失败请求、用剩余数据继续，不会崩。
- 不消耗任何 AI token：三句大白话全部由本地规则生成（日报「过滤记录」注明「本地规则脚本自动生成（零 token）」）。
- 安全判断来自自动检查和规则脚本，仅供参考；日报末尾已附免责提示。
