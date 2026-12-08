# Pruebas no funcionales – Odoo 18 Inventario (Entrega 3)

Factores: **Eficiencia del desempeño** y **Seguridad** (ISO/IEC 25010), seis criterios, ocho escenarios PNF-001 a PNF-008.
Corre sobre el mismo Odoo local del proyecto (`docker-compose.yml`). **Solo contra su entorno de pruebas.**

## Preparación (una vez)
```
pip install -r requirements.txt reportlab matplotlib
set PNF_TEST_PASSWORD=ElijaUnaClave123     (Windows: set / PowerShell: $env:PNF_TEST_PASSWORD="...")
set ODOO_URL=http://localhost:8069  set ODOO_DB=calidad  set ODOO_USER=admin  set ODOO_PASS=admin
```
No suba contraseñas al repositorio. Cierre otros programas pesados y deje solo Odoo y PostgreSQL corriendo.

## Ejecución (en este orden)
| Paso | Comando | Escenario | Tarda |
|---|---|---|---|
| 0 | `python 00_preparar_datos.py` | datos: 200 productos, 20 reglas, 2 usuarios | 1–2 min |
| 1 | `python 01_tiempos_respuesta.py` | PNF-001 tiempos de respuesta | 1 min |
| 2 | `python 02_tiempos_navegador.py` (HEADLESS=1 opcional) | PNF-002 carga de pantallas en Chrome | 2 min |
| 3 | `python 03_carga_concurrente.py` | PNF-003 carga y PNF-004 recursos | 3–5 min |
| 4 | `python 04_seguridad.py` | PNF-005 y PNF-006 seguridad | 1 min |
| 5 | `python 05_zap_baseline.py` | PNF-007 OWASP ZAP (requiere Docker) | 5–10 min |
| 6 | Llenar `instrumentos/lista_chequeo_inspeccion.csv` a mano y guardarlo en `resultados/` | PNF-008 inspección | 20 min |
| 7 | Enviar el cuestionario (`instrumentos/cuestionario_percepcion.md`) y guardar el CSV como `resultados/respuestas_percepcion.csv` con las columnas renombradas Q1…Q7 | indagación (opcional) | 1 día |
| 8 | Completar `equipo.json` y `lecciones.md` | | 15 min |
| 9 | `python generar_informe.py` | genera `Informe_PNF_Odoo_Inventario.pdf` con sus datos reales | 1 min |

`run_all.py` ejecuta los pasos 1 a 4 seguidos. Cada script avisa con un mensaje claro si algo no corresponde a su versión de Odoo
(ruta, selector o método distintos): la operación queda como error y las demás siguen.
Tome capturas (Chrome DevTools > Network, consola de cada script, informe de ZAP) y guárdelas en `resultados/evidencia/` para el Anexo.
Repita las pruebas 3 veces en horarios distintos si el tiempo lo permite y conserve la mediana.
