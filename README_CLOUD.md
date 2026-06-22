# 游戏发行传播规划工作台 — Streamlit Cloud 部署指南

## 项目简介

面向游戏发行 PR 场景的智能工作台，包含媒体监测、文章案例检索、传播规划生成、Human Rating 等核心模块。

**在线试用**：部署后获得 `https://xxx.streamlit.app` 链接，无需安装任何软件。

---

## 快速部署（5 分钟）

### 步骤 1：创建 GitHub 仓库

1. 访问 https://github.com/new
2. 仓库名称：`llmwiki-pr`（或其他你喜欢的名字）
3. 选择 **Public**（或 Private，但 Private 需要 Streamlit Cloud 付费）
4. 点击 **Create repository**

### 步骤 2：上传文件

将以下文件从 `deploy_package` 文件夹上传到 GitHub 仓库根目录：

```
app.py                    ← Cloud 入口（已改造）
app_streamlit.py          ← 本地入口（保留）
articles_fulltext.csv     ← 文章数据库
media_registry.csv        ← 媒体注册表
content_plans.json        ← 规划归档（可选）
query_history.json        ← 查询历史（可选）
requirements.txt          ← Python 依赖
README.md                 ← 说明文档
wiki/                     ← 媒体画像目录
    outlets/
```

**上传方式**：
- 方式 A：GitHub 网页直接拖拽上传
- 方式 B：命令行
  ```bash
  git clone https://github.com/你的用户名/llmwiki-pr.git
  cd llmwiki-pr
  # 复制上述文件到本目录
  git add .
  git commit -m "Initial deployment"
  git push origin main
  ```

### 步骤 3：部署到 Streamlit Cloud

1. 访问 https://streamlit.io/cloud
2. 用 GitHub 账号登录
3. 点击 **New app**
4. 选择仓库：`你的用户名/llmwiki-pr`
5. 主文件路径：`app.py`
6. 点击 **Deploy**

等待 1-2 分钟，部署完成后自动跳转到应用页面。

---

## 数据更新流程

Streamlit Cloud 无法运行浏览器自动化采集，数据更新需在本地完成后推送。

```
本地电脑                    GitHub 仓库              Streamlit Cloud
   │                            │                          │
   │  [运行采集脚本]              │                          │
   │  crawl_all_media.js        │                          │
   │       │                    │                          │
   │       ▼                    │                          │
   │  articles_fulltext.csv 更新 │                          │
   │       │                    │                          │
   │       └─────git push──────>│                          │
   │                            │  数据文件更新               │
   │                            └─────自动触发部署──────────>│
   │                                                       │
   │                                                       ▼
   │                                                   应用刷新
```

**更新步骤**：
```bash
# 在本机完成采集
node crawl_all_media.js

# 推送更新到 GitHub
git add articles_fulltext.csv
git commit -m "Update articles: $(date +%Y-%m-%d)"
git push origin main

# Streamlit Cloud 会自动重新部署（约 1-2 分钟）
```

---

## 文件说明

| 文件 | Cloud 用途 | 本地用途 |
|------|-----------|---------|
| `app.py` | Cloud 入口（子进程功能已禁用） | 不使用 |
| `app_streamlit.py` | 不使用 | 本地完整版（含采集） |
| `articles_fulltext.csv` | 只读数据 | 只读 + 本地采集追加 |
| `media_registry.csv` | 只读数据 | 只读 |
| `wiki/outlets/` | 只读媒体画像 | 只读 |
| `content_plans.json` | Cloud 写入 `/tmp`（重启丢失） | 本地持久保存 |
| `query_history.json` | Cloud 写入 `/tmp`（重启丢失） | 本地持久保存 |

**注意**：Cloud 上生成的规划、评分、历史记录保存在临时目录，应用重启后会丢失。如需持久化，需额外配置数据库（如 Supabase、Google Sheets）。

---

## 功能对比

| 功能 | Cloud 版本 | 本地版本 |
|------|-----------|---------|
| 媒体监测 | 支持 | 支持 |
| 文章案例检索 | 支持 | 支持 |
| 传播规划生成 | 支持 | 支持 |
| Human Rating | 支持（临时存储） | 支持（持久存储） |
| 素材采集（Ingest） | 不支持 | 支持 |
| 数据管理（清空/备份） | 不支持 | 支持 |
| 本地文件导入 | 不支持 | 支持 |

---

## 常见问题

**Q: 部署失败怎么办？**
- 检查 `requirements.txt` 是否包含所有依赖
- 检查 `app.py` 是否有语法错误
- 查看 Streamlit Cloud 日志（管理后台 → Logs）

**Q: 数据文件太大怎么办？**
- GitHub 单文件限制 100MB
- 如果 `articles_fulltext.csv` 超过限制，可以：
  - 只保留前 500 篇文章用于演示
  - 或使用 Git LFS 管理大文件

**Q: 如何添加 API Key？**
- 在 Streamlit Cloud 管理后台 → Settings → Secrets
- 添加 `DEEPSEEK_API_KEY = "你的API密钥"`
- 在 `app.py` 中通过 `st.secrets["DEEPSEEK_API_KEY"]` 读取

**Q: 自定义域名？**
- Streamlit Cloud 免费版不支持自定义域名
- 付费版（Team 及以上）支持

---

## 技术栈

- Python 3.10+
- Streamlit 1.30+
- Pandas 2.0+
- 数据存储：CSV / JSON（Cloud 临时存储）

---

*Last updated: 2026-06-22*
