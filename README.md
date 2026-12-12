# Threads AI Autopilot — V1 AI

Sistem ini mengurus kandungan Threads akaun **@qalesyanawra** menggunakan Gemini dan Threads Graph API rasmi. Fokus semasa ialah views, perbualan dan pertumbuhan follower melalui kandungan biasa serta affiliate — **bukan isu semasa**.

## Format dan waktu post

Akaun ini menggunakan **GitHub Actions + Threads Graph API**, tanpa Zernio. Muzik tidak dijana atau ditambah oleh workflow.

- **Page 1:** cerita satu masalah harian dalam ayat santai + gambar yang sudah diluluskan; satu baris, maksimum 130 aksara.
- **Page 2:** satu solusi yang berkaitan dengan barang; dua ayat pendek dengan baris kosong di tengah, maksimum 140 aksara. Tiada dakwaan pengalaman guna, harga atau diskaun rekaan.
- **Page 3:** pilih soalan daripada `closings` mengikut situasi gambar dan tip produk yang sama. Letak satu baris kosong sebelum URL Shopee.
- Ayat masalah dan solusi datang daripada `assets/affiliate/real-hooks/approved.json`, dipadankan dengan gambar serta disemak sebelum post.
- **Affiliate hanya 07:00 hingga sebelum 00:00 waktu Malaysia (`Asia/Kuala_Lumpur`).** Semakan waktu terpakai kepada run berjadual, run manual, page sambungan dan cubaan semula rangkaian. Semakan dibuat sebelum permintaan penerbitan dihantar; masa paparan akhir masih bergantung pada Meta.
- Jika tengah malam tiba sebelum thread lengkap, page yang belum dihantar menunggu slot selepas 07:00. Respons penerbitan yang tidak pasti disemak terlebih dahulu supaya reply tidak digandakan.
- Had semasa kekal **10 thread produk + 10 post biasa sehari**, dengan jarak minimum **45 minit** antara post. Had ini bukan jaminan output. Produk mesti mempunyai gambar dan teks yang lulus semakan.
- Post biasa dan balasan komen tidak terikat pada had waktu affiliate. Post biasa maksimum dua baris / 140 aksara, dengan satu idea dan gaya BM sembang.
- Pemilihan waktu daripada analytics tidak boleh mengatasi waktu affiliate yang ditetapkan pemilik. Jika sampel tidak cukup, sistem mengekalkan giliran sedia ada.
- Kegagalan caption produk memberi giliran seterusnya kepada post biasa jika kuotanya masih ada. Thread tertangguh disambung sebelum thread produk baharu.

`music_drafts.py` dan rekod muzik lama kekal sebagai utiliti pilihan; tiada workflow aktif atau panel dashboard yang menggunakannya.

## AI reply dan engagement

- Balasan AI pada komen post sendiri: maksimum 2 setiap sesi semakan; pengesanan komen tidak dihadkan kepada dua. Komen tertunggak disimpan dalam queue.
- Komen pada post awam akaun lain: maksimum 3 setiap sesi 30 minit dan maksimum 100 sehari, tertakluk kepada akses carian Meta.
- AI tidak menyalin ayat pencipta lain, tidak mereka pengalaman peribadi, testimoni, harga, stok atau fakta produk.
- Jika Gemini gagal, sistem melaporkan kegagalan; ia tidak menghantar teks siap-sedia.

## Follow Growth

- Workflow Follow-for-Follow menerbitkan satu jemputan harian yang dijana Gemini dengan topic tag Threads **Follower Threads**.
- Ia mengesan komen DONE dan menyimpan username, komen serta status untuk semakan manual.
- Komen DONE ialah dakwaan pengguna, bukan bukti bahawa mereka telah follow.
- API rasmi Threads yang digunakan projek ini tidak menyediakan endpoint follow/unfollow pengguna atau senarai follower individu untuk pengesahan follow-back. Follow sebenar dan pengesahan follow-back kekal manual. Sistem tidak menggunakan scraping atau automasi pelayar untuk memintas had tersebut.

## Pembelajaran daripada post awam

Pembelajaran umum dan pembelajaran affiliate menggunakan carian keyword Threads. Log terkini menunjukkan API hanya memulangkan post akaun sendiri. Oleh itu, pembelajaran pencipta luar dan komen awam belum boleh berjalan sehingga Meta meluluskan permission yang diperlukan.

- Fungsi ini diasingkan dalam workflow `03 Qalesya - Belajar dan Komen Awam`; ia tidak menghalang autopilot utama.
- Jika `THREADS_EXTERNAL_SEARCH_ENABLED` belum `true`, workflow luaran akan melangkau operasi dengan amaran dan tanpa membuat carian atau komen.
- Selepas Meta memberi Advanced Access dan token telah di-authorize semula, tetapkan repository variable `THREADS_EXTERNAL_SEARCH_ENABLED=true`.
- Selepas carian diaktifkan, draf komen disediakan secara lalai. Untuk penerbitan komen, tetapkan juga `THREADS_PUBLIC_COMMENTS_ENABLED=true`. Sesi komen dijadualkan setiap 30 minit; pembelajaran umum dan affiliate dijalankan setiap 4 jam. Manual dispatch masih tersedia.
- Jika API masih tidak memulangkan pencipta luar selepas akses diaktifkan, skrip akan menandakan kegagalan dan tidak menganggap carian sendiri sebagai pembelajaran awam.

