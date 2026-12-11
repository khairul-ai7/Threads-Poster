# Threads AI Autopilot — V1 AI

Sistem ini mengurus kandungan Threads akaun **@qalesyanawra** menggunakan Gemini dan Threads Graph API rasmi. Fokus semasa ialah views, perbualan dan pertumbuhan follower melalui kandungan biasa serta affiliate — **bukan isu semasa**.

## Sasaran kandungan

- Sehingga **10 post affiliate sehari**. Sebelum menulis Page 1, Gemini menjalankan kajian produk melalui Google Search dan membawa URL sumber ke nota dalaman. Caption Page 1 satu baris, maksimum 130 aksara (sasaran 45–95), ringkas dan santai dalam BM Malaysia/rojak biasa; perkataan formal atau janggal akan ditolak. Page 2 ialah reply yang teksnya mengandungi URL produk sahaja, tanpa ayat tambahan atau panggilan AI.
- Sehingga **10 post biasa sehari**. Caption post biasa maksimum satu baris dan 90 aksara; semua post yang diterbitkan mesti ada sekurang-kurangnya satu emoji relevan (maksimum dua). Topik meliputi kehidupan harian, kerja, keluarga, kewangan harian, gajet, membeli-belah dan perbualan affiliate.
- Post diterbitkan maksimum satu setiap 45 minit. Sasaran ialah had, bukan jaminan; kegagalan API, cooldown dan ketiadaan produk boleh mengurangkan jumlah.
- Gemini menjana caption. Draf yang gagal semakan dijana semula sehingga tiga cubaan; tiada caption template digunakan sebagai ganti.
- Jika Page 1 affiliate berjaya tetapi Page 2 gagal, state disimpan dan autopilot akan cuba menyambung thread itu dahulu sebelum membuat post baharu.
- **Had preview link:** teks reply Page 2 memang URL sahaja. Threads boleh membina preview kad secara automatik daripada URL pertama dalam post teks. Butang `X` untuk membuang kad ialah kawalan dalam composer aplikasi; Threads Graph API yang digunakan di sini tidak menyediakan parameter rasmi untuk menekan butang itu sambil mengekalkan URL boleh diklik. Sistem tidak mengubah URL atau menyembunyikannya dengan aksara pelik.
- Kajian Google Search menggunakan kuota Gemini; caj tambahan mungkin dikenakan bergantung pada pelan dan penggunaan.

## AI reply dan engagement

- Balasan AI pada komen post sendiri: maksimum 2 setiap run autopilot.
- Komen pada post awam akaun lain: maksimum 3 setiap sesi 30 minit dan maksimum 100 sehari, tertakluk kepada akses carian Meta.
- AI tidak menyalin ayat pencipta lain, tidak mereka pengalaman peribadi, testimoni, harga, stok atau fakta produk.
- Jika Gemini gagal, sistem melaporkan kegagalan; ia tidak menghantar teks siap-sedia.

## Follow Growth

- Workflow Follow-for-Follow menerbitkan satu jemputan harian yang dijana Gemini dengan topic tag Threads **Follower Threads**.
- Ia mengesan komen DONE dan menyimpan username, komen serta status untuk semakan manual.
- Komen DONE ialah dakwaan pengguna, bukan bukti bahawa mereka telah follow.
- API rasmi Threads yang digunakan projek ini tidak menyediakan endpoint follow/unfollow pengguna atau senarai follower individu untuk pengesahan follow-back. Follow sebenar dan pengesahan follow-back kekal manual. Sistem tidak menggunakan scraping atau automasi pelayar untuk memintas had tersebut.

## Pembelajaran daripada post awam

Pembelajaran umum dan pembelajaran affiliate menggunakan carian keyword Threads yang disasarkan kepada Malaysia (contohnya Malaysia, Penang, Kuala Lumpur, Johor Bahru, kerja/gaji Malaysia dan shopping Malaysia). Endpoint rasmi Trending Topics dalam client lama hanya digunakan untuk US/JP, jadi ia telah dikeluarkan dan tidak lagi dipersembahkan sebagai trend Malaysia. Carian keyword Malaysia masih memerlukan Meta Advanced Access `threads_keyword_search`; sehingga akses itu diluluskan, pembelajaran pencipta luar dan komen awam akan dilangkau dengan status BLOCKED.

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

- `Threads AI Control Center`: memeriksa setiap 10 minit; smart scheduler hanya membenarkan post pada jam yang disokong data engagement akaun sendiri mengikut kategori. Ketika data belum cukup, sistem menggunakan mod cold-start dan cooldown 45 minit sedia ada. Follow tracker berjalan setiap 6 jam.
- `Threads External Access Operations`: workflow berasingan; komen awam dijadualkan pada minit 17 dan 47 setiap jam, manakala pembelajaran umum/affiliate pada minit 29 setiap 4 jam selepas Meta Advanced Access disahkan dan variable diaktifkan. Status BLOCKED dipaparkan dengan jelas apabila permission belum tersedia.
- `Threads Master Control`: satu butang manual untuk menjalankan workflow teras penuh (termasuk AI Company meeting empat pekerja) kemudian workflow external. Boleh matikan mana-mana bahagian melalui input workflow.
- AI Company kekal dengan CEO, Manager, Content dan Growth. Active charter serta tiga keputusan/pengajaran terkini dibaca sebagai konteks bersama untuk post dan reply; data sejarah lama tidak ditulis semula.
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
