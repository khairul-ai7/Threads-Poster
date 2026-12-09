# Threads AI Autopilot — V1 AI

Sistem ini mengurus kandungan Threads akaun **@qalesyanawra** menggunakan Gemini dan Threads Graph API rasmi. Fokus semasa ialah views, perbualan dan pertumbuhan follower melalui kandungan biasa serta affiliate — **bukan isu semasa**.

## Sasaran kandungan

- Sehingga **10 post affiliate sehari**. Setiap affiliate diterbitkan sebagai thread dua bahagian: Page 1 untuk hook/cerita, Page 2 sebagai reply yang mengandungi pautan dan disclosure affiliate.
- Sehingga **10 post biasa sehari**. Topik meliputi kehidupan harian, kerja, keluarga, kewangan harian, gajet, membeli-belah dan perbualan affiliate.
- Post diterbitkan maksimum satu setiap 45 minit. Sasaran ialah had, bukan jaminan; kegagalan API, cooldown dan ketiadaan produk boleh mengurangkan jumlah.
- Gemini menjana caption. Draf yang gagal semakan dijana semula sehingga tiga cubaan; tiada caption template digunakan sebagai ganti.
- Jika Page 1 affiliate berjaya tetapi Page 2 gagal, state disimpan dan autopilot akan cuba menyambung thread itu dahulu sebelum membuat post baharu.

## AI reply dan engagement

- Balasan AI pada komen post sendiri: maksimum 2 setiap run autopilot.
- Komen pada post awam akaun lain: maksimum 3 setiap sesi 30 minit dan maksimum 100 sehari, tertakluk kepada akses carian Meta.
- AI tidak menyalin ayat pencipta lain, tidak mereka pengalaman peribadi, testimoni, harga, stok atau fakta produk.
- Jika Gemini gagal, sistem melaporkan kegagalan; ia tidak menghantar teks siap-sedia.

## Follow Growth

- Workflow Follow-for-Follow menerbitkan satu jemputan harian yang dijana Gemini.
- Ia mengesan komen DONE dan menyimpan username, komen serta status untuk semakan manual.
- Komen DONE ialah dakwaan pengguna, bukan bukti bahawa mereka telah follow.
- API rasmi Threads yang digunakan projek ini tidak menyediakan endpoint follow/unfollow pengguna atau senarai follower individu untuk pengesahan follow-back. Follow sebenar dan pengesahan follow-back kekal manual. Sistem tidak menggunakan scraping atau automasi pelayar untuk memintas had tersebut.

## Pembelajaran daripada post awam

Pembelajaran umum dan pembelajaran affiliate menggunakan carian keyword Threads. Log terkini menunjukkan API hanya memulangkan post akaun sendiri. Oleh itu, pembelajaran pencipta luar dan komen awam belum boleh berjalan sehingga Meta meluluskan permission yang diperlukan.

- Fungsi ini diasingkan dalam workflow `Threads External Access Operations`; ia tidak menghalang autopilot utama.
- Jika `THREADS_EXTERNAL_SEARCH_ENABLED` belum `true`, workflow luaran akan melangkau operasi dengan amaran dan tanpa membuat carian atau komen.
- Selepas Meta memberi Advanced Access dan token telah di-authorize semula, tetapkan repository variable `THREADS_EXTERNAL_SEARCH_ENABLED=true`.
- Selepas diaktifkan, komen awam dijadualkan setiap 30 minit; pembelajaran umum dan affiliate dijalankan setiap 4 jam. Manual dispatch masih tersedia.
- Jika API masih tidak memulangkan pencipta luar selepas akses diaktifkan, skrip akan menandakan kegagalan dan tidak menganggap carian sendiri sebagai pembelajaran awam.

Rujuk [META_ACCESS_REQUIREMENTS.md](META_ACCESS_REQUIREMENTS.md).

## Supabase dashboard

Projek Supabase: `Dashboard threads Monitor` (`clrsvlhuaduwelcpsxak`). Penyegerakan menggunakan jadual sedia ada `public.live_snapshots` melalui atomic merge RPC dan mengekalkan data dashboard yang tidak dimiliki workflow.

Untuk mengaktifkan write-side sync daripada GitHub Actions, tambah GitHub Actions Secret `SUPABASE_SERVICE_ROLE_KEY`. Ambil service-role key daripada Supabase Dashboard → Project Settings → API Keys. **Jangan gunakan publishable/anon key untuk operasi write dan jangan dedahkan service-role key dalam kod atau frontend.** `SUPABASE_URL` menggunakan default projek ini. Untuk override, tambah repository variable `SUPABASE_URL` dalam format URL root penuh `https://<project-ref>.supabase.co`; slash di hujung diterima. Jika service-role secret belum ada, workflow kekal menggunakan state JSON GitHub dan melaporkan sync dilangkau.

Nota: row `live_snapshots` sedia ada mempunyai polisi baca awam. Jangan simpan token, API key atau maklumat sulit dalam snapshot.

## GitHub Actions

- `Threads AI Control Center`: cron disemak setiap 30 minit; autopilot mencuba satu post setiap jam, membalas komen pada post sendiri, mengumpul insights, menjana analytics dan menyimpan state. Follow tracker berjalan setiap 6 jam.
- `Threads External Access Operations`: workflow berasingan; komen awam setiap 30 minit dan pembelajaran umum/affiliate setiap 4 jam selepas Meta Advanced Access disahkan dan variable diaktifkan.
- `Python Checks`: syntax checks, shell syntax dan regression tests pada push/PR.
- `Python Checks`: syntax checks, shell syntax dan regression tests pada push/PR.

Workflow utama dan luaran menggunakan kumpulan concurrency yang sama supaya tidak menulis state pada masa serentak. `.github/scripts/save-state.sh` melakukan commit/rebase/push tanpa force-push dan kemudian menyegerakkan state milik workflow itu ke snapshot Supabase jika key tersedia.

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
