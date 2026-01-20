from __future__ import annotations

import asyncio
import logging
import math
import os
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Literal
from uuid import uuid4

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field as PydField
from sqlmodel import Session, func, select

from ai_analyzer import analyze_text, reduce_analysis_results
from database import get_session, init_db
from models import AnalysisReport, RawPost, TaskRun
from scraper_engine import ScraperEngine

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = FastAPI(title="TrendPulse API", version="0.1.0")

# Add CORS Middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allow all origins for dev convenience
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

engine = ScraperEngine()


class SearchRequest(BaseModel):
    keyword: str = PydField(min_length=1, max_length=100)
    language: Literal["en", "zh"] = "en"
    platform: Literal["Reddit", "YouTube"]
    limit: int = PydField(default=10, ge=1, le=50)


class SearchResponse(BaseModel):
    task_id: str


class PostItem(BaseModel):
    id: int
    platform: str
    url: str
    created_at: datetime
    content_preview: str
    likes: int | None = None
    comments: int | None = None
    views: int | None = None
    sentiment_score: int | None
    summary: str | None
    has_transcript: bool = False


class PostsResponse(BaseModel):
    page: int
    page_size: int
    total: int
    items: list[PostItem]


@dataclass
class TaskState:
    status: Literal["queued", "running", "done", "failed"]
    message: str | None = None
    requested_limit: int | None = None
    selected_count: int = 0
    analyzed_count: int = 0


@dataclass
class LastRunState:
    keyword: str
    platform: str
    language: str
    requested_limit: int
    selected_count: int
    analyzed_count: int
    finished_at: datetime


TASKS: dict[str, TaskState] = {}
LAST_RUN: LastRunState | None = None