Rujuk [META_ACCESS_REQUIREMENTS.md](META_ACCESS_REQUIREMENTS.md).

## Supabase dashboard

Snapshot `account_insights` menyimpan sehingga 90 tarikh Malaysia. Followers ialah bacaan semasa. Klik pautan Shopee dilaporkan mengikut URL untuk hari Malaysia sebelumnya yang sudah lengkap. Run berulang mengemas kini tarikh yang sama. Metrik yang belum tersedia dibiarkan kosong.

Projek Supabase: `Dashboard threads Monitor` (`clrsvlhuaduwelcpsxak`). Penyegerakan menggunakan jadual sedia ada `public.live_snapshots` melalui atomic merge RPC dan mengekalkan data dashboard yang tidak dimiliki workflow.

Untuk mengaktifkan write-side sync daripada GitHub Actions, tambah GitHub Actions Secret `SUPABASE_SERVICE_ROLE_KEY`. Ambil service-role key daripada Supabase Dashboard → Project Settings → API Keys. **Jangan gunakan publishable/anon key untuk operasi write dan jangan dedahkan service-role key dalam kod atau frontend.** `SUPABASE_URL` menggunakan default projek ini. Untuk override, tambah repository variable `SUPABASE_URL` dalam format URL root penuh `https://<project-ref>.supabase.co`; slash di hujung diterima. Jika service-role secret belum ada, workflow kekal menggunakan state JSON GitHub dan melaporkan sync dilangkau.

Nota: row `live_snapshots` sedia ada mempunyai polisi baca awam. Jangan simpan token, API key atau maklumat sulit dalam snapshot.

## GitHub Actions

| Label dalam Actions | Kegunaan |
|---|---|
| **01 Qalesya - Kawalan Manual** | `all` untuk operasi teras; `own_replies` untuk komen sendiri sahaja; pembelajaran awam dan mesyuarat boleh dipilih. |
| **02 Qalesya - Post dan Balasan** | Post mengikut giliran, balas komen, prestasi, rekod follower dan mesyuarat AI. |
| **03 Qalesya - Belajar dan Komen Awam** | Carian topik Malaysia, pembelajaran dan komen pada post luar selepas akses Meta tersedia. |
| **04 Qalesya - Semakan Kod** | Format Ruff, lint, sintaks Python/shell dan ujian regresi pada push/PR. |
| **05 Qalesya - Semakan Kunci Gemini** | Diagnosis kunci secara manual tanpa mencetak rahsia. |

Nama fail workflow dikekalkan supaya pautan dan panggilan workflow sedia ada terus berfungsi.

Jadual GitHub menggunakan UTC:

- `7,37 0-15,23 * * *`: slot 07:07–23:37 MYT untuk affiliate atau post biasa, mengikut giliran, cooldown dan kuota.
- `7,37 16-22 * * *`: slot 00:07–06:37 MYT untuk post biasa sahaja. Kod tetap menyemak waktu sebenar jika GitHub lambat memulakan run.
- `22,52 * * * *`: semakan komen tambahan; bersama slot di atas, sasaran semakan setiap 15 minit.
- `23 */6 * * *`: semakan jemputan follower.
- Workflow awam: komen pada minit 17/47, pembelajaran pada minit 29 setiap empat jam; hanya jika akses diaktifkan.

Workflow utama dan luaran berkongsi concurrency supaya state tidak ditulis serentak. Kedua-duanya mengambil `main` terkini selepas mendapat giliran. GitHub boleh melambatkan cron atau menggantikan run pending; sela masa ialah sasaran. Semakan komen meliputi 30 post terkini dan sehingga 10 halaman replies setiap post.

`.github/scripts/save-state.sh` menyimpan state dengan commit/rebase/push biasa, kemudian menyegerakkan state ke Supabase jika key tersedia. Tiada force-push.

### Semakan kod tempatan

```bash
python -m pip install -r requirements-dev.txt
python -m ruff check .
python -m ruff format --check .
bash .github/scripts/check.sh
```

Runtime utama menggunakan standard library. Pillow digunakan oleh utiliti imej dan dipasang bersama dependency pembangunan supaya ujian imej turut dijalankan dalam CI.

## GitHub Actions Secrets

- `THREADS_TOKEN`
- `THREADS_USER_ID`
- `GEMINI_API_KEY`
- `SUPABASE_SERVICE_ROLE_KEY` (diperlukan untuk sync Supabase; pilihan selagi state masih dipersistkan di GitHub)

Jangan tampal secrets ke dalam kod, issue, log atau chat.

## Batas yang memerlukan tindakan luar kod

1. Meta mesti memberi Advanced Access `threads_keyword_search` sebelum carian post luar, pembelajaran luar dan komen awam boleh digunakan.
2. API Threads tidak memberi fungsi follow pengguna lain atau mengesahkan hubungan follower individu. Follow-back mesti dibuat dan disemak secara manual.
3. GitHub Secret `SUPABASE_SERVICE_ROLE_KEY` perlu dimasukkan oleh pemilik repo melalui GitHub Settings; integrasi kod tidak boleh menetapkan secret itu bagi pihak pengguna.

Semak fail state sistem dan ID post/reply; status workflow `success` sahaja bukan bukti semua fungsi berjaya digunakan.
