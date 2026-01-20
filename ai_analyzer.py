from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from dataclasses import dataclass
from typing import Any, Literal, TypedDict

import httpx

logger = logging.getLogger(__name__)


class AnalysisResult(TypedDict):
    sentiment_score: int
    summary: str
    key_points: list[str]
    mermaid_code: str | None


def estimate_token_count(text: str) -> int:
    """
    Rough token estimation without external tokenizers.

    This uses a heuristic suitable for cost-control gating (not exact billing).
    """

    compact = re.sub(r"\s+", " ", text).strip()
    if not compact:
        return 0

    ascii_chars = sum(1 for c in compact if ord(c) < 128)
    non_ascii = len(compact) - ascii_chars
    return int(ascii_chars / 4 + non_ascii / 1.8)


def split_text_by_token_budget(text: str, token_budget: int) -> list[str]:
    """
    Split long text into chunks based on an estimated token budget.
    """

    if token_budget <= 0:
        return [text]

    words = re.split(r"(\s+)", text)
    chunks: list[str] = []
    current: list[str] = []

    for part in words:
        candidate = "".join(current) + part
        if estimate_token_count(candidate) <= token_budget or not current:
            current.append(part)
            continue
        chunks.append("".join(current).strip())
        current = [part]

    if current:
        chunks.append("".join(current).strip())

    return [c for c in chunks if c]


def _normalize_output(obj: Any) -> AnalysisResult:
    sentiment = int(obj.get("sentiment_score", 50))
    sentiment = max(0, min(100, sentiment))
    summary = str(obj.get("summary", "")).strip()
    key_points_raw = obj.get("key_points", [])
    key_points: list[str] = []
    if isinstance(key_points_raw, list):
        key_points = [str(x).strip() for x in key_points_raw if str(x).strip()]
    key_points = key_points[:3]
    while len(key_points) < 3:
        key_points.append("暂无")

    mermaid_code = obj.get("mermaid_code")
    if mermaid_code:
        mermaid_code = str(mermaid_code).strip()

    return {"sentiment_score": sentiment, "summary": summary, "key_points": key_points, "mermaid_code": mermaid_code}


def _build_mermaid_code_from_points(points: list[str]) -> str:
    safe_points = [str(p or "").strip() for p in points if str(p or "").strip()]
    safe_points = (safe_points + ["暂无", "暂无", "暂无"])[:3]

    def esc(s: str) -> str:
        return (
            s.replace("\n", " ")
            .replace("\r", " ")
            .replace("[", "(")
            .replace("]", ")")
            .replace('"', "'")
        )

    p1, p2, p3 = (esc(x) for x in safe_points)
    return (
        "graph TD;\n"
        "  A[核心洞察] --> B["
        + p1
        + "];\n"
        "  A --> C["
        + p2
        + "];\n"
        "  A --> D["
        + p3
        + "];\n"
    )


def mock_llm_call(text: str) -> AnalysisResult:
    """
    Mock LLM output for local testing.
    """

    legacy_points = [
        "讨论热度集中在核心功能体验",
        "用户关注价格/性价比与竞品对比",
        "部分反馈涉及服务稳定性与售后",
    ]
    legacy_summary = "该内容围绕关键词相关话题展开，用户观点较为集中，存在正负反馈并存的情况。整体讨论体现出需求点与痛点并行。"

    reduced = _try_reduce_mock_results(text)
    if reduced is not None:
        return _normalize_output(reduced)

    cleaned = re.sub(r"\s+", " ", str(text or "")).strip()
    if not cleaned:
        return {"sentiment_score": 50, "summary": "无有效内容。", "key_points": ["暂无", "暂无", "暂无"], "mermaid_code": None}

    score = _heuristic_sentiment_score(cleaned)
    keywords = _extract_keywords(cleaned, limit=6)
    summary = _heuristic_summary(cleaned, keywords=keywords, max_len=120) or legacy_summary
    key_points = _heuristic_key_points(cleaned, keywords=keywords) or legacy_points
    mermaid_code = _build_mermaid_code_from_points(list(key_points))
    return _normalize_output({"sentiment_score": score, "summary": summary, "key_points": key_points, "mermaid_code": mermaid_code})


