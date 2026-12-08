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
- Topik post biasa dipilih daripada tema pembelajaran post awam pencipta luar yang dianalisis dalam 7 hari terakhir; jika tiada data pembelajaran yang masih segar, penerbitan post biasa ditangguhkan dan bukannya menggunakan topik rawak.
- Jika Gemini gagal, respons kosong atau draf gagal semakan, operasi itu **gagal dengan jelas**. Tiada caption template tempatan diterbitkan.
- Kandungan awam yang dipelajari digunakan sebagai corak umum sahaja; sistem tidak menyalin ayat atau meniru identiti pencipta lain.
- AI tidak boleh mereka pengalaman, pembelian, testimoni, harga, stok atau angka.
- Persona Qalesya&Nawra mesti jujur bahawa ia AI jika ditanya.

## AI Current Issues — isu semasa Malaysia

- Sasaran lalai: sehingga **5 post isu semasa sehari**, sebagai sebahagian daripada 10 post komuniti sedia ada. Sasaran 10 affiliate + 10 komuniti tidak dinaikkan.
- Sistem membaca metadata RSS terkini daripada BERNAMA, Malay Mail Malaysia dan Malaysiakini.
- Hanya tajuk, ringkasan pendek, penerbit, tarikh dan pautan artikel digunakan. Sistem tidak menyalin atau menerbitkan semula artikel penuh.
- Berita mesti diterbitkan dalam 24 jam terakhir secara lalai. Berita lama, pautan luar domain penerbit dan item sensitif berkaitan tragedi/keganasan/jenayah akan ditapis.
- Gemini menghasilkan ulasan atau soalan perbincangan asli dalam Bahasa Melayu Malaysia, menyebut sumber berita, kekal neutral dan tidak menambah fakta yang tiada dalam metadata RSS.
- Pautan sumber dan ID post disimpan dalam `post_state.json` untuk audit dan mengelakkan artikel sama diterbitkan berulang kali.
- Jika feed tidak dapat dicapai atau tiada isu yang sesuai, sistem kembali kepada aliran post komuniti sedia ada. Ia tidak mereka berita.
- Sasaran boleh diubah melalui `TARGET_CURRENT_AFFAIRS`; umur maksimum berita melalui `CURRENT_AFFAIRS_MAX_AGE_HOURS`.

Sumber feed: BERNAMA, [Malay Mail](https://www.malaymail.com/rss) dan [Malaysiakini](https://www.malaysiakini.com/en/rss/news.rss). Semak pautan artikel asal untuk konteks penuh.

## AI Life / Cerita Kehidupan

- Post komuniti yang bukan berita semasa akan menggunakan kategori Life / Cerita Kehidupan.
- Topik meliputi kerja, keluarga, kawan, duit, komitmen, hubungan, kejiranan, rutin harian, penat, impian dan perubahan hidup bila makin dewasa.
- Sistem memilih topik daripada senarai pelbagai dan mengelakkan topik yang baru digunakan. Jika tiada berita semasa yang sesuai, slot komuniti bertukar kepada Life; sasaran asal 10 post komuniti tidak berubah.
- AI tidak boleh mereka pengalaman peribadi atau kisah benar. Ia menulis pemerhatian umum dan soalan yang mengundang perbualan.

## Gaya Bahasa Seluruh Sistem

- Semua kandungan yang dijana AI — affiliate, post biasa, Life, isu semasa, komen dan balasan — menggunakan Bahasa Melayu Malaysia harian yang natural.
- Ada rasa Utara (Penang/Kedah/Perlis) secara ringan: perkataan seperti hang, depa, mai, awat dan sat digunakan hanya bila sesuai, bukan dipaksa dalam setiap ayat.
- Elakkan Bahasa Melayu baku, gaya karangan, ayat korporat, terjemahan literal dan campuran Inggeris yang tidak perlu. Nama produk, jenama dan istilah rasmi boleh dikekalkan.
- Berita kekal neutral dan tepat; loghat hanya mengubah cara penyampaian, bukan fakta.

## Workflow

- `Threads AI Autopilot`: setiap jam, satu percubaan post, metrik, analytics dan balasan kepada komen pada post sendiri.
- `Threads AI Public Commenter`: setiap 30 minit, mencari post akaun lain dan menjana komen dengan Gemini.
- `Threads AI Learning`: setiap 4 jam, belajar daripada post awam umum dan komuniti affiliate.
- Setiap workflow menggunakan concurrency group berasingan supaya run Learning tidak dibatalkan oleh jadual Autopilot atau Public Commenter.
- Fail state dimiliki secara berasingan: Autopilot menulis `memory.json` dan `post_state.json`; Public Commenter menulis `engagement_state.json`; Learning menulis `learning_state.json`, `affiliate_learning_state.json` dan `learning_budget.json`.
- Pembelajaran dan engagement tidak lagi menulis serentak ke `memory.json`.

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

Jika akses carian awam disekat, skrip kini menamatkan langkah berkaitan dengan status gagal yang jelas selepas menyimpan diagnostik. Status `success` tetap perlu disahkan dengan ID post/komen yang diterbitkan.
