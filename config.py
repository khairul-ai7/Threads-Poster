
"""Central configuration for Threads AI Autopilot."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


def env_float(name: str, default: float, minimum: float = 0.0) -> float:
    try:
        return max(minimum, float(os.getenv(name, str(default))))
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True)
class Settings:
    # Credentials
    threads_token: str = os.getenv("THREADS_TOKEN", "").strip()
    threads_user_id: str = os.getenv("THREADS_USER_ID", "").strip()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()

    # API
    threads_base_url: str = os.getenv(
        "THREADS_GRAPH_BASE",
        "https://graph.threads.net/v1.0"
    ).rstrip("/")
    gemini_model: str = os.getenv(
        "GEMINI_MODEL",
        "gemini-3.5-flash-lite"
    )

    # Account
    account_username: str = os.getenv(
        "THREADS_USERNAME",
        "qalesyanawra"
    ).strip().lower()

    # Posting
    target_affiliate: int = env_int("TARGET_AFFILIATE", 10, 0)
    target_community: int = env_int("TARGET_COMMUNITY", 10, 0)
    min_post_interval_seconds: int = env_int("MIN_POST_INTERVAL_SECONDS", 2700, 0)
    dry_run: bool = env_bool("DRY_RUN", True)
    enable_auto_post: bool = env_bool("ENABLE_AUTO_POST", False)

    # Engagement
    enable_public_comments: bool = env_bool(
        "ENABLE_PUBLIC_COMMENTS", False
    )
    enable_own_replies: bool = env_bool(
        "ENABLE_OWN_REPLIES", False
    )
    max_comments_per_run: int = env_int(
        "MAX_PUBLIC_COMMENTS_PER_RUN", 3, 0
    )
    max_comments_per_day: int = env_int(
        "MAX_PUBLIC_COMMENTS_PER_DAY", 100, 0
    )
    max_replies_per_run: int = env_int(
        "MAX_OWN_REPLIES_PER_RUN", 5, 0
    )
    comment_cooldown_seconds: int = env_int(
        "COMMENT_COOLDOWN_SECONDS", 60, 0
    )

    # AI
    gemini_timeout: int = env_int("GEMINI_TIMEOUT", 90, 10)
    gemini_retries: int = env_int("GEMINI_RETRIES", 3, 1)
    gemini_web_research_enabled: bool = env_bool("GEMINI_WEB_RESEARCH_ENABLED", True)
    max_ai_calls_per_run: int = env_int("MAX_AI_CALLS_PER_RUN", 20, 1)

    # Files
    database: Path = ROOT / "products.csv"
    post_state_file: Path = ROOT / "post_state.json"
    analytics_file: Path = ROOT / "analytics_history.json"
    memory_file: Path = ROOT / "memory.json"
    engagement_state_file: Path = ROOT / "engagement_state.json"
    own_reply_state_file: Path = ROOT / "own_reply_state.json"

    # Search
    keywords: tuple[str, ...] = tuple(
        item.strip()
        for item in os.getenv(
            "THREADS_KEYWORDS",
            "Malaysia,Penang,Kuala Lumpur,Johor Bahru,kerja Malaysia,gaji Malaysia,makan Malaysia,shopping Malaysia"
        ).split(",")
        if item.strip()
    )


settings = Settings()


def validate_credentials(require_threads: bool = True) -> None:
    missing = []

    if require_threads and not settings.threads_token:
        missing.append("THREADS_TOKEN")

    if require_threads and not settings.threads_user_id:
        missing.append("THREADS_USER_ID")

    if not settings.gemini_api_key:
        missing.append("GEMINI_API_KEY")

    if missing:
        raise RuntimeError(
            "GitHub Secrets belum lengkap: " + ", ".join(missing)
        )


def live_posting_allowed() -> bool:
    """Fail closed: live publishing requires both switches."""
    return (
        not settings.dry_run
        and settings.enable_auto_post
    )


def public_commenting_allowed() -> bool:
    return (
        not settings.dry_run
        and settings.enable_public_comments
    )


def own_replying_allowed() -> bool:
    return (
        not settings.dry_run
        and settings.enable_own_replies
    )