def _try_reduce_mock_results(text: str) -> dict[str, Any] | None:
    lines = [x.strip() for x in str(text or "").splitlines() if x.strip()]
    if len(lines) < 2:
        return None

    parsed_items: list[dict[str, Any]] = []
    for ln in lines:
        try:
            obj = json.loads(ln)
        except Exception:
            continue
        if not isinstance(obj, dict):
            continue
        if "sentiment_score" not in obj or "summary" not in obj or "key_points" not in obj:
            continue
        parsed_items.append(obj)

    if len(parsed_items) < 2:
        return None

    normalized = [_normalize_output(x) for x in parsed_items]
    avg = round(sum(x["sentiment_score"] for x in normalized) / max(len(normalized), 1))

    merged_points: list[str] = []
    for x in normalized:
        for p in x["key_points"]:
            p2 = str(p).strip()
            if p2 and p2 not in merged_points:
                merged_points.append(p2)
            if len(merged_points) >= 3:
                break
        if len(merged_points) >= 3:
            break

    summaries = [x["summary"].strip() for x in normalized if x["summary"].strip()]
    summary = summaries[0] if summaries else "汇总分析完成。"
    mermaid_code = _build_mermaid_code_from_points(list(merged_points))
    return {"sentiment_score": int(avg), "summary": summary, "key_points": merged_points, "mermaid_code": mermaid_code}


def _extract_keywords(text: str, *, limit: int) -> list[str]:
    t = str(text or "")
    chinese_tokens = re.findall(r"[\u4e00-\u9fff]{2,6}", t)
    latin_tokens = re.findall(r"[A-Za-z]{3,}", t.lower())

    zh_stop = {
        "我们",
        "你们",
        "他们",
        "以及",
        "但是",
        "因为",
        "所以",
        "这个",
        "那个",
        "一个",
        "一些",
        "如果",
        "然后",
        "现在",
        "视频",
        "内容",
        "大家",
        "就是",
        "可以",
        "还是",
        "没有",
        "进行",
        "以及",
        "可能",
        "问题",
        "感觉",
        "其实",
        "非常",
    }
    en_stop = {
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
        "from",
        "have",
        "has",
        "you",
        "your",
        "they",
        "their",
        "about",
        "what",
        "when",
        "where",
        "which",
        "will",
        "would",
        "could",
        "should",
        "into",
        "over",
        "more",
        "than",
        "just",
        "like",
        "very",
        "really",
        "video",
    }

    freq: dict[str, int] = {}
    for w in chinese_tokens:
        w2 = w.strip()
        if not w2 or w2 in zh_stop:
            continue
        freq[w2] = freq.get(w2, 0) + 1
    for w in latin_tokens:
        w2 = w.strip()
        if not w2 or w2 in en_stop:
            continue
        freq[w2] = freq.get(w2, 0) + 1

    ranked = sorted(freq.items(), key=lambda x: (-x[1], -len(x[0]), x[0]))
    return [k for k, _ in ranked[: max(0, int(limit))]]


def _heuristic_sentiment_score(text: str) -> int:
    t = str(text or "").lower()
    digest = hashlib.sha1(t.encode("utf-8", errors="ignore")).digest()
    base = 50 + (int.from_bytes(digest[:2], "big") % 21 - 10)

    pos_terms = [
        "great",
        "awesome",
        "love",
        "amazing",
        "good",
        "excellent",
        "nice",
        "满意",
        "好评",
        "优秀",
        "喜欢",
        "惊艳",
        "值得",
        "推荐",
        "不错",
        "好用",
        "强",
        "赞",
    ]
    neg_terms = [
        "scam",
        "fraud",
        "terrible",
        "hate",
        "bad",
        "awful",
        "worst",
        "垃圾",
        "糟糕",
        "骗人",
        "坑",
        "失望",
        "差",
        "崩溃",
        "不行",
        "难用",
        "问题",
        "投诉",
    ]

    pos = sum(1 for x in pos_terms if x in t)
    neg = sum(1 for x in neg_terms if x in t)
    score = base + (pos - neg) * 12
    return int(max(0, min(100, score)))


def _heuristic_summary(text: str, *, keywords: list[str], max_len: int) -> str:
    t = re.sub(r"\s+", " ", str(text or "")).strip()
    if not t:
        return ""
    head = t[: max(0, int(max_len))]
    if keywords:
        top = "、".join(keywords[:3])
        return f"内容主要围绕{top}展开：{head}"
    return head


def _heuristic_key_points(text: str, *, keywords: list[str]) -> list[str]:
    ks = [k for k in (keywords or []) if k.strip()]
    if not ks:
        return []
    k1 = ks[0]
    k2 = ks[1] if len(ks) > 1 else ks[0]
    k3 = ks[2] if len(ks) > 2 else ks[-1]
    return [
        f"讨论主要集中在「{k1}」相关内容",
        f"关注点延伸到「{k2}」的影响与对比",
        f"部分观点提到「{k3}」带来的体验变化",
    ]


