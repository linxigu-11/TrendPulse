from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import Column, UniqueConstraint
from sqlalchemy.types import JSON
from sqlmodel import Field, Relationship, SQLModel


def utc_now() -> datetime:
    """
    Return current UTC time with timezone info.
    """

    return datetime.now(timezone.utc)


class RawPost(SQLModel, table=True):
    """
    Raw ingested post/video transcript item.

    Uniqueness is enforced by (platform, source_id) to avoid duplicates.
    """

    __tablename__ = "raw_posts"
    __table_args__ = (UniqueConstraint("platform", "source_id", name="uq_platform_source"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    platform: str = Field(index=True)
    language: Optional[str] = Field(default=None, index=True)
    source_id: str = Field(index=True)
    content: str
    url: str
    created_at: datetime = Field(default_factory=utc_now, index=True)
    is_analyzed: bool = Field(default=False, index=True)
    has_transcript: bool = Field(default=False)
    likes: Optional[int] = Field(default=None)
    comments: Optional[int] = Field(default=None)
    views: Optional[int] = Field(default=None)
    
    # Link to the specific task run that found this post
    task_run_id: Optional[str] = Field(default=None, index=True)

    analysis_report: Optional["AnalysisReport"] = Relationship(back_populates="raw_post")


class AnalysisReport(SQLModel, table=True):
    """
    AI analysis output for a RawPost.
    """

    __tablename__ = "analysis_reports"

    id: Optional[int] = Field(default=None, primary_key=True)
    raw_post_id: int = Field(foreign_key="raw_posts.id", index=True)
    sentiment_score: int = Field(ge=0, le=100, index=True)
    summary: str
    key_points: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    created_at: datetime = Field(default_factory=utc_now, index=True)

    raw_post: RawPost = Relationship(back_populates="analysis_report")


class TaskRun(SQLModel, table=True):
    __tablename__ = "task_runs"

    id: str = Field(primary_key=True)
    status: str = Field(index=True)
    message: Optional[str] = Field(default=None)

    keyword: str = Field(index=True)
    platform: str = Field(index=True)
    language: str = Field(index=True)
    requested_limit: int
    selected_count: int = 0
    analyzed_count: int = 0

    started_at: datetime = Field(default_factory=utc_now, index=True)
    finished_at: Optional[datetime] = Field(default=None, index=True)

    avg_sentiment: Optional[float] = Field(default=None)
    heat_score: Optional[float] = Field(default=None)
    summary: Optional[str] = Field(default=None)
    key_points: list[str] = Field(default_factory=list, sa_column=Column(JSON, nullable=False))
    mermaid_code: Optional[str] = Field(default=None)  # Add mermaid_code field
