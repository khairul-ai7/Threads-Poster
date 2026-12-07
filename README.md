# Threads AI Autopilot — V1 Test

Versi ini dibekukan untuk ujian beberapa hari pada akaun Threads **qalesyanawra**.

## Mod ujian (selamat)

- Auto-publish post: **OFF**
- Komen pada post awam: **OFF**
- Balasan automatik pada komen sendiri: **OFF**
- DRY_RUN: **ON** untuk semua langkah berkaitan interaksi.
- Sasaran preview: 1 affiliate + 1 komuniti bagi setiap sesi autopilot.
- Autopilot dijadualkan dua kali sehari: 8:00 pagi dan 8:00 malam waktu Malaysia.
- Learning mengumpul post awam setiap 4 jam.
- Dua modul learning berkongsi had maksimum **1 panggilan Gemini sehari**. Jika tiada sampel baharu, tiada panggilan learning dibuat.
- Carian affiliate komuniti dibuat maksimum setiap 12 jam. Post akaun sendiri ditapis keluar daripada sampel komuniti.

> Penting: had satu panggilan Gemini sehari hanya untuk analisis learning. Penjanaan preview dan cadangan engagement/reply dalam Autopilot boleh menggunakan panggilan Gemini tambahan.

## Apa yang V1 buat

1. Menjana preview kandungan affiliate dan komuniti daripada data produk serta memori sedia ada.
2. Mengumpul post awam Threads melalui carian keyword rasmi.
3. Menyimpan sampel baharu dan mengelakkan analisis semula ID yang telah diproses.
4. Menganalisis corak kandungan dan affiliate secara berkumpulan dengan had kredit.
5. Menyediakan cadangan engagement dan balasan untuk semakan manusia.
6. Mengumpul metrik post sendiri apabila permission Threads membenarkannya.
7. Menyimpan state ke GitHub supaya data berterusan antara runner.

Carian komuniti mungkin menghasilkan sifar sampel. Itu bukan bukti tiada komuniti; ia bermaksud endpoint carian dan keyword semasa tidak memulangkan hasil yang layak.

## Cara uji

Biarkan workflow berjalan selama 3–5 hari tanpa mengubah kod atau mengaktifkan fungsi live. Semak:

- GitHub Actions: kedua-dua workflow selesai dengan status **success**.
- `learning_state.json`: sesi dan sampel pembelajaran bertambah.
- `affiliate_learning_state.json`: hanya creator luar akaun sendiri dimasukkan.
- `learning_budget.json`: tidak lebih daripada satu rekod panggilan learning bagi setiap tarikh Malaysia.
- `post_state.json`: preview direkodkan; bilangan published kekal sifar.
- `analytics_history.json`: laporan prestasi bertambah apabila data tersedia.

Jika sesuatu workflow gagal, simpan pautan run dan log penuh untuk diagnosis. Jangan hidupkan auto-post, komen atau balasan semasa tempoh ujian.

## GitHub Secrets

Simpan token dan API key dalam GitHub Actions Secrets sahaja:

- `THREADS_TOKEN`
- `THREADS_USER_ID`
- `GEMINI_API_KEY`

Jangan masukkan token atau API key ke dalam fail kod.

## Nota teknikal

- Menggunakan Python standard library dan Threads Graph API rasmi.
- Jadual GitHub Actions menggunakan UTC; jadual V1 ditetapkan supaya bersamaan waktu Malaysia.
- Kedua-dua workflow berkongsi concurrency group untuk mengelakkan penulisan state serentak.
- State Learning dan state Autopilot mempunyai fail milikan berasingan untuk mengurangkan konflik Git.
- Tiada jaminan bahawa scheduled workflow bermula tepat pada minit yang ditetapkan; GitHub Actions boleh mengalami kelewatan.