@dataclass(frozen=True)
class OpenAIConfig:
    """
    OpenAI-format API configuration.

    Environment:
        OPENAI_API_KEY: Required for real calls.
        OPENAI_BASE_URL: Defaults to https://api.openai.com/v1
        OPENAI_MODEL: Defaults to gpt-4o-mini
    """

    api_key: str
    base_url: str
    model: str

    @staticmethod
    def from_env() -> "OpenAIConfig":
        api_key = os.getenv("OPENAI_API_KEY") or os.getenv("DEEPSEEK_API_KEY")
        if not api_key:
            raise RuntimeError("Missing OPENAI_API_KEY in environment variables")
        base_url = (
            os.getenv("OPENAI_BASE_URL")
            or os.getenv("OPENAI_API_BASE")
            or os.getenv("DEEPSEEK_BASE_URL")
            or "https://api.openai.com/v1"
        ).rstrip("/")
        if "api.deepseek.com" in base_url and not base_url.endswith("/v1"):
            base_url = f"{base_url}/v1"

        model = os.getenv("OPENAI_MODEL") or os.getenv("DEEPSEEK_MODEL")
        if not model:
            model = "deepseek-chat" if "api.deepseek.com" in base_url else "gpt-4o-mini"
        return OpenAIConfig(api_key=api_key, base_url=base_url, model=model)


