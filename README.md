# TrendPulse 舆情脉冲

TrendPulse 是一个基于 Python (FastAPI) 和 Flutter 的全栈舆情分析系统，旨在通过输入关键词，自动从社交媒体（Reddit, YouTube）采集数据，并利用大模型（LLM）生成多维度的舆情分析报告。

## ✨ 主要功能

*   **多源采集引擎**:
    *   **Reddit**: 自动抓取相关讨论帖、评分、评论数。
    *   **YouTube**: 抓取视频信息、互动数据（播放/赞/评）以及 **视频字幕 (CC)**，确保分析基于真实内容。
*   **AI 智能分析**:
    *   **情感打分**: 0-100 分的情感倾向量化。
    *   **观点聚类**: 自动提炼 3 个核心争议点/关注点。
    *   **智能摘要**: 生成约 100 字的“人话”摘要。
    *   **长文本处理**: 内置 Token 估算与 Map-Reduce 机制，高效处理长文本。
*   **可视化仪表盘**:
    *   **实时热度**: 结合互动数据与采集量计算的舆情热度。
    *   **情感仪表盘**: 直观的半圆环仪表盘展示。
    *   **动态卡片**: 横向滚动的核心观点卡片流。
    *   **源数据流**: 原始帖子列表，支持跳转原文，并在 UI 上明确标识“含字幕”的视频源。

## 🛠 技术栈

*   **后端**: Python 3.10+
    *   **Web 框架**: FastAPI / Uvicorn
    *   **数据库**: SQLite (通过 SQLModel/SQLAlchemy ORM 管理)
    *   **爬虫**: `praw` (Reddit), `youtube-transcript-api` & `httpx` (YouTube)
    *   **AI**: OpenAI API 格式兼容 (支持 GPT-4, DeepSeek 等)
*   **前端**: Flutter 3.x
    *   **状态管理**: Riverpod
    *   **图表库**: fl_chart
    *   **网络**: dio / http

## 📂 项目结构

```
TrendPulse/
├── main.py                # FastAPI 入口与路由
├── database.py            # 数据库连接与初始化
├── models.py              # SQLModel 数据模型
├── scraper_engine.py      # 多源采集引擎 (Reddit/YouTube)
├── ai_analyzer.py         # AI 分析模块 (Map-Reduce, Token管理)
├── requirements.txt       # Python 依赖清单
├── trendpulse.db          # SQLite 数据库文件 (自动生成)
└── trendpulse_app/        # Flutter 前端项目
    ├── lib/
    │   ├── src/
    │   │   ├── core/      # 核心模型与 API 客户端
    │   │   ├── features/  # 业务模块 (Dashboard, Posts)
    │   │   └── widgets/   # 通用 UI 组件 (Charts, Carousel)
    └── pubspec.yaml
```

## 🚀 快速开始

### 1. 后端环境配置

确保已安装 Python 3.10+。

```bash
# 安装依赖
pip install -r requirements.txt

# 复制配置文件
copy .env.example .env

# 编辑 .env 文件，填入你的 API Key
# OPENAI_API_KEY=sk-...
# REDDIT_CLIENT_ID=...
# YOUTUBE_API_KEY=...

# 启动服务
python -m uvicorn main:app --host 0.0.0.0 --port 8000 --reload
```

### 2. 前端环境配置

确保已安装 Flutter SDK。

```bash
cd trendpulse_app

# 安装依赖
flutter pub get

# 运行 (连接本地后端)
# 注意：Android 模拟器需使用 10.0.2.2 访问宿主机 localhost
flutter run --dart-define=API_BASE_URL=http://10.0.2.2:8000
```

## 📝 API 文档

启动后端后，访问 `http://localhost:8000/docs` 查看完整的 Swagger/OpenAPI 文档。

*   `POST /api/search`: 创建新的采集分析任务。
*   `GET /api/task/{task_id}`: 轮询任务状态与结果。
*   `GET /api/dashboard`: 获取全局汇总数据（仪表盘用）。
*   `GET /api/posts`: 获取原始帖子列表（分页）。

## ⚠️ 注意事项

1.  **Token 成本**: 系统内置了 `estimate_token_count`，默认对超过 2000 token 的文本进行切片处理。
2.  **网络问题**: 采集 Reddit/YouTube 需确保网络环境能够访问对应 API。
3.  **字幕获取**: 并非所有 YouTube 视频都有字幕，系统会自动降级使用“标题+描述”进行分析，并在前端 UI 上区分显示。

## ❓ 常见问题 (Q&A)

**Q: 情感评分标准是什么？**
A: 评分范围为 0-100。
*   **0-40 (负面)**: 文本中包含大量负面词汇（如"bad", "scam", "垃圾"）或 AI 判定为消极态度。
*   **40-60 (中性)**: 观点平衡或无明显情感倾向。
*   **60-100 (积极)**: 文本中包含正面词汇（如"great", "awesome", "推荐"）或 AI 判定为积极态度。
*   系统会优先使用大模型 (LLM) 进行语义分析，若未配置 API Key 则使用内置的关键词+哈希算法作为兜底。

**Q: 实时数据流有什么用？**
A: 这是 AI 分析的“证据”。它展示了系统抓取到的原始数据（视频/帖子），用户可以：
1.  **验证真实性**: 确认 AI 不是在瞎编，而是基于真实存在的互联网内容。
2.  **查看详情**: 列表显示了点赞/评论/播放等互动数据。
3.  **跳转原文**: 点击列表项可直接打开 YouTube 或 Reddit 原文。

**Q: 为什么在模拟器里无法输入中文？**
A: 这是 Android 模拟器的系统设置问题，默认只安装了英文键盘 (Gboard US)。
*   **解决方法**: 在模拟器中打开 `Settings` -> `System` -> `Languages & input` -> `On-screen keyboard` -> `Gboard` -> `Languages` -> 添加 `Chinese (Simplified)`。
*   **替代方案**: 在宿主机复制中文，长按模拟器输入框粘贴。

## 📊 交付清单核对

- [x] **数据采集**: 支持 Reddit + YouTube (含字幕)。
- [x] **AI 分析**: 情感/观点/摘要/长文本处理全覆盖。
- [x] **Flutter 前端**: 深色主题仪表盘，交互流畅，fl_chart 图表。
- [x] **工程质量**: 类型注解完善，包含 requirements.txt 与 README。
