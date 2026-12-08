from __future__ import annotations

import io
import json
import math
import os
import shutil
import subprocess
import uuid
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from flask import Flask, abort, flash, redirect, render_template, request, send_file, url_for

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "hasil" / "data"
RUNS = ROOT / "hasil" / "runs"
RUST = ROOT / "rust_core"
BIN = RUST / "target" / "release" / ("signal_core.exe" if os.name == "nt" else "signal_core")
DEFAULT_ZIP = Path(os.environ.get("SIGNAL_DATASET_ZIP", str(Path.home() / "Downloads" / "Datasets.zip")))
ACTIVE_ZIP = DATA / "active_dataset.zip"
ALLOWED = {".csv", ".txt", ".xlsx", ".h5"}
app = Flask(__name__, template_folder=str(ROOT / "gui" / "templates"), static_folder=str(ROOT / "gui" / "static"))
app.secret_key = os.environ.get("SIGNAL_DASHBOARD_SECRET", "local-signal-dashboard")

OPERATIONS = {
    "hampel": "Hapus spike (Hampel)",
    "median_filter": "Filter median (nonlinear)",
    "moving_average": "Haluskan (moving average)",
    "gaussian": "Konvolusi kernel Gaussian",
    "savgol": "Penghalus Savitzky–Golay (polinom orde 2)",
    "butterworth": "Butterworth low-pass orde 2, fasa nol",
    "lowpass": "Haluskan (low-pass eksponensial)",
    "detrend": "Hilangkan tren linier",
    "normalize": "Normalisasi z-score",
    "differentiate": "Turunan / laju perubahan",
    "integrate": "Integral kumulatif",
    "rectify": "Penyearahan nilai absolut",
    "fft": "Spektrum frekuensi (FFT)",
    "welch": "Kerapatan spektral daya (Welch)",
}

DATASET_GROUPS = {
    "beef": {"title": "Beef cuts", "subtitle": "Pembusukan daging", "match": "dataset for electronic nose from various beef cuts", "about": "12 sensor / rekaman mutu daging"},
    "pork": {"title": "Pork adulteration", "subtitle": "Komposisi dan pemalsuan", "match": "the dataset for pork adulteration", "about": "420 rekaman · 7 komposisi"},
    "nh3h2": {"title": "NH₃ / H₂ mixture", "subtitle": "Campuran dan konsentrasi gas", "match": "nh3h2 gas mixture", "about": "10 kanal sensor · regresi konsentrasi"},
    "explosives": {"title": "Mixed explosives", "subtitle": "Pengenalan paparan", "match": "mixed explosives dataset", "about": "Sinyal MOX · label biner"},
    "snn": {"title": "Multi-Task SNN vapor", "subtitle": "Pengenalan uap dan konsentrasi", "match": "multi-task spiking neural network", "about": "Rekaman sensor uap multikanal"},
    "staircase": {"title": "Staircase thermal", "subtitle": "Modulasi suhu sensor", "match": "staircase thermal modulation", "about": "Sinyal terhadap tegangan pemanas"},
    "calibration": {"title": "Calibration chemicals", "subtitle": "Kalibrasi dan pergeseran batch", "match": "calibration chemicals selection", "about": "Rekaman bahan kimia lintas batch"},
    "produce": {"title": "Fruit & vegetables", "subtitle": "Mutu buah dan sayuran", "match": "mos-based gas and nir spectral sensors", "about": "40 berkas gas MOS dan spektrum NIR"},
}

DATASET_CATEGORIES = {
    "food": "Mutu pangan",
    "gas": "Gas & uap",
    "sensor": "Karakterisasi sensor",
}
DATASET_CATEGORY_MAP = {
    "beef": "food", "pork": "food", "produce": "food",
    "nh3h2": "gas", "explosives": "gas", "snn": "gas",
    "staircase": "sensor", "calibration": "sensor",
}

def group_id_for_member(member: str) -> str | None:
    p = member.lower()
    if ("__macosx" in p or "/._" in p or p.rsplit("/", 1)[-1].startswith("readme")
            or p.rsplit("/", 1)[-1] == "binary_labels_augmented.txt"):
        return None
    return next((key for key, item in DATASET_GROUPS.items() if item["match"] in p), None)