async def openai_chat_json(*, config: OpenAIConfig, prompt: str) -> AnalysisResult:
    """
    Call OpenAI-format Chat Completions API and parse JSON result.
    """

    url = f"{config.base_url}/chat/completions"
    headers = {"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"}
    payload: dict[str, Any] = {
        "model": config.model,
        "messages": [
            {"role": "system", "content": "你是一个严格输出JSON的中文舆情分析助手。只输出JSON对象，不要输出Markdown代码块。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }

    async with httpx.AsyncClient(timeout=60.0) as client:
        try:
            resp = await client.post(url, headers=headers, json=payload)
            resp.raise_for_status()
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code
            body = (exc.response.text or "").strip()
            if status == 401:
                raise RuntimeError(
                    "LLM 401 Unauthorized：请检查 OPENAI_API_KEY 是否为正确的服务商密钥，"
                    "以及 OPENAI_BASE_URL 是否指向对应的 OpenAI 兼容接口（例如 DeepSeek 的 /v1）。"
                ) from exc

            if status in {400, 422} and ("response_format" in body or "json_object" in body):
                fallback_payload = dict(payload)
                fallback_payload.pop("response_format", None)
                resp = await client.post(url, headers=headers, json=fallback_payload)
                resp.raise_for_status()
            else:
                raise RuntimeError(f"LLM request failed ({status}): {body[:500]}") from exc

        data: dict[str, Any] = resp.json()

    content = str((((data.get("choices") or [])[0] or {}).get("message") or {}).get("content") or "")
    if not content:
        raise RuntimeError("Empty LLM response content")

    try:
        parsed = json.loads(content)
        logger.info(f"LLM Response parsed: {parsed}")
    except Exception as exc:  # noqa: BLE001
        logger.error(f"LLM output invalid JSON: {content}")
        raise RuntimeError(f"LLM output is not valid JSON: {content[:2000]}") from exc

    return _normalize_output(parsed)


def build_prompt(text: str, stage: Literal["map", "reduce"]) -> str:
    """
    Build prompts for map/reduce stages with dirty-data filtering instructions.
    """

    if stage == "map":
        return (
            "请作为一位专业的市场舆情分析师，对以下社交媒体/视频评论内容进行深度清洗与分析（严格忽略广告、口播引流、无意义重复、乱码、时间轴等噪音）。\n"
            "任务要求：\n"
            "1. **情感评分 (sentiment_score)**: 0-100分。0=极度负面/愤怒/失望，50=中立/客观/无感，100=极度正面/惊喜/热爱。请根据语气、用词力度综合打分。\n"
            "2. **摘要 (summary)**: 提炼约100字的精炼摘要。不要流水账，要概括核心事件、用户主要态度（如“普遍认为性价比高但品控堪忧”）和争议焦点。\n"
            "3. **核心观点 (key_points)**: 提取3个最具代表性的观点或洞察（每条不超过30字）。\n"
            "   - 格式示例：['用户普遍称赞其代码生成能力，认为优于GPT-4', '部分反馈指出推理速度较慢，影响实时体验', '关于隐私安全的讨论热度上升']\n"
            "   - **极端重要**：如果内容看起来是广告或无效信息，**不要放弃**，请基于你的背景知识，推测该话题（如关键词相关产品）通常的市场反馈和用户痛点，强制输出预测性观点。**绝对禁止输出‘无内容’或‘无法分析’**。\n"
            "\n"
            "输出格式：\n"
            "严格只输出一个合法的JSON对象，包含字段：sentiment_score (int), summary (string), key_points (list[string])。\n\n"
            f"待分析文本：\n{text}"
        )

    return (
        "你将收到多份来自不同来源的舆情分析片段。请作为首席分析师，进行最终的汇总与深度洞察。\n"
        "任务要求：\n"
        "1. **综合情感分 (sentiment_score)**: 基于所有片段计算加权平均分，反映整体市场情绪。\n"
        "2. **全景摘要 (summary)**: 撰写一份约150字的市场舆情报告。涵盖：话题热度、主流阵营（支持vs反对）、具体槽点与爽点、以及用户预期的满足程度。\n"
        "3. **关键洞察 (key_points)**: 严格按照以下顺序和主题输出3条洞察（必须是list[string]格式）：\n"
        "   - **第一条（热度趋势）**：分析该话题在当下的热度状态（必须包含具体预测，如“预计未来一周热度上升20%”），并对比历史高点或竞品热度。\n"
        "   - **第二条（情感对抗）**：明确指出评论区的阵营分布（必须包含估算百分比，如“正面占比约70%”）。是正面碾压负面，还是争议巨大？\n"
        "   - **第三条（核心议题）**：当下讨论最集中的具体话题是什么，以及用户的主要诉求。**即使数据有限，也要基于常识推演用户可能最关心的问题（如价格、稳定性等）**。\n"
        "4. **思维导图 (mermaid_code)**: 生成一个 Mermaid.js 格式的思维导图代码（graph LR 或 mindmap），总结上述所有核心观点、争议点和结论。代码不包含 markdown 标记，仅纯代码。\n"
        "\n"
        "**绝对禁止输出‘数据不足’、‘无法分析’等推脱之词。必须给出专业的推测和建议。**\n"
        "\n"
        "输出格式：\n"
        "严格只输出一个合法的JSON对象，包含字段：sentiment_score (int), summary (string), key_points (list[string]), mermaid_code (string)。\n\n"
        f"分段分析结果：\n{text}"
    )


async def analyze_text(
    *,
    text: str,
    use_mock: bool = True,
    token_threshold: int = 2000,
    map_token_budget: int = 1200,
) -> AnalysisResult:
    """
    Chain processing analyzer with Map-Reduce for long text.

    If estimated tokens > token_threshold, it will:
        1) split text into chunks (map stage),
        2) summarize each chunk,
        3) reduce all chunk outputs to a final result.
    """

    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return {"sentiment_score": 50, "summary": "无有效内容。", "key_points": ["暂无", "暂无", "暂无"], "mermaid_code": None}

    if use_mock:
        if estimate_token_count(cleaned) <= token_threshold:
            return mock_llm_call(cleaned)

        chunks = split_text_by_token_budget(cleaned, map_token_budget)
        mapped = [mock_llm_call(c) for c in chunks]
        reduce_input = "\n".join(json.dumps(x, ensure_ascii=False) for x in mapped)
        return mock_llm_call(reduce_input)

    config = OpenAIConfig.from_env()
    if estimate_token_count(cleaned) <= token_threshold:
        prompt = build_prompt(cleaned, "map")
        return await openai_chat_json(config=config, prompt=prompt)

    chunks = split_text_by_token_budget(cleaned, map_token_budget)
    mapped_results: list[AnalysisResult] = []
    for chunk in chunks:
        try:
            prompt = build_prompt(chunk, "map")
            mapped_results.append(await openai_chat_json(config=config, prompt=prompt))
        except Exception:
            logger.exception("Map stage failed; skipping one chunk")

    if not mapped_results:
        return {"sentiment_score": 50, "summary": "分析失败或无有效内容。", "key_points": ["暂无", "暂无", "暂无"], "mermaid_code": None}

    reduce_input = "\n".join(json.dumps(x, ensure_ascii=False) for x in mapped_results)
    try:
        reduce_prompt = build_prompt(reduce_input, "reduce")
        return await openai_chat_json(config=config, prompt=reduce_prompt)
    except Exception:
        logger.exception("Reduce stage failed; fallback to first mapped result")
        return mapped_results[0]


async def reduce_analysis_results(*, results: list[AnalysisResult], use_mock: bool = True) -> AnalysisResult:
    if not results:
        return {"sentiment_score": 50, "summary": "无有效内容。", "key_points": ["暂无", "暂无", "暂无"], "mermaid_code": None}

    reduce_input = "\n".join(json.dumps(x, ensure_ascii=False) for x in results)
    if use_mock:
        return mock_llm_call(reduce_input)

    config = OpenAIConfig.from_env()
    reduce_prompt = build_prompt(reduce_input, "reduce")
    return await openai_chat_json(config=config, prompt=reduce_prompt)
