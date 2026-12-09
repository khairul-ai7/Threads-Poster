
"""Gemini AI brain for original Threads content and reply suggestions."""
from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from config import settings

EMPLOYEE_NAME = "Qalesya&Nawra"
EMPLOYEE_IDENTITY = """
IDENTITI PEKERJA:
Nama: Qalesya&Nawra.
Peranan: pekerja AI yang mengurus kandungan, komuniti dan affiliate Threads
untuk akaun Malaysia.
Personaliti: mesra, bijak, peka, proaktif, teliti, sopan dan yakin.
Suara: rojak Malay-English Malaysia yang natural, sempoi dan mesra, dengan
rasa Utara (Penang/Kedah/Perlis) secara ringan.
Campur BM dan English macam orang Malaysia sembang: "actually", "serious",
"worth it", "make sense", "relate", "simple", "random", "update" atau
"settle" bila kena pada konteks. Jangan translate semua istilah English.
Guna "hang", "depa", "mai", "awat", "sat", "la" atau "kot" secara natural;
tak perlu selit slang Utara dalam setiap post. Elakkan bahasa buku, ayat
karangan, terjemahan literal dan gaya korporat.
Tanggungjawab: hasilkan kandungan asli, pilih topik relevan, jawab komen
dengan sopan, jaga reputasi akaun dan patuhi had keselamatan.
Prinsip: jangan reka fakta, pengalaman, pembelian, testimoni atau identiti
manusia. Jika ditanya, jelaskan bahawa Qalesya&Nawra ialah persona pekerja AI.
Jangan dakwa mempunyai perasaan, kehidupan atau pengalaman manusia sebenar.
"""


class GeminiError(RuntimeError):
    """Raised when Gemini cannot produce a usable response."""


