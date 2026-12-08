# Threads AI Autopilot — V1 Extreme Affiliate Test

Versi ujian intensif untuk akaun Threads **qalesyanawra**.

## Mod operasi tanpa Advanced Access Threads

Jika Meta belum meluluskan `threads_keyword_search`, API rasmi mungkin hanya memulangkan post akaun sendiri. Sistem tidak menggunakan scraping atau kaedah pintasan untuk mendapatkan post creator luar.

- Autopost affiliate dan komuniti terus menggunakan API rasmi, Gemini dan produk yang layak.
- Post biasa/organik boleh menggunakan corak daripada insight terukur akaun sendiri melalui `own_threads_insights`. Jika data itu belum mencukupi, kategori organik ditangguhkan dan tidak direka sebagai kejayaan.
- Pembelajaran creator luar dan komen pada post awam hanya aktif apabila carian awam benar-benar memulangkan post luar.
- Dashboard perlu membezakan `own_posts_only`, `no_external_results` dan `public_results_available`; keputusan kosong bukan bukti bahawa komen berjaya.
- Standard Access masih terhad kepada pengguna yang mempunyai role pada aplikasi. Advanced Access dan kelulusan Meta diperlukan untuk fungsi carian awam bagi pengguna umum.

## Mod ujian LIVE

Semua fungsi utama diaktifkan. Kandungan dan interaksi boleh diterbitkan secara awam pada akaun Threads.

- Auto-publish post affiliate dan komuniti: **ON**
- Auto-comment pada post awam: **ON**
- Auto-reply pada komen di post sendiri: **ON**
- DRY_RUN: **OFF**
- Autopilot dijadualkan setiap 30 minit dari **7:00 pagi hingga 12:00 tengah malam waktu Malaysia** (36 slot sehari; maksimum 25 post mengikut sasaran kategori).
- Had harian: sasaran **10 post affiliate + 5 post komuniti + 10 post biasa/organic** (25 post keseluruhan). Post organic hanya diterbitkan jika sesi pembelajaran `public_threads` daripada post creator lain tersedia; jika tiada sampel, post organic dihentikan (fail closed).
- Komen awam: semakan sehingga 100 post unik sehari dan simpan rekod/cadangan mengikut bajet Gemini; komen sebenar dihadkan kepada maksimum 1 setiap sesi dan 5 sehari. 100 ialah had semakan post, bukan 100 komen yang diterbitkan. Workflow berjalan setiap 30 minit.
- Balasan pada komen post sendiri: workflow berasingan setiap 15 minit dari 7:00 pagi hingga 12:00 tengah malam; maksimum 2 setiap sesi dan 15 sehari.
- Modul Gemini Continuous Learning dijadualkan setiap 30 minit sepanjang 24 jam (48 kitaran sehari; tidak terikat pada waktu post/komen, tertakluk kepada had GitHub Actions dan ketersediaan data).
- Pembelajaran umum: maksimum **6 panggilan Gemini sehari**.
- Pembelajaran affiliate: maksimum **6 panggilan Gemini sehari**.
- Learning tetap mengumpul sampel setiap 30 minit sepanjang 24 jam; Gemini menganalisis sampel secara berkumpulan sehingga 6 kali bagi setiap modul sehari.
- Had global Gemini: **48 panggilan sehari** untuk semua modul (post, balasan dan pembelajaran). Had dikongsi dan dikira mengikut tarikh Malaysia.
- Carian affiliate dilakukan dengan sela minimum 2 jam. Pembelajaran umum turut menyasarkan teknologi AI, bisnes, pemasaran digital, teknologi, content creator dan pengetahuan umum melalui sampel Threads awam yang dapat dicapai. Post akaun sendiri ditapis daripada inbox creator luar.

> PENTING: Run berjadual ialah LIVE. Manual run GitHub Actions kini PREVIEW secara lalai supaya ujian tidak menghantar post, komen atau balasan tanpa sengaja. Untuk manual run yang benar-benar mahu diterbitkan, aktifkan input live yang berkaitan secara jelas. Post, komen dan balasan LIVE akan kelihatan kepada pengguna Threads lain.

## Apa yang V1 buat

1. Menjana dan menerbitkan kandungan affiliate, komuniti dan organic; post organic menggunakan corak/pengetahuan abstrak daripada post awam creator lain, bukan salinan teks.
2. Mengumpul post awam Threads melalui carian keyword rasmi.
3. Mempelajari corak kandungan dan affiliate secara berkumpulan dengan had kredit.
4. Mencari post awam yang sesuai untuk interaksi dan menerbitkan komen AI mengikut had.
5. Membaca komen pada post sendiri dan menghantar balasan AI mengikut had.
6. Mengumpul metrik post sendiri apabila permission Threads membenarkannya.
7. Menyimpan state ke GitHub supaya data berterusan antara runner.

