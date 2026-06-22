#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
游戏发行传播规划工作台 — Streamlit 前端 v3.0

面向游戏发行 PR 场景，六大核心模块：
1. 媒体监测：媒体画像、分类筛选、地区/受众/语言维度
2. 素材采集：文章导入、自动标签、质量筛选
3. 文章案例检索：关键词搜索、游戏类型泛搜索、多维度过滤
4. 传播规划生成：输入产品信息 → 输出媒体选择/稿件brief/选题/方向展开
5. Human Rating：多维度评分 + 自我学习反馈
6. 学习历史查看：查询历史、评分记录、规划归档

API：DeepSeek (deepseek-chat / deepseek-reasoner)
"""

import os
import sys
import re
import csv
import json
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from datetime import datetime, timedelta
from collections import Counter, defaultdict

import streamlit as st
import pandas as pd

# =============================================================================
# 环境检测与路径配置（兼容本地和 Streamlit Cloud）
# =============================================================================
PROJECT_ROOT = Path(__file__).parent.resolve()
IS_CLOUD = not os.access(str(PROJECT_ROOT), os.W_OK)

if IS_CLOUD:
    import tempfile
    DATA_DIR = Path(tempfile.gettempdir()) / "llmwiki_data"
    DATA_DIR.mkdir(exist_ok=True)
else:
    DATA_DIR = PROJECT_ROOT


# =============================================================================
# 配置
# =============================================================================
WIKI_DIR = PROJECT_ROOT / "wiki"
RAW_DIR = PROJECT_ROOT / "raw"
CSV_FILE = PROJECT_ROOT / "articles_fulltext.csv"
MEDIA_REGISTRY_FILE = PROJECT_ROOT / "media_registry.csv"
# Cloud兼容：数据文件写入到可写目录
RATINGS_FILE = DATA_DIR / "human_ratings.json"
PLANS_FILE = DATA_DIR / "content_plans.json"
HISTORY_FILE = DATA_DIR / "query_history.json"
LEARNING_FILE = DATA_DIR / "learning_data.json"

WIKI_DIR.mkdir(exist_ok=True)
(RAW_DIR / "articles").mkdir(parents=True, exist_ok=True)

# =============================================================================
# 标签体系
# =============================================================================

CONTENT_TYPE_RULES = {
    "original_deep": ["深度", "专访", "独家", "调研", "万字", "长文", "专题", "剖析", "全景"],
    "industry_comment": ["行业", "评论", "观点", "分析", "趋势", "观察", "洞察", "格局", "生态"],
    "product_review": ["评测", "测评", "试玩", "体验", "品鉴", "上手", "前瞻", "preview", "review"],
    "data_report": ["数据", "报告", "统计", "排行", "榜单", " revenue", "收入", "下载", "DAU", "MAU"],
    "brief": ["短讯", "快讯", "速报", "消息", "宣布", "公布", "发布", "上线", "更新"],
    "financial": ["财报", "年报", "季报", "营收", "利润", "股价", "市值", "投资", "融资", "IPO"],
}

CONTENT_TYPE_LABELS = {
    "original_deep": "原创深度",
    "industry_comment": "行业评论",
    "product_review": "产品评测",
    "data_report": "数据解读",
    "brief": "短讯速报",
    "financial": "财报数据",
}

GAME_GENRE_RULES = {
    "rpg": ["RPG", "角色扮演", "ARPG", "JRPG", "MMORPG", "MMO", "Roguelike", "Roguelite", "魂类", "开放世界"],
    "fps": ["FPS", "射击", "战术竞技", "大逃杀", "Battle Royale", "PUBG", "Valorant", "CS", "守望先锋"],
    "moba": ["MOBA", "DOTA", "英雄联盟", "王者荣耀", "英灵乱战", "风暴英雄"],
    "strategy": ["策略", "SLG", "RTS", "塔防", "自走棋", "Auto Chess", "文明", "三国志", "率土"],
    "simulation": ["模拟", "经营", "建造", "生存", "Sandbox", "沙盒", "Minecraft", "星露谷"],
    "casual": ["休闲", "三消", "消除", "超休闲", "hyper casual", "社交", "派对", "蛋仔", "糖豆人"],
    "indie": ["独立", "Indie", "像素", "解谜", "叙事", "文艺", "实验"],
    "sports": ["体育", "竞速", "赛车", "FIFA", "NBA", "实况", "极限竞速", "马里奥赛车"],
    "card": ["卡牌", "CCG", "TCG", "炉石", "万智牌", "游戏王", "阴阳师", "百闻牌"],
    "other": [],
}

GAME_GENRE_LABELS = {
    "rpg": "RPG", "fps": "FPS/射击", "moba": "MOBA", "strategy": "策略",
    "simulation": "模拟经营", "casual": "休闲", "indie": "独立",
    "sports": "体育竞速", "card": "卡牌", "other": "其他",
}

PLATFORM_RULES = {
    "pc": ["PC", "Steam", "Epic", "Windows", "端游", "电脑", "桌面"],
    "ios": ["iOS", "App Store", "苹果", "iPhone", "iPad"],
    "android": ["Android", "安卓", "Google Play", "应用宝"],
    "ps5": ["PS5", "PlayStation 5", "索尼"],
    "ps4": ["PS4", "PlayStation 4"],
    "xbox": ["Xbox", "微软", "XGP", "Game Pass"],
    "switch": ["Switch", "Nintendo", "任天堂", "NS"],
    "cross_platform": ["跨平台", "多平台", "全平台", "多端", "互通"],
}

PLATFORM_LABELS = {
    "pc": "PC/Steam", "ios": "iOS", "android": "Android", "ps5": "PS5",
    "ps4": "PS4", "xbox": "Xbox", "switch": "Switch", "cross_platform": "跨平台",
}

AUDIENCE_RULES = {
    "b2b_dev": ["开发者", "开发", "技术", "引擎", "程序", "美术", "设计", "GDC", "Unreal", "Unity"],
    "b2c_core": ["核心玩家", "硬核", "主机", "高端", "3A", "重度", "竞技"],
    "b2c_casual": ["休闲玩家", "轻度", "大众", "泛用户", "女性", "家庭", "社交"],
    "investor": ["投资", "资本", "市场", "营收", "股价", "估值", "IPO", "并购"],
    "tech_general": ["科技", "AI", "人工智能", "元宇宙", "VR", "AR", "区块链", "Web3"],
}

AUDIENCE_LABELS = {
    "b2b_dev": "B端开发者", "b2c_core": "C端核心玩家", "b2c_casual": "C端休闲玩家",
    "investor": "投资人", "tech_general": "泛科技受众",
}

MEDIA_TYPE_MAP = {
    "Type A": "industry_b2b", "Type B": "player_deep",
    "Type C": "toc_vertical", "Type D": "esports",
}

MEDIA_CATEGORY_LABELS = {
    "industry_b2b": "行业B端", "player_deep": "玩家深度",
    "toc_vertical": "ToC垂类", "esports": "电竞",
    "unknown": "未分类", "foreign": "海外",
}

# 内容规划输入选项
GAME_SUBGENRES = {
    "RPG": ["ARPG", "JRPG", "MMORPG", "Roguelike", "Roguelite", "动作RPG", "回合制RPG", "开放世界RPG", "CRPG"],
    "FPS/射击": ["战术竞技", "大逃杀", "传统FPS", "TPS", "英雄射击", "生存射击"],
    "MOBA": ["5v5竞技", "轻竞技", "自走棋融合"],
    "策略": ["SLG", "RTS", "塔防", "自走棋", "4X", "战棋"],
    "模拟经营": ["农场", "城市", "商业", "生存", "建造", "生活"],
    "休闲": ["三消", "超休闲", "社交", "派对", "音游", "跑酷"],
    "独立": ["像素", "解谜", "叙事", "平台跳跃", "Metroidvania", "实验性"],
    "体育竞速": ["足球", "篮球", "赛车", "极限运动", "格斗"],
    "卡牌": ["CCG", "TCG", "DBG", "集换式"],
    "其他": ["音游", "视觉小说", "放置", "MUD", "文字"],
}

PLATFORMS = ["PC", "iOS", "Android", "PS5", "PS4", "Xbox", "Switch", "跨平台"]
TARGET_AUDIENCES = ["B端", "C端", "投资人", "泛科技"]

RATING_DIMENSIONS = ["准确性", "实用性", "完整性", "创意性"]

# =============================================================================
# 辅助函数
# =============================================================================

def _load_json(path, default=None):
    if default is None:
        default = {}
    if path.exists():
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    return default


def _save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def load_media_registry():
    """从 media_registry.csv 加载完整媒体库"""
    cache_key = "_media_registry_v2"
    if cache_key in st.session_state:
        return st.session_state[cache_key]
    
    registry = []
    if MEDIA_REGISTRY_FILE.exists():
        with open(MEDIA_REGISTRY_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            for row in reader:
                # 去除 BOM 并规范化列名
                if not isinstance(row, dict):
                    continue
                clean_row = {k.strip().strip('\ufeff'): v for k, v in row.items()}
                media_name = clean_row.get("media_name", "")
                media_type = clean_row.get("media_type", "")
                registry.append({
                    "name": media_name,
                    "type": MEDIA_TYPE_MAP.get(media_type, "unknown"),
                    "type_raw": media_type,
                    "region": clean_row.get("region", ""),
                    "tier": clean_row.get("tier", ""),
                    "audience": clean_row.get("audience", ""),
                    "language": clean_row.get("language", ""),
                    "source_type": row.get("source_type", ""),
                    "url": row.get("url", ""),
                    "crawlable": row.get("crawlable", ""),
                    "content_depth": row.get("content_depth", ""),
                    "priority_score": row.get("priority_score", ""),
                    "status": row.get("status", ""),
                    "notes": row.get("notes", ""),
                })
    
    st.session_state[cache_key] = registry
    return registry


def classify_article(title, fulltext):
    """基于规则对文章进行自动标签分类"""
    text = f"{title} {fulltext[:500]}"
    text_lower = text.lower()
    
    content_types = []
    for ctype, keywords in CONTENT_TYPE_RULES.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                content_types.append(ctype)
                break
    if not content_types:
        content_types = ["brief"]
    
    genres = []
    for genre, keywords in GAME_GENRE_RULES.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                genres.append(genre)
                break
    if not genres:
        genres = ["other"]
    
    platforms = []
    for platform, keywords in PLATFORM_RULES.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                platforms.append(platform)
                break
    if not platforms:
        platforms = ["cross_platform"]
    
    audiences = []
    for audience, keywords in AUDIENCE_RULES.items():
        for kw in keywords:
            if kw.lower() in text_lower:
                audiences.append(audience)
                break
    if not audiences:
        audiences = ["b2c_core"]
    
    quality_score = 3
    if "original_deep" in content_types:
        quality_score = 5
    elif "industry_comment" in content_types:
        quality_score = 4
    elif "product_review" in content_types:
        quality_score = 4
    elif "brief" in content_types:
        quality_score = 2
    elif "financial" in content_types or "data_report" in content_types:
        quality_score = 1
    
    return {
        "content_types": content_types,
        "genres": genres,
        "platforms": platforms,
        "audiences": audiences,
        "quality_score": quality_score,
    }


def get_media_category(media_name, registry=None):
    """获取媒体分类"""
    if registry is None:
        registry = load_media_registry()
    
    media_lower = media_name.lower()
    
    for m in registry:
        if m["name"].lower() == media_lower:
            return m["type"]
    
    for m in registry:
        if media_lower in m["name"].lower() or m["name"].lower() in media_lower:
            return m["type"]
    
    if all(ord(c) < 128 for c in media_name.replace(" ", "")):
        return "foreign"
    
    return "unknown"


def load_csv_articles():
    """加载 CSV 文章并附加标签"""
    if not CSV_FILE.exists():
        return []
    
    try:
        with open(CSV_FILE, "r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            raw_articles = list(reader)
    except Exception:
        return []
    
    # 去除 BOM 并规范化列名
    articles = []
    for row in raw_articles:
        if not isinstance(row, dict):
            continue
        clean_row = {k.strip().strip('\ufeff'): v for k, v in row.items()}
        articles.append(clean_row)
    
    registry = load_media_registry()
    ratings = _load_json(RATINGS_FILE)
    
    for article in articles:
        tags = classify_article(article.get("title", ""), article.get("fulltext", ""))
        article.update(tags)
        article["media_category"] = get_media_category(article.get("media_name", ""), registry)
        article["char_count"] = int(article.get("char_count", 0) or 0)
        
        article_id = f"{article.get('media_name', '')}|{article.get('title', '')}"
        article["human_rating"] = ratings.get(article_id, {}).get("score", 0)
        article["human_feedback"] = ratings.get(article_id, {}).get("feedback", "")
    
    return articles


def parse_frontmatter(content):
    match = re.match(r'^---\n(.*?)\n---\n', content, re.DOTALL)
    if not match:
        return {}
    
    fm = {}
    current_key = None
    current_list = []
    
    for line in match.group(1).split('\n'):
        if line.startswith('  - '):
            item = line[4:].strip().strip('"')
            current_list.append(item)
        elif ':' in line:
            if current_key and current_list:
                fm[current_key] = current_list
                current_list = []
            key, value = line.split(':', 1)
            key = key.strip()
            value = value.strip().strip('"')
            if value:
                fm[key] = value
            else:
                current_key = key
                current_list = []
    
    if current_key and current_list:
        fm[current_key] = current_list
    
    return fm


def extract_body(content):
    match = re.match(r'^---\n.*?\n---\n\n', content, re.DOTALL)
    if match:
        return content[match.end():]
    return content


def load_wiki_outlets():
    """加载 wiki/outlets/ 下的媒体画像页面"""
    outlets = {}
    outlet_dir = WIKI_DIR / "outlets"
    if not outlet_dir.exists():
        return outlets
    
    for md_file in outlet_dir.glob("*.md"):
        content = md_file.read_text(encoding="utf-8")
        fm = parse_frontmatter(content)
        body = extract_body(content)
        outlets[md_file.stem] = {
            "file": md_file.name,
            "title": fm.get("title", md_file.stem),
            "status": fm.get("status", "unknown"),
            "sources": fm.get("sources", []),
            "tags": fm.get("tags", []),
            "body": body,
        }
    return outlets


def run_ingest(article_data):
    if IS_CLOUD:
        return False, "素材采集功能仅在本地环境可用"
    import tempfile
    with tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False, encoding='utf-8') as f:
        json.dump(article_data, f, ensure_ascii=False)
        temp_file = f.name
    
    try:
        result = subprocess.run(
            [sys.executable, str(PROJECT_ROOT / "ingest.py"), "--article-json", temp_file],
            capture_output=True, text=True, cwd=str(PROJECT_ROOT)
        )
        return result.returncode == 0, result.stdout + result.stderr
    finally:
        os.unlink(temp_file)


def run_lint():
    if IS_CLOUD:
        return False, "Lint功能仅在本地环境可用"
    result = subprocess.run(
        [sys.executable, str(PROJECT_ROOT / "lint.py")],
        capture_output=True, text=True, cwd=str(PROJECT_ROOT)
    )
    return result.returncode == 0, result.stdout + result.stderr


# =============================================================================
# DeepSeek API 调用
# =============================================================================

def call_deepseek(prompt, api_key, model="deepseek-chat", temperature=0.7, max_tokens=3000):
    """调用 DeepSeek API"""
    if not api_key:
        return None
    
    url = "https://api.deepseek.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json"
    }
    data = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    
    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(data).encode("utf-8"),
            headers=headers,
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=60) as resp:
            result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"]
    except Exception as e:
        return f"[API Error: {str(e)}]"


def build_plan_prompt(game_name, main_genre, sub_genres, platforms, target_audiences, nodes, selling_points, competitor, target_region, tone_style, related_articles, media_registry):
    """构建传播规划生成的 Prompt（参考信息分级与排版逻辑的自适应框架）"""
    
    # 解析卖点
    selling_list = [s.strip() for s in selling_points.replace('，', '、').replace(',', '、').split('、') if s.strip()]
    top_selling = selling_list[:5] if selling_list else [selling_points[:40]]
    
    # 节点描述
    node_summary = "\n".join([
        f"- {n['name']}（策略：{n['strategy']}，时间：{n.get('time', '未指定')}）"
        + (f"\n  阶段说明：{n['description']}" if n.get('description') else "")
        for n in nodes
    ])
    
    media_summary = ""
    for n in nodes:
        media_summary += f"\n### {n['name']} 推荐媒体\n"
        for aud in target_audiences:
            aud_map = {"B端": "developer", "C端": "player", "投资人": "investor", "泛科技": "general"}
            aud_key = aud_map.get(aud, "")
            matched = [m for m in media_registry if aud_key in m.get("audience", "").lower() and m["status"] == "active"]
            if matched:
                media_summary += f"- **{aud}**: {', '.join([m['name'] for m in matched[:5]])}\n"
    
    article_refs = ""
    if related_articles:
        article_refs = "\n".join([
            f"- {a['title'][:50]} ({a['media_name']}, {'⭐'*a['quality_score']})"
            for a, _ in related_articles[:8]
        ])
    
    tone_hint = ""
    if tone_style == "自动推断":
        tone_hint = "请根据产品卖点和类型自动推断最合适的稿件风格，并说明推断理由。"
    else:
        tone_hint = f"稿件风格倾向：{tone_style}"
    
    prompt = f"""你是一名资深游戏发行PR策略专家。请基于以下产品信息和媒体知识库，生成一份专业的传播规划。

