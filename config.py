import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent

def env_bool(name: str, default: bool = False) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in ("1", "true", "yes", "on")

def env_int(name: str, default: int, minimum: int = 0) -> int:
    try:
        return max(minimum, int(os.getenv(name, default)))
    except (TypeError, ValueError):
        return default

@dataclass(frozen=True)
class Settings:
    threads_token: str = os.getenv("THREADS_TOKEN", "").strip()
    threads_user_id: str = os.getenv("THREADS_USER_ID", "").strip()
    gemini_api_key: str = os.getenv("GEMINI_API_KEY", "").strip()
    threads_base_url: str = "https://graph.threads.net/v1.0"
    gemini_model: str = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")
    account_username: str = "qalesyanawra"
    daily_posts: int = env_int("DAILY_POST_LIMIT", 5, 0)
    daily_comments: int = env_int("DAILY_COMMENT_LIMIT", 5, 0)
    daily_replies: int = env_int("DAILY_REPLY_LIMIT", 10, 0)
    min_comment_score: float = float(os.getenv("MIN_COMMENT_SCORE", "0.80"))
    enable_public_comments: bool = env_bool("ENABLE_PUBLIC_COMMENTS", False)
    enable_own_replies: bool = env_bool("ENABLE_OWN_REPLIES", False)
    dry_run: bool = env_bool("DRY_RUN", True)
    database: Path = ROOT / "products.csv"
    state_file: Path = ROOT / "data" / "memory.json"

settings = Settings()

def validate_credentials():
    missing = []
    if not settings.threads_token:
        missing.append("THREADS_TOKEN")
    if not settings.gemini_api_key:
        missing.append("GEMINI_API_KEY")
    if missing:
        raise RuntimeError("GitHub Secrets belum lengkap: " + ", ".join(missing))