def _env_flag(name: str, *, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None:
        return default
    v = raw.strip().lower()
    if v in {"1", "true", "yes", "y", "on"}:
        return True
    if v in {"0", "false", "no", "n", "off"}:
        return False
    return default


# Scheduler setup
scheduler = BackgroundScheduler()
scheduler.start()

# ... existing code ...

class DashboardResponse(BaseModel):
    avg_sentiment: float
    total_posts: int
    latest_key_points: list[str]
    last_run_limit: int | None = None
    last_run_count: int | None = None
    heat_score: float | None = None
    mermaid_code: str | None = None  # New field


class TaskStatusResponse(BaseModel):
    task_id: str
    status: str
    message: str | None = None
    requested_limit: int | None = None
    selected_count: int = 0
    analyzed_count: int = 0
    avg_sentiment: float | None = None
    heat_score: float | None = None
    summary: str | None = None
    key_points: list[str] | None = None
    mermaid_code: str | None = None

# ... existing code ...

@app.on_event("startup")
def _startup() -> None:
    init_db()
    # Schedule the monitoring job every 6 hours
    scheduler.add_job(
        _run_scheduled_monitoring,
        trigger=IntervalTrigger(hours=6),
        id="monitoring_job",
        replace_existing=True,
    )

def _run_scheduled_monitoring():
    """
    Periodic job to check monitored keywords (mock implementation).
    In a real app, we would fetch subscriptions from DB.
    """
    logger.info("Running scheduled monitoring job...")
    # Mock subscription list
    subscriptions = ["DeepSeek", "ChatGPT"]
    
    for keyword in subscriptions:
        logger.info(f"Auto-analyzing subscription: {keyword}")
        # Trigger a simplified analysis task
        task_id = str(uuid4())
        # We use a smaller limit for auto-monitoring
        _run_background_job(
            task_id=task_id,
            keyword=keyword,
            language="zh",
            platform="YouTube",
            limit=10,
            use_mock_llm=False
        )
        
        # Check result for alerts
        # Note: _run_background_job is synchronous in the scheduler thread context here, 
        # but the inner logic uses asyncio.run(), so it blocks until done.
        with get_session() as session:
            run = session.get(TaskRun, task_id)
            if run and run.avg_sentiment is not None and run.avg_sentiment < 30:
                logger.warning(f"🚨 ALERT: Negative sentiment detected for '{keyword}'! Score: {run.avg_sentiment}")
                # Here we would send an email/SMS/Push notification

# ... existing code ...

@app.get("/api/dashboard", response_model=DashboardResponse)
def dashboard() -> DashboardResponse:
    global LAST_RUN
    with get_session() as session:
        latest_task = session.exec(select(TaskRun).order_by(TaskRun.started_at.desc()).limit(1)).first()
        
        # 1. 计算总数 (仅针对当前任务)
        if latest_task:
            total_posts = int(session.exec(select(func.count(RawPost.id)).where(RawPost.task_run_id == latest_task.id)).one())
        else:
            total_posts = 0

        # 2. 计算平均情感分
        avg_sentiment = 0.0
        if latest_task:
            if latest_task.avg_sentiment is not None:
                # 任务已完成，直接用最终结果
                avg_sentiment = float(latest_task.avg_sentiment)
            else:
                # 任务正在运行，实时计算已分析帖子的平均分
                # 这样用户就能看到分数在变动，而不是一直 0.0
                running_avg = session.exec(
                    select(func.avg(AnalysisReport.sentiment_score))
                    .join(RawPost, RawPost.id == AnalysisReport.raw_post_id)
                    .where(RawPost.task_run_id == latest_task.id)
                ).one()
                if running_avg is not None:
                    avg_sentiment = float(running_avg)
             
        # 3. 获取最新观点
        latest_points: list[str] = []
        mermaid_code = None
        
        if latest_task:
            if latest_task.key_points:
                latest_points = list(latest_task.key_points)
            if latest_task.mermaid_code:
                mermaid_code = latest_task.mermaid_code
        
        if latest_task and latest_task.status == "failed":
            msg = (latest_task.message or "任务失败").strip()
            latest_points = ["任务失败", msg[:40] if msg else "未知错误", "请检查 OPENAI_API_KEY 或启用 USE_MOCK_LLM"]
            mermaid_code = "graph TD; A[任务失败] --> B[请查看错误信息];"
        else:
            # Fallback mermaid
            if not mermaid_code:
                mermaid_code = "graph TD; A[分析中...] --> B{请稍候};"

        # 如果没有任务观点（比如正在运行），尝试从单条报告里凑
        if not latest_points and latest_task:
            recent_reports = session.exec(
                select(AnalysisReport)
                .join(RawPost)
                .where(RawPost.task_run_id == latest_task.id)
                .order_by(AnalysisReport.created_at.desc())
                .limit(10)
            ).all()
            for r in recent_reports:
                for p in (r.key_points or []):
                    if p and p not in latest_points:
                        latest_points.append(p)
                    if len(latest_points) >= 3:
                        break
                if len(latest_points) >= 3:
                    break

        if not latest_points and latest_task and latest_task.status == "running":
             latest_points = ["分析进行中...", f"已分析 {latest_task.analyzed_count} 条", "请稍候..."]

        while len(latest_points) < 3:
            latest_points.append("暂无")

        return DashboardResponse(
            avg_sentiment=avg_sentiment,
            total_posts=total_posts,
            latest_key_points=latest_points,
            last_run_limit=latest_task.requested_limit if latest_task else None,
            last_run_count=latest_task.selected_count if latest_task else None,
            heat_score=float(latest_task.heat_score) if latest_task and latest_task.heat_score is not None else 0.0,
            mermaid_code=mermaid_code,
        )


def _compute_heat_score(posts: list[RawPost]) -> float:
    likes = sum(int(p.likes or 0) for p in posts)
    comments = sum(int(p.comments or 0) for p in posts)
    views = sum(int(p.views or 0) for p in posts)
    weighted = views * 0.001 + likes * 1.0 + comments * 2.0
    raw = math.log10(1.0 + max(0.0, float(weighted))) * 10.0 + len(posts) * 0.5
    # 修复：防止 raw 为 0，如果 weighted > 0 但 raw 很小，至少给点分
    if weighted > 0 and raw < 1.0:
        raw = 1.0
    return float(max(0.0, min(100.0, raw)))


async def _analyze_and_persist(*, session: Session, post: RawPost, use_mock_llm: bool) -> dict[str, Any]:
    result = await analyze_text(text=post.content, use_mock=use_mock_llm)
    report = session.exec(select(AnalysisReport).where(AnalysisReport.raw_post_id == post.id)).first()
    if report:
        report.sentiment_score = int(result["sentiment_score"])
        report.summary = str(result["summary"])
        report.key_points = list(result["key_points"])
        session.add(report)
    else:
        session.add(
            AnalysisReport(
                raw_post_id=post.id,  # type: ignore[arg-type]
                sentiment_score=int(result["sentiment_score"]),
                summary=str(result["summary"]),
                key_points=list(result["key_points"]),
            )
        )
    post.is_analyzed = True
    session.add(post)
    session.commit()
    return dict(result)


def _run_background_job(
    *,
    task_id: str,
    keyword: str,
    language: str,
    platform: str,
    limit: int,
    use_mock_llm: bool,
) -> None:
    global LAST_RUN
    TASKS[task_id] = TaskState(status="running", requested_limit=limit, selected_count=0, analyzed_count=0)
    try:
        async def job() -> None:
            with get_session() as session:
                existing_run = session.get(TaskRun, task_id)
                if existing_run:
                    existing_run.status = "running"
                    existing_run.message = None
                    existing_run.keyword = keyword
                    existing_run.platform = platform
                    existing_run.language = language
                    existing_run.requested_limit = int(limit)
                    existing_run.selected_count = 0
                    existing_run.analyzed_count = 0
                    existing_run.finished_at = None
                    session.add(existing_run)
                else:
                    session.add(
                        TaskRun(
                            id=task_id,
                            status="running",
                            keyword=keyword,
                            platform=platform,
                            language=language,
                            requested_limit=int(limit),
                        )
                    )
                session.commit()

                include_existing = _env_flag("REANALYZE_ON_SEARCH", default=True)
                run_posts = await engine.scrape_and_store(
                    keyword=keyword,
                    language=language,
                    platform=platform,
                    limit=limit,
                    task_id=task_id,  # Pass task_id
                    include_existing=include_existing,
                    session=session,
                )
                state = TASKS.get(task_id)
                if state:
                    state.selected_count = len(run_posts)
                    TASKS[task_id] = state
                task_run = session.get(TaskRun, task_id)
                if task_run:
                    task_run.selected_count = len(run_posts)
                    session.add(task_run)
                    session.commit()

                hard_require_ai = _env_flag("REQUIRE_REAL_AI", default=False)
                if hard_require_ai and use_mock_llm:
                    raise RuntimeError("REQUIRE_REAL_AI=true but USE_MOCK_LLM resolved to true")

                per_post_results: list[dict[str, Any]] = []
                for post in run_posts:
                    try:
                        per_post_results.append(
                            await _analyze_and_persist(session=session, post=post, use_mock_llm=use_mock_llm)
                        )
                        state = TASKS.get(task_id)
                        if state:
                            state.analyzed_count += 1
                            TASKS[task_id] = state
                        task_run = session.get(TaskRun, task_id)
                        if task_run:
                            task_run.analyzed_count = int(state.analyzed_count) if state else int(task_run.analyzed_count)
                            session.add(task_run)
                            session.commit()
                    except Exception:
                        logger.exception("Analysis failed for raw_post_id=%s", post.id)
                        if not use_mock_llm:
                            raise

                reduced = await reduce_analysis_results(results=per_post_results, use_mock=use_mock_llm)
                avg_sentiment = float(
                    sum(int(x.get("sentiment_score") or 0) for x in per_post_results) / max(len(per_post_results), 1)
                )
                heat_score = _compute_heat_score(run_posts)
                finished_at = datetime.now(timezone.utc)
                task_run = session.get(TaskRun, task_id)
                if task_run:
                    task_run.status = "done"
                    task_run.message = None
                    task_run.avg_sentiment = avg_sentiment
                    task_run.heat_score = heat_score
                    task_run.summary = str(reduced.get("summary") or "").strip()
                    task_run.key_points = list(reduced.get("key_points") or [])
                    task_run.mermaid_code = reduced.get("mermaid_code")  # Save mermaid_code
                    task_run.finished_at = finished_at
                    session.add(task_run)
                    session.commit()

        asyncio.run(job())
        done_state = TASKS.get(task_id)
        if done_state:
            done_state.status = "done"
            TASKS[task_id] = done_state
        if done_state:
            LAST_RUN = LastRunState(
                keyword=keyword,
                platform=platform,
                language=language,
                requested_limit=limit,
                selected_count=done_state.selected_count,
                analyzed_count=done_state.analyzed_count,
                finished_at=datetime.now(timezone.utc),
            )
    except Exception as exc:  # noqa: BLE001
        logger.exception("Background job failed")
        failed_state = TASKS.get(task_id) or TaskState(status="failed", requested_limit=limit)
        failed_state.status = "failed"
        failed_state.message = str(exc)
        failed_state.requested_limit = limit
        TASKS[task_id] = failed_state
        with get_session() as session:
            task_run = session.get(TaskRun, task_id)
            if task_run:
                task_run.status = "failed"
                task_run.message = str(exc)
                task_run.finished_at = datetime.now(timezone.utc)
                session.add(task_run)
                session.commit()


@app.post("/api/search", response_model=SearchResponse)
def create_search_task(
    req: SearchRequest,
    background_tasks: BackgroundTasks,
) -> SearchResponse:
    # 强制清理：每次开始新任务前，彻底清空数据库的所有表
    # 实现“阅后即焚”，保证数据绝对纯净
    from sqlmodel import text
    with get_session() as session:
        session.exec(text("DELETE FROM analysis_reports"))
        session.exec(text("DELETE FROM raw_posts"))
        session.exec(text("DELETE FROM task_runs"))
        session.commit()

    # Generate new task ID
    task_id = str(uuid4())
    logger.info(f"Created task {task_id} for keyword: {req.keyword}")

    use_mock_llm = _env_flag("USE_MOCK_LLM", default=False)
    if not use_mock_llm and not os.getenv("OPENAI_API_KEY"):
        TASKS[task_id] = TaskState(
            status="failed",
            message="Missing OPENAI_API_KEY (set it in .env or environment variables)",
            requested_limit=req.limit,
        )
        with get_session() as session:
            session.add(
                TaskRun(
                    id=task_id,
                    status="failed",
                    message="Missing OPENAI_API_KEY (set it in .env or environment variables)",
                    keyword=req.keyword,
                    platform=req.platform,
                    language=req.language,
                    requested_limit=int(req.limit),
                )
            )
            session.commit()
        return SearchResponse(task_id=task_id)

    TASKS[task_id] = TaskState(status="queued", requested_limit=req.limit)
    with get_session() as session:
        session.add(
            TaskRun(
                id=task_id,
                status="queued",
                keyword=req.keyword,
                platform=req.platform,
                language=req.language,
                requested_limit=int(req.limit),
            )
        )
        session.commit()

    # Start background job
    background_tasks.add_task(
        _run_background_job,
        task_id=task_id,
        keyword=req.keyword,
        language=req.language,
        platform=req.platform,
        limit=req.limit,
        use_mock_llm=use_mock_llm,
    )

    return SearchResponse(task_id=task_id)


@app.get("/api/task/{task_id}", response_model=TaskStatusResponse)
def get_task(task_id: str) -> TaskStatusResponse:
    # 优先查库
    with get_session() as session:
        persisted: TaskRun | None = session.get(TaskRun, task_id)
        
    state = TASKS.get(task_id)
    
    if not persisted and not state:
        raise HTTPException(status_code=404, detail="Task not found")
        
    # 合并状态：如果库里有，优先用库里的（因为它是持久化的，且包含了结果）
    # 但如果库里的状态是 running，而内存里的状态更新（比如进度更快），则可以用内存的
    # 不过为了简单稳健，只要库里有记录，就以库为准，因为我们的 worker 是实时写库的
    
    base_obj = persisted if persisted else state
    
    return TaskStatusResponse(
        task_id=task_id,
        status=str(base_obj.status),  # type: ignore[arg-type]
        message=getattr(base_obj, "message", None),
        requested_limit=getattr(base_obj, "requested_limit", None),
        selected_count=int(getattr(base_obj, "selected_count", 0)),
        analyzed_count=int(getattr(base_obj, "analyzed_count", 0)),
        avg_sentiment=(float(persisted.avg_sentiment) if persisted and persisted.avg_sentiment is not None else None),
        heat_score=(float(persisted.heat_score) if persisted and persisted.heat_score is not None else None),
        summary=(str(persisted.summary).strip() if persisted and persisted.summary else None),
        key_points=(list(persisted.key_points) if persisted and persisted.key_points else None),
        mermaid_code=(persisted.mermaid_code if persisted else None),
    )


@app.get("/api/posts", response_model=PostsResponse)
def list_posts(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    task_id: str | None = Query(default=None),
) -> PostsResponse:
    offset = (page - 1) * page_size
    with get_session() as session:
        # Determine which task to filter by
        target_task_id = task_id
        if not target_task_id:
            # If no task_id provided, use the latest task
            latest_task = session.exec(select(TaskRun).order_by(TaskRun.started_at.desc()).limit(1)).first()
            if latest_task:
                target_task_id = latest_task.id
        
        query = select(RawPost)
        
        # Filter by task_run_id if we have a target task
        if target_task_id:
            query = query.where(RawPost.task_run_id == target_task_id)
        
        # Calculate total count for this specific filter
        total = int(session.exec(select(func.count(RawPost.id)).where(RawPost.task_run_id == target_task_id) if target_task_id else select(func.count(RawPost.id))).one())
        
        posts = session.exec(
            query.order_by(RawPost.created_at.desc()).offset(offset).limit(page_size)
        ).all()

        items: list[PostItem] = []
        for p in posts:
            report = session.exec(select(AnalysisReport).where(AnalysisReport.raw_post_id == p.id)).first()
            preview = " ".join(str(p.content or "").split())
            if len(preview) > 180:
                preview = preview[:180].rstrip() + "…"
            items.append(
                PostItem(
                    id=int(p.id or 0),
                    platform=p.platform,
                    url=p.url,
                    created_at=p.created_at,
                    content_preview=preview,
                    likes=int(p.likes) if p.likes is not None else None,
                    comments=int(p.comments) if p.comments is not None else None,
                    views=int(p.views) if p.views is not None else None,
                    sentiment_score=int(report.sentiment_score) if report else None,
                    summary=str(report.summary) if report else None,
                    has_transcript=bool(p.has_transcript),
                )
            )

        return PostsResponse(page=page, page_size=page_size, total=total, items=items)