## 产品信息
- 游戏名称: {game_name}
- 主玩法类型: {main_genre}
- 细分玩法: {', '.join(sub_genres) if sub_genres else '未指定'}
- 发行平台: {', '.join(platforms)}
- 发行区域/市场: {target_region if target_region else '未指定'}
- 目标受众: {', '.join(target_audiences)}
- 传播节点: {', '.join([n['name'] for n in nodes])}
- 节点策略: \n{node_summary}
- 核心卖点: {selling_points}
- 竞品参考: {competitor if competitor else '无'}
- {tone_hint}

## 媒体知识库
{media_summary}

## 参考素材
{article_refs if article_refs else '（暂无高度匹配素材）'}

## 输出要求
不同产品的传播需求、内容调性与结构差异很大，请根据本次输入的产品特征（品类、卖点、受众、区域）自适应选择最合适的结构、语气与内容侧重，无需机械套用固定章节。输出范围严格聚焦媒体PR（媒体约稿、通稿铺发、媒体评测、专访、行业评论、深度稿），不输出社群运营、UGC、社交裂变、社区活动等非PR职能内容。

以下信息分级和排版逻辑供你参考，请根据产品实际需求灵活选用、重组或补充：

**传播定位与核心目的**
- 一句话定位产品，明确本次传播的核心目标
- 差异化：与竞品的核心差异或市场空白

