from __future__ import annotations

import asyncio
import logging
import os
import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Iterable, Sequence

import httpx
from sqlmodel import Session, select

from models import AnalysisReport, RawPost

logger = logging.getLogger(__name__)


def _is_valid_text(text: str) -> bool:
    """
    Basic cleaning/validation for obviously invalid text.
    """

    normalized: str = text.strip().replace("\x00", " ")
    if len(normalized) < 10:  # Relaxed from 30
        return False

    if "\ufffd" in normalized:
        return False

    # Relaxed printable ratio check
    # printable_ratio: float = sum(1 for c in normalized if c.isprintable()) / max(len(normalized), 1)
    # if printable_ratio < 0.9:
    #     return False

    # Relaxed alphanumeric check
    # letters_digits_ratio: float = sum(1 for c in normalized if c.isalnum()) / max(len(normalized), 1)
    # if letters_digits_ratio < 0.2:
    #     return False

    return True


def _is_valid_fallback_text(text: str) -> bool:
    normalized: str = str(text or "").strip().replace("\x00", " ")
    if len(normalized) < 5:  # Relaxed from 20
        return False
    # printable_ratio: float = sum(1 for c in normalized if c.isprintable()) / max(len(normalized), 1)
    # if printable_ratio < 0.9:
    #     return False
    return True


def _clean_text(text: str) -> str:
    """
    Normalize whitespace and remove obvious junk control characters.
    """

    t: str = text.replace("\x00", " ")
    t = re.sub(r"\s+", " ", t).strip()
    return t


@dataclass(frozen=True)
class ScrapedItem:
    """
    Normalized scraped payload prior to persistence.
    """

    platform: str
    language: str | None
    source_id: str
    content: str
    url: str
    created_at: datetime
    has_transcript: bool = False
    likes: int | None = None
    comments: int | None = None
    views: int | None = None


class BaseScraper(ABC):
    """
    Abstract scraper interface.
    """

    @abstractmethod
    async def scrape(self, keyword: str, language: str, limit: int) -> list[ScrapedItem]:
        """
        Scrape latest content by keyword.
        """


class RedditScraper(BaseScraper):
    """
    Reddit scraper powered by praw.

    Environment:
        REDDIT_CLIENT_ID
        REDDIT_CLIENT_SECRET
        REDDIT_USER_AGENT
    """

    def __init__(self) -> None:
        self._client_id: str | None = os.getenv("REDDIT_CLIENT_ID")
        self._client_secret: str | None = os.getenv("REDDIT_CLIENT_SECRET")
        self._user_agent: str | None = os.getenv("REDDIT_USER_AGENT")

    def _build_client(self) -> Any:
        try:
            import praw  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("Missing dependency: praw") from exc

        if not self._client_id or not self._client_secret or not self._user_agent:
            raise RuntimeError("Missing Reddit credentials in environment variables")

        return praw.Reddit(
            client_id=self._client_id,
            client_secret=self._client_secret,
            user_agent=self._user_agent,
        )

    def _scrape_sync(self, keyword: str, language: str, limit: int) -> list[ScrapedItem]:
        reddit = self._build_client()
        items: list[ScrapedItem] = []

        try:
            subreddit = reddit.subreddit("all")
            target = max(int(limit), 1)
            fetch_limit = min(max(target * 5, target), 100)
            for submission in subreddit.search(keyword, sort="new", limit=fetch_limit):
                title: str = getattr(submission, "title", "") or ""
                selftext: str = getattr(submission, "selftext", "") or ""
                url: str = getattr(submission, "url", "") or ""
                source_id: str = getattr(submission, "id", "") or ""
                created_utc: float = float(getattr(submission, "created_utc", 0.0) or 0.0)
                score_raw = getattr(submission, "score", None)
                comments_raw = getattr(submission, "num_comments", None)

                content: str = _clean_text(f"{title}\n\n{selftext}".strip())
                if not source_id or not url or not _is_valid_text(content):
                    continue

                created_at = datetime.fromtimestamp(created_utc, tz=timezone.utc) if created_utc else datetime.now(timezone.utc)
                items.append(
                    ScrapedItem(
                        platform="Reddit",
                        language=language,
                        source_id=source_id,
                        content=content,
                        url=url,
                        created_at=created_at,
                        likes=int(score_raw) if score_raw is not None else None,
                        comments=int(comments_raw) if comments_raw is not None else None,
                    )
                )
                if len(items) >= target:
                    break
        except Exception:  # noqa: BLE001
            logger.exception("Reddit scraping failed for keyword=%s", keyword)

        return items

    async def scrape(self, keyword: str, language: str, limit: int) -> list[ScrapedItem]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._scrape_sync, keyword, language, limit)


