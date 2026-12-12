# Threads AI Autopilot — V1 AI

Sistem ini mengurus kandungan Threads akaun **@qalesyanawra** menggunakan Gemini dan Threads Graph API rasmi. Fokus semasa ialah views, perbualan dan pertumbuhan follower melalui kandungan biasa serta affiliate — **bukan isu semasa**.

## Sasaran kandungan

- **Teks sahaja:** semua penerbitan automatik (affiliate, komuniti dan balasan) menggunakan teks. Tiada upload gambar, video atau carousel. Link affiliate kekal dibenarkan; Threads mungkin memaparkan preview link secara automatik. Draf cadangan muzik kekal untuk langkah manual dalam app.

- Sehingga **10 post affiliate sehari**. Sebelum menulis Page 1, Gemini menjalankan kajian produk melalui Google Search dan membawa URL sumber ke nota dalaman. Caption Page 1 satu baris, maksimum 130 aksara (sasaran 45–95), ringkas dan santai dalam BM Malaysia/rojak biasa; perkataan formal atau janggal akan ditolak. Format baharu: Page 1 ialah hook masalah harian; Page 2 ialah reply punca dan cara praktikal menyelesaikannya; Page 3 ialah reply kepada Page 2 dengan pendedahan ringkas manfaat pembelian, teks `Cuba dapatkan disini..` dan URL produk sebenar. Semua draf disediakan sebelum Page 1 diterbitkan. Cadangan gambar disimpan secara dalaman (foto sendiri atau listing dengan izin); tiada muat naik gambar automatik.
- Sehingga **10 post biasa sehari**. Caption post biasa maksimum dua baris pendek dan 140 aksara. Topik meliputi kehidupan harian, kerja, keluarga, kewangan harian, gajet, membeli-belah dan perbualan affiliate.
- Post diterbitkan maksimum satu setiap 45 minit. Sasaran ialah had, bukan jaminan; kegagalan API, cooldown dan ketiadaan produk boleh mengurangkan jumlah.
- Gemini menjana caption. Draf yang gagal semakan dijana semula sehingga tiga cubaan; setiap cubaan semula menerima draf terakhir dan sebab ia ditolak.
- Jika ketiga-tiga draf affiliate gagal semakan, autopilot memberi satu giliran kepada post komuniti pada slot seterusnya yang layak jika kuota komuniti masih ada.
- Jika Page 1 affiliate berjaya tetapi Page 2 atau Page 3 gagal, state disimpan dan autopilot akan cuba menyambung thread itu dahulu sebelum membuat post baharu.
- **Had preview link:** Page 3 mengandungi CTA dan URL; rekod lama dua page kekal serasi. Threads boleh membina preview kad secara automatik daripada URL pertama dalam post teks. Butang `X` untuk membuang kad ialah kawalan dalam composer aplikasi; Threads Graph API yang digunakan di sini tidak menyediakan parameter rasmi untuk menekan butang itu sambil mengekalkan URL boleh diklik. Sistem tidak mengubah URL atau menyembunyikannya dengan aksara pelik.
- Kajian Google Search menggunakan kuota Gemini; caj tambahan mungkin dikenakan bergantung pada pelan dan penggunaan.

## Draf muzik untuk post biasa

Pada setiap hari waktu Malaysia, autopilot boleh menyediakan satu draf dalam **Dashboard → Overview → Draf muzik hari ini**. Gemini memilih daripada 50 lagu teratas carta harian Spotify Malaysia di Kworb. Senarai pendek mengutamakan kedudukan dan pergerakan carta serta mengecualikan lagu yang dipilih dalam tujuh hari lepas. Jika carian kata kunci Threads tersedia, Gemini turut menerima topik tempatan yang disebut dalam sekurang-kurangnya dua post. Sistem menerima carta dan topik berumur sehingga tiga hari. Jika carta atau Gemini gagal, sistem cuba semula selepas empat jam.

