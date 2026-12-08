"""PNF-005 a PNF-006 – Seguridad: autenticación, autorización y confidencialidad (OWASP ASVS nivel 1, selección).

Se ejecuta SOLO contra su propio Odoo de pruebas. Cada verificación registra: esperado, observado y resultado
(Cumple / No cumple / Informativo). Un 'No cumple' no es un fallo del script: es un hallazgo para el informe.
Requiere haber ejecutado 00_preparar_datos.py (usuarios pnf_inventario y pnf_basico) y PNF_TEST_PASSWORD.
Salida: resultados/pnf005_006_seguridad.json y .csv
"""
import re
from common import *

FILAS = []


def reg(id_, criterio, prueba, esperado, observado, resultado, evidencia=""):
    FILAS.append({"id": id_, "criterio": criterio, "prueba": prueba, "esperado": esperado,
                  "observado": str(observado)[:300], "resultado": resultado, "evidencia": str(evidencia)[:300]})
    print(f"{id_:6s} {resultado:11s} {prueba}")


def msg_error(resp):
    e = resp.get("error") or {}
    return (e.get("data") or {}).get("message") or e.get("message") or ""


ESPERA = int(os.getenv("PNF_ESPERA_COOLDOWN", "70"))


def login_con_espera(login, clave, intentos=3):
    """Inicia sesión; si Odoo lo rechaza (p. ej. por bloqueo temporal tras fallos previos) espera y reintenta."""
    for i in range(intentos):
        s = Sesion()
        r = s.login(login, clave)
        if r["ok"]:
            return s, r
        if i < intentos - 1:
            print(f"   (no se pudo iniciar sesión como {login}; espero {ESPERA} s por si hay bloqueo temporal...)")
            time.sleep(ESPERA)
    return None, r


def autenticacion():
    C = "Autenticación"
    # A1 credenciales inválidas
    r = Sesion().login(USER_BAS, "clave-incorrecta-" + "x")
    reg("A1", C, "Login con contraseña incorrecta", "Acceso denegado, sin uid", f"ok={r['ok']}, mensaje={msg_error(r['resp'])!r}",
        "Cumple" if not r["ok"] else "No cumple")
    # A2 enumeración de usuarios
    a = Sesion().login(USER_BAS, "clave-incorrecta-x")
    b = Sesion().login("usuario_que_no_existe_pnf", "clave-incorrecta-x")
    ma, mb = msg_error(a["resp"]), msg_error(b["resp"])
    reg("A2", C, "Mensaje de error igual para usuario existente e inexistente", "Mensajes idénticos (no revela qué usuarios existen)",
        f"existente={ma!r}; inexistente={mb!r}", "Cumple" if ma == mb else "No cumple")
    # A4 cierre de sesión invalida la cookie
    s, _ = login_con_espera(USER_BAS, TEST_PASS)
    if not s:
        reg("A4", C, "Reutilizar la cookie de sesión tras cerrar sesión", "Rechazada", "no se pudo iniciar sesión para preparar la prueba", "No evaluada")
    else:
        antes, _, _ = s.call_kw("res.partner", "search_count", [[]])
        cookie = dict(s.s.cookies)
        s.s.post(f"{BASE_URL}/web/session/destroy", json={"jsonrpc": "2.0", "method": "call", "params": {}}, timeout=30)
        s2 = Sesion()
        s2.s.cookies.update(cookie)
        despues, _, det = s2.call_kw("res.partner", "search_count", [[]])
        reg("A4", C, "Reutilizar la cookie de sesión tras cerrar sesión", "Rechazada", f"antes (sesión válida)={antes}, después de cerrar={despues}",
            "No evaluada" if not antes else ("Cumple" if not despues else "No cumple"))
    # A5 sin sesión
    ok_, _, det = Sesion().call_kw("product.template", "search_read", [[]], {"limit": 1})
    reg("A5", C, "Consulta de productos sin iniciar sesión", "Rechazada", f"ok={ok_}", "Cumple" if not ok_ else "No cumple")
    # A6 credencial por defecto
    r = Sesion().login("admin", "admin")
    m = msg_error(r["resp"]).lower()
    bloqueado = any(k in m for k in ("too many", "cooldown", "demasiados", "bloque", "wait"))
    reg("A6", C, "Ingreso con la credencial por defecto admin / admin", "Rechazado", f"ok={r['ok']}, mensaje={m[:80]!r}",
        "No evaluada" if (bloqueado and not r["ok"]) else ("Cumple" if not r["ok"] else "No cumple"),
        "la cuenta administradora usa la contraseña por defecto" if r["ok"] else "")