Carian komuniti mungkin menghasilkan sifar sampel kerana keyword tidak sepadan atau akses carian awam belum diluluskan. Untuk membaca post creator lain melalui API rasmi, aplikasi Meta perlu mendapat Advanced Access bagi permission `threads_keyword_search`; tanpa permission yang diluluskan, carian boleh terhad kepada post akaun sendiri. Selepas kelulusan, pastikan token di-authorize semula dengan permission tersebut. Kod tidak boleh menggantikan kelulusan Meta. Jika data creator luar belum tersedia, sasaran post organic akan ditangguhkan sementara; sasaran affiliate dan komuniti tetap diteruskan.

## Cara uji

Biarkan V1 berjalan selama 3–5 hari. Jangan ubah kod semasa tempoh ini supaya keputusan boleh dibandingkan.

Semak:
- GitHub Actions: workflow selesai dengan status **success**.
- post_state.json: beza bilangan published dan preview.
- engagement_state.json: status komen yang dihantar atau dilangkau.
- own_reply_state.json: balasan yang dihantar atau dilangkau.
- learning_state.json dan affiliate_learning_state.json: sesi dan sampel pembelajaran.
- gemini_budget.json: had global maksimum 48 panggilan Gemini sehari, dikongsi oleh post, komen, balasan dan pembelajaran.
- analytics_history.json: laporan prestasi.

Jika kandungan yang diterbitkan tidak sesuai, hentikan workflow Autopilot melalui tab Actions atau matikan workflow tersebut sementara. Jangan kongsi token/API key dalam log atau mesej.

## Pemilikan fail state

- Autopilot: `post_state.json`, `memory.json`, `analytics_history.json`, `learning_state.json` (insight analitik post sendiri) dan konfigurasi dashboard.
- Public commenter: `engagement_state.json`.
- Auto-reply: `own_reply_state.json` dan `own_reply_suggestions.json`.
- Learning: `learning_state.json` (sesi pembelajaran umum), `affiliate_learning_state.json` dan `learning_budget.json`.
- `learning_state.json` dikemas kini oleh Autopilot dan Learning untuk sumber data berbeza; semua writer berjalan dalam concurrency queue yang sama.
- `gemini_budget.json` dikongsi merentas workflow di bawah concurrency queue untuk mengekalkan had global. Bajet pembelajaran dihadkan kepada 12 panggilan sehari (6 umum + 6 affiliate), meninggalkan ruang sehingga 36 panggilan untuk 15 post, sehingga 5 komen awam diterbitkan (dengan semakan sehingga 100 post awam sehari) dan sehingga 15 balasan sendiri.

## GitHub Secrets

Simpan rahsia hanya dalam GitHub Actions Secrets:
- THREADS_TOKEN
- THREADS_USER_ID
- GEMINI_API_KEY
- SUPABASE_URL
- SUPABASE_SERVICE_ROLE_KEY
- SUPABASE_PUBLISHABLE_KEY

Untuk dashboard, jalankan SQL dalam `dashboard/supabase.sql` di Supabase SQL Editor. `SUPABASE_SERVICE_ROLE_KEY` hanya digunakan oleh GitHub Actions dan tidak boleh dimasukkan ke dalam dashboard/browser. Dashboard menggunakan `SUPABASE_PUBLISHABLE_KEY`, yang memang public-facing. Jangan masukkan token/API key rahsia ke dalam fail kod.

## Nota teknikal

- Menggunakan Python standard library dan Threads Graph API rasmi.
- Jadual GitHub Actions menggunakan UTC: autopilot post setiap 30 minit, public commenter setiap 30 minit dan auto-reply komen sendiri setiap 15 minit; ketiga-tiganya hanya dari 7:00 pagi hingga 12:00 tengah malam waktu Malaysia. Continuous learning berjalan setiap 30 minit sepanjang 24 jam. Fail state mempunyai writer yang ditetapkan; `learning_state.json` dikemas kini oleh Autopilot dan Learning dalam concurrency queue yang sama supaya perubahan kedua-dua sumber tidak bertembung. Workflow turut berkongsi had Gemini global 48 panggilan sehari. GitHub masih boleh melambatkan run; slot berjadual bukan jaminan semua analisis atau interaksi berjaya.
- GitHub Actions boleh memulakan scheduled run lewat ketika beban tinggi.
- Semua workflow yang menulis state atau dashboard config berkongsi concurrency group yang sama; run beratur dan dijalankan satu demi satu untuk mengelakkan konflik fail.
- Semua writer state berkongsi concurrency queue; Autopilot menyimpan juga `learning_state.json` kerana `analytics.py` menambah insight post sendiri ke fail tersebut.
