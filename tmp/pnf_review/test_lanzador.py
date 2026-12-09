import ast
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "no_funcional/ejecutar_todo.py"
spec = importlib.util.spec_from_file_location("lanzador", PATH)
lanzador = importlib.util.module_from_spec(spec)
spec.loader.exec_module(lanzador)


class TestLanzador(unittest.TestCase):
    def test_solo_actualiza_cuentas_de_prueba(self):
        sesion = Mock()
        sesion.call_kw.side_effect = [(True, 1, [31, 32]), (True, 1, True)]
        lanzador.preparar_usuarios(sesion, ("pnf_basico", "pnf_inventario"), "clave-de-prueba")
        self.assertEqual(sesion.call_kw.call_args_list[0].args, (
            "res.users", "search", [[["login", "in", ["pnf_basico", "pnf_inventario"]]]]
        ))
        self.assertEqual(sesion.call_kw.call_args_list[1].args, (
            "res.users", "write", [[31, 32], {"password": "clave-de-prueba"}]
        ))

    def test_no_modifica_usuarios_si_falta_una_cuenta(self):
        sesion = Mock()
        sesion.call_kw.return_value = (True, 1, [31])
        with self.assertRaises(RuntimeError):
            lanzador.preparar_usuarios(sesion, ("pnf_basico", "pnf_inventario"), "clave")
        self.assertEqual(sesion.call_kw.call_count, 1)

    def test_no_modifica_ids_duplicados(self):
        sesion = Mock()
        sesion.call_kw.return_value = (True, 1, [31, 31])
        with self.assertRaises(RuntimeError):
            lanzador.preparar_usuarios(sesion, ("pnf_basico", "pnf_inventario"), "clave")
        self.assertEqual(sesion.call_kw.call_count, 1)

    def test_fallo_al_cambiar_clave_se_propaga(self):
        sesion = Mock()
        sesion.call_kw.side_effect = [(True, 1, [31, 32]), (False, 1, {})]
        with self.assertRaises(RuntimeError):
            lanzador.preparar_usuarios(sesion, ("pnf_basico", "pnf_inventario"), "clave")

    def test_detecta_archivos_nuevos_y_actualizados(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "resultado.json"
            self.assertIsNone(lanzador.huella(path))
            path.write_text("{}")
            antes = lanzador.huella(path)
            path.write_text('{"nuevo": true}')
            self.assertNotEqual(antes, lanzador.huella(path))

    def test_codigo_y_cobertura_del_lanzador(self):
        ast.parse(PATH.read_text(encoding="utf-8"))
        ast.parse((ROOT / "no_funcional/generar_informe.py").read_text(encoding="utf-8"))
        self.assertEqual(len(lanzador.PRUEBAS), 5)
        self.assertEqual(lanzador.PRUEBAS[-1][0], "05_zap_baseline.py")
        self.assertFalse((ROOT / "no_funcional/run_all.py").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
