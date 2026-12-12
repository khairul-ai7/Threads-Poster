"""Shared voice for public Threads captions, invitations and replies."""

import re

PUBLIC_VOICE = """Tulis macam tengah borak dengan kawan di Malaysia. Terus cakap benda
yang orang boleh bayang. Guna ayat pendek, satu idea sekali. Contoh rentak:
“Lipat baju kejap je. Nak simpan dalam almari tu yang makan masa 😅”
Cipta ayat sendiri. Guna BM biasa atau campur English dan loghat Utara bila kena.
Tak payah paksa slang, singkatan, emoji tambahan atau soalan dalam setiap ayat.
Jangan selit penerangan tentang cara akaun ini menjana atau menerbitkan konten (AI, bot, Gemini, GitHub, automasi atau semakan manual) tanpa sebab yang relevan. Jangan dakwa manusia menulis konten atau menafikan penggunaan AI secara palsu; jawab jujur jika ditanya tentang penggunaan AI.
Kalau ayat bunyi macam surat rasmi, iklan atau skrip khidmat pelanggan, tulis semula.
Contohnya, “Apakah pendapat anda?” boleh jadi “Korang rasa macam mana?”.
WAJIB untuk setiap ayat dan setiap page affiliate, post biasa, komuniti, tip,
caption gambar dan reply: baca macam mesej WhatsApp. Guna nak, tak, kat, je,
dah, kejap, cek, kalau bila natural. Elak ayat skema, bahasa iklan dan susunan
ayat terjemahan. “Bagi memudahkan urusan” jadi “Biar senang sikit”; “Pastikan
ukuran bersesuaian” jadi “Cek saiz dulu”. Ini contoh rentak, bukan template.
Kalau ayat masih kedengaran macam karangan, tulis semula sebelum publish.
Jangan reka pengalaman sendiri atau dakwaan produk."""

# Target recognisable phrases. Ordinary words like "boleh" or "terima kasih"
# can occur in a perfectly conversational sentence and need no replacement.
_FORMAL = re.compile(
    r"\b(?:anda|adakah|apakah|bagaimanakah|bolehkah|perlukah|hendaklah|"
    r"sekiranya|sehubungan (?:dengan )?itu|oleh yang demikian|oleh hal yang demikian|"
    r"di samping itu|oleh itu|kesimpulannya|justeru|ianya|merupakan|mempesonakan|menyerlahkan|menzahirkan|"
    r"telus pandang|penggunaan harian|amat sesuai|para pengguna|dapatkan di sini|"
    r"bagi memudahkan|untuk memudahkan urusan|bersesuaian|sewajarnya|sebaik-baiknya|"
    r"saudara datang (?:makan|berkunjung)|produk ini (?:sangat|amat|merupakan)|"
    r"dapatkan produk ini|memenuhi keperluan|meningkatkan keselesaan|"
    r"mengoptimumkan|memanfaatkan sepenuhnya|sebagai alternatif|berkunjung|"
    r"untuk makluman|dimaklumkan bahawa|sukacita dimaklumkan|sila nyatakan|"
    r"semoga bermanfaat|terima kasih atas (?:maklum balas|pertanyaan)|"
    r"kami menghargai (?:maklum balas|sokongan))\b",
    re.IGNORECASE,
)


def casual_style_issue(text):
    match = _FORMAL.search(" ".join(text.split()))
    if match:
        return f"Bahasa terlalu formal pada frasa “{match[0]}”. Cuba cakap macam tengah borak dengan kawan."
    return None


def affiliate_copy_issue(text, *, limit=140):
    """Keep reviewed problem/solution copy short and conversational."""
    if not isinstance(text, str) or not text.strip():
        return "Teks masalah atau solusi kosong."
    if len(text) > limit or len(text.replace("\n\n", "\n").splitlines()) > 2:
        return f"Ayat terlalu panjang; maksimum {limit} aksara dan dua baris."
    if re.search(
        r"https?://|\b(?:affiliate|komis(?:en|ion)|komesyen|commission|iklan|sponsored)\b",
        text,
        re.I,
    ):
        return "Page masalah dan solusi mesti teks ringkas tanpa link atau label promosi."
    return casual_style_issue(text)