**受众分层与渠道策略**
- 用表格输出受众层级、渠道、核心目标、内容调性
- 常见分层：ToC（玩家/垂类媒体）、ToB（行业/行媒）、内部（官号矩阵）等，可根据产品调整

**核心信息点体系**
- 官方定位句：从卖点中提炼统领句
- 核心卖点（按优先级编号）
- 信息分层：必须提及 / 可选展开 / 严格规避

**节点规划**
- 对每个节点输出传播目标、媒体选择、稿件Brief、选题、排期
- 集中爆发节点：单一波次执行
- 分阶段传播节点：预热→启动→扩散三阶段递进

**排期总表**
- 用表格输出节点、时间、策略、稿件类型、目标媒体、核心动作

**风险与注意事项**
- 规避概念/红线、数据披露合规、竞品对比尺度、媒体排期冲突、时效性管理、受众调性区分

**参考资料与素材清单**
- 列出需要补充的产品文档、历史稿件、视觉素材、数据素材、竞品素材

**执行摘要**
- 产品、平台、区域、受众、节点、素材、DDL等核心信息汇总

请确保内容专业、可执行，符合游戏发行媒体PR的实际工作需求。调性上请根据产品属性自然推导：工业级产品可偏客观专业，二次元产品可偏故事化与圈层共鸣，国民级产品可偏大众亲和力，技术型产品可偏深度与数据驱动。避免用同一套调性硬套所有产品。"""
    
    return prompt


# =============================================================================
# 页面配置
# =============================================================================
st.set_page_config(
    page_title="游戏发行传播规划工作台",
    page_icon="🎮",
    layout="wide",
    initial_sidebar_state="expanded"
)

# =============================================================================
# 侧边栏导航
# =============================================================================
with st.sidebar:
    st.title("🎮 传播规划工作台")
    st.caption("游戏发行 PR 内容规划系统")
    st.divider()
    
    page = st.radio(
        "导航",
        ["媒体监测", "素材采集", "文章案例检索", "传播规划生成", "Human Rating", "学习历史", "设置"],
        index=0,
    )
    
    st.divider()
    
    articles = load_csv_articles()
    registry = load_media_registry()
    high_quality = len([a for a in articles if a["quality_score"] >= 4])
    
    st.metric("收录素材", len(articles))
    st.metric("高质量素材", high_quality)
    st.metric("媒体库", len(registry))
    
    st.divider()
    st.caption(f"v3.0 | {datetime.now().strftime('%Y-%m-%d')}")




def generate_local_plan(game_name, main_genre, sub_genres, platforms, target_audiences, nodes, selling_points, competitor, target_region, tone_style, related_articles, media_registry):
    """本地规则生成传播规划（参考信息分级与排版逻辑的自适应框架）"""
    
    # 解析卖点为列表
    selling_list = [s.strip() for s in selling_points.replace('，', '、').replace(',', '、').split('、') if s.strip()]
    top_selling = selling_list[:5] if selling_list else [selling_points[:40]]
    
    # 根据产品特征推断调性提示（仅用于本地模板输出说明）
    tone_hint = ""
    if tone_style == "自动推断":
        tone_hint = "（调性根据产品特征自动匹配，当前为规则模板默认值）"
    else:
        tone_hint = f"（调性倾向：{tone_style}）"
    
    plan = f"""# 传播规划参考框架：{game_name}

> **说明**：以下框架根据输入产品特征自适应生成，章节结构、内容侧重、语气调性均可根据实际产品需求调整。核心保留信息分级、受众分层、节点规划、排期总表、风险清单等PR工作流要素，具体表达可根据产品类型（工业级AI / 二次元 / 国民级 / 技术型等）灵活重组。

---

## 传播定位与核心目的

- **核心目的**：配合 {', '.join([n['name'] for n in nodes])} 节点，建立产品认知并驱动目标受众行动
- **产品定位**：{game_name} 是一款 {main_genre} 游戏，{selling_points[:60]}...
- **差异化定位**：{competitor if competitor else '暂无直接竞品对标'} — 需从核心卖点中提炼差异化记忆点
- **调性提示**：{tone_hint}

---

## 受众分层与渠道策略

| 层级 | 受众 | 渠道 | 核心目标 | 内容调性 |
|------|------|------|----------|----------|
| ToC | 玩家/用户 | 游戏垂类媒体、KOL | 用户触达与转化 | 卖点导向、情感共鸣、体验驱动 |
| ToB | 行业从业者 | 行业媒体、开发者社区 | 行业影响力与品牌信任 | 技术深度、商业模式、社会责任 |
| 内部 | 员工/公众 | 司内官号矩阵 | 品牌资产与团队能力展示 | 技术实力、人文叙事、团队路径 |

> 注：受众分层可根据产品特征调整（如二次元产品可增设“圈层KOL/同人社区”，硬核产品可增设“核心玩家/硬核社区”）。

---

## 核心信息点体系

### 官方定位句
（建议从以下卖点中提炼一句统领全传播的定位句）
{game_name}：{top_selling[0] if top_selling else '待补充核心定位'}

### 核心卖点（按优先级）
"""
    
    for i, s in enumerate(top_selling, 1):
        plan += f"{i}. **卖点{i}**：{s[:50]}{'...' if len(s) > 50 else ''}\n"
    
    plan += f"""
### 信息分层
- **必须提及**：{selling_points[:80]}...
- **可选展开**：{competitor if competitor else '竞品对比、行业趋势引用'}
- **严格规避**：需提前与产品/合规团队确认红线概念（如未获授权的技术表述、竞品贬低、未审核数据）

---

## 节点规划

