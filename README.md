# 每日四篇 · Daily Reads

每天从 33 个工程 / 系统设计 / 管理 / 产品 & AI 信息源里抓 RSS，用 DeepSeek 选出 4 篇（四类各 1 篇），
生成 Markdown 推送，并把全部历史发布成静态网站 + RSS。

目标读者：工作日只有碎片时间、需要高信息密度输入的工程师。

## 产出

| 产物 | 位置 | 用途 |
| --- | --- | --- |
| 每日 Markdown | `digests/YYYY-MM-DD.md` | 直接复制到聊天、Notion、Obsidian |
| 结构化数据 | `data/digests/YYYY-MM-DD.json` | 站点数据源、可二次加工 |
| 静态站点 | `docs/index.html` | 全部历史、搜索、按类别筛选 |
| RSS | `docs/feed.xml` | 丢进任意阅读器 |
| 聊天推送 | Feishu / Telegram / 通用 Webhook | 生成后自动推送 |
| 去重状态 | `data/seen.json` | 已推荐过的文章不再出现 |

站点示例（本地生成后打开 `docs/index.html`）：按日期倒序，卡片含中文译名、英文原标题、核心洞察、阅读价值、预计耗时和原文链接。

## 架构

```mermaid
flowchart LR
  subgraph sources[33 个 RSS 源]
    A1[工程架构]
    A2[系统设计]
    A3[工程管理]
    A4[产品 & Agent]
  end
  sources --> fetch[fetch.py\n并发抓取 / 清洗 / 去跟踪参数]
  fetch --> score[score.py\n时效 + 权重 + 关键词预排序]
  score -->|每类 ≤12 篇候选| llm[llm.py\nDeepSeek 选题 + 严格校验]
  llm --> md[render.py\nMarkdown]
  llm --> json[data/digests]
  json --> site[site.py\nJinja2 静态站 + RSS]
  md --> notify[notify.py\nFeishu / Telegram / Webhook]
  site --> pages[GitHub Pages]
```

设计要点：

- **模型只输出索引，不输出链接。** URL 由程序按候选索引回填，杜绝幻觉链接。
- **输出必须是严格 JSON。** 校验 4 篇、4 个类别各 1、索引不重复；失败自动带错误重试一次，仍失败则当日任务失败而不是发布坏数据。
- **预排序控制成本。** 每类只喂 12 篇候选（约 1.5 万 tokens），DeepSeek 单日成本约几分钱。
- **失败隔离。** 单个 RSS 源挂掉只记日志，不影响当日任务；推送失败不影响站点发布。

## 快速开始

```bash
uv sync
export DEEPSEEK_API_KEY=sk-...          # PowerShell: $env:DEEPSEEK_API_KEY="sk-..."

# 只抓取和预排序，不调用模型：先确认源还活着
uv run python -m digest.main --dry-run

# 生成当天内容 + 站点
uv run python -m digest.main

# 只重建站点（改模板后）
uv run python -m digest.main --render-only
```

打开 `docs/index.html` 查看站点。

常用参数：

| 参数 | 作用 |
| --- | --- |
| `--dry-run` | 只抓取、打分、打印候选，不调用模型 |
| `--force` | 当天已有结果也重新生成 |
| `--date 2026-12-09` | 补指定日期 |
| `--render-only` | 不动数据，只重建站点 |
| `--no-notify` | 跳过推送 |

## 自动化

`.github/workflows/daily.yml`：每天 `06:00 UTC`（北京时间 14:00）计划触发，也支持手动 `workflow_dispatch`。

流程：抓取 → DeepSeek 选题 → 写 `digests/` + `data/` → 重建 `docs/` → 提交（Pages 自动重建）→ 推送聊天。

### 需要的仓库配置

Secrets（Settings → Secrets and variables → Actions）：

| 名称 | 必填 | 说明 |
| --- | --- | --- |
| `DEEPSEEK_API_KEY` | 是 | DeepSeek 控制台创建 |
| `FEISHU_WEBHOOK` | 否 | 飞书群自定义机器人 Webhook |
| `FEISHU_SECRET` | 否 | 机器人开启「签名校验」时填的密钥 |
| `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` | 否 | Telegram 推送 |
| `NOTIFY_WEBHOOK` | 否 | 通用 JSON Webhook |

