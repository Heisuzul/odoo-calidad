"""Ejecuta en orden las pruebas automáticas (sin ZAP, que es lento). Uso: python run_all.py"""
import subprocess, sys
for n in ["01_tiempos_respuesta.py", "02_tiempos_navegador.py", "03_carga_concurrente.py", "04_seguridad.py"]:
    print(f"\n===== {n} =====")
    rc = subprocess.run([sys.executable, n]).returncode
    if rc:
        print(f"{n} terminó con código {rc}; se continúa con la siguiente.")