Buka draf di Threads, pilih pelekat muzik, cari tajuk dan artis yang tertera, kemudian terbitkan. Kekalkan caption supaya sistem boleh memadankannya dengan satu post sendiri dalam tempoh tiga hari. Draf boleh disalin jika pautan membuka pelayar. Ketersediaan lagu bergantung pada katalog dalam app.

Sistem menyimpan bacaan views pertama yang diterima semasa umur post 24–30 jam. Perbandingan menggunakan median sekurang-kurangnya tiga post komuniti autopilot dalam 28 hari sebelumnya, pada waktu terbit dalam lingkungan dua jam. Gemini menerima keputusan tersebut untuk pemilihan seterusnya. Padanan mengesahkan caption sahaja. Data ini tidak mengesahkan pelekat audio atau membuktikan punca perubahan views.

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

- Fungsi ini diasingkan dalam workflow `Threads External Access Operations`; ia tidak menghalang autopilot utama.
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

Gunakan **Threads Master Control** untuk operasi manual: `all` untuk operasi teras atau `own_replies` untuk semak dan balas komen sahaja tanpa menerbitkan post baharu. Gunakan **Gemini API Key Diagnostics** untuk menyemak kunci. Ujian tempatan dan CI menggunakan `bash .github/scripts/check.sh`.

- `Threads AI Control Center`: autopilot dijadualkan pada minit 07 dan 37 setiap jam; semakan komen turut dijadualkan pada minit 22 dan 52 (sasaran setiap 15 minit sepanjang hari); follow tracker pada minit 23 setiap 6 jam. Workflow mengenal pasti operasi melalui cron expression GitHub, bukan minit jam runner, jadi kelewatan cron tidak menyebabkan operasi ter-skip.
- `Threads External Access Operations`: workflow berasingan; komen awam dijadualkan pada minit 17 dan 47 setiap jam, manakala pembelajaran umum/affiliate pada minit 29 setiap 4 jam selepas Meta Advanced Access disahkan dan variable diaktifkan. Status BLOCKED dipaparkan dengan jelas apabila permission belum tersedia.
- `Python Checks`: syntax checks, shell syntax dan regression tests pada push/PR.

Workflow utama dan luaran menggunakan kumpulan concurrency yang sama supaya tidak menulis state pada masa serentak; setiap operasi mengambil main terkini selepas mendapat giliran. GitHub boleh melambatkan cron atau menggantikan run pending, jadi 15 minit ialah sasaran, bukan jaminan. Semakan komen meliputi 30 post terkini dan sehingga 10 halaman replies bagi setiap post; ia bukan webhook real-time. `.github/scripts/save-state.sh` melakukan commit/rebase/push tanpa force-push dan kemudian menyegerakkan state milik workflow itu ke snapshot Supabase jika key tersedia.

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


## Approved AI operations (December 2026)

- Community posts use Malaysian conversational Malay/rojak, maximum two short lines / 140 characters, and at least one context-appropriate emoji. Affiliate first-page copy remains one short line / 130 characters; affiliate second-page replies remain the product URL only.
- Scheduled publishing consults `smart_scheduler.py`, which reads the latest verified own-post analytics in Malaysia time. If fewer than three supported posting-hour windows exist, the existing cadence remains as a conservative fallback; missing data is never treated as zero or proof of a best time.
- Malaysia topic discovery uses official Threads keyword search with Malaysia-relevant keywords. It requires Meta Advanced Access for `threads_keyword_search`; US/JP Trending Topics results are not presented as Malaysia trends.
- Four-worker AI Company (CEO, Manager, Content and Growth) is retained. Historical `company_state.json` is preserved.
- `threads-master-control.yml` can re-run the core and external reusable workflows after Python regression checks. External operations remain blocked unless `THREADS_EXTERNAL_SEARCH_ENABLED=true` and Meta access is approved.
