from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class ProjectLayoutTests(unittest.TestCase):
    def test_requested_project_folders_exist(self):
        for name in ("gui", "hasil", "laporan", "rust_core", "src", "tests"):
            with self.subTest(folder=name):
                self.assertTrue((ROOT / name).is_dir())

    def test_distribution_assets_exist(self):
        assets = (
            "gui/templates/index.html",
            "gui/static/style.css",
            "hasil/data/active_dataset.zip",
            "laporan/Laporan_Akhir_Signal_Lab_IEEE.pdf",
            "laporan/Laporan_Akhir_Signal_Lab_IEEE.tex",
            "rust_core/Cargo.toml",
            "rust_core/src/main.rs",
            "src/app.py",
            "Jalankan_Dashboard.bat",
            "README.md",
            ".gitignore",
        )
        for rel in assets:
            with self.subTest(asset=rel):
                self.assertTrue((ROOT / rel).is_file())

if __name__ == "__main__":
    unittest.main()