"""
    
    aud_map = {"B端": "developer", "C端": "player", "投资人": "investor", "泛科技": "general"}
    
    for i, n in enumerate(nodes):
        node_name = n['name']
        strategy = n['strategy']
        plan += f"### {node_name}（策略：{strategy}）\n\n"
        
        # 传播目标
        if strategy == "集中爆发":
            plan += f"- **传播目标**：配合{node_name}节点，集中一波通稿/约稿，最大化信息密度与触达效率\n"
        else:
            plan += f"- **传播目标**：围绕{node_name}建立持续认知，分阶段释放信息，形成舆论递进\n"
        
        if n.get('description'):
            plan += f"- **阶段说明**：{n['description']}\n"
        
        # 媒体选择
        plan += "- **媒体选择**：\n"
        if strategy == "集中爆发":
            for aud in target_audiences:
                aud_key = aud_map.get(aud, "")
                matched = [m for m in media_registry if aud_key in m.get("audience", "").lower() and m["status"] == "active" and m["tier"] in ["tier_1", "tier_2"]]
                if matched:
                    names = [m["name"] for m in matched[:6]]
                    plan += f"  - {aud}：{', '.join(names)}\n"
        else:
            for sp in ["预热", "启动", "扩散"]:
                plan += f"  - {sp}："
                for aud in target_audiences:
                    aud_key = aud_map.get(aud, "")
                    matched = [m for m in media_registry if aud_key in m.get("audience", "").lower() and m["status"] == "active" and m["tier"] in ["tier_1", "tier_2"]]
                    if matched:
                        names = [m["name"] for m in matched[:3]]
                        plan += f"{aud}({', '.join(names)}) "
                plan += "\n"
        
        # 稿件Brief
        plan += "- **稿件Brief框架**：\n"
        if strategy == "集中爆发":
            for aud in target_audiences:
                if aud == "B端":
                    plan += f"  - {aud}：行业评论/技术前瞻 | 800-1500字 | 聚焦产品差异化与技术亮点，建立行业认知\n"
                elif aud == "C端":
                    plan += f"  - {aud}：媒体评测/体验报告 | 1000-2000字 | 核心玩法+优缺点+评分，驱动用户行动\n"
                elif aud == "投资人":
                    plan += f"  - {aud}：市场定位分析 | 1000-2000字 | 差异化+市场空间+竞争格局，建立商业信任\n"
                else:
                    plan += f"  - {aud}：产品影响力报道 | 800-1200字 | 技术创新+行业标杆，扩大品牌声量\n"
        else:
            brief_staged = {
                "预热": {"B端": "技术前瞻稿 | 800-1500字", "C端": "首曝/预告解析 | 500-800字", "投资人": "市场定位分析 | 1000-2000字", "泛科技": "技术创新报道 | 800-1200字"},
                "启动": {"B端": "开发复盘/技术深度 | 1500-3000字", "C端": "媒体评测/首发体验 | 1000-2000字", "投资人": "首发数据解读 | 800-1500字", "泛科技": "产品影响力报道 | 800-1200字"},
                "扩散": {"B端": "行业评论/趋势分析 | 800-1500字", "C端": "深度评测/对比分析 | 1000-2000字", "投资人": "增长数据/市场分析 | 1000-1500字", "泛科技": "行业趋势引用 | 800-1200字"},
            }
            for sp in ["预热", "启动", "扩散"]:
                plan += f"  - {sp}：\n"
                for aud in target_audiences:
                    brief = brief_staged.get(sp, {}).get(aud, "持续内容输出")
                    plan += f"    - {aud}：{brief}\n"
        
        # 选题建议
        plan += "- **选题建议**：\n"
        if strategy == "集中爆发":
            plan += f"  1. 「{game_name}」{node_name}深度稿：{top_selling[0][:30] if top_selling else '核心卖点'}... 核心卖点解析\n"
            plan += f"  2. 专访团队：{game_name} 的 {main_genre} 设计思路与开发故事\n"
            plan += f"  3. 行业观察：{main_genre} 赛道视角下的 {game_name} 入局分析\n"
        else:
            plan += f"  - **预热**：\n"
            plan += f"    1. 「{game_name}」{node_name}前瞻：{top_selling[0][:30] if top_selling else '核心卖点'}... 如何定义新品类\n"
            plan += f"    2. 专访团队：{game_name} 背后的开发故事与技术选型\n"
            plan += f"  - **启动**：\n"
            plan += f"    1. 「{game_name}」{node_name}评测：{top_selling[0][:30] if top_selling else '核心卖点'}... 是否值得期待\n"
            plan += f"    2. 深度解析：{game_name} 的 {main_genre} 设计哲学\n"
            plan += f"  - **扩散**：\n"
            plan += f"    1. 复盘分析：{game_name} 从立项到{node_name}的传播策略\n"
            plan += f"    2. 行业影响：{game_name} 如何改变 {main_genre} 赛道格局\n"
        
        # 排期
        offset = n.get('time', f"T+{i*7}" if i > 0 else "T")
        plan += f"- **排期**：{offset} 集中执行\n\n"
    
    plan += "---\n\n## 排期总表\n\n"
    plan += "| 节点 | 时间 | 策略 | 稿件类型 | 目标媒体 | 核心动作 |\n"
    plan += "|------|------|------|----------|----------|----------|\n"
    
    for i, n in enumerate(nodes):
        node_name = n['name']
        strategy = n['strategy']
        if strategy == "集中爆发":
            offset = n.get('time', f"T+{i*7}" if i > 0 else "T")
            media_suggestion = "TBD"
            if related_articles:
                media_suggestion = related_articles[i % len(related_articles)][0]["media_name"] if i < len(related_articles) else "垂直媒体"
            plan += f"| {node_name} | {offset} | 集中爆发 | 通稿+约稿 | {media_suggestion} | 内容发布+媒体沟通 |\n"
        else:
            base_offset = n.get('time', f"T+{i*7}" if i > 0 else "T")
            for j, sp in enumerate(["预热", "启动", "扩散"]):
                if j == 0:
                    offset = base_offset
                else:
                    offset = f"T+{i*7+j*3}" if i > 0 or j > 0 else "T"
                media_suggestion = "TBD"
                if related_articles:
                    idx = (i + j) % len(related_articles) if related_articles else 0
                    media_suggestion = related_articles[idx][0]["media_name"] if idx < len(related_articles) else "垂直媒体"
                plan += f"| {node_name}-{sp} | {offset} | 分阶段 | 内容发布 | {media_suggestion} | 内容发布+媒体沟通 |\n"
    
    plan += f"""\n---\n\n## 风险与注意事项

1. **规避概念/红线**：提前与产品/合规团队确认不可使用的概念表述（如未获授权的技术词汇、竞品贬低性用语），在brief中明确列出
2. **数据披露合规**：涉及用户数、收入、DAU等数据需经IR/合规审核后方可披露；引用第三方数据需标注来源
3. **竞品对比尺度**：提及竞品时需保持客观，避免贬低或引发争议；优先使用"差异化"而非" superiority"叙事
4. **媒体排期冲突**：同一周期内避免向同类媒体推送重复选题，注意排期错峰；优先保障核心媒体的独家/首发权益
5. **时效性管理**：节点类选题需紧跟产品节奏，过时内容及时下架或更新；预留审核修改buffer（建议初稿DDL前3-5天提交审核）
6. **受众调性区分**：B端稿件与C端稿件需严格区分，避免混用导致信息错位；同一卖点在不同受众语境下需重新包装
"""
    
    plan += f"""\n---\n\n## 参考资料与素材清单

- **产品白皮书/官方文档**：（请补充内部链接）
- **历史稿件/官方通稿**：（请补充参考链接）
- **视觉素材**：截图、PV、角色设定、UI展示（需确认可对外披露范围）
- **数据素材**：用户数据、市场表现、技术参数（需经IR审核）
- **竞品素材**：竞品分析报告、行业趋势数据（用于B端稿件支撑）

---

## 执行摘要