def dataset_group_files(group_id: str, files: list[str] | None = None) -> list[str]:
    all_files = files if files is not None else archive_files()
    selected = [f for f in all_files if group_id_for_member(f) == group_id]
    priority = {".csv": 0, ".xlsx": 1, ".h5": 2, ".txt": 3}
    return sorted(selected, key=lambda f: priority.get(Path(f).suffix.lower(), 9))

def unique_string_columns(frame: pd.DataFrame) -> pd.DataFrame:
    labels: list[str] = []
    used: dict[str, int] = {}
    for col in frame.columns:
        label = str(col)
        used[label] = used.get(label, 0) + 1
        labels.append(label if used[label] == 1 else f"{label} ({used[label]})")
    frame.columns = labels
    return frame

def dataset_family(member: str) -> str:
    group = DATASET_GROUPS.get(group_id_for_member(member) or "")
    return f"{group['title']} · {group['subtitle']}" if group else "Kumpulan data e-nose"

def dataset_family(member: str) -> str:
    p = member.lower()
    families = [
        ("beef", "Beef cuts · pembusukan daging"), ("pork", "Pork · pemalsuan / komposisi"),
        ("nh3", "NH₃/H₂ · campuran gas dan konsentrasi"),
        ("explosive", "Mixed explosives · deteksi paparan"),
        ("polymer", "Polymer vapour array · respons sensor polimer"),
        ("staircase", "Staircase thermal modulation · respons pemanas bertingkat"),
        ("calibration", "Calibration chemicals · kalibrasi dan pergeseran batch"),
        ("fruit", "Fruit/vegetable · mutu buah dan sayuran"),
    ]
    return next((label for key, label in families if key in p), "Kumpulan data e-nose · periksa nama rekaman")


def dataset_path() -> Path | None:
    if ACTIVE_ZIP.exists():
        return ACTIVE_ZIP
    return DEFAULT_ZIP if DEFAULT_ZIP.exists() else None


def archive_files() -> list[str]:
    zpath = dataset_path()
    if not zpath:
        return []
    try:
        with zipfile.ZipFile(zpath) as z:
            return [x.filename for x in z.infolist() if not x.is_dir() and Path(x.filename).suffix.lower() in ALLOWED]
    except zipfile.BadZipFile:
        return []


