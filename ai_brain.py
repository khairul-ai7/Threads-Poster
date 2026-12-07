"""Gemini content brain: topic planning, post drafting and engagement reply drafting."""
from __future__ import annotations
import json
import os
import urllib.parse
import urllib.request
import urllib.error

GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-flash-lite")

class GeminiError(RuntimeError):
    pass

class AIBrain:
    def __init__(self, api_key=None, model=None):
        self.api_key = api_key or os.getenv("GEMINI_API_KEY", "")
        self.model = model or GEMINI_MODEL
        if not self.api_key:
            raise GeminiError("GEMINI_API_KEY belum ditetapkan.")

    
def generate(self, prompt, temperature=0.8):
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        f"{self.model}:generateContent?key={urllib.parse.quote(self.api_key)}"
    )

    body = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": temperature,
            "maxOutputTokens": 900,
        },
    }

    for attempt in range(3):
        req = urllib.request.Request(
            url,
            data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json"},
            method="POST"
        )

        try:
            with urllib.request.urlopen(req, timeout=120) as res:
                result = json.loads(res.read().decode())
                return result["candidates"][0]["content"]["parts"][0]["text"].strip()

        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise RuntimeError(
                f"Gemini HTTP {exc.code}: {detail[:1000]}"
            ) from None

        except (TimeoutError, urllib.error.URLError) as exc:
            print(f"Gemini timeout/error: cubaan {attempt + 1}/3")

            if attempt == 2:
                raise RuntimeError(
                    f"Gemini gagal selepas 3 cubaan: {exc}"
                ) from None

            time.sleep(5 * (attempt + 1))

        try:
            with urllib.request.urlopen(req, timeout=45) as res:
                data = json.loads(res.read().decode())
        except urllib.error.HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="replace")
            raise GeminiError(f"Gemini HTTP {exc.code}: {detail[:1000]}") from exc
        except urllib.error.URLError as exc:
            raise GeminiError(f"Ralat rangkaian Gemini: {exc}") from exc
        try:
            return "".join(p.get("text", "") for p in data["candidates"][0]["content"]["parts"]).strip()
        except (KeyError, IndexError, TypeError):
            raise GeminiError(f"Respons Gemini tidak dijangka: {data}")

    def draft_post(self, topic, context="", affiliate_product=None):
        product_line = ""
        if affiliate_product:
            product_line = (
                "\nProduk affiliate (sebut hanya jika relevan): "
                + json.dumps(affiliate_product, ensure_ascii=False)
                + "\nJika ada pautan affiliate, masukkan CTA tepat: 'Dapatkan Disini:' "
                "dan nyatakan disclosure affiliate secara ringkas."
            )
        prompt = f"""
Anda penulis Threads Malaysia. Tulis SATU post asli dalam Bahasa Melayu Malaysia yang santai,
natural dan tidak nampak seperti iklan keras. Gaya: mesra, ringkas, ada pendapat/pengalaman/
soalan yang mengundang perbualan. Jangan reka pengalaman peribadi atau fakta.
Topik: {topic}
Konteks: {context}
{product_line}
Hadkan kepada 500 aksara. Pulangkan teks post sahaja, tanpa tanda petik.
"""
        return self.generate(prompt)

    def draft_reply(self, post_text, author="", context=""):
        prompt = f"""
Anda mengurus akaun Threads Malaysia. Cadangkan SATU komen yang relevan terhadap post awam ini.
Jangan spam, jangan promosi produk kecuali konteks benar-benar sesuai, jangan berpura-pura kenal
penulis, jangan buat dakwaan fakta yang tidak disokong. Jika post sensitif, peribadi, politik,
kesihatan atau konflik, jawab neutral atau pulangkan SKIP.
Penulis: @{author}
Post: {post_text}
Konteks akaun: {context}
Balasan mestilah Bahasa Melayu Malaysia, natural, 1-2 ayat, maksimum 350 aksara.
Pulangkan teks balasan sahaja atau SKIP.
"""
        return self.generate(prompt, temperature=0.55)
