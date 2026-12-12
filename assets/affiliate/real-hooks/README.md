# Gambar real untuk hook Qalesya

Satu Item ID, satu fail JPEG berbeza. Had keras 100,000 bait (100 KB) setiap gambar, dimensi maksimum 1080 px dan minimum 640 px pada sisi pendek. Maksimum keseluruhan 87.1 MB untuk 871 foto (tidak termasuk indeks dan sejarah Git). Indeks merangkumi 871 link dalam snapshot products.csv.
- Fail dalam indeks masih **pending**, bukan foto siap.
- Tiada SVG, tiada gambar kategori dikongsi, tiada penggunaan automatik gambar lama.
- Semakan hash piksel dan dHash menolak gambar sama atau hampir sama; semakan visual masih diperlukan.
- Foto janaan menunjukkan situasi rekaan, bukan bukti pengalaman pembeli atau foto produk rasmi.
- Pustaka ini tidak mengubah workflow Threads, tidak auto-publish dan tidak membuat apa-apa panggilan API secara lalai.

## Semak secara offline

`python affiliate_real_images.py`

## Import gambar yang sudah ada

Pasang Pillow secara manual (`python -m pip install Pillow`), kemudian letakkan gambar bernama Item ID dalam folder sumber:
`python affiliate_real_images.py --import-dir /path/to/photos`

## Penjanaan API (pilihan berbayar, hanya selepas kelulusan pemilik)

Gunakan key khas GEMINI_IMAGE_API_KEY, jangan masukkan key dalam GitHub.
Model: gemini-3.1-flash-lite-image; semak harga rasmi https://ai.google.dev/gemini-api/docs/pricing.
Contoh 10 permintaan yang diluluskan:
`python affiliate_real_images.py --generate --accept-paid-api --max-requests 10`
Had permintaan bukan had kos mutlak. Tiada cubaan semula automatik atau fallback berbayar.
Jika gambar gagal, proses berhenti dan gambar yang sudah disimpan boleh disemak semula offline.
Ulang secara manual selepas semakan, kemudian commit fail sebenar ke GitHub. Fail yang gagal had saiz atau terlalu serupa tidak disimpan. Audit tidak membuat panggilan API dan memeriksa saiz fail sebenar; gambar sedia ada tidak ditulis semula secara automatik.

## Batch untuk semua baki foto

Sediakan JSONL secara offline (tiada caj):
`python affiliate_real_images.py --export-batch /tmp/hooks-requests.jsonl`

Selepas pemilik meluluskan caj dan mempunyai API key berbayar, gunakan Gemini Batch API dengan model `gemini-3.1-flash-lite-image` untuk fail tersebut. Rujuk https://ai.google.dev/gemini-api/docs/batch-api. Simpan fail keputusan di luar Git; jangan commit respons mentah base64.

Import fail hasil batch secara offline:
`python affiliate_real_images.py --import-batch /tmp/hooks-results.jsonl`

Import hanya menyimpan JPEG yang memenuhi had dan semakan duplikasi. Jalankan audit dan semak foto sebelum commit. Tiada job dihantar secara automatik dan tiada penerbitan Threads.
