# -*- coding: utf-8 -*-
"""
banco_flujo_auditoria.py - Corre la prueba del flujo de n8n del bot de auditoria (n8n/probar_flujo_auditoria.js) con Node, para que
la regresion del cierre la incluya. Aqui no hay n8n: se prueban la forma del flujo y sus dos nodos Code tal cual.

    python banco_flujo_auditoria.py
"""
import shutil
import subprocess
import sys
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.stdout.reconfigure(errors="replace")
node = shutil.which("node")
if not node:
    print("  FALLO: no está Node en el PATH (lo usa la regresión del servicio para las pruebas del WMS)")
    sys.exit(1)
r = subprocess.run([node, str(AQUI / "n8n" / "probar_flujo_auditoria.js")], capture_output=True, text=True, encoding="utf-8", errors="replace")
print(r.stdout + r.stderr)
sys.exit(r.returncode)
