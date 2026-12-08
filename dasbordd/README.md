# Signal Lab — Dashboard Pengolahan Sinyal E-Nose

Dashboard localhost untuk delapan koleksi e-nose yang disertakan di `data/active_dataset.zip`. Dataset dipilih langsung dari kartu; tidak perlu mengunggah ZIP.

## Pencarian & pengelompokan

Dataset dapat difilter menurut Mutu pangan, Gas & uap, atau Karakterisasi sensor, lalu dicari berdasarkan judul, tugas, atau sensor. Setelah memilih koleksi, gunakan pencarian rekaman untuk menyaring daftar rekaman.

## Analisis

Pilih kanal numerik, lalu gunakan statistik, Hampel/median, konvolusi rerata bergerak/Gaussian, Savitzky–Golay orde 2, low-pass IIR orde satu, Butterworth low-pass orde 2 fasa nol, detrend, normalisasi z-score, turunan, integral, rectify, FFT, atau PSD Welch. Grafik gnuplot tersedia sebagai PNG dan data olahan dapat diunduh sebagai CSV.

Grafik interaktif bisa diperbesar dengan roda mouse atau tombol +/−, digeser dengan menarik grafik, dan dikembalikan dengan Reset. Arahkan kursor ke kurva untuk melihat waktu/frekuensi, nilai mentah, dan nilai hasil olah. Unduh PNG gnuplot tersedia di bawah grafik.

## Menjalankan

1. Ekstrak seluruh isi `Signal_Dashboard.zip` ke folder biasa.
2. Klik dua kali `Jalankan_Dashboard.bat`.
3. Buka `http://127.0.0.1:5000` jika browser tidak terbuka otomatis.

Peluncur memasang paket Python jika perlu. Python 3.10+, Rust/Cargo, dan gnuplot perlu tersedia di PATH. Semua pemrosesan berjalan lokal.

## Catatan

Frekuensi sampling harus sesuai metadata sebelum membaca sumbu waktu/frekuensi. Statistik hasil merangkum sinyal mentah. PCA, klasifikasi/regresi, STFT, desain FIR umum, respons fase/group delay, dan validasi model belum tersedia sebagai menu interaktif.