- **产品**：{game_name}（{main_genre}）
- **平台**：{', '.join(platforms)}
- **区域**：{target_region if target_region else '未指定'}
- **受众**：{', '.join(target_audiences)}
- **传播节点**：{', '.join([n['name'] + '(' + n['strategy'] + ')' for n in nodes])}
- **匹配素材**：{len(related_articles)} 篇
- **可用媒体**：{len(media_registry)} 家
- **初稿DDL**：建议根据实际节点倒推，预留审核修改buffer
- **生成模式**：本地规则（配置 DeepSeek API 可获得 AI 增强版）
"""
    
    return plan


# =============================================================================
# 模块1：媒体监测
# =============================================================================
if page == "媒体监测":
    st.title("📡 媒体监测")
    
    registry = load_media_registry()
    articles = load_csv_articles()
    wiki_outlets = load_wiki_outlets()
    
    # 统计媒体已收录文章数
    media_article_count = defaultdict(int)
    for a in articles:
        media_article_count[a.get("media_name", "")] += 1
    
    # 过滤器
    col1, col2, col3, col4, col5 = st.columns(5)
    with col1:
        name_filter = st.text_input("媒体名称", placeholder="搜索...")
    with col2:
        type_filter = st.multiselect(
            "媒体类型",
            ["行业B端", "玩家深度", "ToC垂类", "电竞"],
            default=[],
        )
    with col3:
        region_filter = st.multiselect(
            "地区",
            sorted(set(m["region"] for m in registry if m["region"])),
            default=[],
        )
    with col4:
        lang_filter = st.multiselect(
            "语言",
            sorted(set(m["language"] for m in registry if m["language"])),
            default=[],
        )
    with col5:
        tier_filter = st.multiselect(
            "Tier",
            ["tier_1", "tier_2"],
            default=[],
        )
    
    # 映射过滤条件
    type_map_rev = {v: k for k, v in MEDIA_CATEGORY_LABELS.items()}
    allowed_types = [type_map_rev.get(t, t) for t in type_filter]
    
    filtered = []
    for m in registry:
        if name_filter and name_filter.lower() not in m["name"].lower():
            continue
        if allowed_types and m["type"] not in allowed_types:
            continue
        if region_filter and m["region"] not in region_filter:
            continue
        if lang_filter and m["language"] not in lang_filter:
            continue
        if tier_filter and m["tier"] not in tier_filter:
            continue
        filtered.append(m)
    
    st.write(f"共 {len(filtered)} 家媒体（媒体库总计 {len(registry)} 家）")
    
    if filtered:
        df_data = []
        for m in filtered:
            articles_count = media_article_count.get(m["name"], 0)
            has_wiki = any(m["name"].lower().replace(" ", "-") in k.lower().replace("outlet-", "") for k in wiki_outlets.keys())
            df_data.append({
                "媒体名称": m["name"],
                "类型": MEDIA_CATEGORY_LABELS.get(m["type"], m["type"]),
                "地区": m["region"],
                "语言": m["language"],
                "Tier": m["tier"],
                "受众": m["audience"],
                "内容深度": m["content_depth"],
                "优先级": m["priority_score"],
                "已收录素材": articles_count,
                "Wiki画像": "✅" if has_wiki else "❌",
            })
        
        df = pd.DataFrame(df_data)
        st.dataframe(df, hide_index=True)
        
        st.divider()
        
        # 媒体画像详情
        st.subheader("📄 媒体画像详情")
        
        selected = st.selectbox(
            "选择媒体查看详情",
            [f"{m['name']} ({MEDIA_CATEGORY_LABELS.get(m['type'], m['type'])})" for m in filtered],
        )
        
        if selected:
            selected_name = selected.split(" (")[0]
            
            col_left, col_right = st.columns([2, 1])
            
            with col_left:
                # 查找 Wiki 页面
                wiki_key = None
                for k in wiki_outlets.keys():
                    if selected_name.lower().replace(" ", "-") in k.lower().replace("outlet-", ""):
                        wiki_key = k
                        break
                
                if wiki_key and wiki_key in wiki_outlets:
                    outlet = wiki_outlets[wiki_key]
                    st.markdown(f"### {outlet['title']}")
                    st.markdown(outlet['body'])
                else:
                    # 显示 media_registry 中的信息
                    m_info = next((m for m in registry if m["name"] == selected_name), None)
                    if m_info:
                        st.markdown(f"### {m_info['name']}")
                        st.markdown(f"**地区**: {m_info['region']} | **语言**: {m_info['language']} | **Tier**: {m_info['tier']}")
                        st.markdown(f"**受众**: {m_info['audience']}")
                        st.markdown(f"**内容深度**: {m_info['content_depth']} | **优先级评分**: {m_info['priority_score']}")
                        st.markdown(f"**来源类型**: {m_info['source_type']} | **可爬取**: {m_info['crawlable']}")
                        st.markdown(f"**备注**: {m_info['notes']}")
                        st.info("该媒体暂无 Wiki 画像页面。请执行 Ingest 操作积累素材后生成。")
            
            with col_right:
                # 显示该媒体已收录的文章
                media_articles = [a for a in articles if a.get("media_name") == selected_name]
                st.markdown(f"**已收录素材**: {len(media_articles)} 篇")
                
                if media_articles:
                    for a in media_articles[:10]:
                        st.markdown(f"- {a['title'][:40]}... ({'⭐'*a['quality_score']})")
                else:
                    st.info("暂无收录素材")
    else:
        st.info("没有符合条件的媒体。请调整筛选条件。")


# =============================================================================
# 模块2：素材采集
# =============================================================================
elif page == "素材采集":
    st.title("📥 素材采集")
    
    if IS_CLOUD:
        st.info("☁️ 当前运行在 Streamlit Cloud 环境。素材采集功能仅在本地环境可用。如需更新数据，请在本地运行采集脚本后推送至 GitHub。")
    
    tab1, tab2, tab3 = st.tabs(["单篇导入", "CSV 批量", "质量筛选"])
    
    with tab1:
        st.subheader("手动输入文章")
        
        col1, col2 = st.columns(2)
        with col1:
            title = st.text_input("文章标题", placeholder="例如：AI 重塑游戏开发流程")
        with col2:
            media_name = st.text_input("来源媒体", placeholder="例如：触乐")
        
        url = st.text_input("文章 URL", placeholder="https://...")
        content = st.text_area("文章正文", placeholder="粘贴文章正文内容...", height=300)
        
        if st.button("🚀 执行 Ingest", type="primary"):
            if not title or not content:
                st.error("请填写标题和正文")
            else:
                article_data = {
                    "title": title, "media_name": media_name or "手动输入",
                    "url": url or "", "content": content,
                    "date": datetime.now().strftime("%Y-%m-%d"),
                }
                with st.spinner("正在 Ingest..."):
                    success, output = run_ingest(article_data)
                if success:
                    st.success("Ingest 完成！")
                else:
                    st.error("Ingest 失败")
                st.code(output, height=300)
                st.rerun()
    
    with tab2:
        st.subheader("从 CSV 批量导入")
        
        articles = load_csv_articles()
        st.info(f"当前 CSV 文件中有 {len(articles)} 篇文章")
        
        if CSV_FILE.exists():
            with open(CSV_FILE, "r", encoding="utf-8") as f:
                sample = f.read(500)
            st.text_area("CSV 预览", sample, height=100, disabled=True)
        
        max_articles = st.number_input("最大导入数量", min_value=1, max_value=len(articles) or 100, value=min(5, len(articles) or 5))
        
        if st.button("📥 批量 Ingest", type="primary"):
            if IS_CLOUD:
                st.error("批量导入功能仅在本地环境可用")
            elif not CSV_FILE.exists():
                st.error("CSV 文件不存在")
            else:
                with st.spinner(f"正在导入 {max_articles} 篇文章..."):
                    result = subprocess.run(
                        [sys.executable, str(PROJECT_ROOT / "ingest.py"), "--csv", str(CSV_FILE), "--max", str(max_articles)],
                        capture_output=True, text=True, cwd=str(PROJECT_ROOT)
                    )
                if result.returncode == 0:
                    st.success(f"成功导入 {max_articles} 篇文章")
                else:
                    st.error("导入失败")
                st.code(result.stdout + result.stderr, height=300)
                st.rerun()
    
    with tab3:
        st.subheader("素材质量筛选")
        
        articles = load_csv_articles()
        if not articles:
            st.info("暂无素材")
        else:
            col1, col2, col3 = st.columns(3)
            with col1:
                quality_filter = st.multiselect(
                    "质量等级",
                    ["5星(原创深度)", "4星(评论/评测)", "3星(普通)", "2星(短讯)", "1星(财报/短讯)"],
                    default=["5星(原创深度)", "4星(评论/评测)"]
                )
            with col2:
                content_filter = st.multiselect(
                    "内容类型",
                    ["原创深度", "行业评论", "产品评测", "数据解读", "短讯速报", "财报数据"],
                    default=["原创深度", "行业评论", "产品评测"]
                )
            with col3:
                exclude_financial = st.checkbox("剔除财报/数据类", value=True)
            
            quality_map = {"5星(原创深度)": 5, "4星(评论/评测)": 4, "3星(普通)": 3, "2星(短讯)": 2, "1星(财报/短讯)": 1}
            allowed_scores = [quality_map[q] for q in quality_filter]
            content_map = {"原创深度": "original_deep", "行业评论": "industry_comment", "产品评测": "product_review", "数据解读": "data_report", "短讯速报": "brief", "财报数据": "financial"}
            allowed_content = [content_map[c] for c in content_filter]
            
            filtered = []
            for a in articles:
                score_ok = a["quality_score"] in allowed_scores
                content_ok = any(ct in allowed_content for ct in a.get("content_types", []))
                financial_ok = not (exclude_financial and ("financial" in a.get("content_types", []) or "data_report" in a.get("content_types", [])))
                if score_ok and content_ok and financial_ok:
                    filtered.append(a)
            
            st.write(f"筛选结果：{len(filtered)} / {len(articles)} 篇")
            
            if filtered:
                df = pd.DataFrame([
                    {
                        "标题": a["title"][:50] + "..." if len(a["title"]) > 50 else a["title"],
                        "媒体": a["media_name"],
                        "质量": "⭐" * a["quality_score"],
                        "类型": ", ".join([CONTENT_TYPE_LABELS.get(ct, ct) for ct in a["content_types"][:2]]),
                        "品类": ", ".join([GAME_GENRE_LABELS.get(g, g) for g in a["genres"][:2]]),
                        "字数": a["char_count"],
                    }
                    for a in filtered[:50]
                ])
                st.dataframe(df, hide_index=True)


# =============================================================================
# 模块3：文章案例检索
# =============================================================================
elif page == "文章案例检索":
    st.title("🔍 文章案例检索")
    
    articles = load_csv_articles()
    
    st.markdown("通过关键词、游戏类型、内容类型等多维度检索知识库中的文章素材。")
    
    col1, col2, col3 = st.columns(3)
    with col1:
        keyword = st.text_input("关键词搜索", placeholder="输入关键词搜索标题和正文...")
    with col2:
        genre_search = st.multiselect(
            "游戏品类",
            list(GAME_GENRE_LABELS.values()),
            default=[],
        )
    with col3:
        content_search = st.multiselect(
            "内容类型",
            ["原创深度", "行业评论", "产品评测", "数据解读", "短讯速报", "财报数据"],
            default=[],
        )
    
    col4, col5, col6 = st.columns(3)
    with col4:
        platform_search = st.multiselect("平台", list(PLATFORM_LABELS.values()), default=[])
    with col5:
        audience_search = st.multiselect("受众", list(AUDIENCE_LABELS.values()), default=[])
    with col6:
        quality_min_search = st.slider("最低质量", 1, 5, 1)
    
    # 映射
    genre_map_rev = {v: k for k, v in GAME_GENRE_LABELS.items()}
    content_map_rev = {v: k for k, v in CONTENT_TYPE_LABELS.items()}
    platform_map_rev = {v: k for k, v in PLATFORM_LABELS.items()}
    audience_map_rev = {v: k for k, v in AUDIENCE_LABELS.items()}
    
    allowed_genres = [genre_map_rev.get(g, g) for g in genre_search]
    allowed_content = [content_map_rev.get(c, c) for c in content_search]
    allowed_platforms = [platform_map_rev.get(p, p) for p in platform_search]
    allowed_audiences = [audience_map_rev.get(a, a) for a in audience_search]
    
    results = []
    for a in articles:
        score = 0
        
        # 关键词匹配
        if keyword:
            text = f"{a.get('title', '')} {a.get('fulltext', '')[:1000]}".lower()
            if keyword.lower() in text:
                score += 10 * text.count(keyword.lower())
        
        # 品类匹配
        if allowed_genres and any(g in a.get("genres", []) for g in allowed_genres):
            score += 20
        
        # 内容类型匹配
        if allowed_content and any(ct in a.get("content_types", []) for ct in allowed_content):
            score += 15
        
        # 平台匹配
        if allowed_platforms and any(p in a.get("platforms", []) for p in allowed_platforms):
            score += 10
        
        # 受众匹配
        if allowed_audiences and any(aud in a.get("audiences", []) for aud in allowed_audiences):
            score += 10
        
        # 质量
        if a["quality_score"] >= quality_min_search:
            score += a["quality_score"] * 2
        else:
            score = 0
        
        if score > 0 or (not keyword and not allowed_genres and not allowed_content and not allowed_platforms and not allowed_audiences):
            if a["quality_score"] >= quality_min_search:
                results.append((a, score))
    
    # 排序
    results.sort(key=lambda x: x[1], reverse=True)
    
    st.write(f"检索结果：{len(results)} 篇")
    
    if results:
        df = pd.DataFrame([
            {
                "标题": a["title"][:50] + "..." if len(a["title"]) > 50 else a["title"],
                "媒体": a["media_name"],
                "质量": "⭐" * a["quality_score"],
                "类型": ", ".join([CONTENT_TYPE_LABELS.get(ct, ct) for ct in a["content_types"][:2]]),
                "品类": ", ".join([GAME_GENRE_LABELS.get(g, g) for g in a["genres"][:2]]),
                "平台": ", ".join([PLATFORM_LABELS.get(p, p) for p in a["platforms"][:2]]),
                "受众": ", ".join([AUDIENCE_LABELS.get(aud, aud) for aud in a["audiences"][:2]]),
                "字数": a["char_count"],
                "匹配度": score,
            }
            for a, score in results[:100]
        ])
        st.dataframe(df, hide_index=True)
        
        # 文章详情
        st.divider()
        st.subheader("📄 文章详情")
        
        selected = st.selectbox(
            "选择文章查看",
            [f"{a['media_name']} | {a['title'][:50]}" for a, _ in results[:50]],
        )
        
        if selected:
            selected_article = next((a for a, s in results if f"{a['media_name']} | {a['title'][:50]}" == selected), None)
            if selected_article:
                st.markdown(f"**{selected_article['title']}**")
                st.caption(f"{selected_article['media_name']} | {selected_article.get('publish_date', '')[:10]}")
                st.markdown(f"**标签**: 质量{'⭐'*selected_article['quality_score']} | 内容类型: {', '.join([CONTENT_TYPE_LABELS.get(ct, ct) for ct in selected_article['content_types']])} | 品类: {', '.join([GAME_GENRE_LABELS.get(g, g) for g in selected_article['genres']])}")
                st.text_area("正文", selected_article.get("fulltext", "")[:2000], height=300, disabled=True)
    else:
        st.info("没有找到符合条件的文章。请调整检索条件。")


# =============================================================================
# 模块4：传播规划生成
# =============================================================================
elif page == "传播规划生成":
    st.title("📋 传播规划生成")
    
    st.markdown("输入游戏产品信息，基于媒体知识库生成专业传播规划。支持 DeepSeek API 增强生成质量。")
    
    # API 配置检查
    api_key = st.session_state.get("deepseek_api_key", "")
    if not api_key:
        st.info("💡 提示：在「设置」页配置 DeepSeek API Key 可启用 AI 增强生成")
    
    with st.container():
        st.subheader("🎮 产品信息输入")
        
        # 初始化 session state（跨页面持久化）
        _plan_defaults = {
            "plan_game_name": "",
            "plan_main_genre": list(GAME_SUBGENRES.keys())[0],
            "plan_sub_genres": [],
            "plan_platforms": ["PC"],
            "plan_target_audiences": ["C端"],
            "plan_target_region": "",
            "plan_custom_audience": "",
            "plan_selling_points": "",
            "plan_competitor": "",
            "plan_tone_style": "自动推断",
            "plan_budget_hint": "中规模（覆盖主要圈层）",
        }
        for k, v in _plan_defaults.items():
            if k not in st.session_state:
                st.session_state[k] = v
        
        # 草稿加载
        draft_file = DATA_DIR / "plan_draft.json"
        if draft_file.exists():
            col_draft, _ = st.columns([1, 4])
            with col_draft:
                if st.button("📂 加载上次草稿"):
                    with open(draft_file, "r", encoding="utf-8") as f:
                        draft = json.load(f)
                    for k, v in draft.items():
                        if k == "plan_nodes_df":
                            st.session_state[k] = pd.DataFrame(v)
                        else:
                            st.session_state[k] = v
                    st.rerun()
        
        col1, col2 = st.columns(2)
        with col1:
            game_name = st.text_input("游戏名称 *", placeholder="例如：原神", key="plan_game_name")
            main_genre = st.selectbox("主玩法类型 *", list(GAME_SUBGENRES.keys()), key="plan_main_genre")
            sub_genres = st.multiselect(f"{main_genre} 细分玩法", GAME_SUBGENRES[main_genre], key="plan_sub_genres")
        
        with col2:
            platforms = st.multiselect("发行平台 *", PLATFORMS, key="plan_platforms")
            target_audiences = st.multiselect("目标受众 *", TARGET_AUDIENCES, key="plan_target_audiences")
        
        col3, col4 = st.columns(2)
        with col3:
            target_region = st.text_input("发行区域 / 市场", placeholder="例如：中国、东南亚、北美、全球...", key="plan_target_region")
        with col4:
            custom_audience = st.text_input("自定义受众（可选）", placeholder="例如：二次元圈层、军迷群体、女性玩家...", key="plan_custom_audience")
        
        st.markdown("**传播节点**")
        st.caption("每个节点独立配置传播策略，直接命名并指定时间。阶段说明可用于描述子阶段（如：参展前预热+参展后回顾）")
        
        if "plan_nodes_df" not in st.session_state:
            st.session_state.plan_nodes_df = pd.DataFrame([
                {"节点名称": "首曝", "策略": "集中爆发", "时间/排期": "T+0", "阶段说明": ""},
                {"节点名称": "公测", "策略": "分阶段传播", "时间/排期": "T+14", "阶段说明": ""},
            ])
        
        edited_df = st.data_editor(
            st.session_state.plan_nodes_df,
            num_rows="dynamic",
            column_config={
                "节点名称": st.column_config.TextColumn("节点名称", required=True, help="例如：首曝、CBT、游戏展海外首曝"),
                "策略": st.column_config.SelectboxColumn("策略", options=["集中爆发", "分阶段传播"], required=True, default="集中爆发"),
                "时间/排期": st.column_config.TextColumn("时间/排期", help="例如：T+0、6月5日、CBT前7天"),
                "阶段说明": st.column_config.TextColumn("阶段说明", help="例如：参展前预热+参展后回顾；或：预热（媒体预约）→爆发（现场报道）→扩散（深度回顾）"),
            },
            use_container_width=True,
            hide_index=True,
        )
        
        # 手动持久化，避免 st.data_editor 的 key 机制导致状态格式错误
        st.session_state.plan_nodes_df = edited_df
        
        selling_points = st.text_area("核心卖点 / 传播主题 *", placeholder="例如：开放世界探索 + 二次元美术 + 跨平台互通。请输入3-5个核心传播卖点...", height=80, key="plan_selling_points")
        competitor = st.text_input("竞品参考（可选）", placeholder="例如：塞尔达传说、幻塔", key="plan_competitor")
        
        # 高级选项
        with st.expander("高级选项"):
            col_a, col_b = st.columns(2)
            with col_a:
                tone_style = st.selectbox("稿件风格倾向", ["自动推断", "客观专业", "故事化", "数据驱动", "技术深度", "轻松活泼"], key="plan_tone_style")
            with col_b:
                budget_hint = st.selectbox("预算规模提示", ["不限", "小规模（聚焦核心媒体）", "中规模（覆盖主要圈层）", "大规模（全渠道饱和）"], key="plan_budget_hint")
        
        # 保存/清空草稿
        scol1, scol2 = st.columns(2)
        with scol1:
            if st.button("💾 保存草稿"):
                nodes_data = st.session_state.plan_nodes_df.to_dict("records") if isinstance(st.session_state.plan_nodes_df, pd.DataFrame) else []
                draft = {
                    "plan_game_name": st.session_state.get("plan_game_name", ""),
                    "plan_main_genre": st.session_state.get("plan_main_genre", ""),
                    "plan_sub_genres": st.session_state.get("plan_sub_genres", []),
                    "plan_platforms": st.session_state.get("plan_platforms", []),
                    "plan_target_audiences": st.session_state.get("plan_target_audiences", []),
                    "plan_target_region": st.session_state.get("plan_target_region", ""),
                    "plan_custom_audience": st.session_state.get("plan_custom_audience", ""),
                    "plan_selling_points": st.session_state.get("plan_selling_points", ""),
                    "plan_competitor": st.session_state.get("plan_competitor", ""),
                    "plan_tone_style": st.session_state.get("plan_tone_style", "自动推断"),
                    "plan_budget_hint": st.session_state.get("plan_budget_hint", "中规模（覆盖主要圈层）"),
                    "plan_nodes_df": nodes_data,
                }
                with open(draft_file, "w", encoding="utf-8") as f:
                    json.dump(draft, f, ensure_ascii=False, indent=2)
                st.success("草稿已保存！")
        with scol2:
            if st.button("🗑️ 清空输入"):
                for k in _plan_defaults.keys():
                    st.session_state[k] = _plan_defaults[k]
                st.session_state.plan_nodes_df = pd.DataFrame([
                    {"节点名称": "首曝", "策略": "集中爆发", "时间/排期": "T+0", "阶段说明": ""},
                    {"节点名称": "公测", "策略": "分阶段传播", "时间/排期": "T+14", "阶段说明": ""},
                ])
                st.rerun()
    
    st.divider()
    
    if st.button("📋 生成传播规划", type="primary"):
        # 构建节点列表
        all_nodes = []
        for _, row in edited_df.iterrows():
            name = str(row.get("节点名称", "")).strip()
            if name:
                all_nodes.append({
                    "key": name,
                    "name": name,
                    "strategy": row.get("策略", "集中爆发"),
                    "time": str(row.get("时间/排期", "")).strip(),
                    "description": str(row.get("阶段说明", "")).strip(),
                })
        
        if not game_name or not selling_points or not platforms or not target_audiences or not all_nodes:
            st.error("请填写必填项（带 * 的字段），至少选择一个传播节点")
        else:
            with st.spinner("正在分析媒体库并生成规划..."):
                articles = load_csv_articles()
                registry = load_media_registry()
                
                # 合并自定义受众
                all_audiences = target_audiences[:]
                if custom_audience.strip():
                    all_audiences.append(custom_audience.strip())
                
                # 匹配相关素材
                related_articles = []
                genre_key = None
                for gk, gl in GAME_GENRE_LABELS.items():
                    if gl == main_genre:
                        genre_key = gk
                        break
                
                for a in articles:
                    score = 0
                    if genre_key and genre_key in a.get("genres", []):
                        score += 10
                    aud_map = {"B端": "b2b_dev", "C端": "b2c_core", "投资人": "investor", "泛科技": "tech_general"}
                    for ta in target_audiences:
                        if aud_map.get(ta) in a.get("audiences", []):
                            score += 5
                    score += a["quality_score"] * 2
                    if score > 0:
                        related_articles.append((a, score))
                
                related_articles.sort(key=lambda x: x[1], reverse=True)
                
                # 生成规划
                if api_key:
                    prompt = build_plan_prompt(game_name, main_genre, sub_genres, platforms, all_audiences, all_nodes, selling_points, competitor, target_region, tone_style, related_articles, registry)
                    plan = call_deepseek(prompt, api_key, model="deepseek-chat", temperature=0.7, max_tokens=4000)
                else:
                    plan = generate_local_plan(game_name, main_genre, sub_genres, platforms, all_audiences, all_nodes, selling_points, competitor, target_region, tone_style, related_articles, registry)
            
            if plan:
                st.success("传播规划生成完成！")
                st.markdown(plan)
                
                plan_id = f"{game_name}-{datetime.now().strftime('%Y%m%d%H%M%S')}"
                
                # 导出/下载按钮
                plan_json_data = json.dumps({
                    "game_name": game_name, "genre": main_genre, "sub_genres": sub_genres,
                    "platforms": platforms, "target_audiences": all_audiences,
                    "nodes": all_nodes, "selling_points": selling_points,
                    "competitor": competitor, "target_region": target_region,
                    "tone_style": tone_style, "budget_hint": budget_hint,
                    "plan": plan, "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "api_used": bool(api_key),
                }, ensure_ascii=False, indent=2)
                ec1, ec2, ec3 = st.columns(3)
                with ec1:
                    st.download_button(
                        label="📥 下载 Markdown",
                        data=plan,
                        file_name=f"{game_name}_传播规划.md",
                        mime="text/markdown",
                        key=f"dl_md_{plan_id}"
                    )
                with ec2:
                    st.download_button(
                        label="📥 下载 JSON",
                        data=plan_json_data,
                        file_name=f"{game_name}_传播规划.json",
                        mime="application/json",
                        key=f"dl_json_{plan_id}"
                    )
                with ec3:
                    with st.expander("📋 复制全文"):
                        st.text_area("传播规划全文", value=plan, height=300, label_visibility="collapsed")
                
                # 保存规划
                plans = _load_json(PLANS_FILE)
                plans[plan_id] = {
                    "game_name": game_name, "genre": main_genre, "sub_genres": sub_genres,
                    "platforms": platforms, "target_audiences": all_audiences,
                    "nodes": all_nodes, "selling_points": selling_points,
                    "competitor": competitor, "target_region": target_region, "tone_style": tone_style, "budget_hint": budget_hint,
                    "plan": plan, "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    "api_used": bool(api_key),
                }
                _save_json(PLANS_FILE, plans)
                
                # 记录历史
                history = _load_json(HISTORY_FILE)
                history_entry = {
                    "type": "plan", "plan_id": plan_id, "game_name": game_name,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                history[f"plan_{plan_id}"] = history_entry
                _save_json(HISTORY_FILE, history)
                
                st.info(f"规划已保存（ID: {plan_id}）")
                
                st.divider()
                
                # 快速评分入口
                st.subheader("👤 快速评分")
                st.markdown("生成质量如何？前往「Human Rating」页进行详细评分。")
                
                quick_score = st.slider("总体评分", 1, 5, 3, key=f"quick_{plan_id}")
                if st.button("提交快速评分", key=f"btn_quick_{plan_id}"):
                    ratings = _load_json(RATINGS_FILE)
                    ratings[plan_id] = {
                        "type": "plan", "score": quick_score, "dimensions": {},
                        "game_name": game_name, "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                    }
                    _save_json(RATINGS_FILE, ratings)
                    st.success("评分已保存！")
            else:
                st.error("规划生成失败，请检查 API 配置或重试。")

# =============================================================================
# 模块5：Human Rating
# =============================================================================
elif page == "Human Rating":
    st.title("👤 Human Rating")
    
    st.markdown("对生成的传播规划进行多维度评分，反馈数据用于持续优化系统。")
    
    plans = _load_json(PLANS_FILE)
    ratings = _load_json(RATINGS_FILE)
    
    if not plans:
        st.info("暂无传播规划。请前往「传播规划生成」创建规划后再评分。")
    else:
        # 选择规划
        plan_items = sorted(plans.items(), key=lambda x: x[1].get("created", ""), reverse=True)
        selected_plan = st.selectbox(
            "选择规划进行评分",
            [f"{p['game_name']} ({p['created']}) [{pid}]" for pid, p in plan_items],
        )
        
        if selected_plan:
            plan_id = selected_plan.split("[")[-1].rstrip("]")
            plan_data = plans.get(plan_id, {})
            
            st.markdown(f"**产品**: {plan_data.get('game_name', '未知')} | **品类**: {plan_data.get('genre', '未知')} | **生成时间**: {plan_data.get('created', '')}")
            
            if plan_data.get("api_used"):
                st.caption("🤖 该规划由 DeepSeek AI 生成")
            else:
                st.caption("⚙️ 该规划由本地规则生成")
            
            st.divider()
            
            # 多维度评分
            st.subheader("多维度评分")
            
            existing = ratings.get(plan_id, {})
            existing_dims = existing.get("dimensions", {})
            
            cols = st.columns(len(RATING_DIMENSIONS))
            dim_scores = {}
            for i, dim in enumerate(RATING_DIMENSIONS):
                with cols[i]:
                    dim_scores[dim] = st.slider(dim, 1, 5, existing_dims.get(dim, 3), key=f"dim_{plan_id}_{dim}")
            
            overall = st.slider("总体评分", 1, 5, existing.get("score", 3), key=f"overall_{plan_id}")
            
            feedback = st.text_area(
                "详细反馈 / 修改建议",
                value=existing.get("feedback", ""),
                placeholder="例如：媒体匹配不够精准，缺少XX媒体；选题方向过于泛化，建议增加XX角度；稿件brief字数建议不合理...",
                height=120,
            )
            
            if st.button("💾 提交评分", type="primary"):
                ratings[plan_id] = {
                    "type": "plan",
                    "score": overall,
                    "dimensions": dim_scores,
                    "feedback": feedback,
                    "game_name": plan_data.get("game_name", ""),
                    "genre": plan_data.get("genre", ""),
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                _save_json(RATINGS_FILE, ratings)
                
                # 学习数据积累
                learning = _load_json(LEARNING_FILE)
                learning_entry = {
                    "plan_id": plan_id,
                    "scores": dim_scores,
                    "overall": overall,
                    "feedback": feedback,
                    "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
                }
                if "ratings_history" not in learning:
                    learning["ratings_history"] = []
                learning["ratings_history"].append(learning_entry)
                _save_json(LEARNING_FILE, learning)
                
                st.success("评分已保存！学习数据已更新。")
            
            # 查看历史评分
            st.divider()
            st.subheader("📊 该规划的历史评分")
            
            learning = _load_json(LEARNING_FILE)
            history = [h for h in learning.get("ratings_history", []) if h.get("plan_id") == plan_id]
            
            if history:
                for h in history:
                    st.markdown(f"**{h['timestamp']}** — 总体: {'⭐'*h['overall']} | 维度: {', '.join([f'{k}:{v}' for k,v in h['scores'].items()])}")
                    if h.get("feedback"):
                        st.caption(f"反馈: {h['feedback'][:100]}")
            else:
                st.info("暂无历史评分")
            
            st.divider()
            
            # 学习洞察
            st.subheader("🧠 学习洞察")
            
            all_history = learning.get("ratings_history", [])
            if len(all_history) >= 3:
                avg_overall = sum(h["overall"] for h in all_history) / len(all_history)
                avg_dims = {}
                for dim in RATING_DIMENSIONS:
                    scores = [h["scores"].get(dim, 0) for h in all_history if "scores" in h]
                    if scores:
                        avg_dims[dim] = sum(scores) / len(scores)
                
                st.markdown(f"**历史评分均值**: {'⭐'*round(avg_overall)} ({avg_overall:.1f}/5)")
                
                dim_df = pd.DataFrame([{"维度": k, "平均分": v} for k, v in avg_dims.items()])
                st.bar_chart(dim_df.set_index("维度"))
                
                weak_dim = min(avg_dims, key=avg_dims.get)
                st.info(f"💡 系统发现 **{weak_dim}** 维度评分偏低，建议重点关注并优化。")
            else:
                st.info("已收集 {len(all_history)} 条评分。积累3条以上后，系统将生成学习洞察。".format(len(all_history)))


# =============================================================================
# 模块6：学习历史查看
# =============================================================================
elif page == "学习历史":
    st.title("📚 学习历史")
    
    st.markdown("查看所有查询、传播规划、评分记录的历史归档。")
    
    tab1, tab2, tab3 = st.tabs(["传播规划历史", "评分记录", "查询日志"])
    
    with tab1:
        plans = _load_json(PLANS_FILE)
        if plans:
            plan_items = sorted(plans.items(), key=lambda x: x[1].get("created", ""), reverse=True)
            for pid, p in plan_items:
                with st.expander(f"{p['game_name']} ({p.get('genre', '未知')}) — {p['created']}"):
                    st.markdown(f"**平台**: {', '.join(p.get('platforms', []))}")
                    st.markdown(f"**受众**: {', '.join(p.get('target_audiences', []))}")
                    st.markdown(f"**节点**: {', '.join([n['name'] for n in p.get('nodes', [])])}")
                    st.markdown(f"**卖点**: {p.get('selling_points', '')}")
                    st.markdown(f"**API增强**: {'✅' if p.get('api_used') else '❌'}")
                    
                    # 下载按钮
                    dcol1, dcol2 = st.columns(2)
                    with dcol1:
                        st.download_button(
                            label="📥 下载 Markdown",
                            data=p.get("plan", ""),
                            file_name=f"{p['game_name']}_传播规划.md",
                            mime="text/markdown",
                            key=f"dl_hist_md_{pid}"
                        )
                    with dcol2:
                        st.download_button(
                            label="📥 下载 JSON",
                            data=json.dumps(p, ensure_ascii=False, indent=2),
                            file_name=f"{p['game_name']}_传播规划.json",
                            mime="application/json",
                            key=f"dl_hist_json_{pid}"
                        )
                    
                    st.markdown("---")
                    st.markdown(p.get("plan", "（无规划内容）"))
        else:
            st.info("暂无传播规划历史。")
    
    with tab2:
        ratings = _load_json(RATINGS_FILE)
        if ratings:
            rating_items = sorted(ratings.items(), key=lambda x: x[1].get("timestamp", ""), reverse=True)
            for rid, r in rating_items:
                with st.expander(f"{r.get('game_name', '未知')} — {'⭐'*r.get('score', 0)} — {r.get('timestamp', '')}"):
                    dims = r.get("dimensions", {})
                    if dims:
                        st.markdown("**维度评分**: " + " | ".join([f"{k}: {'⭐'*v}" for k, v in dims.items()]))
                    if r.get("feedback"):
                        st.markdown(f"**反馈**: {r['feedback']}")
        else:
            st.info("暂无评分记录。")
    
    with tab3:
        history = _load_json(HISTORY_FILE)
        if history:
            hist_items = sorted(history.items(), key=lambda x: x[1].get("timestamp", ""), reverse=True)
            for hid, h in hist_items:
                st.markdown(f"- **{h.get('type', 'unknown')}**: {h.get('game_name', '未命名')} @ {h.get('timestamp', '')}")
        else:
            st.info("暂无查询日志。")
    
    st.divider()
    
    # 数据导出
    st.subheader("数据导出")
    
    col1, col2 = st.columns(2)
    with col1:
        if st.button("📥 导出评分数据"):
            st.download_button(
                "下载 ratings.json",
                json.dumps(ratings, ensure_ascii=False, indent=2),
                file_name="human_ratings.json",
                mime="application/json",
            )
    with col2:
        if st.button("📥 导出规划数据"):
            st.download_button(
                "下载 plans.json",
                json.dumps(plans, ensure_ascii=False, indent=2),
                file_name="content_plans.json",
                mime="application/json",
            )


# =============================================================================
# 设置页
# =============================================================================
elif page == "设置":
    st.title("⚙️ 设置")
    
    tab1, tab2, tab3 = st.tabs(["API 配置", "数据管理", "关于"])
    
    with tab1:
        st.subheader("DeepSeek API 配置")
        
        current_key = st.session_state.get("deepseek_api_key", "")
        api_key = st.text_input(
            "DeepSeek API Key",
            type="password",
            placeholder="sk-...",
            value=current_key,
            help="用于传播规划生成的 AI 增强。支持 deepseek-chat 和 deepseek-reasoner 模型。"
        )
        
        if api_key:
            st.session_state["deepseek_api_key"] = api_key
            st.success("API Key 已设置（仅当前会话有效）")
            
            # 测试连接
            if st.button("🧪 测试连接"):
                with st.spinner("测试 DeepSeek API 连接..."):
                    test_result = call_deepseek("你好", api_key, max_tokens=50)
                if test_result and not test_result.startswith("[API Error"):
                    st.success("连接成功！")
                    st.code(test_result[:100])
                else:
                    st.error(f"连接失败: {test_result}")
        
        st.divider()
        st.caption("API Key 仅在当前会话中保存，不会写入文件。")
    
    with tab2:
        st.subheader("数据管理")
        
        col1, col2, col3 = st.columns(3)
        if IS_CLOUD:
            st.info("☁️ 数据管理功能仅在本地环境可用")
        else:
            with col1:
                if st.button("🗑️ 清空 Wiki 目录"):
                    if st.checkbox("确认删除？"):
                        import shutil
                        for subdir in ["concepts", "entities", "outlets", "syntheses"]:
                            d = WIKI_DIR / subdir
                            if d.exists():
                                shutil.rmtree(d)
                                d.mkdir()
                        st.success("Wiki 目录已清空")
                        st.rerun()
            
            with col2:
                if st.button("📦 备份 Wiki"):
                    import shutil
                    backup_dir = PROJECT_ROOT / f"wiki_backup_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                    shutil.copytree(WIKI_DIR, backup_dir)
                    st.success(f"已备份到 {backup_dir.name}")
        
        with col3:
            if st.button("📊 重新统计"):
                st.rerun()
        
        st.divider()
        
        st.subheader("文件信息")
        files_info = []
        for f in [CSV_FILE, MEDIA_REGISTRY_FILE, RATINGS_FILE, PLANS_FILE, HISTORY_FILE, LEARNING_FILE]:
            if f.exists():
                stat = f.stat()
                files_info.append({
                    "文件": f.name,
                    "大小": f"{stat.st_size / 1024:.1f} KB",
                    "修改时间": datetime.fromtimestamp(stat.st_mtime).strftime("%Y-%m-%d %H:%M"),
                })
        
        if files_info:
            df_files = pd.DataFrame(files_info)
            st.dataframe(df_files, hide_index=True)
    
    with tab3:
        st.subheader("关于")
        st.markdown("""
        **游戏发行传播规划工作台 v3.0**
        
        专为游戏发行 PR/媒体传播场景设计，六大核心模块：
        1. 媒体监测 — 88家媒体画像与筛选
        2. 素材采集 — 文章导入与质量筛选
        3. 文章案例检索 — 多维度素材检索
        4. 传播规划生成 — AI/本地双模式规划输出
        5. Human Rating — 多维度评分与学习闭环
        6. 学习历史 — 查询与评分归档
        
        **技术栈：** Python 3.13 + Streamlit + DeepSeek API
        **版本：** v3.0
        """)
        st.divider()
        st.caption("© 2026 游戏发行传播规划工作台")
