# Qalesya – pustaka gambar hook

- Sumber senarai: `products.csv`, blob `95ce03b8c2bc6e89f9adfd15130c1be4b694ba99`.
- 871 link unik; 659 mempunyai calon ilustrasi kategori, 212 belum ada gambar.
- 589 produk berstatus CANDIDATE mempunyai padanan calon; 188 belum mempunyai padanan.
- 21 fail SVG asal (960×720), dikongsi antara produk dengan situasi berkaitan. Ini ilustrasi generik, bukan foto sebenar Shopee, bukan bukti pengalaman pengguna, dan bukan gambar tepat produk atau jenama.
- Padanan dibuat melalui kata kunci nama listing sahaja; **semak hook sebenar dan produk sebelum memilih gambar**. Jika tidak sesuai, jangan gunakan. `candidate_review_required` bukan kelulusan automatik. `needs_image` bermakna belum ada gambar.
- Indeks `image-index.json` menyimpan item ID, nama, link, status dan laluan ilustrasi; folder `hooks/` menyimpan gambar.
- SVG ialah fail sumber visual. Untuk posting foto, eksport SVG yang telah disemak ke PNG atau JPEG menggunakan editor SVG. Tiada auto-upload atau perubahan workflow penerbitan.
- Foto listing sebenar hanya boleh ditambah apabila sumber dan kebenaran penggunaan jelas. Jangan tiru testimoni atau gambar before/after.
- Indeks ini merupakan snapshot: perlu dikemas kini jika products.csv berubah.