def extract_numeric_frame(zpath: Path, member: str) -> pd.DataFrame:
    ext = Path(member).suffix.lower()
    with zipfile.ZipFile(zpath) as z:
        if member not in z.namelist():
            raise ValueError("Berkas tidak ditemukan di dalam arsip.")
        payload = z.read(member)
    if ext == ".csv":
        try:
            df = pd.read_csv(io.BytesIO(payload), sep=None, engine="python")
            numeric_header = len(df.columns) > 0 and all(pd.notna(pd.to_numeric(str(c), errors="coerce")) for c in df.columns)
            if numeric_header or not any(pd.api.types.is_numeric_dtype(df[c]) for c in df.columns):
                df = pd.read_csv(io.BytesIO(payload), sep=None, engine="python", header=None)
        except Exception:
            df = pd.read_csv(io.BytesIO(payload), header=None)
        if {"value", "feed_id", "label"}.issubset(set(map(str, df.columns))):
            values = df["value"].fillna("").astype(str)
            rows = []
            for item in values:
                payload_values = item.split(":", 1)[-1]
                parsed = pd.to_numeric(pd.Series(payload_values.split(",")), errors="coerce").dropna().tolist()
                rows.append(parsed)
            width = max((len(row) for row in rows), default=0)
            if width:
                stem = "NIR" if "nir" in member.lower() or "as7263" in member.lower() else "Sensor"
                names = [f"{stem} band {i+1}" if stem == "NIR" else f"{stem} value" for i in range(width)]
                return unique_string_columns(pd.DataFrame([row + [np.nan] * (width-len(row)) for row in rows], columns=names))
    elif ext == ".txt":
        df = pd.read_csv(io.BytesIO(payload), sep=r"\s+", header=None, engine="python", comment="#")
    elif ext == ".xlsx":
        first = pd.read_excel(io.BytesIO(payload), sheet_name=0, header=None, nrows=2)
        if first.shape[0] >= 2 and any(str(v).strip().lower().startswith("ida #") for v in first.iloc[0].dropna()):
            top = first.iloc[0].ffill().fillna("Kelompok")
            sub = first.iloc[1].fillna("Kanal")
            df = pd.read_excel(io.BytesIO(payload), sheet_name=0, header=None, skiprows=2)
            df.columns = [f"{a} / {b}" for a, b in zip(top, sub)]
        else:
            df = pd.read_excel(io.BytesIO(payload), sheet_name=0)
            numeric_header = len(df.columns) > 0 and all(pd.notna(pd.to_numeric(str(c), errors="coerce")) for c in df.columns)
            if numeric_header:
                df = pd.read_excel(io.BytesIO(payload), sheet_name=0, header=None)
    elif ext == ".h5":
        try:
            import h5py
        except ImportError as e:
            raise ValueError("Untuk membaca HDF5, instal paket h5py.") from e
        with h5py.File(io.BytesIO(payload), "r") as h5:
            found: dict[str, np.ndarray] = {}
            def visit(name, obj):
                if isinstance(obj, h5py.Dataset) and np.issubdtype(obj.dtype, np.number):
                    arr = np.asarray(obj)
                    if arr.ndim == 1:
                        found[name] = arr
                    elif arr.ndim >= 2:
                        flat = arr.reshape(-1, arr.shape[-1]) if arr.ndim > 2 else arr
                        for i in range(flat.shape[0]):
                            found[f"{name} / seri {i + 1}"] = flat[i]
            h5.visititems(visit)
        if not found:
            raise ValueError("Tidak ada deret numerik yang dikenali di HDF5.")
        return unique_string_columns(pd.DataFrame(dict((k, pd.Series(v)) for k, v in found.items())))
    else:
        raise ValueError("Format berkas belum didukung.")
    numeric = df.select_dtypes(include=[np.number]).copy()
    if numeric.empty:
        for col in df.columns:
            numeric[col] = pd.to_numeric(df[col], errors="coerce")
        numeric = numeric.select_dtypes(include=[np.number])
    numeric = numeric.dropna(axis=1, how="all").reset_index(drop=True)
    if numeric.empty:
        raise ValueError("Tidak ditemukan kolom angka. Pastikan berkas memiliki data numerik.")
    if "the dataset for pork adulteration" in member.lower() and numeric.shape[1] == 10:
        numeric.columns = ["MQ2", "MQ4", "MQ6", "MQ9", "MQ135", "MQ136", "MQ137", "MQ138", "Suhu", "Kelembapan"]
    return unique_string_columns(numeric)


