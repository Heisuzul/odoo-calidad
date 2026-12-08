"""PNF-007 – Escaneo pasivo de vulnerabilidades con OWASP ZAP (baseline) en Docker.

Requiere Docker. Escanea SOLO su Odoo local. Genera resultados/zap_baseline.html y zap_baseline.json.
El escaneo 'baseline' es pasivo: rastrea la aplicación y analiza respuestas, no lanza ataques activos.
La primera ejecución descarga la imagen (~1 GB). Duración típica: 3–8 minutos.
"""
import subprocess, sys
from common import *

OBJETIVO = os.getenv("ZAP_TARGET", "http://host.docker.internal:8069")
IMAGEN = os.getenv("ZAP_IMAGE", "ghcr.io/zaproxy/zaproxy:stable")


def main():
    cmd = ["docker", "run", "--rm", "--add-host=host.docker.internal:host-gateway", "-v", f"{RES}:/zap/wrk:rw", "-t", IMAGEN,
           "zap-baseline.py", "-t", OBJETIVO, "-r", "zap_baseline.html", "-J", "zap_baseline.json", "-m", "3", "-I"]
    print(" ".join(cmd))
    rc = subprocess.run(cmd).returncode
    print("Código de salida de ZAP:", rc, "(0 sin alertas, 1 con fallos, 2 con advertencias; con -I no es un error)")
    f = RES / "zap_baseline.json"
    if f.exists():
        d = json.loads(f.read_text(encoding="utf-8"))
        filas = []
        for site in d.get("site", []):
            for a in site.get("alerts", []):
                filas.append({"alerta": a.get("name"), "riesgo": a.get("riskdesc"), "instancias": a.get("count"), "cwe": a.get("cweid")})
        guardar_csv("pnf007_zap_alertas.csv", filas, ["alerta", "riesgo", "instancias", "cwe"])
        print(f"{len(filas)} alertas distintas; resumen en resultados/pnf007_zap_alertas.csv")


if __name__ == "__main__":
    main()
