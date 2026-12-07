"""PNF-002 – Tiempo de carga de pantallas en el navegador (Selenium + Navigation Timing).

Para cada pantalla se mide: (a) tiempo hasta que la vista es visible y tiene datos (cronómetro de Python alrededor
de driver.get + espera de selector) y (b) DOMContentLoaded y load del API Navigation Timing.
Por pantalla: 10 mediciones tras 1 de calentamiento. Salida: resultados/pnf002_navegador.json (+ _crudo.csv)
Si una pantalla no carga (ruta o selector distinto en su versión), queda registrada como error y el resto continúa.
Variables: HEADLESS=1 para no abrir ventana.
"""
from common import *
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support import expected_conditions as EC
from selenium.webdriver.support.ui import WebDriverWait

N = int(os.getenv("PNF_N_NAVEGADOR", "10"))
HEADLESS = os.getenv("HEADLESS", "0") == "1"
PANTALLAS = [  # (nombre, ruta, selector CSS de "ya hay contenido")
    ("P1 Lista de productos", "/odoo/action-stock.product_template_action_product?view_type=list", ".o_list_view .o_data_row"),
    ("P2 Ficha de producto", "/odoo/action-stock.product_template_action_product/{pid}", ".o_form_view .o_field_widget[name='name']"),
    ("P3 Ajustes de inventario", "/odoo/action-stock.action_view_inventory_tree", ".o_list_view .o_data_row, .o_view_nocontent"),
    ("P4 Reglas de reabastecimiento", "/odoo/action-stock.action_orderpoint", ".o_list_view .o_data_row, .o_view_nocontent"),
    ("P5 Transferencias", "/odoo/action-stock.action_picking_tree_all", ".o_list_view .o_data_row, .o_view_nocontent"),
]


def main():
    s = admin()
    ok, _, ids = s.call_kw("product.template", "search", [[["name", "ilike", "PNF-"]]], {"limit": 1})
    pid = ids[0] if ok and ids else 1
    opts = Options()
    if HEADLESS:
        opts.add_argument("--headless=new")
    opts.add_argument("--window-size=1600,1000")
    drv = webdriver.Chrome(options=opts)
    salida = {"entorno": entorno(), "navegador": None, "n_por_pantalla": N, "pantallas": {}}
    crudo = []
    try:
        salida["navegador"] = drv.capabilities.get("browserVersion")
        drv.get(f"{BASE_URL}/web/login?db={DB}")
        WebDriverWait(drv, 20).until(EC.visibility_of_element_located((By.CSS_SELECTOR, "input[name='login']"))).send_keys(ADMIN_USER)
        drv.find_element(By.CSS_SELECTOR, "input[name='password']").send_keys(ADMIN_PASS)
        drv.find_element(By.CSS_SELECTOR, "button[type='submit']").click()
        WebDriverWait(drv, 30).until(EC.presence_of_element_located((By.CSS_SELECTOR, ".o_navbar, .o_main_navbar")))
        for nombre, ruta, sel in PANTALLAS:
            url = BASE_URL + ruta.format(pid=pid)
            visibles, dcl, load, err = [], [], [], 0
            for i in range(N + 1):  # la primera es calentamiento
                try:
                    drv.get("about:blank")
                    t0 = time.perf_counter()
                    drv.get(url)
                    WebDriverWait(drv, 30).until(EC.presence_of_element_located((By.CSS_SELECTOR, sel)))
                    ms = (time.perf_counter() - t0) * 1000
                    nav = drv.execute_script("const n=performance.getEntriesByType('navigation')[0];"
                                             "return n?[n.domContentLoadedEventEnd,n.loadEventEnd]:[null,null]")
                    ok_i = True
                except Exception as e:
                    ms, nav, ok_i = None, [None, None], False
                if i == 0:
                    continue
                crudo.append({"pantalla": nombre, "n": i, "ms_visible": None if ms is None else round(ms, 1),
                              "dcl_ms": nav[0], "load_ms": nav[1], "ok": ok_i})
                if ok_i:
                    visibles.append(ms)
                    if nav[0] is not None: dcl.append(nav[0])
                    if nav[1] is not None: load.append(nav[1])
                else:
                    err += 1
            salida["pantallas"][nombre] = {"url": url, "visible": resumen(visibles, N, err),
                                           "dom_content_loaded_media": round(statistics.mean(dcl), 1) if dcl else None,
                                           "load_media": round(statistics.mean(load), 1) if load else None}
            r = salida["pantallas"][nombre]["visible"]
            print(f"{nombre:34s} visible: media={r.get('media')} ms  p95={r.get('p95')} ms  errores={err}/{N}")
            if err == N:
                drv.save_screenshot(str(RES / f"pnf002_error_{nombre[:2]}.png"))
    finally:
        drv.quit()
    guardar_json("pnf002_navegador.json", salida)
    guardar_csv("pnf002_navegador_crudo.csv", crudo, ["pantalla", "n", "ms_visible", "dcl_ms", "load_ms", "ok"])


if __name__ == "__main__":
    main()
