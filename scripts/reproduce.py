"""Execute the notebook in a fresh kernel, then export an offline HTML report.

Run from the project folder: python scripts/reproduce.py
"""
from pathlib import Path
import os
import sys

import nbformat
from nbclient import NotebookClient
from nbconvert import HTMLExporter

ROOT = Path(__file__).resolve().parents[1]
(ROOT / '.cache').mkdir(exist_ok=True)
os.environ.setdefault('MPLCONFIGDIR', str(ROOT / '.cache/matplotlib'))
os.environ.setdefault('JUPYTER_CONFIG_DIR', str(ROOT / '.cache/jupyter-config'))
os.environ.setdefault('JUPYTER_RUNTIME_DIR', str(ROOT / '.cache/jupyter-runtime'))
os.environ.setdefault('IPYTHONDIR', str(ROOT / '.cache/ipython'))
notebook_path = ROOT / '01_bank_churn_analysis.ipynb'
notebook = nbformat.read(notebook_path, as_version=4)
nbformat.validate(notebook)
# Use the Python that runs this script, without relying on a globally installed kernel.
client = NotebookClient(notebook, timeout=180, resources={'metadata': {'path': str(ROOT)}})
client.km = client.create_kernel_manager()
client.km.kernel_spec.argv = [
    sys.executable, '-m', 'ipykernel_launcher', '-f', '{connection_file}'
]
client.execute()
errors = [output for cell in notebook.cells if cell.cell_type == 'code'
          for output in cell.get('outputs', []) if output.output_type == 'error']
assert not errors
nbformat.write(notebook, notebook_path)
exporter = HTMLExporter(template_name='lab')
exporter.exclude_input_prompt = True
exporter.exclude_output_prompt = True
html, _ = exporter.from_notebook_node(notebook)
(ROOT / 'report.html').write_text(html, encoding='utf-8')
print('OK: fresh-kernel execution and HTML export completed.')
