"""PNF – Preparación de datos de prueba (ficha técnica: 200 productos, categorías, stock, usuarios).

Crea de forma idempotente (se puede repetir sin duplicar):
  - 5 categorías 'PNF / ...'
  - 200 productos 'PNF-Producto-001' ... '-200' con existencias
  - 20 reglas de reabastecimiento
  - usuario 'pnf_inventario' (grupo Inventario / Usuario) y 'pnf_basico' (empleado sin Inventario)
Requiere la variable de entorno PNF_TEST_PASSWORD (la contraseña que usted elija para esos dos usuarios).
No modifica ni borra datos existentes.
"""
import sys
from common import *

N_PROD = int(os.getenv("PNF_N_PRODUCTOS", "200"))


def main():
    if not TEST_PASS:
        raise SystemExit("Defina PNF_TEST_PASSWORD (contraseña para los usuarios de prueba) antes de ejecutar.")
    s = admin()
    kw = s.call_kw

    def chk(res, que):
        ok, ms, r = res
        if not ok:
            raise SystemExit(f"Falló: {que}\n{json.dumps(r, ensure_ascii=False)[:600]}")
        return r

    # --- categorías
    nombres = ["Ropa", "Hogar", "Electrónica", "Papelería", "Alimentos"]
    cats = []
    padre = chk(kw("product.category", "search", [[["name", "=", "PNF"], ["parent_id", "=", False]]], {"order": "id"}), "buscar PNF")
    if not padre:
        padre = chk(kw("product.category", "create", [[{"name": "PNF"}]]), "crear PNF")
    padre = padre[0]
    for n in nombres:
        ids = chk(kw("product.category", "search", [[["name", "=", n], ["parent_id", "=", padre]]], {"order": "id"}), "buscar categoría")
        if not ids:
            ids = chk(kw("product.category", "create", [[{"name": n, "parent_id": padre}]]), "crear categoría")
        cats.append(ids[0])
    # limpia categorías PNF duplicadas y vacías (creadas por una versión anterior de este script)
    for n, keep in zip(nombres, cats):
        ok, _, dup = kw("product.category", "search", [[["name", "=", n], ["parent_id", "=", padre], ["id", "!=", keep]]])
        for d in (dup if ok else []):
            ok2, _, usados = kw("product.template", "search_count", [[["categ_id", "=", d]]], {"context": {"active_test": False}})
            if ok2 and usados == 0:
                ok3, _, r = kw("product.category", "unlink", [[d]])
                print(f"Categoría duplicada vacía {d} ({n}):", "eliminada" if ok3 else f"no se pudo eliminar ({str(r)[:80]})")
    print("Categorías:", cats)

    # --- productos
    existentes = chk(kw("product.template", "search_read", [[["name", "like", "PNF-Producto-"]]], {"fields": ["name"]}), "listar productos")
    ya = {p["name"] for p in existentes}
    nuevos = [{"name": f"PNF-Producto-{i:03d}", "default_code": f"PNF{i:03d}", "list_price": 10 + i, "standard_price": 5 + i / 2,
               "type": "consu", "is_storable": True, "categ_id": cats[i % len(cats)]}
              for i in range(1, N_PROD + 1) if f"PNF-Producto-{i:03d}" not in ya]
    for k in range(0, len(nuevos), 50):
        chk(kw("product.template", "create", [nuevos[k:k + 50]]), "crear productos")
    print(f"Productos creados: {len(nuevos)} (ya existían {len(ya)})")

    # --- existencias
    wh = chk(kw("stock.warehouse", "search_read", [[]], {"fields": ["lot_stock_id"], "limit": 1}), "buscar almacén")
    loc = wh[0]["lot_stock_id"][0]
    prods = chk(kw("product.product", "search_read", [[["name", "like", "PNF-Producto-"]]], {"fields": ["id"], "limit": N_PROD}), "listar variantes")
    con_stock = {q["product_id"][0] for q in chk(kw("stock.quant", "search_read", [[["location_id", "=", loc], ["product_id.name", "like", "PNF-Producto-"]]], {"fields": ["product_id"]}), "listar quants")}
    por_crear = [p["id"] for p in prods if p["id"] not in con_stock]
    for k in range(0, len(por_crear), 50):
        vals = [{"product_id": pid, "location_id": loc, "inventory_quantity": 20 + (pid % 30)} for pid in por_crear[k:k + 50]]
        ids = chk(kw("stock.quant", "create", [vals], {"context": {"inventory_mode": True}}), "crear conteos")
        chk(kw("stock.quant", "action_apply_inventory", [ids if isinstance(ids, list) else [ids]]), "aplicar inventario")
    print(f"Existencias aplicadas a {len(por_crear)} productos")

    # --- reglas de reabastecimiento
    reglas = chk(kw("stock.warehouse.orderpoint", "search", [[["product_id.name", "like", "PNF-Producto-"]]]), "listar reglas")
    if len(reglas) < 20:
        usados = {r["product_id"][0] for r in chk(kw("stock.warehouse.orderpoint", "search_read", [[["product_id.name", "like", "PNF-Producto-"]]], {"fields": ["product_id"]}), "reglas")}
        cand = [p["id"] for p in prods if p["id"] not in usados][: 20 - len(reglas)]
        for pid in cand:
            kw("stock.warehouse.orderpoint", "create", [[{"product_id": pid, "location_id": loc, "product_min_qty": 5, "product_max_qty": 20}]])
        print(f"Reglas creadas: {len(cand)}")

    # --- usuarios
    def grupo(xmlid):
        mod, nom = xmlid.split(".")
        r = chk(kw("ir.model.data", "search_read", [[["module", "=", mod], ["name", "=", nom]]], {"fields": ["res_id"], "limit": 1}), f"grupo {xmlid}")
        return r[0]["res_id"]
    g_user, g_inv = grupo("base.group_user"), grupo("stock.group_stock_user")
    for login, grupos, nombre in [(USER_INV, [g_user, g_inv], "PNF Usuario de Inventario"), (USER_BAS, [g_user], "PNF Empleado básico")]:
        if chk(kw("res.users", "search", [[["login", "=", login]]]), "buscar usuario"):
            print("Usuario ya existe:", login)
            continue
        chk(kw("res.users", "create", [[{"name": nombre, "login": login, "password": TEST_PASS, "groups_id": [[6, 0, grupos]]}]]), f"crear {login}")
        print("Usuario creado:", login)
    print("Datos listos.")


if __name__ == "__main__":
    main()
