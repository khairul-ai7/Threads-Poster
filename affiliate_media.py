"""Resolve a reviewed affiliate hook from the public Qalesya image library.

Draft archives are never eligible. No image generation or paid image API here.
"""

import hashlib
import json
import re
from pathlib import Path

from writing_style import affiliate_copy_issue

ROOT = Path(__file__).resolve().parent
FOLDER = ROOT / "assets/affiliate/real-hooks"
RAW_PREFIX = (
    "https://raw.githubusercontent.com/khairul-ai7/Threads-Poster/main/assets/affiliate/real-hooks/"
)


def approved_hook_url(item_id):
    item_id = str(item_id or "")
    if not re.fullmatch(r"[0-9]+", item_id):
        return None
    try:
        approved = json.loads((FOLDER / "approved.json").read_text(encoding="utf-8"))
        entry = approved.get(item_id)
        if not isinstance(entry, dict):
            return None
        if entry.get("width", 0) < 640 or entry.get("height", 0) < 640:
            return None
        if max(entry["width"], entry["height"]) > 1080:
            return None
        path = FOLDER / (item_id + ".jpg")
        if not path.is_file() or path.stat().st_size > 100_000:
            return None
        raw = path.read_bytes()
        if not raw.startswith(b"\xff\xd8") or not raw.endswith(b"\xff\xd9"):
            return None
        if hashlib.sha256(raw).hexdigest() != entry.get("sha256"):
            return None
        return RAW_PREFIX + item_id + ".jpg"
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        return None


def is_approved_hook_url(url):
    if not isinstance(url, str) or not url.startswith(RAW_PREFIX):
        return False
    match = re.fullmatch(r"([0-9]+)\.jpg", url[len(RAW_PREFIX) :])
    return bool(match and approved_hook_url(match.group(1)) == url)


def approved_hook_copy(item_id):
    """Reviewed copy tied to the specific image; no claims of personal use."""
    if not approved_hook_url(item_id):
        return None
    try:
        item = json.loads((FOLDER / "approved.json").read_text(encoding="utf-8"))[str(item_id)]
        hook, solution = item["hook"], item["solution"]
        if not all(isinstance(value, str) and value.strip() for value in (hook, solution)):
            return None
        hook, solution = hook.strip(), solution.strip()
        if "\n" in hook or affiliate_copy_issue(hook, limit=130) or affiliate_copy_issue(solution):
            return None
        return hook, solution
    except (OSError, ValueError, TypeError, KeyError):
        return None


def approved_hook_variants(item_id):
    """Only use reviewed alternatives for the same approved scene and solution."""
    if not approved_hook_copy(item_id):
        return []
    try:
        entry = json.loads((FOLDER / "approved.json").read_text(encoding="utf-8"))[str(item_id)]
        variants = entry.get("alternative_hooks", [])
        if not isinstance(variants, list):
            return []
        return [
            hook.strip()
            for hook in variants
            if isinstance(hook, str)
            and hook.strip()
            and "\n" not in hook.strip()
            and not affiliate_copy_issue(hook.strip(), limit=130)
        ]
    except (OSError, ValueError, TypeError, KeyError):
        return []


def affiliate_recommendation(item_id, day):
    """Read the closing question for this product, including on pending replies."""
    entries = json.loads((FOLDER / "approved.json").read_text(encoding="utf-8"))
    entry = entries.get(str(item_id), {})
    options = entry.get("closings")
    if not options:
        return "Korang rasa yang ni sesuai tak untuk cara tadi?"
    text = options[day.toordinal() % len(options)]
    if affiliate_copy_issue(text) or "?" not in text:
        raise ValueError("Semak cadangan dan soalan Page 3.")
    return text
