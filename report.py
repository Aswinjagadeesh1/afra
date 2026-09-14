"""Offline interactive report, with untrusted evidence rendered as text."""
import json
from pathlib import Path

def export_dashboard(data,path):
    template = Path(__file__).with_name('investigation_template.html').read_text(encoding='utf-8')
    # Prevent script-end injection in embedded JSON. Evidence is rendered via textContent.
    payload = json.dumps(data,ensure_ascii=True).replace('<','\\u003c').replace('>','\\u003e').replace('&','\\u0026')
    Path(path).write_text(template.replace('/*AFRA_DATA*/',payload),encoding='utf-8')
