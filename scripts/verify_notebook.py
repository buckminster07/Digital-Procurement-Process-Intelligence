"""Validate and execute the notebook in demo mode without network bootstrap."""
import os
from pathlib import Path

import nbformat
from nbclient import NotebookClient

root = Path(__file__).resolve().parents[1]
os.chdir(root)
notebook = nbformat.read(root / "notebooks/procurement_colab.ipynb", as_version=4)
nbformat.validate(notebook)
for cell in notebook.cells:
    if cell.cell_type == "code" and "setup" in cell.metadata.get("tags", []):
        cell.source = "from pathlib import Path\nimport sys, os, subprocess\nROOT = Path.cwd()"
NotebookClient(notebook, timeout=300, kernel_name="python3",
               resources={"metadata": {"path": str(root)}}).execute()
output = root / "outputs" / "verified_notebook.ipynb"
nbformat.write(notebook, output)
print("Notebook validated and executed successfully in demo mode.")
