import ast
import importlib
import pathlib
import unittest

APP_ROOT = pathlib.Path(__file__).resolve().parents[1]


class TestAppStructure(unittest.TestCase):
    def test_hooks_declares_no_erpnext_and_valid_spa_route(self):
        hooks = importlib.import_module("ropi_pos_2.hooks")
        self.assertEqual(hooks.app_name, "ropi_pos_2")
        self.assertEqual(hooks.required_apps, [])
        self.assertIn(
            {"from_route": "/ropi-pos-2/<path:app_path>", "to_route": "ropi-pos-2"},
            hooks.website_route_rules,
        )

    def test_install_defines_three_pos2_roles(self):
        install = importlib.import_module("ropi_pos_2.install")
        self.assertEqual(
            install.ALL_ROLES,
            ("POS 2 Admin", "POS 2 Manager", "POS 2 Cashier"),
        )

    def test_no_erpnext_or_hrms_imports_anywhere_in_app(self):
        forbidden = {"erpnext", "hrms"}
        for py_file in APP_ROOT.rglob("*.py"):
            if "tests" in py_file.parts:
                continue
            tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    roots = {alias.name.split(".")[0] for alias in node.names}
                elif isinstance(node, ast.ImportFrom) and node.module:
                    roots = {node.module.split(".")[0]}
                else:
                    continue
                self.assertFalse(
                    roots & forbidden,
                    f"Forbidden import {roots & forbidden} in {py_file}",
                )