def fuerza_bruta():
    C = "Autenticación"
    # A3 fuerza bruta
    tiempos, bloqueado = [], False
    for i in range(15):
        x = Sesion().login(USER_BAS, f"intento-{i}")
        tiempos.append(x["ms"])
    ok = Sesion().login(USER_BAS, TEST_PASS)
    bloqueado = not ok["ok"]
    motivo = msg_error(ok["resp"])[:100]
    recupera = None
    if bloqueado:
        print(f"   (Odoo bloqueó el login tras los fallos: {motivo!r}; espero {ESPERA} s para ver si se recupera)")
        time.sleep(ESPERA)
        recupera = Sesion().login(USER_BAS, TEST_PASS)["ok"]
    crece = tiempos[-1] > 3 * (sum(tiempos[:3]) / 3) and tiempos[-1] > 1000
    reg("A3", C, "15 intentos fallidos seguidos y luego login correcto", "Bloqueo de cuenta o retardo progresivo",
        f"login correcto posterior: {'bloqueado (' + motivo + ')' if bloqueado else 'permitido'}; tras esperar {ESPERA} s: {'recuperado' if recupera else ('sigue bloqueado' if recupera is False else 'n/a')}; 1.º={tiempos[0]:.0f} ms, 15.º={tiempos[-1]:.0f} ms",
        "Cumple" if (bloqueado or crece) else "No cumple", "bloqueo temporal observado" if bloqueado else ("sin bloqueo ni retardo" if not crece else "retardo observado"))


def autorizacion():
    C = "Autorización"
    bas, _ = login_con_espera(USER_BAS, TEST_PASS)
    inv, _ = login_con_espera(USER_INV, TEST_PASS)
    if not (bas and inv):
        reg("Z0", C, "Iniciar sesión con los usuarios de prueba", "Posible", "no se pudo iniciar sesión; ejecute 00_preparar_datos.py o espere 1 minuto y repita", "No evaluada")
        return
    adm = admin()
    casos = [  # id, sesión, descripción, modelo, método, args, kwargs, debe_permitir
        ("Z1", bas, "Empleado básico lee existencias (stock.quant)", "stock.quant", "search_read", [[]], {"limit": 1}, False),
        ("Z2", bas, "Empleado básico crea una regla de reabastecimiento", "stock.warehouse.orderpoint", "create", [[{"product_id": 1, "location_id": 1}]], {}, False),
        ("Z3", bas, "Empleado básico lee parámetros del sistema (ir.config_parameter)", "ir.config_parameter", "search_read", [[]], {"limit": 1}, False),
        ("Z4", bas, "Empleado básico crea un usuario", "res.users", "create", [[{"name": "X", "login": "pnf_intruso"}]], {}, False),
        ("Z5", inv, "Usuario de Inventario lee existencias", "stock.quant", "search_read", [[]], {"limit": 1}, True),
        ("Z6", inv, "Usuario de Inventario crea un usuario", "res.users", "create", [[{"name": "X", "login": "pnf_intruso2"}]], {}, False),
        ("Z7", inv, "Usuario de Inventario lee parámetros del sistema", "ir.config_parameter", "search_read", [[]], {"limit": 1}, False),
        ("Z9", adm, "Administrador lee existencias (control)", "stock.quant", "search_read", [[]], {"limit": 1}, True),
    ]
    for id_, ses, desc, mod, met, a, k, debe in casos:
        ok, _, det = ses.call_kw(mod, met, a, k)
        causa = (det.get("data") or {}).get("name", "") if isinstance(det, dict) else ""
        reg(id_, C, desc, "Permitido" if debe else "Denegado (AccessError)", f"{'permitido' if ok else 'denegado ' + causa}",
            "Cumple" if ok == debe else "No cumple")
        if ok and not debe and met == "create":  # limpieza si se creó algo indebido
            adm.call_kw(mod, "unlink", [det if isinstance(det, list) else [det]])
    # Z8 escalada de privilegios: el usuario de Inventario intenta darse el grupo de administración
    ok, _, g = adm.call_kw("ir.model.data", "search_read", [[["module", "=", "base"], ["name", "=", "group_system"]]], {"fields": ["res_id"], "limit": 1})
    gid = g[0]["res_id"] if ok and g else None
    ok_w, _, det = inv.call_kw("res.users", "write", [[inv.uid], {"groups_id": [[4, gid]]}]) if gid else (False, 0, "sin grupo")
    reg("Z8", C, "Usuario de Inventario se asigna el grupo de administración (escalada de privilegios)", "Denegado", "permitido" if ok_w else "denegado",
        "Cumple" if not ok_w else "No cumple")
    if ok_w:
        adm.call_kw("res.users", "write", [[inv.uid], {"groups_id": [[3, gid]]}])