Variables：

| 名称 | 说明 |
| --- | --- |
| `NOTIFY_TYPE` | `feishu` / `telegram` / `generic`；不设则只更新站点 |
| `SITE_URL` | 站点地址，例如 `https://Zewang0217.github.io/daily-reads`，用于推送里的归档链接和 RSS |
| `DEEPSEEK_MODEL` | 默认 `deepseek-chat` |

### 部署注意（重要）

GitHub Pages 对**私有仓库**的支持需要 GitHub Pro / Team / Enterprise。三条路，任选其一：

1. **公开仓库 + Pages**（免费）：仓库里只有文章链接和摘要，没有密钥；适合本项目的实际内容。
2. **私有仓库 + GitHub Pro**：保持私有，直接启用 Pages（Source 选 GitHub Actions）。
3. **私有仓库 + Cloudflare Pages**（免费）：Cloudflare 连接本仓库，构建目录填 `docs`、无构建命令；站点公开，仓库保持私有。

启用 Pages 时 Source 选 **Deploy from a branch**，分支 `main`、目录 `/docs`。部署步骤在 `docs/` 为空时也能通过（显示空状态页）。

## 配置信息源

编辑 `config/feeds.yaml`：

- `category` 必须是 `categories` 里的四个 id 之一；
- `weight` 只影响喂给模型的顺序，不决定终选（终选由模型判断）；
- `window_days` 控制回看天数，默认 7 天；仅当某个分类没有通过筛选的候选时，该分类才放宽到最多 14 天（仍去重、剔除低质量内容）。兜底后仍不足四类则保留上一次有效简报，不生成残缺版本；
- `max_per_feed` 控制单个源进候选池的篇数（默认 3），防止高频博客挤占类别；
- 失效源直接删，抓取失败不会中断任务。

`config/prompt.md` 是选题提示词：类别覆盖规则、剔除口径、输出 JSON 契约都在里面，可直接调。

### 关于失效源

以下原始地址已确认没有可用 RSS，未纳入配置：

- `https://www.anthropic.com/rss.xml`（404；官网 `/news` 无 RSS，可后续用 RSSHub 自建路由）
- `https://linear.app/rss.xml`（返回 HTML 反爬页；`/blog/rss.xml` 也是 404）
- `https://softwareleadweekly.com/issues.rss`（404）

已用可访问的平替补齐：Netflix / Shopify / GitHub Engineering、Martin Fowler、Charity Majors、LeadDev、
Latent Space、Ethan Mollick、Eugene Yan、Lilian Weng、Hamel Husain、Product Talk、SVPG、InfoQ 中文、美团技术团队。

国内补充：阮一峰的网络日志（工程）、少数派（产品 taste）、极客公园（产品）、量子位（AI 前沿）。

## 目录结构

```
config/feeds.yaml       信息源、类别、回看窗口
config/prompt.md        选题提示词
src/digest/fetch.py     RSS 抓取与清洗
src/digest/score.py     过滤、去重、预排序
src/digest/llm.py       DeepSeek 调用与严格校验
src/digest/render.py    Markdown 渲染
src/digest/site.py      静态站与 RSS 生成
src/digest/notify.py    聊天推送
src/digest/main.py      CLI 入口
data/digests/           每日 JSON（站点数据源）
digests/                每日 Markdown
docs/                   生成的站点（GitHub Pages 根目录）
tests/                  单元测试
```

## 开发

```bash
uv run ruff check .
uv run pytest
```

测试不访问网络：RSS 解析、过滤排序、JSON 校验、Markdown 格式、站点渲染、去重状态均有覆盖。

## 成本

`deepseek-chat` 每次约 1.5 万输入 tokens + 1 千输出 tokens，按官方价约 ¥0.03–0.05/天。
RSS 抓取与 Pages 托管免费。

## 已知限制

- Substack 类源（Pragmatic Engineer、Lenny's、ByteByteGo 等）只有免费文章可读，付费墙内容会以公开摘要参与筛选。
- 部分 Atom 源不提供发布时间，这类条目会降权但保留。
- 站点是纯静态生成，筛选和搜索在浏览器端完成，不上报任何数据。