def build_rust() -> None:
    if BIN.exists():
        return
    proc = subprocess.run(["cargo", "build", "--release"], cwd=RUST, capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError("Kompilasi Rust gagal: " + (proc.stderr[-1200:] or proc.stdout[-1200:]))


def gnuplot_plot(run_dir: Path, raw_path: Path, processed_path: Path, image_path: Path,
                 title: str, ylabel: str, spectrum: bool = False) -> None:
    gnuplot = shutil.which("gnuplot")
    if not gnuplot:
        raise RuntimeError("gnuplot tidak ditemukan. Instal gnuplot atau tambahkan ke PATH.")
    def gp(p: Path) -> str:
        return p.resolve().as_posix().replace("'", "\\'")
    if spectrum:
        series_label = "PSD Welch (relatif)" if "Welch" in title else "amplitudo satu sisi"
        body = f"plot '{gp(processed_path)}' using 1:2 with lines lw 2 lc rgb '#45D6B5' title '{series_label}'\n"
        xlabel = "Frekuensi (Hz)"
    else:
        body = (f"plot '{gp(raw_path)}' using 1:2 with lines lw 1 lc rgb '#94A3B8' title 'mentah', "
                f"'{gp(processed_path)}' using 1:2 with lines lw 2 lc rgb '#45D6B5' title 'hasil olah'\n")
        xlabel = "Waktu (s)"
    script = f"""
set terminal pngcairo size 1440,620 enhanced font 'Arial,12' background rgb '#101820'
set output '{gp(image_path)}'
set title '{title.replace("'", "\\'")}' textcolor rgb '#F4F7F8' font 'Arial,15'
set xlabel '{xlabel}' textcolor rgb '#B8C5CE'
set ylabel '{ylabel}' textcolor rgb '#B8C5CE'
set border lc rgb '#35434F'
set tics textcolor rgb '#B8C5CE'
set grid lc rgb '#283640' dt 2
set key textcolor rgb '#F4F7F8' box opaque lc rgb '#35434F' right top
set lmargin 10
set rmargin 3
set bmargin 4
{body}
"""
    proc = subprocess.run([gnuplot], input=script, cwd=run_dir, capture_output=True, text=True)
    if proc.returncode or not image_path.exists():
        raise RuntimeError("gnuplot gagal membuat grafik: " + (proc.stderr[-800:] or proc.stdout[-800:]))


def metrics(values: np.ndarray) -> dict:
    v = values[np.isfinite(values)]
    if not len(v):
        return {}
    mean = float(np.mean(v))
    rms = float(np.sqrt(np.mean(v * v)))
    std = float(np.std(v))
    return {
        "samples": f"{len(v):,}", "min": f"{np.min(v):.5g}", "max": f"{np.max(v):.5g}",
        "mean": f"{mean:.5g}", "median": f"{np.median(v):.5g}", "std": f"{std:.5g}",
        "rms": f"{rms:.5g}", "peak_to_peak": f"{np.ptp(v):.5g}",
        "energy": f"{np.sum(v * v):.5g}", "crest": f"{(np.max(np.abs(v)) / rms if rms else 0):.5g}",
    }


def gnuplot_histogram(run_dir: Path, data_path: Path, image_path: Path) -> None:
    gp = lambda p: p.resolve().as_posix().replace("'", "\\'")
    script = f"""
set terminal pngcairo size 900,420 enhanced font 'Arial,11' background rgb '#101820'
set output '{gp(image_path)}'
set title 'Distribusi amplitudo' textcolor rgb '#F4F7F8'
set xlabel 'Amplitudo' textcolor rgb '#B8C5CE'
set ylabel 'Frekuensi' textcolor rgb '#B8C5CE'
set border lc rgb '#35434F'; set tics textcolor rgb '#B8C5CE'; set grid lc rgb '#283640'
stats '{gp(data_path)}' using 2 nooutput
binwidth=(STATS_max-STATS_min)/40.0
if (binwidth <= 0) binwidth=1.0
bin(x,width)=width*floor(x/width)+width/2.0
plot '{gp(data_path)}' using (bin($2,binwidth)):(1.0) smooth freq with boxes lc rgb '#45D6B5' notitle
"""
    subprocess.run([shutil.which("gnuplot") or "gnuplot"], input=script, cwd=run_dir,
                   capture_output=True, text=True, check=True)


def create_interactive_data(run_dir: Path, spectrum: bool, operation: str) -> Path:
    raw = np.loadtxt(run_dir / "raw.tsv", ndmin=2)
    processed = np.loadtxt(run_dir / "processed.tsv", ndmin=2)
    if spectrum:
        x, y = processed[:, 0], processed[:, 1]
        raw_y = None
    else:
        x, y, raw_y = processed[:, 0], processed[:, 1], raw[:, 1]
    n = len(x)
    if n > 7000:
        bucket_size = max(1, math.ceil(n / 1750))
        keep = {0, n - 1}
        for start in range(0, n, bucket_size):
            end = min(start + bucket_size, n)
            for values in (y, raw_y):
                if values is None:
                    continue
                segment = values[start:end]
                keep.add(start + int(np.argmin(segment)))
                keep.add(start + int(np.argmax(segment)))
        indexes = np.asarray(sorted(keep), dtype=int)
    else:
        indexes = np.arange(n)
    payload = {
        "x": x[indexes].tolist(), "processed": y[indexes].tolist(),
        "raw": raw_y[indexes].tolist() if raw_y is not None else None,
        "point_index": indexes.tolist(), "point_count": n,
        "x_label": "Frekuensi (Hz)" if spectrum else "Waktu (s)",
        "y_label": "PSD relatif" if operation == "welch" else ("Amplitudo" if spectrum else "Nilai sinyal"),
        "series_label": "PSD Welch" if operation == "welch" else ("FFT" if operation == "fft" else "Hasil olah"),
        "spectrum": spectrum,
    }
    path = run_dir / "chart_data.json"
    path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return path


def run_analysis(member: str, column: str, operation: str, window: int, parameter: float, fs: float) -> dict:
    zpath = dataset_path()
    if not zpath:
        raise ValueError("Dataset ZIP belum dipilih. Unggah Datasets.zip atau periksa jalur dataset.")
    frame = extract_numeric_frame(zpath, member)
    if column not in frame.columns:
        raise ValueError("Kolom yang dipilih sudah tidak tersedia.")
    series = pd.to_numeric(frame[column], errors="coerce").dropna().to_numpy(dtype=float)
    if len(series) < 2:
        raise ValueError("Sinyal harus berisi sedikitnya dua sampel numerik.")
    run_id = uuid.uuid4().hex[:12]
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True)
    raw_path = run_dir / "raw.tsv"
    input_path = run_dir / "rust_input.txt"
    result_path = run_dir / "processed.tsv"
    spectrum = operation in {"fft", "welch"}
    safe_fs = max(fs, 1e-12)
    np.savetxt(raw_path, np.column_stack((np.arange(len(series)) / safe_fs, series)), fmt=["%.9g", "%.12g"], delimiter="\t")
    np.savetxt(input_path, series, fmt="%.12g")
    build_rust()
    proc = subprocess.run([str(BIN), operation, str(input_path), str(result_path), str(window), str(parameter), str(fs)],
                          capture_output=True, text=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr.strip() or "Pemrosesan Rust gagal.")
    out = np.loadtxt(result_path, ndmin=2)
    if not spectrum:
        out[:, 0] /= safe_fs
        np.savetxt(result_path, out, fmt=["%.9g", "%.12g"], delimiter="\t")
    chart = run_dir / "signal.png"
    gnuplot_plot(run_dir, raw_path, result_path, chart, OPERATIONS[operation],
                 "PSD relatif" if operation == "welch" else ("Amplitudo" if spectrum else "Nilai"), spectrum=spectrum)
    histogram = run_dir / "histogram.png"
    gnuplot_histogram(run_dir, raw_path, histogram)
    chart_data = create_interactive_data(run_dir, spectrum, operation)
    processed_csv = run_dir / "hasil.csv"
    if spectrum:
        metric_name = "psd_relatif" if operation == "welch" else "amplitudo"
        pd.DataFrame(out, columns=["frekuensi_hz", metric_name]).to_csv(processed_csv, index=False)
    else:
        pd.DataFrame({"indeks": out[:, 0].astype(int), "sinyal_olah": out[:, 1]}).to_csv(processed_csv, index=False)
    explanations = {
        "hampel": "Mengganti pencilan lokal dengan median lingkungan; cocok untuk spike tajam.",
        "median_filter": "Mengambil median lokal; menekan spike tanpa merata-ratakan tepi tajam.",
        "moving_average": "Konvolusi kernel kotak; mengurangi variasi cepat, tetapi dapat melembutkan transisi.",
        "gaussian": "Konvolusi berbobot Gaussian; sampel dekat memiliki bobot lebih besar.",
        "savgol": "Memasang polinom lokal orde dua; bentuk puncak lebih terjaga daripada perataan kotak.",
        "butterworth": "Low-pass Butterworth orde dua yang diterapkan maju-balik agar fasa mendekati nol; cutoff dimasukkan dalam Hz.",
        "lowpass": "IIR orde satu eksponensial; alpha kecil menghaluskan lebih kuat dan menambah keterlambatan.",
        "detrend": "Mengurangi tren linier untuk menonjolkan perubahan relatif terhadap baseline.",
        "normalize": "Mengubah kanal ke z-score agar kanal berskala berbeda dapat dibandingkan.",
        "differentiate": "Mengukur laju perubahan per detik; berguna untuk melihat waktu awal paparan.",
        "integrate": "Menghitung akumulasi terhadap waktu; hasil sensitif terhadap offset dan drift.",
        "rectify": "Mengubah amplitudo menjadi nilai absolut dan menghilangkan tandanya.",
        "fft": "FFT radix-2 menampilkan komponen frekuensi; sinyal di-padding nol sampai pangkat dua berikutnya.",
        "welch": "Welch merata-ratakan spektrum segmen berjendela yang bertumpang tindih untuk mengurangi ragam estimasi.",
    }
    return {"id": run_id, "chart": f"/runs/{run_id}/signal.png", "chart_data": f"/runs/{run_id}/chart-data",
            "hist": f"/runs/{run_id}/histogram.png",
            "download": f"/download/{run_id}", "metrics": metrics(series), "operation": OPERATIONS[operation],
            "file": member, "column": str(column), "n": len(series), "spectrum": spectrum,
            "family": dataset_family(member), "explanation": explanations[operation]}