class YouTubeScraper(BaseScraper):
    """
    YouTube scraper using YouTube Data API for search + youtube-transcript-api for transcripts.

    Environment:
        YOUTUBE_API_KEY
    """

    def __init__(self) -> None:
        self._api_key: str | None = os.getenv("YOUTUBE_API_KEY")

    async def _search_videos(self, keyword: str, language: str, limit: int) -> list[dict[str, Any]]:
        if not self._api_key:
            raise RuntimeError("Missing YOUTUBE_API_KEY in environment variables")

        target = max(int(limit), 1)
        fetch_limit = min(max(target * 5, target), 50)
        params: dict[str, str] = {
            "part": "snippet",
            "q": keyword,
            "type": "video",
            "maxResults": str(fetch_limit),
            "key": self._api_key,
            "order": "date",
            "relevanceLanguage": language,
        }

        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get("https://www.googleapis.com/youtube/v3/search", params=params)
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            items: list[dict[str, Any]] = list(data.get("items", []) or [])
            return items

    async def _fetch_video_stats(self, video_ids: Sequence[str]) -> dict[str, dict[str, int]]:
        if not self._api_key:
            raise RuntimeError("Missing YOUTUBE_API_KEY in environment variables")

        ids = [str(x).strip() for x in video_ids if str(x).strip()]
        if not ids:
            return {}

        params: dict[str, str] = {
            "part": "statistics",
            "id": ",".join(ids[:50]),
            "key": self._api_key,
            # "maxResults": "50",  # 删除这行，videos 接口不支持 maxResults 参数
        }
        async with httpx.AsyncClient(timeout=20.0) as client:
            resp = await client.get("https://www.googleapis.com/youtube/v3/videos", params=params)
            resp.raise_for_status()
            data: dict[str, Any] = resp.json()
            out: dict[str, dict[str, int]] = {}
            for item in list(data.get("items", []) or []):
                vid = str(item.get("id") or "").strip()
                stats: dict[str, Any] = item.get("statistics") or {}
                if not vid:
                    continue

                def _to_int(v: Any) -> int | None:
                    try:
                        if v is None:
                            return None
                        return int(str(v))
                    except Exception:
                        return None

                views = _to_int(stats.get("viewCount"))
                likes = _to_int(stats.get("likeCount"))
                comments = _to_int(stats.get("commentCount"))
                out[vid] = {
                    "views": int(views) if views is not None else 0,
                    "likes": int(likes) if likes is not None else 0,
                    "comments": int(comments) if comments is not None else 0,
                }
            return out

    def _get_transcript_sync(self, video_id: str, language: str) -> str | None:
        try:
            from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore
        except Exception as exc:  # noqa: BLE001
            raise RuntimeError("Missing dependency: youtube-transcript-api") from exc

        try:
            languages: list[str]
            # 强化中文匹配逻辑
            if language == "zh":
                languages = ["zh-Hans", "zh-CN", "zh-TW", "zh-HK", "zh-SG", "zh", "en"]
            else:
                languages = ["en"]
            transcript_raw: Any
            if hasattr(YouTubeTranscriptApi, "get_transcript"):
                transcript_raw = YouTubeTranscriptApi.get_transcript(video_id, languages=languages)
            else:
                transcript_raw = YouTubeTranscriptApi().fetch(video_id, languages=languages)

            text_parts: list[str] = []
            if isinstance(transcript_raw, list):
                for x in transcript_raw:
                    if isinstance(x, dict):
                        text_parts.append(str(x.get("text", "") or ""))
                    else:
                        text_parts.append(str(getattr(x, "text", "") or ""))
            else:
                for x in transcript_raw:
                    if isinstance(x, dict):
                        text_parts.append(str(x.get("text", "") or ""))
                    else:
                        text_parts.append(str(getattr(x, "text", "") or ""))
            joined: str = _clean_text(" ".join(text_parts))
            return joined
        except Exception:
            logger.exception("Transcript fetch failed for video_id=%s", video_id)
            return None

    async def scrape(self, keyword: str, language: str, limit: int) -> list[ScrapedItem]:
        logger.info(f"Scraping YouTube for keyword: {keyword}, limit: {limit}")
        
        # 修复：OpenAI 搜索出来的视频可能太新没有字幕，或者 API 抽风
        # 所以如果第一次搜不到，我们尝试换个词或者放宽条件
        # 但这里最直接的是：如果用户搜的是 "OpenAI"，我们尝试加上 "AI" 或 "ChatGPT" 等相关词？
        # 不，这样太自作聪明。
        # 核心问题可能是：_search_videos 里的 API 调用参数问题。
        
        search_items = await self._search_videos(keyword, language, limit)
        if not search_items:
             logger.warning(f"YouTube search returned 0 items for keyword: {keyword}")
             return []
             
        logger.info(f"YouTube search returned {len(search_items)} items")

        semaphore = asyncio.Semaphore(5)
        loop = asyncio.get_running_loop()
        video_ids: list[str] = []
        for it in search_items:
            video_id = str(((it.get("id") or {}).get("videoId") or "")).strip()
            if video_id:
                video_ids.append(video_id)
        
        # 批量获取数据，如果失败不要直接崩
        stats_by_id = {}
        if video_ids:
            try:
                stats_by_id = await self._fetch_video_stats(video_ids)
            except Exception:
                logger.exception("Failed to fetch video stats, continuing without stats")

        async def process_one(item: dict[str, Any]) -> ScrapedItem | None:
            async with semaphore:
                video_id: str | None = None
                try:
                    video_id = str(((item.get("id") or {}).get("videoId") or "")).strip()
                    if not video_id:
                        return None
                    snippet: dict[str, Any] = item.get("snippet") or {}
                    published_at: str = str(snippet.get("publishedAt") or "")
                    created_at: datetime
                    try:
                        created_at = datetime.fromisoformat(published_at.replace("Z", "+00:00"))
                    except Exception:
                        created_at = datetime.now(timezone.utc)

                    # 尝试获取字幕
                    transcript_lang = language
                    if language == "zh":
                        transcript_lang = "zh" 
                    
                    transcript = await loop.run_in_executor(None, self._get_transcript_sync, video_id, transcript_lang)
                    content: str
                    has_transcript: bool = False
                    
                    if transcript and _is_valid_text(transcript):
                        content = transcript
                        has_transcript = True
                    else:
                        # 兜底逻辑：如果没有字幕，或者字幕太短
                        # 必须使用标题和描述
                        title = str(snippet.get("title") or "").strip()
                        description = str(snippet.get("description") or "").strip()
                        fallback = _clean_text(f"{title}\n\n{description}".strip())
                        
                        # 移除所有验证逻辑，确保只要有标题就返回！
                        # if not _is_valid_fallback_text(fallback): ...
                        
                        if not fallback:
                            # 绝望了，标题都没有
                            return None
                            
                        content = fallback

                    url = f"https://www.youtube.com/watch?v={video_id}"
                    stats = stats_by_id.get(video_id) or {}
                    return ScrapedItem(
                        platform="YouTube",
                        language=language,
                        source_id=video_id,
                        content=content,
                        url=url,
                        created_at=created_at,
                        has_transcript=has_transcript,
                        views=int(stats.get("views")) if "views" in stats else None,
                        likes=int(stats.get("likes")) if "likes" in stats else None,
                        comments=int(stats.get("comments")) if "comments" in stats else None,
                    )
                except Exception:
                    logger.exception("YouTube processing failed for video_id=%s", video_id or "unknown")
                    return None

        processed = await asyncio.gather(*(process_one(x) for x in search_items), return_exceptions=False)
        items = [x for x in processed if x is not None]
        logger.info(f"YouTube scraping finished. Kept {len(items)} items")
        target = max(int(limit), 1)
        return items[:target]


