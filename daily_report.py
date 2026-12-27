#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GitHub 淘金日报 —— 每天 07:00 自动运行
数据源：GitHub Trending(daily) + GitHub Search API
流程：抓取 -> 去重 -> 硬过滤(成人/黑客/刷星/空壳) -> 方向匹配 -> 排序 -> 读 README
      -> AI 写三句大白话(失败则模板降级) -> 写入 Obsidian「每日呈报」
"""
import argparse
import hashlib
import html as html_lib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent
VAULT_REPORT_DIR = Path(os.environ.get(
    "GTH_REPORT_DIR", "/home/thomas/Documents/Obsidian Vault/每日呈报"))
DATA_DIR = PROJECT_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
LOG_DIR = PROJECT_DIR / "logs"
HISTORY_FILE = DATA_DIR / "star_history.json"
UA = "Mozilla/5.0 (X11; Linux x86_64) github-treasure-hunter/1.0"
GH_API = "https://api.github.com"
SEARCH_SLEEP = 1.2

CAT_LABELS = {"ai": "AI 工具", "video": "视频创作", "prod": "效率神器"}
LABEL_TO_CAT = {v: k for k, v in CAT_LABELS.items()}
CAT_ORDER = ["ai", "video", "prod"]

# --------------------------------------------------------------------------
# 关键词
# --------------------------------------------------------------------------
AI_TERMS = {
    "ai": 1.2, "artificial intelligence": 1.5, "llm": 1.5, "llms": 1.5, "gpt": 1.3,
    "chatgpt": 1.3, "claude": 1.2, "codex": 1.2, "gemini": 1.2, "deepseek": 1.2,
    "openai": 1.2, "anthropic": 1.2, "agent": 1.0, "agents": 1.0, "ai agent": 1.8,
    "ai agents": 1.8, "mcp": 1.2, "prompt": 1.0, "prompts": 1.0, "rag": 1.0,
    "chatbot": 1.0, "copilot": 1.1, "comfyui": 1.5, "stable diffusion": 1.5,
    "diffusion": 1.0, "text to image": 1.2, "text to video": 1.4, "image generation": 1.2,
    "video generation": 1.2, "machine learning": 1.0, "deep learning": 1.0,
    "neural": 1.0, "ollama": 1.2, "langchain": 1.2, "llama": 1.0, "qwen": 1.0,
    "fine tune": 1.0, "finetune": 1.0, "embedding": 0.8, "vector database": 1.0,
    "agent skill": 1.8, "agent skills": 1.8, "claude skill": 1.6, "claude skills": 1.6,
    "codex skill": 1.6, "skill": 0.5, "skills": 0.5, "model": 0.5, "models": 0.5,
    "人工智能": 1.5, "大模型": 1.5, "智能体": 1.5, "提示词": 1.3, "模型": 0.6,
    "生成式": 1.2, "ai工具": 1.5, "ai 工具": 1.5, "ai应用": 1.3, "ai 应用": 1.3,
}
VIDEO_TERMS = {
    "video": 1.3, "videos": 1.3, "video editing": 1.8, "ffmpeg": 1.3, "subtitle": 1.3,
    "subtitles": 1.3, "剪辑": 1.6, "字幕": 1.5, "视频": 1.5, "short video": 1.3,
    "shorts": 0.8, "reels": 0.8, "tiktok": 1.0, "youtube": 0.8, "bilibili": 1.0,
    "抖音": 1.0, "快手": 1.0, "小红书": 1.0, "storyboard": 1.4, "分镜": 1.5,
    "animation": 1.0, "动画": 1.2, "mv": 1.3, "music video": 1.8, "film": 1.0,
    "电影": 1.0, "短片": 1.2, "拍摄": 1.0, "录屏": 1.5, "screen recorder": 1.5,
    "screen recording": 1.5, "live stream": 1.0, "直播": 1.0, "avatar video": 1.3,
    "数字人": 1.3, "lip sync": 1.2, "口播": 1.5, "画风": 1.2, "运镜": 1.3,
    "转场": 1.0, "后期": 1.0, "rendering": 0.6, "渲染": 0.8, "vlog": 1.0,
}
PROD_TERMS = {
    "productivity": 1.6, "效率": 1.5, "效率工具": 1.8, "obsidian": 1.3, "notion": 1.0,
    "note taking": 1.4, "notes": 0.9, "note": 0.6, "笔记": 1.3, "todo": 1.2,
    "to do": 1.0, "待办": 1.3, "task": 0.6, "tasks": 0.6, "任务管理": 1.3,
    "automation": 1.2, "自动化": 1.3, "workflow": 1.0, "工作流": 1.2,
    "clipboard": 1.2, "剪贴板": 1.4, "screenshot": 1.0, "截图": 1.3, "ocr": 1.0,
    "pdf": 0.7, "launcher": 1.0, "启动器": 1.2, "taskbar": 1.0, "dock": 0.8,
    "菜单栏": 1.2, "menu bar": 1.2, "hotkey": 1.0, "hotkeys": 1.0, "快捷键": 1.4,
    "rss": 1.0, "bookmark": 1.0, "书签": 1.2, "calendar": 1.0, "日历": 1.2,
    "email": 0.7, "邮件": 1.0, "download manager": 1.4, "下载": 0.8,
    "file manager": 1.2, "文件管理": 1.2, "knowledge base": 1.2, "知识库": 1.2,
    "second brain": 1.4, "第二大脑": 1.4, "pomodoro": 1.2, "番茄钟": 1.3,
    "utility": 0.6, "utilities": 0.6, "小工具": 1.0, "工具": 0.4,
    "command palette": 1.2, "window manager": 1.2, "窗口管理": 1.2, "reader": 0.8,
    "阅读": 0.8, "markdown": 0.5, "搜索": 0.4, "search": 0.3,
}

# --------------------------------------------------------------------------
# 硬过滤正则（成人 / 黑客 / 刷星垃圾 / 空壳）
# --------------------------------------------------------------------------
ADULT_RE = re.compile(r"""
    \b(?:porn|porno|xxx|nsfw|hentai|erotic|erotica|onlyfans|r18|jav|nude|nudes|nudity|
        milf|bdsm|escort|sexy|uncensored|nsfl|nsfw18|18\+|ai\s*girlfriend|girlfriend\s+(?:photo|video))\b
    |18\s*禁|成人(?:内容|视频|图片|影视|网站|ai|向)?|色情|裸(?:照|聊|体)|黄片|黄网|约炮|福利姬|
     涩图|里番|无码|做爱|自慰|情色|不雅