@app.get("/")
def index():
    files = archive_files()
    groups = [{"id": key, **item, "count": len(dataset_group_files(key, files)),
               "category": DATASET_CATEGORY_MAP[key], "category_label": DATASET_CATEGORIES[DATASET_CATEGORY_MAP[key]]}
              for key, item in DATASET_GROUPS.items()]
    dataset_count = sum(item["count"] for item in groups)
    group_id = request.args.get("group", "")
    if group_id not in DATASET_GROUPS:
        group_id = ""
    group_files = dataset_group_files(group_id, files) if group_id else []
    requested_file = request.args.get("file", "")
    selected = requested_file if requested_file in group_files else (group_files[0] if group_files else "")
    columns = []
    if selected and dataset_path():
        try:
            columns = list(extract_numeric_frame(dataset_path(), selected).columns)
        except Exception as e:
            flash(str(e), "error")
    return render_template("index.html", groups=groups, group_id=group_id, group_files=group_files,
                           selected=selected, columns=columns, operations=OPERATIONS,
                           dataset_ready=bool(files), dataset_count=dataset_count)


@app.post("/upload")
def upload():
    f = request.files.get("dataset")
    if not f or not f.filename.lower().endswith(".zip"):
        flash("Pilih arsip .zip yang berisi dataset.", "error")
        return redirect(url_for("index"))
    DATA.mkdir(exist_ok=True)
    f.save(ACTIVE_ZIP)
    flash("Arsip dataset dipilih. Pilih file dan kolom sinyal untuk mulai analisis.", "success")
    return redirect(url_for("index"))


