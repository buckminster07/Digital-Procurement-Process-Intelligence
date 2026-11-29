"""Download verified official Windows binaries into the ignored .runtime folder."""
import hashlib
from pathlib import Path
import tarfile
import urllib.request
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = ROOT / ".runtime"
RUNTIME.mkdir(exist_ok=True)
PACKAGES = [
    ("grafana.tar.gz", "https://dl.grafana.com/grafana/release/13.3.2/grafana_13.3.2_44555861735_windows_amd64.tar.gz",
     "8545e8702b219220dddf687053ddfc0503f3acd5bb80a4a401daa2d5faae1056"),
    ("prometheus.zip", "https://github.com/prometheus/prometheus/releases/download/v3.16.0/prometheus-3.16.0.windows-amd64.zip",
     "89c03c2f24400fb58668440b6d7226f68564acda27d657e77acfbda42be32cb3")
]

for filename, url, expected in PACKAGES:
    path = RUNTIME / filename
    if not path.exists():
        print("Downloading", filename, flush=True)
        urllib.request.urlretrieve(url, path)
    with path.open("rb") as handle:
        actual = hashlib.file_digest(handle, "sha256").hexdigest()
    if actual != expected:
        raise RuntimeError(f"Checksum mismatch for {filename}; do not execute this archive.")
    print("Verified", filename, flush=True)
    destination = RUNTIME / filename.split(".")[0]
    if not destination.exists():
        destination.mkdir()
        if filename.endswith(".zip"):
            with ZipFile(path) as bundle:
                for member in bundle.namelist():
                    (destination / member).resolve().relative_to(destination.resolve())
                bundle.extractall(destination)
        else:
            with tarfile.open(path) as bundle:
                bundle.extractall(destination, filter="data")
    print("Extracted", filename, flush=True)
