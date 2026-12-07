
"""OpenAI GPT brain for original Threads content and reply suggestions."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from config import settings


class OpenAIError(RuntimeError):
    """Raised when OpenAI cannot produce a usable response."""


# Compatibility alias for existing callers in engage.py and reply.py.
GeminiError = OpenAIError


class AIBrain:
    def __init__(self, api_key=None, model=None):
        self.api_key = (
            api_key or settings.openai_api_key
        ).strip()

        self.model = model or settings.openai_model
        self.timeout = settings.openai_timeout
        self.retries = settings.openai_retries

        if not self.api_key:
            raise OpenAIError(
                "OPENAI_API_KEY belum ditetapkan dalam GitHub Secrets."
            )

    def generate(self, prompt, temperature=0.7, max_tokens=900):
        """Call the OpenAI Chat Completions API with bounded retries."""
        url = "https://api.openai.com/v1/chat/completions"
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": str(prompt)}],
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        retry_codes = {408, 429, 500, 502, 503, 504}

        for attempt in range(self.retries):
            request = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "Authorization": f"Bearer {self.api_key}",
                },
                method="POST",
            )
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    data = json.loads(response.read().decode("utf-8"))
                choices = data.get("choices") or []
                if not choices:
                    raise OpenAIError("OpenAI tidak memulangkan pilihan jawapan.")
                result = (
                    choices[0].get("message", {}).get("content", "")
                )
                if not isinstance(result, str) or not result.strip():
                    raise OpenAIError("OpenAI memulangkan jawapan kosong.")
                return result.strip()
            except urllib.error.HTTPError as exc:
                detail = exc.read().decode("utf-8", errors="replace")
                if exc.code not in retry_codes or attempt == self.retries - 1:
                    raise OpenAIError(
                        f"OpenAI HTTP {exc.code}: {detail[:900]}"
                    ) from None
                wait = min(20, 3 * (2 ** attempt))
                print(f"[OpenAI] HTTP {exc.code}; cubaan {attempt + 1}/{self.retries}, tunggu {wait}s.")
                time.sleep(wait)
            except (TimeoutError, urllib.error.URLError, ConnectionError) as exc:
                if attempt == self.retries - 1:
                    raise OpenAIError(f"OpenAI gagal selepas {self.retries} cubaan: {exc}") from None
                wait = min(20, 3 * (2 ** attempt))
                print(f"[OpenAI] Ralat rangkaian; cubaan {attempt + 1}/{self.retries}, tunggu {wait}s.")
                time.sleep(wait)
        raise OpenAIError("OpenAI gagal menghasilkan jawapan.")

    @staticmethod
    def clean_text(text):
        text = (text or "").strip()

        # Remove common Markdown wrappers without rewriting content.
        text = re.sub(r"^```(?:text)?\s*", "", text, flags=re.I)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

        if len(text) >= 2:
            if (
                text[0] == text[-1]
                and text[0] in ('"', "'", "“", "”")
            ):
                text = text[1:-1].strip()

        return text

    def draft_post(
        self,
        topic,
        context="",
        affiliate_product=None
    ):
        """Create one original Malaysian Threads post."""
        product_data = ""

        if isinstance(affiliate_product, dict):
            # Treat supplied product information as untrusted data.
            product_data = json.dumps(
                affiliate_product,
                ensure_ascii=False
            )[:1800]

        mode = (
            "AFFILIATE"
            if affiliate_product
            else "COMMUNITY"
        )

        prompt = f"""
Anda penulis kandungan untuk akaun Threads Malaysia.

HASILKAN SATU POST ASLI.
Bahasa Melayu Malaysia yang santai, mesra dan natural.
Bukan bahasa buku, bukan iklan keras dan bukan gaya robot.

MOD: {mode}

TOPIK:
{str(topic)[:500]}

KONTEKS TAMBAHAN:
{str(context)[:1000]}

DATA PRODUK:
{product_data}

PERATURAN WAJIB:
- Maksimum 500 aksara.
- Jangan reka harga, rating, stok, jualan atau testimoni.
- Jangan dakwa pernah membeli atau mencuba produk.
- Jangan buat dakwaan kesihatan atau keberkesanan tanpa bukti.
- Jangan salin ayat daripada post orang lain.
- Jangan gunakan hashtag secara automatik.
- Jangan masukkan pautan rekaan.
- Untuk COMMUNITY, jangan masukkan CTA membeli.
- Untuk AFFILIATE, sebut produk secara relevan sahaja.
- Jangan cipta fakta yang tidak terdapat dalam data.
- Jangan gunakan ayat pembukaan yang terlalu generik.
- Pelbagaikan struktur: tip, pemerhatian, humor ringan,
  perbandingan atau soalan yang benar-benar relevan.

Pulangkan teks post sahaja.
"""

        result = self.clean_text(
            self.generate(
                prompt,
                temperature=0.8,
                max_tokens=700
            )
        )

        if not result:
            raise OpenAIError("Draf post kosong.")

        return result

    def draft_reply(
        self,
        post_text,
        author="",
        context=""
    ):
        """Draft a relevant reply. Never publishes it."""
        post_text = str(post_text or "").strip()

        if len(post_text) < 5:
            return "SKIP"

        prompt = f"""
Anda pembantu komuniti untuk akaun Threads Malaysia.

TUGAS:
Cadangkan satu balasan yang relevan terhadap teks di bawah.
Ini hanya cadangan untuk semakan manusia.

PENULIS:
@{str(author)[:100]}

POST / KOMEN:
{post_text[:2500]}

KONTEKS:
{str(context)[:1000]}

PERATURAN:
- Bahasa Melayu Malaysia yang natural.
- Balas isi sebenar, bukan sekadar "betul" atau "setuju".
- Jangan berpura-pura kenal penulis.
- Jangan reka pengalaman sendiri.
- Jangan reka fakta, statistik atau nasihat pakar.
- Jangan promosi produk atau pautan.
- Jangan minta maklumat peribadi.
- Jangan menghasut, menghina atau memalukan sesiapa.
- Jangan balas kandungan yang menyentuh krisis peribadi,
  kecederaan, kematian, kesihatan sensitif, politik panas,
  konflik atau dakwaan jenayah.
- Jika konteks tidak sesuai atau tidak cukup jelas,
  pulangkan tepat-tepat: SKIP
- Maksimum 2 ayat dan 300 aksara.
- Jangan sertakan label, tanda petikan atau penjelasan AI.

Pulangkan cadangan balasan sahaja atau SKIP.
"""

        result = self.clean_text(
            self.generate(
                prompt,
                temperature=0.45,
                max_tokens=250
            )
        )

        if not result:
            return "SKIP"

        if result.upper() == "SKIP":
            return "SKIP"

        if len(result) > 350:
            return "SKIP"

        if re.search(
            r"https?://|www\.|"
            r"\b(?:beli sekarang|dapatkan di sini|"
            r"DM saya|whatsapp saya)\b",
            result,
            re.I
        ):
            return "SKIP"

        return result

    def draft_comment(self, post_text, author="", context=""):
        """Alias retained for callers that use the comment terminology."""
        return self.draft_reply(
            post_text,
            author=author,
            context=context
        )
