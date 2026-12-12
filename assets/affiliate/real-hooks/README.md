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

## Publishing approved affiliate hooks

The posting script prefers eligible products with an approved image. `approved.json` records visually reviewed hook files with dimensions and SHA-256. Keep draft archives outside this folder. Only matching files under 100 KB may be attached; otherwise affiliate posts remain text-only. Community posts and replies remain text-only. Image publishing checks the live account is qalesyanawra. Existing sales, cooldown and posting controls are unchanged.

## Format wajib Qalesya — 3 page bersambung

1. Page 1: hook masalah pendek dan satu JPEG yang diluluskan.
2. Page 2: reply kepada Page 1, punca dan penyelesaian; teks sahaja.
3. Page 3: reply kepada Page 2, pautan Shopee sebenar dan pendedahan affiliate.

`approved.json` mesti mengandungi hash, dimensi, hook dan solution yang sepadan dengan foto. Gambar draf tidak layak. Produk tanpa gambar/teks sah atau yang telah digunakan baru-baru ini dilangkau, tanpa fallback affiliate teks. Penjanaan gambar tidak dipanggil. Rekod thread lama 2 page masih boleh diselesaikan. Jika status reply tidak pasti, pemulihan memeriksa reply sendiri dan berhenti untuk semakan jika tiada bukti penerbitan.
