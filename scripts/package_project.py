"""Create a source-only ZIP for manual GitHub upload or handoff."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parents[1]
files = [root / name for name in
         ["README.md", "LICENSE", ".gitignore", "requirements.txt", "procurement.py"]]
for folder in ["notebooks", "tests", "scripts", "grafana", "data", ".github", "docs/images"]:
    files.extend(p for p in (root / folder).rglob("*")
                 if p.is_file() and "__pycache__" not in p.parts
                 and p.suffix in {".py", ".ipynb", ".sql", ".md", ".yml", ".json", ".ps1", ".jpg"})
files.extend([root / "docs/methodology.md", root / "docs/glossary.md"])
archive = root / "Digital-Procurement-Process-Intelligence.zip"
with ZipFile(archive, "w", ZIP_DEFLATED) as bundle:
    for path in sorted(set(files)):
        bundle.write(path, path.relative_to(root).as_posix())
print(f"Packaged {len(set(files))} source files into {archive.name}")