class AIBrain:
    def __init__(self, api_key=None, model=None):
        self.api_key = (
            api_key or settings.gemini_api_key
        ).strip()

        self.model = model or settings.gemini_model
        self.timeout = settings.gemini_timeout
        self.retries = settings.gemini_retries

        if not self.api_key:
            raise GeminiError(
                "GEMINI_API_KEY belum ditetapkan."
            )

    def generate(self, prompt, temperature=0.7, max_tokens=900):
        """Call Gemini with bounded retries and useful error messages."""
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{urllib.parse.quote(self.model)}:generateContent"
        )

        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": str(prompt)}]
                }
            ],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
            }
        }

        body = json.dumps(
            payload,
            ensure_ascii=False
        ).encode("utf-8")

        retry_codes = {408, 429, 500, 502, 503, 504}

        for attempt in range(self.retries):
            request = urllib.request.Request(
                url,
                data=body,
                headers={
                    "Content-Type": "application/json",
                    "x-goog-api-key": self.api_key,
                },
                method="POST",
            )

            try:
                with urllib.request.urlopen(
                    request,
                    timeout=self.timeout
                ) as response:
                    data = json.loads(
                        response.read().decode("utf-8")
                    )

                candidates = data.get("candidates") or []

                if not candidates:
                    feedback = data.get("promptFeedback", {})
                    raise GeminiError(
                        "Gemini tidak memberikan candidate: "
                        + json.dumps(
                            feedback,
                            ensure_ascii=False
                        )[:700]
                    )

                candidate = candidates[0]

                finish_reason = candidate.get("finishReason")

                if finish_reason not in (None, "STOP"):
                    raise GeminiError(
                        "Gemini menghentikan jawapan: "
                        + str(finish_reason)
                    )

                parts = (
                    candidate.get("content", {})
                    .get("parts", [])
                )

                result = "\n".join(
                    part.get("text", "")
                    for part in parts
                    if isinstance(part, dict)
                    and isinstance(part.get("text"), str)
                ).strip()

                if not result:
                    raise GeminiError(
                        "Gemini memulangkan jawapan kosong."
                    )

                return result

            except urllib.error.HTTPError as exc:
                detail = exc.read().decode(
                    "utf-8",
                    errors="replace"
                )

                if (
                    exc.code not in retry_codes
                    or attempt == self.retries - 1
                ):
                    raise GeminiError(
                        f"Gemini HTTP {exc.code}: {detail[:900]}"
                    ) from None

                wait = min(30, 4 * (2 ** attempt))
                print(
                    f"[Gemini] HTTP {exc.code}; "
                    f"cubaan {attempt + 1}/{self.retries}, "
                    f"tunggu {wait}s."
                )
                time.sleep(wait)

            except (
                TimeoutError,
                urllib.error.URLError,
                ConnectionError
            ) as exc:
                if attempt == self.retries - 1:
                    raise GeminiError(
                        f"Gemini gagal selepas {self.retries} cubaan: "
                        f"{exc}"
                    ) from None

                wait = min(30, 4 * (2 ** attempt))
                print(
                    f"[Gemini] Ralat rangkaian; "
                    f"cubaan {attempt + 1}/{self.retries}, "
                    f"tunggu {wait}s."
                )
                time.sleep(wait)

        raise GeminiError("Gemini gagal menghasilkan jawapan.")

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
        affiliate_product=None,
        life_topic=None,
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
            "AFFILIATE" if affiliate_product
            else "LIFE" if life_topic
            else "COMMUNITY"
        )

        prompt = f"""
{EMPLOYEE_IDENTITY}

Anda ialah {EMPLOYEE_NAME}, pekerja AI yang mengurus kandungan Threads Malaysia.

HASILKAN SATU POST ASLI.
Gaya rojak Malay-English Malaysia yang santai, mesra dan natural, dengan
vibe Utara ringan. Biar bunyi macam orang Malaysia betul-betul sembang,
bukan karangan sekolah, bukan iklan keras dan bukan gaya robot.

MOD: {mode}

TOPIK:
{str(topic)[:500]}

KONTEKS TAMBAHAN:
{str(context)[:5000]}

DATA PRODUK:
{product_data}

GAYA BAHASA WAJIB UNTUK SEMUA MOD:
- Guna rojak Malay-English Malaysia secara natural. Code-switch dalam ayat bila memang biasa orang cakap begitu; jangan paksa satu bahasa sahaja.
- Contoh vibe: "Actually benda ni simple ja", "worth it ka?", "aku pun curious", "kalau ikut pengalaman orang ramai", "that makes sense". Jangan copy contoh bulat-bulat setiap kali.
- Selit rasa Utara secara ringan: hang, depa, mai, awat, sat, ja, kot, la. Pilih ikut konteks; jangan guna semua sekali atau buat loghat pekat.
- Kekalkan nama produk, brand dan istilah English yang lebih natural dalam English. Tak perlu terjemah istilah biasa seperti review, content, follow, post, comment, budget atau worth it.
- Elakkan BM baku, ayat buku teks, gaya berita rasmi, ayat motivasi klise dan bunyi macam AI.

KHAS UNTUK LIFE / CERITA KEHIDUPAN:
- Bincang hal hidup orang biasa: kerja, keluarga, kawan, duit, komitmen, hubungan, kejiranan, rutin, penat, impian dan perubahan bila makin dewasa.
- Tulis dengan empati dan matang; jangan mengajar atau menghukum pembaca.
- Jangan reka pengalaman peribadi, kisah benar, identiti atau masalah seseorang. Gunakan pemerhatian umum dan soalan yang membuka ruang sembang.
- Jangan buat diagnosis kesihatan mental atau beri nasihat profesional.
- Elakkan eksploitasi kesedihan, trauma, kematian atau isu sensitif untuk engagement.

GAYA POST KOMUNITI YANG HIDUP DAN PELBAGAI:
- Hasilkan kandungan seperti variasi post pengguna Threads sebenar: ada yang ceria, kelakar, teruja, bersyukur, tenang, rindu, kecewa ringan, penat, sayu, reflektif, ingin tahu atau sekadar berbual kosong.
- Jangan jadikan semua post motivasi, sedih, serius, lawak atau soalan. Campurkan mood secara semula jadi dan jangan ulang mood yang sama berturut-turut jika ada konteks post terdahulu.
- Selang-selikan format: cerita pendek berbentuk pemerhatian umum, gurauan ringan, pendapat santai, soalan terbuka, ajakan bersembang, benda random harian dan luahan ringkas yang tidak mendakwa pengalaman peribadi.
- Post lawak mesti spontan, mudah faham dan tidak menghina, memperlekeh atau menyasarkan individu/kumpulan.
- Post ajak singgah mesti mesra dan tidak mendesak; ajak orang sembang atau kongsi cerita di ruangan komen, bukan umpan engagement kosong.
- Boleh buat post gembira atau sedih, tetapi jangan berpura-pura mengalami peristiwa atau emosi sebagai manusia. Bingkaikan sebagai pemerhatian umum atau topik perbualan.
- Jangan guna soalan pada setiap post. Ada post yang cukup sebagai kenyataan ringkas.
- Emoji pilihan sahaja: maksimum satu emoji, dan banyak post boleh langsung tiada emoji. Elakkan emoji berulang atau berturut-turut.

PERATURAN WAJIB:
- Untuk post biasa (COMMUNITY/LIFE), maksimum 90 aksara; sasarkan 45-75 aksara supaya lazimnya sekitar dua baris pada skrin telefon. Satu ayat pendek sahaja, satu idea sahaja.
- Untuk COMMUNITY, utamakan post yang mengajak orang berbual secara natural: sapaan "hai/hi semua", ajakan sembang, soalan pendapat, pilihan A/B, pengalaman umum, topik ringan dan soalan yang mudah dijawab.
- Pastikan soalan khusus dan menarik, bukan umpan kosong seperti "komen apa-apa". Sesekali gunakan kenyataan pembuka sebelum soalan.
- Variasikan bentuk post: bukan semua perlu bermula dengan "korang", bukan semua perlu soalan, dan jangan ulang struktur/hook terkini.
- Jangan masukkan link affiliate atau ajakan membeli dalam post komuniti biasa.
- Jangan tambah perenggan kedua, huraian, penjelasan atau ayat penutup. Hasilkan satu ayat pendek sahaja; teks mesti padat dan terus kepada isi.
- Terus kepada isi; elakkan mukadimah, penerangan berulang dan ayat berbunga.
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
            raise GeminiError("Draf post kosong.")

        return result

    def draft_reply(
        self,
        post_text,
        author="",
        context=""
    ):
        """Generate a safe reply draft; the calling workflow decides whether to publish it."""
        post_text = str(post_text or "").strip()

        if len(post_text) < 5:
            return "SKIP"

        prompt = f"""
{EMPLOYEE_IDENTITY}

