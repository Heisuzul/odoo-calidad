r"""Lanzador único de las pruebas no funcionales de Odoo.

Desde la raíz: .\.venv\Scripts\python.exe no_funcional/ejecutar_todo.py
Desde esta carpeta: ..\.venv\Scripts\python.exe ejecutar_todo.py

Inicia Docker Compose, prepara datos y contraseñas de las dos cuentas PNF,
ejecuta los scripts 01 a 05 y genera el informe PDF. La inspección PNF-008
se realiza manualmente. ODOO_USER/ODOO_PASS conservan sus valores configurados
o los predeterminados admin/admin; no se modifica la clave del administrador.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

BASE = Path(__file__).resolve().parent
RESULTADOS = BASE / "resultados"
PRUEBAS = (
    ("01_tiempos_respuesta.py", ("pnf001_tiempos.json", "pnf001_tiempos_crudo.csv")),
    ("02_tiempos_navegador.py", ("pnf002_navegador.json", "pnf002_navegador_crudo.csv")),
    ("03_carga_concurrente.py", ("pnf003_carga.json", "pnf003_carga_crudo.csv", "pnf004_recursos.csv")),
    ("04_seguridad.py", ("pnf005_006_seguridad.json", "pnf005_006_seguridad.csv")),
    ("05_zap_baseline.py", ("zap_baseline.json", "zap_baseline.html", "pnf007_zap_alertas.csv")),
)


def ejecutar(archivo):
    print(f"\nEjecutando {archivo}", flush=True)
    return subprocess.run([sys.executable, str(BASE / archivo)], cwd=BASE).returncode


def huella(ruta):
    if not ruta.exists():
        return None
    stat = ruta.stat()
    return stat.st_mtime_ns, stat.st_size


def preparar_usuarios(sesion, nombres, clave):
    """Actualiza exclusivamente las cuentas de prueba, incluso si ya existían."""
    ok, _, ids = sesion.call_kw("res.users", "search", [[["login", "in", list(nombres)]]])
    if not ok or not isinstance(ids, list) or len(ids) != 2 or len(set(ids)) != 2:
        raise RuntimeError("No se localizaron exactamente las dos cuentas de prueba esperadas.")
    ok, _, resultado = sesion.call_kw("res.users", "write", [ids, {"password": clave}])
    if not ok or resultado is not True:
        raise RuntimeError("No se pudo asignar la contraseña a las dos cuentas PNF.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sin-informe", action="store_true", help="Ejecutar pruebas sin regenerar el PDF.")
    args = parser.parse_args()
    requeridos = ["requests", "selenium"]
    if not args.sin_informe:
        requeridos += ["reportlab", "matplotlib"]
    faltantes = [nombre for nombre in requeridos if importlib.util.find_spec(nombre) is None]
    if faltantes:
        print("Faltan dependencias: " + ", ".join(faltantes), file=sys.stderr)
        print(f'Instala con: & "{sys.executable}" -m pip install -r "{BASE / "requirements.txt"}" reportlab matplotlib', file=sys.stderr)
        return 1

    # common lee estas variables al importarse; los subprocesos las heredan.
    os.environ["PNF_TEST_PASSWORD"] = secrets.token_urlsafe(24)
    from common import Sesion, ADMIN_USER, ADMIN_PASS, USER_BAS, USER_INV, TEST_PASS

    print("Iniciando Odoo y PostgreSQL. Docker Desktop debe estar abierto.", flush=True)
    try:
        subprocess.run(["docker", "compose", "up", "-d"], cwd=BASE.parent, check=True)
    except (OSError, subprocess.CalledProcessError):
        print("No se pudieron iniciar los contenedores. Revisa Docker Desktop.", file=sys.stderr)
        return 1

    sesion = None
    for intento in range(20):
        try:
            candidata = Sesion()
            respuesta = candidata.login(ADMIN_USER, ADMIN_PASS)
        except Exception:
            if intento < 19:
                time.sleep(3)
            continue
        if respuesta["ok"]:
            sesion = candidata
        break  # No repetir credenciales rechazadas y provocar un bloqueo.
    if sesion is None:
        print("No se pudo iniciar sesión automáticamente. Revisa URL, base y credenciales ODOO_USER/ODOO_PASS (predeterminadas: admin/admin).", file=sys.stderr)
        return 1

    if ejecutar("00_preparar_datos.py"):
        print("La preparación falló; se detiene la ejecución.", file=sys.stderr)
        return 1
    try:
        preparar_usuarios(sesion, (USER_BAS, USER_INV), TEST_PASS)
        for usuario in (USER_BAS, USER_INV):
            if not Sesion().login(usuario, TEST_PASS)["ok"]:
                raise RuntimeError("No se pudo verificar una cuenta PNF. Si hubo intentos fallidos previos, espera a que termine el bloqueo temporal y repite.")
    except Exception as error:
        # No imprimir respuestas RPC ni contraseñas.
        mensaje = str(error) if isinstance(error, RuntimeError) else "Error de conexión al preparar las cuentas PNF."
        print(mensaje, file=sys.stderr)
        return 1
    print("Cuentas PNF preparadas automáticamente. No necesitas introducir una contraseña PNF.", flush=True)

    fallidos = []
    for archivo, salidas in PRUEBAS:
        antes = {nombre: huella(RESULTADOS / nombre) for nombre in salidas}
        codigo = ejecutar(archivo)
        sin_actualizar = [nombre for nombre in salidas if huella(RESULTADOS / nombre) is None or huella(RESULTADOS / nombre) == antes[nombre]]
        if codigo or sin_actualizar:
            fallidos.append(archivo)
            print(f"Revisar {archivo}: código {codigo}; archivos sin actualizar: {', '.join(sin_actualizar) or 'ninguno'}.", file=sys.stderr)

    print(f"\nResultados en: {RESULTADOS}", flush=True)
    print("Un resultado 'No cumple' es un hallazgo de calidad, no necesariamente un error del script.", flush=True)
    print("PNF-008 requiere completar manualmente resultados/lista_chequeo_inspeccion.csv; revisa también equipo.json y lecciones.md.", flush=True)
    if fallidos:
        print("Hay errores de ejecución en: " + ", ".join(fallidos) + ". No se regenera el informe para evitar mezclar resultados antiguos con nuevos.", file=sys.stderr)
        return 1
    if not args.sin_informe:
        if ejecutar("generar_informe.py"):
            return 1
        print(f"PDF generado: {BASE / 'Informe_PNF_Odoo_Inventario.pdf'}", flush=True)
    print("Ejecución automática terminada. Revisa los resultados y las evidencias.", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nEjecución interrumpida.", file=sys.stderr)
        raise SystemExit(130)