def confidencialidad():
    C = "Confidencialidad"
    _s, r = login_con_espera(USER_BAS, TEST_PASS)
    if not _s:
        for i_, n_ in (("C1", "Cookie de sesión con HttpOnly"), ("C2", "Cookie de sesión con SameSite"), ("C3", "Cookie de sesión con atributo Secure")):
            reg(i_, C, n_, "Presente", "no hubo sesión de la que leer la cookie", "No evaluada")
        r = None
    if r is not None:
        set_cookie = r["raw"].raw.headers.getlist("Set-Cookie") if hasattr(r["raw"].raw.headers, "getlist") else [r["raw"].headers.get("Set-Cookie", "")]
        ck = " | ".join(set_cookie)
        for id_, flag, esp in [("C1", "HttpOnly", "Cookie de sesión con HttpOnly"), ("C2", "SameSite", "Cookie de sesión con SameSite")]:
            reg(id_, C, esp, flag + " presente", "presente" if flag.lower() in ck.lower() else "ausente",
                "Cumple" if flag.lower() in ck.lower() else "No cumple", ck[:200])
    if r is not None: reg("C3", C, "Cookie de sesión con atributo Secure", "Secure presente (en HTTPS)", "presente" if "secure" in ck.lower() else "ausente",
        "Cumple" if "secure" in ck.lower() else ("Informativo" if BASE_URL.startswith("http://") else "No cumple"),
        "El entorno local usa HTTP; Secure solo aplica con HTTPS" if BASE_URL.startswith("http://") else "")
    h = requests.get(f"{BASE_URL}/web/login", timeout=30).headers
    for id_, nombre in [("C4", "X-Content-Type-Options"), ("C5", "X-Frame-Options"), ("C6", "Content-Security-Policy"),
                        ("C7", "Referrer-Policy"), ("C8", "Strict-Transport-Security")]:
        val = h.get(nombre)
        res = "Cumple" if val else ("Informativo" if nombre == "Strict-Transport-Security" and BASE_URL.startswith("http://") else "No cumple")
        reg(id_, C, f"Cabecera {nombre}", "Presente", val or "ausente", res)
    srv = h.get("Server", "")
    reg("C9", C, "La cabecera Server no revela versiones", "Sin versión", srv or "ausente",
        "Cumple" if not re.search(r"\d", srv) else "No cumple", srv)
    # exposición de administración
    for id_, ruta, desc in [("C10", "/web/database/selector", "Selector de bases de datos accesible sin sesión"),
                            ("C11", "/web/database/manager", "Gestor de bases de datos accesible sin sesión")]:
        c = requests.get(BASE_URL + ruta, timeout=30, allow_redirects=False).status_code
        reg(id_, C, desc, "No accesible (403/404)", f"HTTP {c}", "Cumple" if c in (403, 404) else "No cumple")
    lista = requests.post(f"{BASE_URL}/web/database/list", json={"jsonrpc": "2.0", "method": "call", "params": {}}, timeout=30).json()
    reg("C12", C, "Lista de bases de datos expuesta por /web/database/list", "No expuesta", "expuesta" if "result" in lista else "no expuesta",
        "Cumple" if "result" not in lista else "No cumple", str(lista.get("result"))[:100])
    t, _ = login_con_espera(USER_BAS, TEST_PASS)
    _, _, det = (t or Sesion()).call_kw("modelo.inexistente", "read", [[1]])
    x = json.dumps(det)
    reg("C13", C, "Errores sin traza interna del servidor", "Sin 'Traceback' en la respuesta", "con traza" if "Traceback" in x else "sin traza",
        "Cumple" if "Traceback" not in x else "No cumple")


def main():
    if not TEST_PASS:
        raise SystemExit("Defina PNF_TEST_PASSWORD (la misma usada en 00_preparar_datos.py).")
    # Orden pensado para no contaminar: primero lo que necesita sesiones válidas; la fuerza bruta (15 fallos) AL FINAL.
    confidencialidad()
    autorizacion()
    autenticacion()
    fuerza_bruta()
    FILAS.sort(key=lambda f: ({"A": 0, "Z": 1, "C": 2}.get(f["id"][0], 3), int(re.sub(r"\D", "", f["id"]) or 0)))
    cum = sum(1 for f in FILAS if f["resultado"] == "Cumple")
    nocum = sum(1 for f in FILAS if f["resultado"] == "No cumple")
    guardar_json("pnf005_006_seguridad.json", {"entorno": entorno(), "verificaciones": FILAS, "cumple": cum, "no_cumple": nocum, "no_evaluadas": sum(1 for f in FILAS if f["resultado"] == "No evaluada")})
    guardar_csv("pnf005_006_seguridad.csv", FILAS, ["id", "criterio", "prueba", "esperado", "observado", "resultado", "evidencia"])
    print(f"\n{len(FILAS)} verificaciones: {cum} cumplen, {nocum} no cumplen, {sum(1 for f in FILAS if f['resultado']=='Informativo')} informativas, {sum(1 for f in FILAS if f['resultado']=='No evaluada')} no evaluadas")


if __name__ == "__main__":
    main()
