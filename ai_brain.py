
"""Gemini AI brain for Threads content and engagement."""
from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.parse
import urllib.request


GEMINI_MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.1-flash-lite"
)

GEMINI_TIMEOUT = 120
GEMINI_RETRIES = 3


class GeminiError(RuntimeError):
    """Gemini API error."""
    pass


class AIBrain:
    def __init__(self, api_key=None, model=None):
        self.api_key = (
            api_key or os.getenv("GEMINI_API_KEY", "")
        ).strip()

        self.model = model or GEMINI_MODEL

        if not self.api_key:
            raise GeminiError(
                "GEMINI_API_KEY belum ditetapkan."
            )

    def generate(self, prompt, temperature=0.8):
        """Generate text using Gemini with retry handling."""

        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
            f"?key={urllib.parse.quote(self.api_key)}"
        )

        body = {
            "contents": [
                {
                    "parts": [
                        {"text": prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": 900,
            },
        }

        payload = json.dumps(
            body,
            ensure_ascii=False
        ).encode("utf-8")

        for attempt in range(GEMINI_RETRIES):
            req = urllib.request.Request(
                url,
                data=payload,
                headers={
                    "Content-Type": "application/json"
                },
                method="POST"
            )

            try:
                with urllib.request.urlopen(
                    req,
                    timeout=GEMINI_TIMEOUT
                ) as response:
                    data = json.loads(
                        response.read().decode("utf-8")
                    )

                candidates = data.get("candidates", [])

                if not candidates:
                    feedback = data.get(
                        "promptFeedback", {}
                    )
                    raise GeminiError(
                        "Gemini tidak menghasilkan jawapan: "
                        + json.dumps(
                            feedback,
                            ensure_ascii=False
                        )[:800]
                    )

                content = candidates[0].get(
                    "content", {}
                )

                parts = content.get("parts", [])

                result = "".join(
                    part.get("text", "")
                    for part in parts
                    if isinstance(part, dict)
                ).strip()

                if not result:
                    raise GeminiError(
                        "Jawapan Gemini kosong atau tidak lengkap."
                    )

                return result

            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(
                    "utf-8",
                    errors="replace"
                )

                retryable = (
                    exc.code == 429
                    or exc.code in (500, 502, 503, 504)
                )

                if not retryable or attempt == GEMINI_RETRIES - 1:
                    raise GeminiError(
                        f"Gemini HTTP {exc.code}: {detail[:1000]}"
                    ) from None

                print(
                    f"Gemini HTTP {exc.code}: "
                    f"cubaan {attempt + 1}/{GEMINI_RETRIES}"
                )

            except (
                TimeoutError,
                urllib.error.URLError,
                ConnectionError
            ) as exc:
                if attempt == GEMINI_RETRIES - 1:
                    raise GeminiError(
                        f"Gemini gagal selepas "
                        f"{GEMINI_RETRIES} cubaan: {exc}"
                    ) from None

                print(
                    f"Gemini timeout/rangkaian: "
                    f"cubaan {attempt + 1}/{GEMINI_RETRIES}"
                )

            time.sleep(5 * (attempt + 1))

        raise GeminiError("Gemini gagal menghasilkan jawapan.")

    def draft_post(
        self,
        topic,
        context="",
        affiliate_product=None
    ):
        """Draft an original Malaysian Threads post."""

        product_line = ""

        if affiliate_product:
            product_line = (
                "\nProduk affiliate: "
                + json.dumps(
                    affiliate_product,
                    ensure_ascii=False
                )
                + "\nGunakan CTA tepat: Dapatkan Disini:"
                "\nSertakan disclosure affiliate secara ringkas."
            )

        prompt = f"""
Anda penulis Threads Malaysia.

Tulis SATU post asli dalam Bahasa Melayu Malaysia.
Gaya santai, mesra, natural dan tidak nampak seperti
iklan keras.

Gunakan pendapat umum, tip berguna atau soalan yang
mengundang perbualan.

Jangan reka pengalaman peribadi atau fakta.

Topik: {topic}
Konteks: {context}
{product_line}

Had maksimum 500 aksara.
Pulangkan teks post sahaja tanpa tanda petik.
"""

        return self.generate(
            prompt,
            temperature=0.8
        )

    def draft_reply(
        self,
        post_text,
        author="",
        context=""
    ):
        """Draft a relevant and safe Threads reply."""

        prompt = f"""
Anda mengurus akaun Threads Malaysia.

Tugas anda ialah mencadangkan SATU komen yang relevan
terhadap post awam berikut.

Peraturan:
- Jangan spam.
- Jangan promosi produk kecuali benar-benar sesuai.
- Jangan berpura-pura kenal penulis.
- Jangan reka fakta atau pengalaman.
- Jangan mengaku sudah follow, like atau membeli.
- Jangan balas komen yang mengandungi promosi mencurigakan.
- Jika topik sensitif, peribadi, politik, kesihatan
  atau konflik, pulangkan SKIP.
- Jika tiada balasan yang sesuai, pulangkan SKIP.

Penulis: @{author}

Post:
{post_text}

Konteks:
{context}

Bahasa: Melayu Malaysia yang santai dan natural.
Panjang: 1 hingga 2 ayat.
Had maksimum: 350 aksara.

Pulangkan teks balasan sahaja atau SKIP.
"""

        return self.generate(
            prompt,
            temperature=0.55
        )
