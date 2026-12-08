"""Utilidades comunes de las pruebas no funcionales (PNF) de Odoo 18 Inventario.

Variables de entorno (las mismas del proyecto):
  ODOO_URL (http://localhost:8069), ODOO_DB (calidad), ODOO_USER (admin), ODOO_PASS (admin)
  PNF_TEST_PASSWORD  contraseña que se asigna a los usuarios de prueba (la elige usted)
  ODOO_CONTAINER     nombre del contenedor de Odoo (opcional; se detecta solo)
Los resultados se escriben en ./resultados/.
"""
import csv, json, math, os, pathlib, statistics, time
import requests

BASE_URL = os.getenv("ODOO_URL", "http://localhost:8069").rstrip("/")
DB = os.getenv("ODOO_DB", "calidad")
ADMIN_USER = os.getenv("ODOO_USER", "admin")
ADMIN_PASS = os.getenv("ODOO_PASS", "admin")
TEST_PASS = os.getenv("PNF_TEST_PASSWORD", "")
USER_INV = "pnf_inventario"      # usuario con grupo Inventario / Usuario
USER_BAS = "pnf_basico"          # empleado interno sin grupos de Inventario
RES = pathlib.Path(__file__).resolve().parent / "resultados"
RES.mkdir(exist_ok=True)
TIMEOUT = 60


class RpcError(Exception):
    pass


class Sesion:
    """Sesión web de Odoo (cookie de sesión) con llamadas JSON-RPC cronometradas."""

    def __init__(self):
        self.s = requests.Session()
        self.uid = None

    def login(self, login, password):
        t0 = time.perf_counter()
        r = self.s.post(f"{BASE_URL}/web/session/authenticate", timeout=TIMEOUT, json={
            "jsonrpc": "2.0", "method": "call",
            "params": {"db": DB, "login": login, "password": password}})
        ms = (time.perf_counter() - t0) * 1000
        data = r.json()
        res = data.get("result") or {}
        self.uid = res.get("uid") or None
        return {"ok": bool(self.uid), "ms": ms, "http": r.status_code, "resp": data, "raw": r}

    def call_kw(self, model, method, args=None, kwargs=None):
        """Devuelve (ok, ms, resultado_o_error)."""
        t0 = time.perf_counter()
        try:
            r = self.s.post(f"{BASE_URL}/web/dataset/call_kw/{model}/{method}", timeout=TIMEOUT, json={
                "jsonrpc": "2.0", "method": "call",
                "params": {"model": model, "method": method, "args": args or [], "kwargs": kwargs or {}}})
            ms = (time.perf_counter() - t0) * 1000
            data = r.json()
        except Exception as e:  # red caída, timeout, respuesta no JSON
            return False, (time.perf_counter() - t0) * 1000, {"exception": repr(e)}
        if "error" in data:
            return False, ms, data["error"]
        return True, ms, data.get("result")

    def get(self, ruta):
        t0 = time.perf_counter()
        try:
            r = self.s.get(f"{BASE_URL}{ruta}", timeout=TIMEOUT)
            return r.status_code < 400, (time.perf_counter() - t0) * 1000, r
        except Exception as e:
            return False, (time.perf_counter() - t0) * 1000, e


def admin():
    s = Sesion()
    r = s.login(ADMIN_USER, ADMIN_PASS)
    if not r["ok"]:
        raise SystemExit(f"No se pudo iniciar sesión como {ADMIN_USER} en {BASE_URL} (db={DB}). "
                         f"Revise ODOO_URL, ODOO_DB, ODOO_USER y ODOO_PASS.")
    return s


def percentil(v, p):
    """Percentil por rango más cercano."""
    if not v:
        return None
    v = sorted(v)
    k = max(1, math.ceil(p / 100 * len(v)))
    return v[k - 1]


def resumen(ms_ok, n_total, n_err):
    """Estadísticos de tiempo de respuesta (ms) y tasa de error."""
    d = {"n": n_total, "errores": n_err, "error_pct": round(100 * n_err / n_total, 2) if n_total else None}
    if ms_ok:
        d.update(media=round(statistics.mean(ms_ok), 1), mediana=round(statistics.median(ms_ok), 1),
                 p95=round(percentil(ms_ok, 95), 1), desv=round(statistics.pstdev(ms_ok), 1),
                 min=round(min(ms_ok), 1), max=round(max(ms_ok), 1))
    return d


def guardar_json(nombre, obj):
    (RES / nombre).write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


def guardar_csv(nombre, filas, campos):
    with open(RES / nombre, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=campos, extrasaction="ignore")
        w.writeheader()
        w.writerows(filas)


def entorno():
    """Metadatos del entorno para anexar al informe."""
    import platform
    d = {"fecha": time.strftime("%Y-%m-%d %H:%M:%S"), "url": BASE_URL, "db": DB,
         "so_cliente": platform.platform(), "python": platform.python_version(),
         "cpu_logicas_cliente": os.cpu_count()}
    try:
        r = requests.post(f"{BASE_URL}/web/webclient/version_info", json={"jsonrpc": "2.0", "method": "call", "params": {}}, timeout=15)
        d["odoo"] = r.json().get("result")
    except Exception as e:
        d["odoo"] = f"no disponible: {e!r}"
    return d


def ops_consulta(s):
    """Operaciones de Inventario medidas (nombre -> función que devuelve (ok, ms, res))."""
    ok, _, ids = s.call_kw("product.template", "search", [[["name", "ilike", "PNF-"]]], {"limit": 5})
    if not ok or not ids:
        ok, _, ids = s.call_kw("product.template", "search", [[]], {"limit": 5})
    pid = ids[0] if ok and ids else 1
    spec_prod = {"name": {}, "list_price": {}, "default_code": {}, "categ_id": {"fields": {"display_name": {}}}}
    return {
        "O1 Listar productos (80)": lambda: s.call_kw("product.template", "web_search_read", [],
            {"domain": [], "specification": spec_prod, "limit": 80, "offset": 0}),
        "O2 Buscar producto por texto": lambda: s.call_kw("product.template", "web_search_read", [],
            {"domain": [["name", "ilike", "PNF-Producto-01"]], "specification": spec_prod, "limit": 80}),
        "O3 Abrir ficha de producto": lambda: s.call_kw("product.template", "web_read", [[pid]],
            {"specification": {"name": {}, "list_price": {}, "standard_price": {}, "default_code": {}, "categ_id": {"fields": {"display_name": {}}}, "qty_available": {}}}),
        "O4 Consultar existencias (80)": lambda: s.call_kw("stock.quant", "web_search_read", [],
            {"domain": [["location_id.usage", "=", "internal"]], "specification": {"product_id": {"fields": {"display_name": {}}}, "location_id": {"fields": {"display_name": {}}}, "quantity": {}}, "limit": 80}),
        "O5 Listar reglas de reabastecimiento": lambda: s.call_kw("stock.warehouse.orderpoint", "web_search_read", [],
            {"domain": [], "specification": {"product_id": {"fields": {"display_name": {}}}, "product_min_qty": {}, "product_max_qty": {}}, "limit": 80}),
        "O6 Cargar la aplicación (HTML)": lambda: s.get("/odoo"),
    }


def op_escritura(s):
    """Crear + eliminar un producto (dos llamadas; se mide la creación)."""
    ok, ms, nid = s.call_kw("product.template", "create", [[{"name": "PNF-temporal", "list_price": 10.0}]])
    if ok:
        s.call_kw("product.template", "unlink", [nid if isinstance(nid, list) else [nid]])
    return ok, ms, nid