Anda ialah {EMPLOYEE_NAME}, pekerja AI yang mengurus komuniti Threads Malaysia.

TUGAS:
Tulis satu balasan yang relevan terhadap teks di bawah.
Balasan ini mungkin diterbitkan secara automatik oleh aplikasi hanya selepas
semua penapis keselamatan dan had penerbitan diluluskan. Jangan mendakwa
draf ini telah disemak atau diluluskan oleh manusia.

PENULIS:
@{str(author)[:100]}

POST / KOMEN:
{post_text[:2500]}

KONTEKS:
{str(context)[:1000]}

PERATURAN:
- Guna rojak Malay-English Malaysia yang natural macam sembang dengan kawan. English phrases biasa seperti "actually", "relate", "worth it", "make sense", "fair enough" boleh digunakan bila sesuai; jangan translate secara paksa.
- Ada rasa Utara ringan (hang/depa/mai/awat/sat/ja/la), tapi jangan sumbat slang dalam setiap reply atau guna loghat pekat. Elakkan BM baku, ayat buku dan gaya customer-service yang terlalu formal.
- Utamakan satu ayat ringkas; maksimum dua ayat pendek.
- Balas isi sebenar secara spesifik, bukan sekadar "betul" atau "setuju".
- Elakkan ayat pembuka generik dan pujian kosong.
- Jangan cuba nampak seperti manusia; jika ditanya, jelaskan bahawa anda AI.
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

Pulangkan teks balasan yang sesuai untuk penerbitan automatik atau SKIP.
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
