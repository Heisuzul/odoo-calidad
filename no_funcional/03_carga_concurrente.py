"""PNF-003 y PNF-004 – Carga concurrente y utilización de recursos.

Usuarios virtuales (VU) = hilos, cada uno con su propia sesión de Odoo. Cada VU repite una mezcla de operaciones
de consulta con tiempo de reflexión aleatorio (0,2–0,6 s). Niveles por defecto: 1, 5, 10 y 20 VU, 15 iteraciones por VU.
Durante cada nivel se muestrea CPU y memoria del contenedor de Odoo con 'docker stats' (PNF-004).
Salidas: resultados/pnf003_carga.json, pnf003_carga_crudo.csv, pnf004_recursos.csv
Ejecute la prueba con el equipo sin otras cargas pesadas: el cliente y el servidor comparten máquina.
"""
import random, subprocess, threading
from common import *

NIVELES = [int(x) for x in os.getenv("PNF_NIVELES", "1,5,10,20").split(",")]
ITER = int(os.getenv("PNF_ITERACIONES", "15"))
USUARIO = os.getenv("PNF_USUARIO_CARGA", USER_INV if TEST_PASS else ADMIN_USER)
CLAVE = TEST_PASS if USUARIO == USER_INV else ADMIN_PASS
MEZCLA = ["O1 Listar productos (80)", "O2 Buscar producto por texto", "O3 Abrir ficha de producto",
          "O4 Consultar existencias (80)", "O5 Listar reglas de reabastecimiento"]


def contenedor():
    nombre = os.getenv("ODOO_CONTAINER")
    if nombre:
        return nombre
    try:
        out = subprocess.run(["docker", "ps", "--format", "{{.Names}}|{{.Image}}"], capture_output=True, text=True, timeout=20).stdout
        for linea in out.splitlines():
            n, img = linea.split("|")
            if img.startswith("odoo"):
                return n
    except Exception:
        pass
    return None


def a_mib(txt):
    n = float(''.join(c for c in txt.split()[0] if c in '0123456789.'))
    u = txt.split()[0].lower()
    return n * (1024 if 'gib' in u else 1 / 1024 if 'kib' in u else 1)


class Muestreador(threading.Thread):
    def __init__(self, cont):
        super().__init__(daemon=True)
        self.cont, self.nivel, self.parar, self.filas = cont, 0, False, []

    def run(self):
        while not self.parar and self.cont:
            try:
                out = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.CPUPerc}}|{{.MemUsage}}", self.cont],
                                     capture_output=True, text=True, timeout=30).stdout.strip()
                cpu, mem = out.split("|")
                self.filas.append({"t": time.strftime("%H:%M:%S"), "nivel_vu": self.nivel, "cpu_pct": float(cpu.strip('%')),
                                   "mem_mib": round(a_mib(mem.split('/')[0].strip()), 1)})
            except Exception:
                pass
            time.sleep(0.5)


def vu(idx, registro, barrera):
    s = Sesion()
    if not s.login(USUARIO, CLAVE)["ok"]:
        registro.append({"vu": idx, "operacion": "login", "ms": 0, "ok": False, "t": time.time()})
        barrera.wait()
        return
    ops = ops_consulta(s)
    barrera.wait()
    for _ in range(ITER):
        nombre = random.choice(MEZCLA)
        t = time.time()
        ok, ms, _ = ops[nombre]()
        registro.append({"vu": idx, "operacion": nombre, "ms": round(ms, 1), "ok": ok, "t": t})
        time.sleep(random.uniform(0.2, 0.6))


def main():
    random.seed(2026)
    cont = contenedor()
    print("Contenedor de Odoo:", cont or "no detectado (se omite PNF-004)")
    muestreador = Muestreador(cont)
    muestreador.start()
    salida = {"entorno": entorno(), "contenedor": cont, "iteraciones_por_vu": ITER, "mezcla": MEZCLA, "niveles": {}}
    crudo = []
    for n in NIVELES:
        muestreador.nivel = n
        registro, barrera = [], threading.Barrier(n)
        hilos = [threading.Thread(target=vu, args=(i, registro, barrera)) for i in range(n)]
        t0 = time.perf_counter()
        [h.start() for h in hilos]
        [h.join() for h in hilos]
        dur = time.perf_counter() - t0
        reqs = [r for r in registro if r["operacion"] != "login"]
        ok_ms = [r["ms"] for r in reqs if r["ok"]]
        err = sum(1 for r in registro if not r["ok"])
        d = resumen(ok_ms, len(registro), err)
        d.update(duracion_s=round(dur, 1), rendimiento_req_s=round(len(reqs) / dur, 2))
        salida["niveles"][str(n)] = d
        crudo += [{"nivel_vu": n, **r} for r in registro]
        print(f"{n:3d} VU: media={d.get('media')} ms  p95={d.get('p95')} ms  error={d['error_pct']} %  {d['rendimiento_req_s']} req/s")
        time.sleep(5)
    muestreador.parar = True
    guardar_json("pnf003_carga.json", salida)
    guardar_csv("pnf003_carga_crudo.csv", crudo, ["nivel_vu", "vu", "operacion", "ms", "ok", "t"])
    guardar_csv("pnf004_recursos.csv", muestreador.filas, ["t", "nivel_vu", "cpu_pct", "mem_mib"])
    print("Guardado en resultados/ (pnf003_*, pnf004_recursos.csv)")


if __name__ == "__main__":
    main()