@app.post("/analyze")
def analyze():
    try:
        member = request.form["dataset_file"]
        group_id = request.form.get("dataset_group", "")
        if group_id not in DATASET_GROUPS or group_id_for_member(member) != group_id:
            raise ValueError("Pilih kelompok dataset dan rekaman yang sesuai.")
        result = run_analysis(member, request.form["signal_column"],
                              request.form["operation"], int(request.form.get("window", 9)),
                              float(request.form.get("parameter", 3.0)),
                              float(request.form.get("sample_rate", 1.0)))
        files = archive_files()
        groups = [{"id": key, **item, "count": len(dataset_group_files(key, files)),
                   "category": DATASET_CATEGORY_MAP[key], "category_label": DATASET_CATEGORIES[DATASET_CATEGORY_MAP[key]]}
                  for key, item in DATASET_GROUPS.items()]
        dataset_count = sum(item["count"] for item in groups)
        group_files = dataset_group_files(group_id, files)
        frame = extract_numeric_frame(dataset_path(), result["file"])
        columns = list(frame.columns)
        return render_template("index.html", groups=groups, group_id=group_id, group_files=group_files,
                               selected=result["file"], columns=columns, operations=OPERATIONS,
                               dataset_ready=bool(files), dataset_count=dataset_count, result=result)
    except Exception as e:
        flash(str(e), "error")
        return redirect(url_for("index", group=request.form.get("dataset_group", ""), file=request.form.get("dataset_file", "")))


@app.get("/runs/<run_id>/<filename>")
def run_asset(run_id, filename):
    if not all(ch in "0123456789abcdef" for ch in run_id) or filename not in {"signal.png", "histogram.png", "chart-data"}:
        abort(404)
    path = RUNS / run_id / ("chart_data.json" if filename == "chart-data" else filename)
    if not path.is_file(): abort(404)
    return send_file(path, mimetype="application/json" if filename == "chart-data" else "image/png")


@app.get("/download/<run_id>")
def download(run_id):
    if not all(ch in "0123456789abcdef" for ch in run_id): abort(404)
    path = RUNS / run_id / "hasil.csv"
    if not path.is_file(): abort(404)
    return send_file(path, as_attachment=True, download_name="hasil_sinyal.csv", mimetype="text/csv")


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", "5000")), debug=False)


