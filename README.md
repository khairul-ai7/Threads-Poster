# Threads AI Autopilot — V1 AI

Versi V1 AI yang dikekalkan sebelum perubahan V2. Sistem menggunakan Gemini untuk menulis post, menganalisis sampel awam dan menggubal balasan yang kontekstual. Ia tidak menggunakan teks post atau komen siap-sedia sebagai pengganti apabila AI gagal.

## Sasaran harian

- **10 post affiliate** — dijana Gemini berdasarkan produk yang layak dalam `products.csv`.
- **10 post biasa** — dijana Gemini dengan input corak pembelajaran awam dan prestasi akaun sendiri.
- **Sehingga 100 komen AI** pada post awam akaun lain — maksimum 3 setiap sesi 30 minit, maksimum 1 komen kepada setiap pencipta sehari, dan sekurang-kurangnya 60 saat antara komen yang dihantar.
- Balasan AI kepada komen pada post sendiri: maksimum 2 setiap sesi autopilot.
- Post diterbitkan maksimum satu setiap 45 minit; sasaran 20 post memerlukan run berjadual yang berjaya.

Angka ini ialah had sasaran, bukan jaminan. Post dan komen hanya dikira selepas Threads mengesahkan ID penerbitan. Jika tiada sampel awam yang sesuai, sistem tidak mereka interaksi.

## AI sebenar, bukan teks template

- Model lalai: `gemini-3.5-flash-lite`.
- Gemini menjana setiap caption affiliate, post biasa dan komen.
- Jika Gemini gagal, respons kosong atau draf gagal semakan, operasi itu **gagal dengan jelas**. Tiada caption template tempatan diterbitkan.
- Kandungan awam yang dipelajari digunakan sebagai corak umum sahaja; sistem tidak menyalin ayat atau meniru identiti pencipta lain.
- AI tidak boleh mereka pengalaman, pembelian, testimoni, harga, stok atau angka.
- Persona Qalesya&Nawra mesti jujur bahawa ia AI jika ditanya.

## Workflow

- `Threads AI Autopilot`: setiap jam, satu percubaan post, metrik, analytics dan balasan kepada komen pada post sendiri.
- `Threads AI Public Commenter`: setiap 30 minit, mencari post akaun lain dan menjana komen dengan Gemini.
- `Threads AI Learning`: setiap 4 jam, belajar daripada post awam umum dan komuniti affiliate.
- Ketiga-tiga workflow berkongsi concurrency group untuk mengelakkan penulisan state serentak.

## Keperluan Meta yang penting

Carian post akaun lain bergantung pada permission **`threads_keyword_search` Advanced Access**. Tanpa akses itu, Meta boleh memulangkan post akaun sendiri sahaja. Dalam keadaan tersebut:

- Sistem akan menapis post sendiri.
- Pembelajaran awam dan komen pada post orang lain tidak akan berjalan.
- Log akan menyatakan `ACCESS BLOCKED`; sistem tidak akan menganggap sifar hasil sebagai komen berjaya.
- Selepas Advanced Access diluluskan, sahkan semula/reauthorize token supaya permission itu wujud pada token semasa.

Kod tidak boleh memberikan kelulusan Meta atau memintas permission API.

## GitHub Actions Secrets

Simpan hanya dalam GitHub Actions Secrets:

- `THREADS_TOKEN`
- `THREADS_USER_ID`
- `GEMINI_API_KEY`

Autopilot mengesahkan username dan ID akaun sebelum menerbitkan post. Jangan tampal token atau API key dalam kod, isu GitHub atau log.

## Semakan operasi

Periksa:
- `post_state.json`: kiraan affiliate/community yang benar-benar diterbitkan.
- `engagement_state.json`: post awam yang ditemui, komen AI dan status penerbitan.
- `learning_state.json` dan `affiliate_learning_state.json`: sampel luar dan analisis Gemini.
- `memory.json`: sejarah post, komen, topik dan prestasi.
- `analytics_history.json`: metrik serta laporan akaun sendiri.

Status GitHub Actions `success` hanya bermaksud job tamat tanpa ralat yang tidak dikendalikan. Sahkan juga log bahawa Gemini menjana kandungan dan Threads memulangkan ID post/komen.
