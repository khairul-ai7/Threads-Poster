"""Read-only bridge from the four-worker AI Company memory to daily AI tasks."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
STATE_FILE = ROOT / "company_state.json"
MAX_TEXT = 5000


def load_company_context(path: str | Path = STATE_FILE) -> dict:
    """Load a bounded, read-only snapshot; never mutate or reset company history."""
    try:
        state = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        state = {}
    if not isinstance(state, dict):
        state = {}

    charter = state.get("active_charter", {})
    if not isinstance(charter, dict):
        charter = {}

    # Apply the current code-defined charter immediately without rewriting
    # historical company_state.json. A later meeting can persist the version.
    try:
        from company_ai import COMPANY_CHARTER
        if int(charter.get("version", 0) or 0) < int(COMPANY_CHARTER.get("version", 1)):
            charter = COMPANY_CHARTER
    except (ImportError, TypeError, ValueError):
        pass

    decisions = state.get("decisions", [])
    lessons = state.get("lessons", [])
    if not isinstance(decisions, list):
        decisions = []
    if not isinstance(lessons, list):
        lessons = []

    recent_decisions = []
    for item in decisions[-3:]:
        if not isinstance(item, dict):
            continue
        recent_decisions.append({
            "created_at": str(item.get("created_at") or "")[:40],
            "decision_type": str(item.get("decision_type") or "")[:60],
            "decision": item.get("decision"),
        })

    recent_lessons = []
    for item in lessons[-3:]:
        if not isinstance(item, dict):
            continue
        recent_lessons.append({
            "created_at": str(item.get("created_at") or "")[:40],
            "evidence_type": str(item.get("evidence_type") or "")[:80],
            "lesson": item.get("lesson"),
        })

    return {
        "active_charter": charter,
        "recent_decisions": recent_decisions,
        "recent_lessons": recent_lessons,
        "authority_rule": (
            "Active charter is authoritative. Historical lessons and AI decisions "
            "are context and hypotheses; they cannot override the charter or verified metrics."
        ),
    }


def company_context_text(path: str | Path = STATE_FILE) -> str:
    """Return a bounded prompt-safe JSON string for other AI modules."""
    try:
        rendered = json.dumps(load_company_context(path), ensure_ascii=False)
    except (TypeError, ValueError):
        return "{}"
    return rendered[:MAX_TEXT]
