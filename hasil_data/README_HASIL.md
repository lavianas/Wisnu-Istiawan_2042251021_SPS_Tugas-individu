# Hasil batch seluruh dataset Signal Lab

## Cakupan

Proses batch memeriksa **1307 entri berkas yang didukung** di arsip, termasuk berkas samping. **42 berkas pengukuran dari delapan koleksi** diproses atau dipertahankan sebagai label; 422 berkas non-sinyal (metadata macOS, README, dan label referensi) dicatat terpisah. Pemrosesan numerik dilaksanakan oleh Rust.

Metode default yang dipakai adalah **moving average jendela M=5** pada setiap kolom numerik yang teridentifikasi sebagai kanal pengukuran. Kolom label, target, konsentrasi gas, waktu, serta metadata yang terdeteksi dipertahankan tanpa filter. Label Staircase (`label.xlsx`) juga dipertahankan, tidak dihaluskan. Nilai kosong tetap kosong dan tidak dihitung sebagai nol.

## Isi paket

- Folder `01_...` sampai `08_...`: keluaran dikelompokkan menurut koleksi dataset.
- Satu `*_hasil_olah.csv` untuk setiap berkas koleksi. Kolom sensor disimpan berpasangan dengan akhiran `__mentah` dan `__MA5`; kolom label/metadata yang numerik dipertahankan tanpa perubahan.
- Satu grafik PNG ikhtisar per berkas pengukuran. Untuk dataset multikanal, grafik menampilkan hingga empat kanal pertama; **seluruh kanal** tetap diproses dan tersedia di CSV.
- `Ringkasan_Semua_Kanal.csv`: metrik sebelum/sesudah untuk setiap kanal yang diproses.
- `Daftar_Berkas_Diproses.csv`: jejak status tiap berkas arsip terpilih.
- `Berkas_NonSinyal_Tidak_Difilter.csv`: daftar entri yang bukan sinyal untuk difilter beserta alasannya.
- `Catatan_Kegagalan_atau_Peringatan.csv`: catatan jika ada berkas atau grafik yang gagal dibuat.

## Catatan interpretasi

Moving average menekan variasi cepat, tetapi juga dapat meredam transien yang bermakna. Hasil ini adalah keluaran eksplorasi/filtering, bukan bukti peningkatan akurasi klasifikasi. Frekuensi sampling tidak diseragamkan atau disimpulkan dari nama file; indeks pada grafik adalah indeks sampel. Kolom seperti konsentrasi/label tidak difilter. Periksa metadata sumber sebelum interpretasi fisik.

## Ringkasan status

- berhasil: 881 berkas
- label_dipertahankan_tidak_difilter: 4 berkas

## Kanal terolah per koleksi

- beef: 11 kanal
- calibration: 20950 kanal
- explosives: 2940 kanal
- nh3h2: 10 kanal
- pork: 4200 kanal
- produce: 77 kanal
- snn: 56 kanal
- staircase: 450 kanal

Tidak tercatat kegagalan pemrosesan maupun pembuatan grafik.