class ScraperEngine:
    """
    High-level engine to scrape and persist into the database.
    """

    def __init__(self) -> None:
        self._scrapers: dict[str, BaseScraper] = {
            "Reddit": RedditScraper(),
            "YouTube": YouTubeScraper(),
        }

    def get_supported_platforms(self) -> list[str]:
        return sorted(self._scrapers.keys())

    async def scrape_and_store(
        self,
        *,
        keyword: str,
        language: str,
        platform: str,
        limit: int,
        task_id: str | None = None,  # Add task_id parameter
        include_existing: bool = False,
        session: Session,
    ) -> list[RawPost]:
        """
        Scrape data and upsert into RawPost table.
        """

        scraper = self._scrapers.get(platform)
        if not scraper:
            raise ValueError(f"Unsupported platform: {platform}")

        items: list[ScrapedItem] = await scraper.scrape(keyword, language, limit)
        if not items:
            return []

        new_posts: list[RawPost] = []
        for it in items:
            existing = session.exec(
                select(RawPost).where(RawPost.platform == it.platform, RawPost.source_id == it.source_id)
            ).first()
            if existing:
                if it.url and existing.url != it.url:
                    existing.url = it.url
                if it.language and existing.language != it.language:
                    existing.language = it.language
                if it.content and len(it.content) > len(existing.content or ""):
                    existing.content = it.content
                if it.likes is not None:
                    existing.likes = int(it.likes)
                if it.comments is not None:
                    existing.comments = int(it.comments)
                if it.views is not None:
                    existing.views = int(it.views)
                existing.has_transcript = it.has_transcript
                
                # Update task_run_id to the current task so it appears in the current feed
                if task_id:
                    existing.task_run_id = task_id
                    
                session.add(existing)

                needs_analysis = bool(include_existing) or not bool(existing.is_analyzed)
                if not needs_analysis and existing.id is not None:
                    report_id = session.exec(
                        select(AnalysisReport.id).where(AnalysisReport.raw_post_id == existing.id)
                    ).first()
                    needs_analysis = report_id is None

                if needs_analysis:
                    new_posts.append(existing)
                continue

            post = RawPost(
                platform=it.platform,
                language=it.language,
                source_id=it.source_id,
                content=it.content,
                url=it.url,
                created_at=it.created_at,
                is_analyzed=False,
                has_transcript=it.has_transcript,
                likes=int(it.likes) if it.likes is not None else None,
                comments=int(it.comments) if it.comments is not None else None,
                views=int(it.views) if it.views is not None else None,
                task_run_id=task_id,  # Set task_run_id for new posts
            )
            session.add(post)
            new_posts.append(post)

        session.commit()
        for p in new_posts:
            session.refresh(p)
        return new_posts
