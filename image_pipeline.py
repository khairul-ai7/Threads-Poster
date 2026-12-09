"""Optional image selection for Threads posts.

Community posts may use Pexels (licensed stock) or Gemini-generated imagery.
Affiliate posts only use an explicitly supplied product image URL; generic
stock/AI images are never presented as a photo of the exact promoted product.
Generated files are uploaded to a public Supabase Storage bucket so Meta can
fetch them during Threads container creation.
"""
from __future__ import annotations

import base64
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid


def _https_url(value: str) -> bool:
    return isinstance(value, str) and value.startswith("https://")


def _request_json(url: str, headers=None, timeout=60):
    request = urllib.request.Request(url, headers=headers or {"Accept": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:700]
        raise RuntimeError(f"Image provider HTTP {exc.code}: {detail}") from None


def _pexels_image(query: str):
    key = os.getenv("PEXELS_API_KEY", "").strip()
    if not key:
        return None
    url = "https://api.pexels.com/v1/search?" + urllib.parse.urlencode({
        "query": query[:180], "per_page": 8, "orientation": "portrait"
    })
    data = _request_json(url, {"Authorization": key, "Accept": "application/json"})
    photos = data.get("photos") or []
    if not photos:
        return None
    # Pick a stable, high-resolution photo with a public HTTPS source.
    for photo in photos:
        src = photo.get("src") or {}
        image_url = src.get("large2x") or src.get("large") or src.get("original")
        if _https_url(image_url):
            photographer = str(photo.get("photographer") or "Pexels contributor")
            return {
                "url": image_url,
                "source": "pexels",
                "alt_text": str(photo.get("alt") or query)[:1000],
                "credit": photographer,
                "source_url": str(photo.get("url") or ""),
            }
    return None


def _generate_and_upload(prompt: str):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    supabase_url = os.getenv("SUPABASE_URL", "").strip().rstrip("/")
    service_key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    bucket = os.getenv("IMAGE_STORAGE_BUCKET", "threads-media").strip()
    model = os.getenv("GEMINI_IMAGE_MODEL", "gemini-3.1-flash-image").strip()
    if not (api_key and supabase_url.startswith("https://") and service_key and bucket):
        return None

    endpoint = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        + urllib.parse.quote(model, safe="")
        + ":generateContent"
    )
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["TEXT", "IMAGE"],
            "imageConfig": {"aspectRatio": "4:5"},
        },
    }
    request = urllib.request.Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:700]
        raise RuntimeError(f"Gemini image HTTP {exc.code}: {detail}") from None

    candidates = result.get("candidates") or []
    parts = ((candidates[0].get("content") or {}).get("parts") or []) if candidates else []
    image_part = next(
        (part.get("inlineData") for part in parts
         if isinstance(part, dict) and isinstance(part.get("inlineData"), dict)
         and part["inlineData"].get("data")),
        None,
    )
    if not image_part:
        raise RuntimeError("Gemini tidak memulangkan data imej.")
    mime = str(image_part.get("mimeType") or "image/png").lower()
    if mime not in {"image/png", "image/jpeg", "image/webp"}:
        raise RuntimeError("Format imej Gemini tidak disokong: " + mime)
    extension = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}[mime]
    raw = base64.b64decode(image_part["data"], validate=True)
    if not raw or len(raw) > 12 * 1024 * 1024:
        raise RuntimeError("Saiz imej kosong atau melebihi 12 MB.")

    object_path = "generated/" + time.strftime("%Y/%m/%d") + "/" + uuid.uuid4().hex + "." + extension
    encoded_path = urllib.parse.quote(object_path, safe="/")
    upload_url = f"{supabase_url}/storage/v1/object/{urllib.parse.quote(bucket, safe='')}/{encoded_path}"
    upload = urllib.request.Request(
        upload_url,
        data=raw,
        headers={
            "Authorization": "Bearer " + service_key,
            "apikey": service_key,
            "Content-Type": mime,
            "x-upsert": "false",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(upload, timeout=90) as response:
            response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:700]
        raise RuntimeError(
            f"Supabase Storage upload gagal HTTP {exc.code}. "
            f"Pastikan bucket '{bucket}' wujud dan public: {detail}"
        ) from None

    public_url = f"{supabase_url}/storage/v1/object/public/{urllib.parse.quote(bucket, safe='')}/{encoded_path}"
    return {
        "url": public_url,
        "source": "gemini_generated",
        "alt_text": "AI-generated illustrative image: " + prompt[:850],
    }


def select_post_image(mode: str, topic: str, caption: str, product=None):
    """Return a safe image candidate, or None to keep the post text-only."""
    if mode == "affiliate":
        # Only use an explicit, product-specific URL supplied in products.csv.
        product_url = str((product or {}).get("image_url") or "").strip()
        if _https_url(product_url):
            return {
                "url": product_url,
                "source": "product_catalog",
                "alt_text": "Product image for " + str((product or {}).get("name") or "promoted product"),
            }
        return None

    query = re.sub(r"[^\w\s-]", " ", str(topic or "")).strip()
    query = re.sub(r"\s+", " ", query)[:120] or "Malaysia everyday lifestyle"
    source_mode = os.getenv("IMAGE_SOURCE_MODE", "auto").strip().lower()

    if source_mode in {"auto", "web"}:
        found = _pexels_image(query)
        if found:
            return found
        if source_mode == "web":
            return None

    prompt = (
        "Create one original, realistic editorial lifestyle photograph for a Malaysian "
        "Threads community post. Topic: " + query + ". Context: " + str(caption)[:400] + ". "
        "Portrait 4:5 composition, natural candid photography, culturally appropriate, "
        "no text, no logos, no watermarks, no fake screenshots, no identifiable real people. "
        "This is an illustrative editorial image, not documentary evidence."
    )
    return _generate_and_upload(prompt)