""", re.I | re.X)
# 单独的 adult/sex 容易误伤（如 adult education），仅在搭配内容词时拦截
ADULT_CTX_RE = re.compile(
    r"\b(?:adult|sex)\s*(?:content|video|videos|image|images|photo|photos|only|ai|generator|chat|site|tube|star)\b",
    re.I)

HACKER_RE = re.compile(r"""
    \b(?:jailbreak|jailbroken|jailbreaking|keygen|crack|cracked|cracking|exploit|exploits|
        pentest|pentesting|hacking|hacker|hackers|hacktool|bypass|bypasses|cheat|cheats|
        cheatengine|phishing|stealer|infostealer|trojan|malware|ransomware|spyware|rootkit|
        ddos|decompiler|decompile|deobfuscator|doxing|doxxing|reverse\s+engineer(?:ing)?|
        privilege\s+escalation|brute\s*force|credential\s+stuffing)\b
    |cve-\d{4}|破甲|越狱|破解|免杀|渗透|黑客|外挂|钓鱼|木马|撞库|脱壳|提权|反编译|
     逆向(?:破解|工程|协议|游戏|软件|app)|挂机脚本|引流脚本|抢购脚本|秒杀脚本|验证码识别|
     绕过(?:付费|限制|验证|检测)|盗号|免登录
""", re.I | re.X)

SPAM_RE = re.compile(r"""
    \b(?:usdt|vcc|airdrop|airdrops|coregold|star\s*for\s*star|free\s+stars?|
        star\s+exchange|stars?\s+exchange|referral\s+code|invite\s+code|seed\s+phrase|
        crypto\s+wallet|wallet\s+drainer|token\s+sale|presale)\b
    |互star|互赞|互粉|刷星|刷star|求star|求星|空投|邀请码|注册送|代充|充值卡|薅羊毛|
     免费领|拉新|返利|钱包助记词|助记词|引流|加微信|联系方式
