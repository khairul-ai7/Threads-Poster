"""Topics the account owner retired from posting and content learning."""

import re

_CAMERA = re.compile(
    r"\b(?:dash(?:board)?|road)[\W_]*cam(?:era)?\b|"
    r"\b(?:kamera|kamera papan pemuka|perakam video)\s+(?:kereta|kenderaan)\b",
    re.I,
)
_DRIVING = re.compile(
    r"\b(?:drive|driving|memandu|pandu|pemanduan|bawa kereta|atas jalan|jalan jauh|highway)\b",
    re.I,
)
_CONTEXT = re.compile(r"\b(?:malam|night|rakaman|recording|bukti|merakam)\b", re.I)


def retired_topic(value):
    text = str(value or "")
    return bool(_CAMERA.search(text) or (_DRIVING.search(text) and _CONTEXT.search(text)))
