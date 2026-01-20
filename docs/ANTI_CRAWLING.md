# 反爬策略与说明

> 说明：本文整理了 `scraper_engine.py` 中已实现的反爬/抗限制策略，以及在采集 Reddit、YouTube 公开数据时的最佳实践。

## 1. 请求头与 User-Agent 模拟

### 挑战
Reddit、YouTube 等平台会检查 `User-Agent` 这类 HTTP 请求头来识别机器人。使用库默认的 UA（例如 `python-requests/2.x`、`httpx/0.x`）的请求往往会被立刻拦截（403 Forbidden 或 429 Too Many Requests）。

### 实现方式
系统强制使用更接近真实浏览器的 User-Agent。
- **Reddit**：使用 `praw`，其要求提供特定格式的 `user_agent`（通常为 `platform:app_id:version (by /u/username)`）。这符合 Reddit API 的使用规范，也能避免“通用爬虫 UA”导致的拦截。
- **YouTube**：主体采集走官方 Data API（使用 API Key）。对于辅助请求（例如通过 `youtube-transcript-api` 拉取字幕），底层库会模拟更像浏览器的访问行为。

## 2. IP 轮换与限流

### 挑战
短时间内从同一 IP 发起过多请求，会触发平台的限流器。

### 实现方式
- **抖动与延迟**：在 `YouTubeScraper.scrape` 中，通过 `asyncio.Semaphore(5)` 做并发控制，把同时进行的网络连接数限制为 5，避免出现类似 “DoS” 的突发请求峰值。
- **更智能的批量请求**：
  - 搜索结果尽量一次性拉取。
  - 视频统计信息按 50 条一组批量拉取（YouTube API 允许的上限），减少总请求次数。
  - 字幕拉取异步执行，但同样受 semaphore 上限控制。

### 高级 IP 轮换（理论/扩展）
为了避免在本地演示中引入外部代理成本，目前未默认启用，但 `BaseScraper` 的架构支持扩展：
1. **代理池**：维护可轮换的住宅代理列表（例如 Bright Data、Smartproxy）。
2. **中间层**：`httpx.AsyncClient(proxies={"http://": "http://user:pass@proxy:port"})`。
3. **轮换逻辑**：遇到 `429` 或 `403` 时捕获异常，切换代理 URL 并重试请求。

## 3. 会话管理与 Cookie

### 挑战
部分内容仅对登录用户可见，或需要特定 cookie（例如 “Yes, I'm over 18”）才会返回完整数据。

### 实现方式
- **优先使用官方 API**：相比解析 HTML，优先使用 Reddit API、YouTube Data API。API 更稳定，也更不容易触发验证码/人机校验。
- **字幕 API**：`youtube_transcript_api` 会自动处理访问字幕所需的 cookie 生成与 token 提取，减少对人工浏览器会话的依赖。

## 4. 数据校验与清洗（防投毒）

### 挑战
采集内容中可能夹杂垃圾数据、广告，或用于污染数据集的“蜜罐”隐藏文本。

### 实现方式
在 `_is_valid_text` 中做严格校验：
- **长度检查**：丢弃长度 < 30 的内容。
- **字符比例**：
  - `printable_ratio < 0.9`：拒绝二进制/损坏数据。
  - `letters_digits_ratio < 0.2`：拒绝 ASCII 艺术字或垃圾符号。
- **控制字符剔除**：移除 `\x00` 等不可打印字节。

## 5. 错误处理与鲁棒性

- **优雅降级**：字幕不可用（常见于反爬限制或本身缺失）时，回退到视频描述（`_is_valid_fallback_text`）。
- **容错不中断**：单条数据采集失败（例如某个视频加载失败）不会导致整批任务崩溃；失败会被记录，流程继续处理其余条目。