""", re.I | re.X)

# 批量伪造的“盗版软件下载站”仓库：无许可证 + 0 fork + 大量堆砌 download/portable/tutorial 类 topic
WAREZ_TOPIC_RE = re.compile(
    r"(?:^|-)(?:download|portable|tutorial|review|latest|full|free|windows-11|pc|desktop|"
    r"demo|guide|setup|mod|version|windows|app|software|plugin|vst|vst3)(?:-|$)", re.I)


WAREZ_STRONG_RE = re.compile(
    r"(?:^|-)(?:crack|cracked|patched|repack|preactivated|activator|keygen|serial|torrent|"
    r"full-version|free-download|unlocked)(?:-|$)", re.I)


def is_warez_spam(c):
    topics = c.get("topics") or []
    if c.get("license") or (c.get("forks") or 0) != 0:
        return False
    if any(WAREZ_STRONG_RE.search(t) for t in topics):
        return True
    if len(topics) < 8:
        return False
    text = " ".join([c.get("description") or "", c.get("name") or "", " ".join(topics)])
    if not re.search(r"windows|desktop|for the|portable|premium|\bpro\b", text, re.I):
        return False
    soft = sum(1 for t in topics if WAREZ_TOPIC_RE.search(t))
    return soft >= 3


IRRELEVANT_RE = re.compile(
    r"\b(?:awesome\s+list|curated\s+list|interview\s+questions?|roadmap|cheat\s*sheet\s+for|"
    r"video\s+museum|collection\s+of\s+(?:videos?|clips))\b|视频合集|资源合集|资源收集|收录.*视频",
    re.I)


# --------------------------------------------------------------------------
# 工具函数
# --------------------------------------------------------------------------
def log(msg):
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] {msg}", flush=True)


def ensure_dirs():
    for d in (DATA_DIR, CACHE_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def http_get(url, timeout=20, headers=None, retries=2):
    hdrs = {"User-Agent": UA, "Accept": "application/vnd.github+json"}
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token and "api.github.com" in url:
        hdrs["Authorization"] = f"Bearer {token}"
    if headers:
        hdrs.update(headers)
    last_err = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, headers=hdrs)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read().decode("utf-8", errors="replace"), r.status
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="replace")
            except Exception:
                pass
            if e.code in (403, 429) and ("rate limit" in body.lower() or "secondary" in body.lower()):
                log(f"GitHub 限速，跳过：{url[:90]} ({e.code})")
                return None, e.code
            last_err = f"HTTP {e.code}"
            if e.code == 404:
                return None, 404
        except Exception as e:
            last_err = str(e)
        time.sleep(1.5 * (attempt + 1))
    log(f"请求失败 {url[:90]} -> {last_err}")
    return None, None


def cached_json(url, ttl=3600, fresh=False):
    key = hashlib.sha1(url.encode()).hexdigest()[:20]
    path = CACHE_DIR / f"{key}.json"
    if not fresh and path.exists() and (time.time() - path.stat().st_mtime) < ttl:
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            pass
    text, status = http_get(url)
    if not text:
        return None
    try:
        data = json.loads(text)
    except Exception:
        return None
    try:
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    except Exception:
        pass
    return data


def fmt_stars(n):
    return f"{int(n):,}"


def term_hits(text, terms):
    """返回命中的关键词权重和（每个词只计一次）"""
    score = 0.0
    for kw, w in terms.items():
        k = kw.lower()
        if re.search(r"[a-z0-9]", k):
            pat = r"(?<![a-z0-9])" + re.escape(k) + r"(?:s|es)?(?![a-z0-9])"
            if re.search(pat, text):
                score += w
        else:
            if k in text:
                score += w
    return score


def classify(c):
    """根据名称/描述/topics（以及已抓到的 README）给三个方向打分，返回 {cat: score} 与主方向"""
    name = (c.get("name") or "").lower().replace("-", " ").replace("_", " ")
    desc = (c.get("description") or "").lower()
    readme = (c.get("readme_clean") or "").lower()[:2500]
    topics = " ".join(c.get("topics") or []).lower().replace("-", " ")
    scores = {}
    for cat, terms in (("ai", AI_TERMS), ("video", VIDEO_TERMS), ("prod", PROD_TERMS)):
        s = 2.0 * term_hits(name, terms) + 1.5 * term_hits(topics, terms) \
            + 1.0 * term_hits(desc, terms) + 0.6 * term_hits(readme, terms)
        if s > 0:
            scores[cat] = round(s, 2)
    # 动态壁纸/桌面美化只是“支持视频格式”，不算视频创作
    combined = name + " " + desc + " " + topics
    if "wallpaper" in combined or "壁纸" in combined:
        strong_video = re.search(r"video editing|剪辑|字幕|subtitle|storyboard|分镜|rendering|渲染|filmmaking", combined)
        if not strong_video and "video" in scores:
            scores["video"] = round(scores["video"] * 0.25, 2)
            if scores["video"] <= 0:
                scores.pop("video", None)
    c["cat_scores"] = scores
    best = max(scores, key=scores.get) if scores else None
    c["primary"] = best if (best and scores[best] >= 1.0) else None
    return scores


def clean_readme(text):
    t = re.sub(r"<!--.*?-->", " ", text, flags=re.S)
    t = re.sub(r"```.*?```", " ", t, flags=re.S)
    t = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", t)
    t = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", t)
    t = re.sub(r"<[^>]+>", " ", t)
    t = re.sub(r"[#>*_`|~]+", " ", t)
    t = re.sub(r"\s+", " ", t)
    return t.strip()


def alnum_len(s):
    return sum(1 for ch in s if ch.isalnum())


# --------------------------------------------------------------------------
# 1. 抓取
# --------------------------------------------------------------------------
def fetch_trending(fresh=False):
    cache_file = CACHE_DIR / f"trending-{datetime.now().strftime('%Y%m%d%H')}.html"
    raw = None
    if not fresh and cache_file.exists() and (time.time() - cache_file.stat().st_mtime) < 3600:
        raw = cache_file.read_text(encoding="utf-8", errors="ignore")
    if not raw:
        raw, status = http_get("https://github.com/trending?since=daily", timeout=25,
                               headers={"Accept": "text/html"})
        if raw:
            cache_file.write_text(raw, encoding="utf-8")
    if not raw:
        log("Trending 页面抓取失败，仅使用搜索数据")
        return []
    out = []
    arts = re.findall(r'<article class="Box-row">(.*?)</article>', raw, re.S)
    for a in arts:
        m = re.search(r'<h2[^>]*>.*?href="/([^"/?#]+/[^"/?#]+)"', a, re.S)
        if not m:
            continue
        full = m.group(1).strip()
        st = re.search(r"([\d,]+)\s*stars today", a)
        desc_m = re.search(r'<p class="col-9[^"]*"[^>]*>(.*?)</p>', a, re.S)
        desc = ""
        if desc_m:
            desc = html_lib.unescape(re.sub(r"<[^>]+>", "", desc_m.group(1))).strip()
            desc = re.sub(r"\s+", " ", desc)
        lang_m = re.search(r'itemprop="programmingLanguage">(.*?)<', a)
        out.append({
            "full_name": full,
            "stars_today": int(st.group(1).replace(",", "")) if st else None,
            "trending_desc": desc,
            "trending_lang": lang_m.group(1) if lang_m else None,
        })
    log(f"Trending 抓到 {len(out)} 个项目")
    return out


def search_repos(q, sort="stars", per_page=50, fresh=False):
    params = urllib.parse.urlencode({"q": q, "sort": sort, "order": "desc", "per_page": per_page})
    url = f"{GH_API}/search/repositories?{params}"
    data = cached_json(url, ttl=1800, fresh=fresh)
    if data is None:
        log(f"搜索失败：{q}")
        return []
    items = data.get("items") or []
    log(f"搜索 [{q[:58]}] -> {len(items)} 条 (total {data.get('total_count')})")
    return items


def item_to_candidate(it, source):
    lic = (it.get("license") or {}).get("spdx_id")
    if lic in ("NOASSERTION", "NOASSERTION"):
        lic = None
    owner = it.get("owner") or {}
    return {
        "full_name": it.get("full_name"),
        "name": it.get("name") or (it.get("full_name") or "").split("/")[-1],
        "html_url": it.get("html_url") or f"https://github.com/{it.get('full_name')}",
        "description": (it.get("description") or "").strip(),
        "topics": it.get("topics") or [],
        "language": it.get("language"),
        "license": lic,
        "created_at": it.get("created_at"),
        "pushed_at": it.get("pushed_at"),
        "stars": int(it.get("stargazers_count") or 0),
        "forks": int(it.get("forks_count") or 0),
        "fork": bool(it.get("fork")),
        "archived": bool(it.get("archived")),
        "size": int(it.get("size") or 0),
        "default_branch": it.get("default_branch") or "main",
        "owner_type": owner.get("type") or "User",
        "sources": {source},
        "stars_today": None,
        "delta_24h": None,
    }


def fetch_all_candidates(now, fresh=False):
    cands = {}

    def add(c, source):
        fn = c.get("full_name")
        if not fn:
            return
        if fn in cands:
            cands[fn]["sources"].add(source)
            for k in ("description", "topics", "language", "license", "created_at", "stars",
                      "forks", "size", "default_branch", "owner_type", "pushed_at"):
                if not cands[fn].get(k) and c.get(k):
                    cands[fn][k] = c[k]
        else:
            cands[fn] = c

    # --- Trending ---
    trending = fetch_trending(fresh=fresh)
    for t in trending:
        full = t["full_name"]
        repo = cached_json(f"{GH_API}/repos/{full}", ttl=1800, fresh=fresh)
        if repo:
            c = item_to_candidate(repo, "trending")
        else:
            c = {
                "full_name": full, "name": full.split("/")[-1],
                "html_url": f"https://github.com/{full}", "description": t["trending_desc"],
                "topics": [], "language": t["trending_lang"], "license": None,
                "created_at": None, "pushed_at": None, "stars": 0, "forks": 0,
                "fork": False, "archived": False, "size": 100, "default_branch": "main",
                "owner_type": "User", "sources": set(),
            }
        c["stars_today"] = t["stars_today"]
        c["sources"].add("trending")
        add(c, "trending")
    log(f"Trending 补全后共 {len(cands)} 个候选")

    # --- 搜索池 ---
    day7 = (now - timedelta(days=7)).strftime("%Y-%m-%d")
    day30 = (now - timedelta(days=30)).strftime("%Y-%m-%d")
    queries = [
        ("new", f"created:>{day7} stars:>=30", 100),
        ("ai", f"AI in:name,description,topics created:>{day30} stars:>=100", 50),
        ("video", f"video in:name,description,topics created:>{day30} stars:>=50", 50),
        ("video", f"视频 in:name,description created:>{day30} stars:>=20", 30),
        ("prod", f"productivity in:name,description,topics created:>{day30} stars:>=50", 50),
        ("prod", f"效率 in:name,description created:>{day30} stars:>=20", 30),
    ]
    search_count = 0
    for source, q, per in queries:
        items = search_repos(q, per_page=per, fresh=fresh)
        search_count += len(items)
        for it in items:
            add(item_to_candidate(it, f"search-{source}"), f"search-{source}")
        time.sleep(SEARCH_SLEEP)
    log(f"搜索共返回 {search_count} 条，去重后候选池 {len(cands)} 个")
    return cands, {"trending_raw": len(trending), "search_raw": search_count}


# --------------------------------------------------------------------------
# 2. 硬过滤 + 方向匹配 + 排序
# --------------------------------------------------------------------------
def hard_screen(c, now):
    text = " ".join([
        c.get("name") or "", c.get("description") or "", " ".join(c.get("topics") or [])
    ]).lower()
    if c.get("fork"):
        return "fork/archived"
    if c.get("archived"):
        return "fork/archived"
    if ADULT_RE.search(text) or ADULT_CTX_RE.search(text):
        return "adult"
    if HACKER_RE.search(text):
        return "hacker"
    if SPAM_RE.search(text) or is_warez_spam(c):
        return "spam"
    if IRRELEVANT_RE.search(text):
        return "irrelevant"
    if c.get("size", 0) == 0 and len(c.get("description") or "") < 10:
        return "nocontent"
    return None


def enrich_metrics(c, now, history):
    created = None
    if c.get("created_at"):
        try:
            created = datetime.fromisoformat(c["created_at"].replace("Z", "+00:00"))
        except Exception:
            created = None
    age_days = None
    if created:
        age_days = max((now - created).total_seconds() / 86400.0, 0.25)
    c["age_days"] = age_days
    c["stars_per_day"] = (c["stars"] / age_days) if (age_days and c["stars"]) else 0.0

    # 本地历史快照 → 真实 24h 涨星
    h = history.get(c["full_name"])
    delta = None
    if h and isinstance(h, dict) and h.get("stars") is not None:
        elapsed_days = (now.timestamp() - float(h.get("ts", 0))) / 86400.0
        if elapsed_days >= 0.25:
            delta = max(c["stars"] - int(h["stars"]), 0)
            c["delta_24h"] = round(delta / elapsed_days) if elapsed_days > 0 else delta
    scores = classify(c)
    # 排序分：涨星速度为主，总量和方向匹配为辅
    v = max(c.get("stars_today") or 0, c.get("delta_24h") or 0, 0)
    speed = 1.2 * math.log1p(v) + 0.8 * math.log1p(min(c["stars_per_day"], 5000))
    base = 0.45 * math.log1p(c["stars"])
    rel = 0.25 * min(scores.get(c.get("primary") or "", 0), 8) if scores else 0
    trend_bonus = 0.7 if "trending" in c["sources"] else 0.0
    c["rank_score"] = round(speed + base + rel + trend_bonus, 3)
    return c


# --------------------------------------------------------------------------
# 3. README
# --------------------------------------------------------------------------
def fetch_readme(c):
    if c.get("readme_loaded"):
        return None
    c["readme_loaded"] = True
    full = c["full_name"]
    branch = c.get("default_branch") or "main"
    branches = [branch]
    for b in ("main", "master"):
        if b not in branches:
            branches.append(b)
    names = ["README.md", "readme.md", "README.MD", "Readme.md", "README.rst", "README.txt"]
    tried = set()
    raw = None
    for br in branches:
        for fn in names:
            if fn in tried and br != branch:
                continue
            url = f"https://raw.githubusercontent.com/{full}/{br}/{fn}"
            text, status = http_get(url, timeout=12, headers={"Accept": "text/plain"}, retries=0)
            if text and status == 200:
                raw = text
                break
        if raw:
            break
        tried.update(names[:2])
    c["readme_raw"] = raw or ""

    # README 层面的成人/黑客/垃圾过滤 + 空壳检测
    low = (raw or "").lower()
    if ADULT_RE.search(low) or ADULT_CTX_RE.search(low):
        return "adult"
    if HACKER_RE.search(low) and re.search(r"jailbreak|破甲|破解|渗透|exploit|keygen|cheat|bypass|逆向|外挂|钓鱼|木马|免杀",
                                             (c.get("name", "") + " " + c.get("description", "")).lower()):
        return "hacker"
    if SPAM_RE.search(low):
        return "spam"
    cleaned = clean_readme(raw or "")
    c["readme_clean"] = cleaned
    if alnum_len(cleaned) < 60 and len(c.get("description") or "") < 25:
        return "nocontent"

    # 安全信号
    flags = []
    if re.search(r"(?:curl|wget)[^\n|]{0,200}\|\s*(?:sudo\s+)?(?:ba|z|k)?sh\b|"
                 r"(?:iwr|irm|Invoke-WebRequest|Invoke-RestMethod)[^\n]{0,200}\|\s*(?:iex|bash)",
                 raw or "", re.I):
        flags.append("README 给了一键安装脚本（curl | bash 之类），装之前要看清脚本内容")
    if not c.get("license"):
        flags.append("仓库没有标注开源许可证")
    age = c.get("age_days")
    if age is not None and age <= 3 and c["stars"] >= 300:
        age_txt = "不到 1 天" if age < 1 else f"{age:.0f} 天"
        flags.append(f"项目创建才 {age_txt}就涨到 {c['stars']:,} 星，热度可能有水分")
    if c.get("language") in (None, "") and c.get("size", 0) < 50:
        flags.append("仓库几乎没有源代码（可能只放了文档或安装包）")
    c["safety_flags"] = flags
    c["safety_level"] = "caution" if flags else "ok"
    return None


# --------------------------------------------------------------------------
# 4. 规则选品 + 三句大白话（纯本地规则，不调用任何 AI，零 token）
# --------------------------------------------------------------------------
CAT_NOUN = {"ai": "AI 工具", "video": "视频创作工具", "prod": "效率工具"}

# 按“名称 + 描述 + topics + README 前 800 字”匹配，顺序从具体到宽泛
WHAT_RULES = [
    # AI 工具
    (r"ui[/ -]?ux|design intelligence|design system|界面设计",
     "给 AI 编程助手加设计能力的技能包，让它做出来的网页和界面更专业好看。"),
    (r"code[- ]review|代码审查|代码评审",
     "AI 代码审查工具，帮你自动找代码里的毛病并给修改建议。"),
    (r"news radar|daily briefing|news aggregator|新闻雷达|资讯聚合",
     "你的 AI 新闻雷达，每天自动把关心的资讯整理成简报。"),
    (r"generative ui|生成式 ?ui",
     "生成式 UI 工具，让 AI 直接生成可用的界面。"),
    (r"game art|sprite|pixel art|游戏美术",
     "AI 生成游戏美术素材的工具，写句话就能出角色、地图和动画。"),
    (r"agent[- ]skills?|skills?,? prompts|prompt pack|提示词|技能包",
     "给 Claude Code、Codex 这类 AI 助手用的技能/提示词包，装上就能多会几样本事。"),
    (r"code[- ]first film|film studio|blender|一镜到底|短片",
     "一个用代码做电影感短片的项目，把镜头、场景和做法都写进了代码里。"),
    (r"image generation|text[- ]to[- ]image|stable diffusion|comfyui|\bflux\b|画图|文生图",
     "AI 画图工具，输入文字就能生成图片。"),
    (r"video generation|text[- ]to[- ]video|image[- ]to[- ]video|文生视频|图生视频",
     "AI 生成视频的工具，用文字或图片就能做出视频片段。"),
    (r"headless browser|playwright|puppeteer|无头浏览器",
     "浏览器自动化工具，能帮你在网页上自动操作、截图取数。"),
    (r"coding agent|code agent|agent harness|claude code|codex|远程指挥|智能体|\bai agent\b",
     "一个 AI 智能体工具，能帮你写代码、改文件、跑命令，还能用手机远程指挥电脑。"),
    (r"chatbot|ai assistant|聊天机器人|ai 助手",
     "一个 AI 聊天/助手工具。"),
    (r"ocr|document parser|pdf[- ]to[- ]markdown|pdf 转|文档解析",
     "文档解析工具，能把 PDF、Office 文件转成 AI 好读的格式。"),
    (r"\bllm\b|large language model|大模型",
     "和大模型（LLM）相关的工具，用来调用、评测或管理 AI 模型。"),
    # 视频创作
    (r"subtitle|字幕", "视频字幕工具，帮你自动生成或处理字幕。"),
    (r"video edit|ffmpeg|剪辑|video processing|video production",
     "视频剪辑/处理工具，帮你省下后期时间。"),
    (r"explainer|animation|动画|motion|分镜|storyboard",
     "做动画或解说视频的工具/模板。"),
    (r"screen record|录屏", "录屏工具，帮你把屏幕操作录下来。"),
    (r"\bvideo\b|视频", "一个视频创作相关的小工具。"),
    # 效率神器
    (r"workspace|office|docx|powerpoint|白板|office 编辑",
     "把笔记、白板、文档和 Office 编辑合在一起的办公工作台。"),
    (r"dynamic island|灵动岛|taskbar|dock|菜单栏|desktop-app|桌面",
     "桌面小工具（灵动岛/任务栏/菜单栏），把常用信息放到桌面随手可看。"),
    (r"note|notes|obsidian|notion|knowledge|笔记|知识库",
     "笔记/知识管理工具，帮你把资料和想法放在一处。"),
    (r"launcher|启动器|raycast|alfred",
     "桌面启动器，用一个搜索框快速打开软件、执行操作。"),
    (r"clipboard|剪贴板", "剪贴板管理工具，帮你找回之前复制过的内容。"),
    (r"screenshot|截图", "截图/文字识别工具，帮你快速抓图取字。"),
    (r"automation|workflow|自动化|工作流",
     "自动化/工作流工具，把重复的电脑操作串起来自动做。"),
    (r"download|下载", "下载工具，帮你把网上的文件存到本地。"),
    (r"browser|浏览器", "浏览器相关小工具，帮你在网页上更省事。"),
]

USE_RULES = [
    (r"ui[/ -]?ux|design intelligence|design system|界面设计",
     "你平时做网页、小程序或内部页面时，它能帮 AI 把界面做得更专业，不用自己抠样式。"),
    (r"code[- ]review|代码审查|代码评审",
     "你提交代码前先让它过一遍，能提前发现一些小毛病，省得被同事或线上问题打脸。"),
    (r"news radar|daily briefing|news aggregator|新闻雷达|资讯聚合",
     "如果你每天要追行业消息，它能自动帮你筛新闻、出简报，省得自己刷。"),
    (r"game art|sprite|pixel art|游戏美术",
     "你要做小游戏或像素风素材时，可以拿它快速出角色、地图和动画。"),
    (r"agent[- ]skills?|skills?,? prompts|prompt pack|提示词|技能包",
     "如果你在用 AI 编程助手，把它装上就能让助手更会干活，省下反复写提示词的时间。"),
    (r"code[- ]first film|film studio|blender|一镜到底|短片",
     "你想做有电影感的短片又没团队，可以照它的代码和步骤，自己做出完整的片子。"),
    (r"generative ui|生成式 ?ui",
     "你做网页或产品原型时，可以让 AI 直接生成能用的界面，省下写前端的时间。"),
    (r"image generation|text[- ]to[- ]image|stable diffusion|comfyui|文生图|画图",
     "要做封面、配图或海报时，可以拿它快速出图，省得找素材。"),
    (r"video generation|text[- ]to[- ]video|image[- ]to[- ]video|文生视频|图生视频",
     "要做短视频素材或片头时，可以拿它快速生成片段。"),
    (r"headless browser|playwright|puppeteer|无头浏览器|automation|自动化|workflow|工作流",
     "平时想在网页上自动填表、抓数据或省掉重复操作，它能帮你把流程串起来自动跑。"),
    (r"coding agent|code agent|agent harness|claude code|codex|远程指挥|智能体|\bai agent\b",
     "如果你平时写代码或用 AI 助手，它能让 AI 替你改文件、跑命令，通勤路上也能用手机接着干活。"),
    (r"subtitle|字幕",
     "你做视频加字幕时，它能自动生成或处理字幕，省下逐句打字的时间。"),
    (r"video edit|ffmpeg|剪辑|video processing|video production",
     "你平时做视频、剪片子时，它能省掉一部分后期处理的时间。"),
    (r"explainer|animation|动画|分镜|storyboard",
     "你做解说视频或动画时，可以拿它套模板、省下画图排版的时间。"),
    (r"workspace|office|docx|powerpoint|白板",
     "开会记笔记、写文档、做表格时，不用在几个软件之间来回切，一件事在一个地方就能搞定。"),
    (r"dynamic island|灵动岛|taskbar|dock|菜单栏|desktop-app|桌面",
     "日常用电脑时，看日程、找剪贴板、切窗口更顺手，桌面也更清爽。"),
    (r"note|notes|obsidian|notion|knowledge|笔记|知识库",
     "平时记笔记、整理资料时更省事，找东西也更快。"),
    (r"launcher|启动器|raycast|alfred|clipboard|剪贴板|screenshot|截图",
     "平时用电脑想少点重复操作、随手找东西，它能让日常操作更省事。"),
]

USEFUL_CAT_FALLBACK = {
    "ai": "如果你想试 AI 工具、给自己的工作流加点自动化，它可以拿来直接上手玩玩。",
    "video": "如果你平时做视频、剪片或写脚本，它可能帮你省掉一部分素材和后期时间。",
    "prod": "如果你想让电脑上的日常操作更省事、更顺手，它可以放进你的效率工具箱。",
}


def has_cjk(text):
    return bool(re.search(r"[\u4e00-\u9fff]", text or ""))


def trim_text(text, limit=100):
    text = re.sub(r"\s+", " ", (text or "").strip()).strip("。. ")
    if len(text) <= limit:
        return text
    cut = text[:limit]
    best = -1
    for sep in ("。", "；", ";", "，", ",", " - ", ". "):
        idx = cut.rfind(sep)
        if idx > best:
            best = idx
    if best >= 40:
        cut = cut[:best]
    return cut.rstrip("，,;；。. ") + "…"


def match_rule(rules, text):
    for pat, sentence in rules:
        if re.search(pat, text, re.I):
            return sentence
    return None


def generate_sentences(c):
    """基于仓库元数据 + README 摘要的本地规则，生成三句大白话（零 token）"""
    desc = (c.get("description") or "").strip()
    cat = c.get("primary") or "prod"
    cat_noun = CAT_NOUN.get(cat, "开源工具")
    lang = c.get("language") or "多种语言"
    text = " ".join([c.get("name") or "", desc, " ".join(c.get("topics") or [])])
    if not desc:
        text += " " + (c.get("readme_clean") or "")[:800]

    # 第一句：它是干什么的
    if has_cjk(desc):
        what = trim_text(desc, 95)
        if not what.endswith("…"):
            what += "。"
    else:
        what = match_rule(WHAT_RULES, text)
        if not what:
            if desc:
                what = f"一个用 {lang} 写的{cat_noun}：{trim_text(desc, 90)}"
                if not what.endswith("…"):
                    what += "。"
            else:
                what = f"一个用 {lang} 写的{cat_noun}。"

    # 第二句：对我有什么用
    useful = match_rule(USE_RULES, text) or USEFUL_CAT_FALLBACK.get(cat, USEFUL_CAT_FALLBACK["prod"])

    # 第三句：安不安全
    lic = c.get("license") or "未标注许可证"
    flags = c.get("safety_flags") or []
    if flags:
        safe = (f"代码公开在 GitHub，许可证是 {lic}，但要留意：{'；'.join(flags[:2])}；"
                f"建议先看源码再决定装不装。")
    else:
        age = c.get("age_days")
        age_txt = ""
        if age is not None:
            if age >= 365:
                age_txt = f"已开源 {age / 365:.1f} 年，"
            elif age >= 30:
                age_txt = f"已开源 {age / 30:.0f} 个月，"
        safe = (f"项目在 GitHub 公开开源，{age_txt}许可证是 {lic}，目前有 {c['stars']:,} 星，"
                f"没发现可疑脚本；安装前扫一眼源码更稳妥。")

    return {"what": what, "useful": useful, "safe": safe,
            "category": CAT_LABELS.get(cat, "效率神器"), "by_llm": False}


def pick_projects(survivors):
    """确定性选品：每个方向先保底 1 个，再按综合分补满 5 个（每方向最多 2 个）"""
    picks, used = [], set()
    by_cat = {cat: sorted([c for c in survivors if c.get("primary") == cat],
                          key=lambda x: x.get("rank_score", 0), reverse=True)
              for cat in CAT_ORDER}
    for cat in CAT_ORDER:
        if by_cat[cat]:
            c = by_cat[cat][0]
            picks.append(c)
            used.add(c["full_name"])
    cat_count = {}
    for c in picks:
        cat_count[c.get("primary")] = cat_count.get(c.get("primary"), 0) + 1
    rest = sorted([c for c in survivors if c["full_name"] not in used],
                  key=lambda x: x.get("rank_score", 0), reverse=True)
    for c in rest:
        if len(picks) >= 5:
            break
        if cat_count.get(c.get("primary"), 0) >= 2:
            continue
        picks.append(c)
        used.add(c["full_name"])
        cat_count[c.get("primary")] = cat_count.get(c.get("primary"), 0) + 1
    for c in rest:  # 某方向没候选时，放宽每方向 2 个的上限
        if len(picks) >= 5:
            break
        if c["full_name"] not in used:
            picks.append(c)
            used.add(c["full_name"])
    return picks[:5]


# --------------------------------------------------------------------------
# 6. 写日报
# --------------------------------------------------------------------------
def gain_text(c):
    if c.get("stars_today"):
        return f"今日 +{c['stars_today']:,}"
    if c.get("delta_24h") is not None:
        return f"近 24h +{c['delta_24h']:,}"
    spd = c.get("stars_per_day") or 0
    if spd >= 10:
        return f"日均 +{int(round(spd)):,}"
    return ""


def render_report(report_date, picks, stats, prev_link, next_link):
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = []
    lines.append("---")
    lines.append(f"date: {report_date}")
    lines.append("类型: GitHub 淘金日报")
    lines.append("tags: [GitHub, 日报, AI工具, 视频创作, 效率神器]")
    lines.append("---")
    lines.append("")
    lines.append(f"# GitHub 淘金日报 · {report_date}")
    lines.append("")
    lines.append("> [!info] 今日速览")
    lines.append("> 从 GitHub 过去 24 小时涨星榜和近 30 天新项目里，按「AI 工具 / 视频创作 / 效率神器」"
                 "筛出 5 个；成人内容、黑客工具、刷星空壳已自动剔除。")
    lines.append("")
    lines.append("## 今日精选 5 个")
    lines.append("")
    for i, (c, s) in enumerate(picks, 1):
        name = c.get("name") or c["full_name"].split("/")[-1]
        cat = s.get("category") or CAT_LABELS.get(c.get("primary"), "效率神器")
        meta = [f"**{cat}**", f"⭐ {fmt_stars(c['stars'])}"]
        g = gain_text(c)
        if g:
            meta.append(g)
        if c.get("language"):
            meta.append(c["language"])
        meta.append(c.get("license") or "未标注许可证")
        meta.append(f"`{c['full_name']}`")
        lines.append(f"### {i}. [{name}]({c['html_url']})")
        lines.append(" · ".join(meta))
        lines.append("")
        lines.append(f"- **它是干什么的**：{s['what']}")
        lines.append(f"- **对我有什么用**：{s['useful']}")
        lines.append(f"- **安不安全**：{s['safe']}")
        lines.append("")
    lines.append("## 今日过滤记录")
    lines.append("")
    ex = stats.get("excluded", {})
    lines.append(f"- 抓取：Trending {stats.get('trending_raw', 0)} 个，搜索返回 {stats.get('search_raw', 0)} 条，"
                 f"去重后 {stats.get('unique', 0)} 个候选")
    lines.append(f"- 剔除：成人内容 {ex.get('adult', 0)} 个、黑客/破解 {ex.get('hacker', 0)} 个、"
                 f"刷星垃圾 {ex.get('spam', 0)} 个、空壳无内容 {ex.get('nocontent', 0)} 个、"
                 f"方向不符 {ex.get('irrelevant', 0)} 个、fork/归档 {ex.get('fork/archived', 0)} 个")
    lines.append(f"- 入选前候选：{stats.get('eligible', 0)} 个；摘要方式：本地规则脚本自动生成（零 token）")
    lines.append("")
    lines.append("---")
    nav = []
    if prev_link:
        nav.append(f"[[{prev_link}|← 前一天]]")
    if next_link:
        nav.append(f"[[{next_link}|后一天 →]]")
    nav.append(f"生成时间：{now_str}")
    lines.append(" · ".join(nav))
    lines.append("")
    lines.append("*安全判断来自自动检查和规则脚本，仅供参考；安装任何项目前请自己看一眼源码和安装命令。*")
    lines.append("")
    return "\n".join(lines)


def find_neighbor_links(report_dir, report_date):
    try:
        files = sorted(p.stem for p in report_dir.glob("*GitHub淘金日报.md"))
    except Exception:
        return None, None
    prev_link = None
    next_link = None
    for stem in files:
        d = stem[:10]
        if not re.match(r"\d{4}-\d{2}-\d{2}$", d):
            continue
        if d < report_date:
            prev_link = stem
        elif d > report_date and next_link is None:
            next_link = stem
    return prev_link, next_link


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser(description="GitHub 淘金日报")
    ap.add_argument("--date", default=None, help="日报日期 YYYY-MM-DD（默认今天）")
    ap.add_argument("--fresh", action="store_true", help="忽略缓存，重新抓取")
    ap.add_argument("--dry-run", action="store_true", help="只在终端打印，不写文件")
    args = ap.parse_args()

    ensure_dirs()
    now = datetime.now().astimezone()
    report_date = args.date or now.strftime("%Y-%m-%d")

    # 历史涨星记录
    history = {}
    if HISTORY_FILE.exists():
        try:
            history = json.loads(HISTORY_FILE.read_text(encoding="utf-8"))
        except Exception:
            history = {}

    cands, fetch_stats = fetch_all_candidates(now, fresh=args.fresh)

    # 硬过滤 + 方向匹配
    excluded = {}
    eligible = []
    for c in cands.values():
        reason = hard_screen(c, now)
        if not reason and not c.get("description") and not c.get("topics"):
            # 没写简介的仓库：先看 README，有真内容且方向对口就保留，空壳才剔除
            reason = fetch_readme(c)
            if not reason:
                classify(c)
        if reason:
            excluded[reason] = excluded.get(reason, 0) + 1
            c["exclude_reason"] = reason
            continue
        enrich_metrics(c, now, history)
        if not c.get("primary"):
            excluded["irrelevant"] = excluded.get("irrelevant", 0) + 1
            c["exclude_reason"] = "irrelevant"
            continue
        eligible.append(c)

    log(f"硬过滤后方向相关候选 {len(eligible)} 个；剔除统计 {excluded}")

    # 按方向取头部做 README 精筛（每方向最多 4 个）
    eligible.sort(key=lambda x: x.get("rank_score", 0), reverse=True)
    shortlist = []
    used = set()
    per_cat = {cat: 0 for cat in CAT_ORDER}
    for c in eligible:
        cat = c["primary"]
        if per_cat[cat] >= 4:
            continue
        shortlist.append(c)
        used.add(c["full_name"])
        per_cat[cat] += 1
        if len(shortlist) >= 12:
            break

    # 抓 README 并做二次过滤
    survivors = []
    for c in shortlist:
        reason = fetch_readme(c)
        if reason:
            excluded[reason] = excluded.get(reason, 0) + 1
            log(f"README 复查剔除 [{reason}] {c['full_name']}")
            continue
        survivors.append(c)

    # 数量不够时从剩余候选补
    if len(survivors) < 5:
        for c in eligible:
            if c["full_name"] in used:
                continue
            used.add(c["full_name"])
            reason = fetch_readme(c)
            if reason:
                excluded[reason] = excluded.get(reason, 0) + 1
                continue
            survivors.append(c)
            if len(survivors) >= 8:
                break

    if len(survivors) < 5:
        log(f"警告：合格候选不足 5 个（只有 {len(survivors)} 个），仍继续生成")

    # 有安全警示（一键脚本、无许可证、刚创建就暴涨等）的仓库排序降权
    for c in survivors:
        c["rank_score"] = round(c.get("rank_score", 0) - 0.8 * len(c.get("safety_flags") or []), 3)
    survivors.sort(key=lambda x: x.get("rank_score", 0), reverse=True)

    picks = [(c, generate_sentences(c)) for c in pick_projects(survivors)]

    stats = {
        "trending_raw": fetch_stats.get("trending_raw", 0),
        "search_raw": fetch_stats.get("search_raw", 0),
        "unique": len(cands),
        "excluded": excluded,
        "eligible": len(eligible),
        "shortlist": len(survivors),
    }

    report_dir = VAULT_REPORT_DIR
    report_dir.mkdir(parents=True, exist_ok=True)
    prev_link, next_link = find_neighbor_links(report_dir, report_date)
    content = render_report(report_date, picks, stats, prev_link, next_link)

    fname = f"{report_date}-GitHub淘金日报.md"
    out_path = report_dir / fname

    if args.dry_run:
        print("\n" + "=" * 70 + "\n")
        print(content)
    else:
        out_path.write_text(content, encoding="utf-8")
        log(f"日报已写入：{out_path}")
        # 运行记录
        try:
            (LOG_DIR / f"run-{report_date}.json").write_text(json.dumps({
                "date": report_date,
                "generated_at": now.isoformat(),
                "stats": stats,
                "summary_mode": "rule-script",
                "picks": [{
                    "full_name": c["full_name"], "stars": c["stars"],
                    "category": s.get("category"),
                } for c, s in picks],
            }, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:
            log(f"写运行记录失败（忽略）：{e}")

    # 更新历史涨星快照
    try:
        ts = now.timestamp()
        for fn, c in cands.items():
            history[fn] = {"stars": c["stars"], "ts": ts}
        cutoff = ts - 30 * 86400
        history = {k: v for k, v in history.items()
                   if isinstance(v, dict) and float(v.get("ts", 0)) >= cutoff}
        if not args.dry_run:
            HISTORY_FILE.write_text(json.dumps(history, ensure_ascii=False, indent=1), encoding="utf-8")
    except Exception as e:
        log(f"更新时间快照失败（忽略）：{e}")

    log(f"完成：入选 {len(picks)} 个（规则脚本摘要，零 token）")
    for c, s in picks:
        log(f"  - [{s.get('category')}] {c['full_name']} ★{c['stars']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
