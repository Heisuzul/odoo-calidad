"""PNF-001 – Tiempos de respuesta de operaciones de Inventario (Eficiencia del desempeño / comportamiento temporal).

Una sola sesión, sin concurrencia. Por operación: 2 llamadas de calentamiento y N mediciones (por defecto 30).
Métricas: media, mediana, p95, desviación estándar, mínimo, máximo y % de error.
Salida: resultados/pnf001_tiempos.json y pnf001_tiempos_crudo.csv
"""
import sys
from common import *

N = int(os.getenv("PNF_N_REPETICIONES", "30"))
CALENTAMIENTO = 2


def main():
    s = admin()
    ops = ops_consulta(s)
    ops["O7 Crear producto"] = lambda: op_escritura(s)
    # comprobación previa: cada operación debe responder bien una vez
    for nombre, f in ops.items():
        ok, ms, r = f()
        if not ok:
            raise SystemExit(f"La operación '{nombre}' falló en la comprobación previa; no se mide.\n"
                             f"Detalle: {str(r)[:500]}\nAjuste la operación en common.py o ejecute 00_preparar_datos.py.")
    crudo, salida = [], {"entorno": entorno(), "n_por_operacion": N, "operaciones": {}}
    for nombre, f in ops.items():
        for _ in range(CALENTAMIENTO):
            f()
        ok_ms, err = [], 0
        for i in range(1, N + 1):
            ok, ms, _ = f()
            crudo.append({"operacion": nombre, "n": i, "ms": round(ms, 1), "ok": ok})
            ok_ms.append(ms) if ok else None
            err += 0 if ok else 1
        salida["operaciones"][nombre] = resumen(ok_ms, N, err)
        r = salida["operaciones"][nombre]
        print(f"{nombre:42s} media={r.get('media')} ms  p95={r.get('p95')} ms  error={r['error_pct']} %")
    guardar_json("pnf001_tiempos.json", salida)
    guardar_csv("pnf001_tiempos_crudo.csv", crudo, ["operacion", "n", "ms", "ok"])
    print("Guardado en resultados/pnf001_tiempos.json")


if __name__ == "__main__":
    main()
