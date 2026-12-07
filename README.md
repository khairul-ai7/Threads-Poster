# Threads AI Autopilot — V1 Live Test

Versi ujian V1 untuk akaun Threads **qalesyanawra**.

## Mod ujian LIVE

Semua fungsi utama diaktifkan. Kandungan dan interaksi boleh diterbitkan secara awam pada akaun Threads.

- Auto-publish post affiliate dan komuniti: **ON**
- Auto-comment pada post awam: **ON**
- Auto-reply pada komen di post sendiri: **ON**
- DRY_RUN: **OFF**
- Autopilot dijadualkan dua kali sehari: 8:00 pagi dan 8:00 malam waktu Malaysia.
- Had penerbitan: sasaran 1 affiliate + 1 komuniti bagi setiap sesi.
- Komen awam: maksimum 1 setiap sesi, 5 sehari.
- Balasan pada komen post sendiri: maksimum 2 setiap sesi.
- Learning mengumpul post awam setiap 4 jam.
- Dua modul learning berkongsi had maksimum **1 panggilan Gemini sehari**.
- Carian affiliate komuniti dibuat maksimum setiap 12 jam. Post akaun sendiri ditapis daripada inbox komuniti.

> PENTING: Ini mod LIVE. Post, komen dan balasan yang berjaya dihantar akan kelihatan kepada pengguna Threads lain. Semak kandungan dan akaun secara berkala sepanjang ujian.

## Apa yang V1 buat

1. Menjana dan menerbitkan kandungan affiliate/komuniti daripada data produk dan memori.
2. Mengumpul post awam Threads melalui carian keyword rasmi.
3. Mempelajari corak kandungan dan affiliate secara berkumpulan dengan had kredit.
4. Mencari post awam yang sesuai untuk interaksi dan menerbitkan komen AI mengikut had.
5. Membaca komen pada post sendiri dan menghantar balasan AI mengikut had.
6. Mengumpul metrik post sendiri apabila permission Threads membenarkannya.
7. Menyimpan state ke GitHub supaya data berterusan antara runner.

Carian komuniti mungkin menghasilkan sifar sampel. Itu bukan bukti tiada komuniti; endpoint carian dan keyword semasa mungkin tidak memulangkan hasil yang layak.

## Cara uji

Biarkan V1 berjalan selama 3–5 hari. Jangan ubah kod semasa tempoh ini supaya keputusan boleh dibandingkan.

Semak:
- GitHub Actions: workflow selesai dengan status **success**.
- post_state.json: beza bilangan published dan preview.
- engagement_state.json: status komen yang dihantar atau dilangkau.
- own_reply_state.json: balasan yang dihantar atau dilangkau.
- learning_state.json dan affiliate_learning_state.json: sesi dan sampel pembelajaran.
- learning_budget.json: maksimum satu panggilan Gemini learning bagi setiap tarikh Malaysia.
- analytics_history.json: laporan prestasi.

Jika kandungan yang diterbitkan tidak sesuai, hentikan workflow Autopilot melalui tab Actions atau matikan workflow tersebut sementara. Jangan kongsi token/API key dalam log atau mesej.

## GitHub Secrets

Simpan rahsia hanya dalam GitHub Actions Secrets:
- THREADS_TOKEN
- THREADS_USER_ID
- GEMINI_API_KEY

Jangan masukkan token atau API key ke dalam fail kod.

## Nota teknikal

- Menggunakan Python standard library dan Threads Graph API rasmi.
- Jadual GitHub Actions menggunakan UTC; jadual V1 ditetapkan pada 8 pagi dan 8 malam waktu Malaysia.
- GitHub Actions boleh memulakan scheduled run lewat ketika beban tinggi.
- Kedua-dua workflow berkongsi concurrency group untuk mengurangkan konflik penulisan state.
- Learning dan Autopilot menyimpan fail state masing-masing untuk mengurangkan konflik Git.
