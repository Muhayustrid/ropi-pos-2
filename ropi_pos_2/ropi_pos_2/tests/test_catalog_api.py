import inspect
import io
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
import frappe.app
from frappe.sessions import clear_sessions
from frappe.tests import IntegrationTestCase
from frappe.utils.password import update_password
from werkzeug.test import Client
from werkzeug.wrappers import Response

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import PNG_BYTES, _disk_path
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_order


class TestCatalogApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("CAT-A", "Catalog Outlet A")
		self.outlet_b = make_outlet("CAT-B", "Catalog Outlet B")

		self.cashier_a = make_user("pos2-cat-cashier-a@example.com")
		self.manager_a = make_user("pos2-cat-manager-a@example.com")
		self.manager_b = make_user("pos2-cat-manager-b@example.com")
		self.global_admin = make_user("pos2-cat-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		self._created_file_paths: list[Path] = []

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()

	def _track(self, file_url: str | None) -> None:
		if file_url:
			self._created_file_paths.append(_disk_path(file_url))

	def _make_unit(self, outlet: str, unit_name: str):
		return frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": outlet, "unit_name": unit_name}
		).insert(ignore_permissions=True)

	def _make_category(self, outlet: str, category_name: str):
		return frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": outlet, "category_name": category_name}
		).insert(ignore_permissions=True)

	def _make_product(self, outlet: str, product_name: str, **overrides):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": product_name,
				"price": 15000,
				"hpp": 7000,
				**overrides,
			}
		).insert(ignore_permissions=True)

	def test_whitelist_hardening_all_endpoints(self):
		from ropi_pos_2.api import catalog

		expected = {
			catalog.list_units: ({"GET", "POST", "QUERY"}, list),
			catalog.save_unit: ({"POST"}, dict),
			catalog.delete_unit: ({"POST"}, dict),
			catalog.list_categories: ({"GET", "POST", "QUERY"}, list),
			catalog.save_category: ({"POST"}, dict),
			catalog.delete_category: ({"POST"}, dict),
			catalog.list_products: ({"GET", "POST", "QUERY"}, list),
			catalog.save_product: ({"POST"}, dict),
			catalog.delete_product: ({"POST"}, dict),
			catalog.list_packages: ({"GET", "POST", "QUERY"}, list),
			catalog.save_package: ({"POST"}, dict),
			catalog.delete_package: ({"POST"}, dict),
			catalog.upload_media: ({"POST"}, dict),
		}
		self.assertEqual(len(expected), 13)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertIs(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_units_crud_idor_and_delete_or_archive(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.list_units(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_unit(self.outlet_a.name, {"unit_name": "Box"})

		frappe.set_user(self.manager_a.name)
		unit_used = catalog.save_unit(
			self.outlet_a.name,
			json.dumps({"unit_name": "Pcs", "sort_order": 1, "outlet": self.outlet_b.name}),
		)
		self.assertEqual(unit_used["outlet"], self.outlet_a.name)
		unit_unused = catalog.save_unit(
			self.outlet_a.name,
			{"unit_name": "Lusin", "sort_order": 2},
		)

		updated = catalog.save_unit(
			self.outlet_a.name,
			{"name": unit_unused["name"], "unit_name": "Pack", "is_active": 0},
		)
		self.assertEqual(updated["unit_name"], "Pack")
		self.assertEqual(updated["is_active"], 0)

		active_only = catalog.list_units(self.outlet_a.name)
		self.assertEqual([row["name"] for row in active_only], [unit_used["name"]])
		with_inactive = catalog.list_units(self.outlet_a.name, include_inactive=1)
		self.assertEqual([row["name"] for row in with_inactive], [unit_used["name"], unit_unused["name"]])

		# Cross-outlet IDOR attempts on update and delete.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_unit(self.outlet_b.name, {"name": unit_used["name"], "unit_name": "Hijack"})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_unit(self.outlet_b.name, unit_used["name"])

		# Reference in Product triggers archive instead of hard delete.
		frappe.set_user(self.manager_a.name)
		self._make_product(self.outlet_a.name, "Roti Unit", unit=unit_used["name"])
		archived = catalog.delete_unit(self.outlet_a.name, unit_used["name"])
		self.assertEqual(archived, {"action": "archived", "name": unit_used["name"]})
		self.assertEqual(frappe.db.get_value("POS 2 Unit", unit_used["name"], "is_active"), 0)

		deleted = catalog.delete_unit(self.outlet_a.name, unit_unused["name"])
		self.assertEqual(deleted, {"action": "deleted", "name": unit_unused["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Unit", unit_unused["name"]))

	def test_categories_crud_idor_and_delete_or_archive(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		cat_prod = catalog.save_category(
			self.outlet_a.name,
			{"category_name": "Roti", "color": "#ff8800", "icon": "bread", "sort_order": 1},
		)
		cat_pkg = catalog.save_category(self.outlet_a.name, {"category_name": "Paket"})
		cat_promo = catalog.save_category(self.outlet_a.name, {"category_name": "Promo"})
		cat_free = catalog.save_category(self.outlet_a.name, {"category_name": "Kosong"})

		updated = catalog.save_category(
			self.outlet_a.name,
			{"name": cat_free["name"], "color": "#0088ff", "icon": "", "is_active": 0},
		)
		self.assertEqual(updated["color"], "#0088ff")
		self.assertEqual(updated["is_active"], 0)

		self.assertEqual(len(catalog.list_categories(self.outlet_a.name)), 3)
		self.assertEqual(len(catalog.list_categories(self.outlet_a.name, include_inactive=1)), 4)

		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_category(self.outlet_b.name, {"name": cat_prod["name"], "category_name": "Steal"})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_category(self.outlet_b.name, cat_prod["name"])

		frappe.set_user(self.manager_a.name)
		self._make_product(self.outlet_a.name, "Roti Kat", category=cat_prod["name"])
		frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Kat",
				"category": cat_pkg["name"],
				"base_price": 25000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": self.outlet_a.name,
				"promo_name": "Promo Kat",
				"discount_type": "Amount",
				"discount_value": 1000,
				"scope": "Category",
				"target_category": cat_promo["name"],
			}
		).insert(ignore_permissions=True)

		for cat in (cat_prod, cat_pkg, cat_promo):
			res = catalog.delete_category(self.outlet_a.name, cat["name"])
			self.assertEqual(res["action"], "archived")
			self.assertEqual(frappe.db.get_value("POS 2 Category", cat["name"], "is_active"), 0)

		deleted = catalog.delete_category(self.outlet_a.name, cat_free["name"])
		self.assertEqual(deleted, {"action": "deleted", "name": cat_free["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Category", cat_free["name"]))

	def test_products_permissions_hpp_masking_search_and_current_stock_guard(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		cat1 = self._make_category(self.outlet_a.name, "Manis")
		cat2 = self._make_category(self.outlet_a.name, "Gurih")
		unit = self._make_unit(self.outlet_a.name, "Pcs")

		p1 = catalog.save_product(
			self.outlet_a.name,
			{
				"outlet": self.outlet_b.name,
				"product_name": "Roti Coklat 50%",
				"sku": "SKU-CKL-01",
				"barcode": "899000111",
				"category": cat1.name,
				"unit": unit.name,
				"price": 12000,
				"hpp": 5000,
				"current_stock": 999,
				"sort_order": 2,
			},
		)
		self.assertEqual(p1["outlet"], self.outlet_a.name)
		self.assertEqual(p1["current_stock"], 0)
		self.assertEqual(p1["hpp"], 5000)

		p2 = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Roti Keju",
				"sku": "SKU-KJ-02",
				"barcode": "899000222",
				"category": cat2.name,
				"price": 14000,
				"hpp": 6500,
				"sort_order": 1,
				"is_active": 1,
			},
		)
		p3_inactive = catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Roti Lama", "price": 9000, "hpp": 3000, "is_active": 0},
		)
		frappe.db.set_value("POS 2 Product", p1["name"], "current_stock", 12)

		# Update ignores client current_stock override.
		p1_updated = catalog.save_product(
			self.outlet_a.name,
			{"name": p1["name"], "price": 13000, "current_stock": 777},
		)
		self.assertEqual(p1_updated["price"], 13000)
		self.assertEqual(p1_updated["current_stock"], 12)

		# Cashier reads products with category metadata, without hpp, and cannot write/delete/upload.
		frappe.set_user(self.cashier_a.name)
		cashier_rows = catalog.list_products(self.outlet_a.name)
		self.assertEqual([r["name"] for r in cashier_rows], [p2["name"], p1["name"]])
		for row in cashier_rows:
			self.assertNotIn("hpp", row)
		by_name = {r["name"]: r for r in cashier_rows}
		self.assertEqual(by_name[p1["name"]]["category_name"], cat1.category_name)

		with self.assertRaises(frappe.PermissionError):
			catalog.save_product(self.outlet_a.name, {"product_name": "Illegal", "price": 1000})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_product(self.outlet_a.name, p1["name"])
		with self.assertRaises(frappe.PermissionError):
			catalog.upload_media(self.outlet_a.name)

		# Manager and Global Admin see hpp.
		frappe.set_user(self.manager_a.name)
		mgr_rows = catalog.list_products(self.outlet_a.name, include_inactive=1)
		self.assertEqual(len(mgr_rows), 3)
		self.assertIn("hpp", mgr_rows[0])
		self.assertEqual(
			{r["name"]: r["hpp"] for r in mgr_rows}[p3_inactive["name"]],
			3000,
		)

		frappe.set_user(self.global_admin.name)
		admin_rows = catalog.list_products(self.outlet_a.name)
		self.assertIn("hpp", admin_rows[0])

		# Search filters name, SKU, barcode, and treats LIKE wildcards / injection literally.
		frappe.set_user(self.manager_a.name)
		self.assertEqual([r["name"] for r in catalog.list_products(self.outlet_a.name, search="Keju")], [p2["name"]])
		self.assertEqual([r["name"] for r in catalog.list_products(self.outlet_a.name, search="CKL-01")], [p1["name"]])
		self.assertEqual([r["name"] for r in catalog.list_products(self.outlet_a.name, search="899000222")], [p2["name"]])
		self.assertEqual([r["name"] for r in catalog.list_products(self.outlet_a.name, search="50%")], [p1["name"]])
		self.assertEqual(catalog.list_products(self.outlet_a.name, search="' OR 1=1 --"), [])
		self.assertEqual([r["name"] for r in catalog.list_products(self.outlet_a.name, category=cat1.name)], [p1["name"]])

		# Cross-outlet IDOR rejected.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_product(self.outlet_b.name, {"name": p1["name"], "price": 1})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_product(self.outlet_b.name, p1["name"])

	def test_product_hpp_history_hook_when_table_exists(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		real_table_exists = frappe.db.table_exists
		real_get_doc = frappe.get_doc
		inserted_history: list[dict] = []

		def fake_table_exists(doctype, *args, **kwargs):
			if doctype == "POS 2 HPP History":
				return True
			return real_table_exists(doctype, *args, **kwargs)

		def fake_get_doc(*args, **kwargs):
			if args and isinstance(args[0], dict) and args[0].get("doctype") == "POS 2 HPP History":
				mock_doc = MagicMock()
				inserted_history.append(args[0])
				return mock_doc
			return real_get_doc(*args, **kwargs)

		with (
			patch.object(frappe.db, "table_exists", side_effect=fake_table_exists),
			patch.object(frappe, "get_doc", side_effect=fake_get_doc),
		):
			created = catalog.save_product(
				self.outlet_a.name,
				{"product_name": "Roti HPP", "price": 10000, "hpp": 4000},
			)
			self.assertEqual(inserted_history, [])

			catalog.save_product(
				self.outlet_a.name,
				{"name": created["name"], "hpp": 4000},
			)
			self.assertEqual(inserted_history, [])

			catalog.save_product(
				self.outlet_a.name,
				{"name": created["name"], "hpp": 5500},
			)

		self.assertEqual(len(inserted_history), 1)
		entry = inserted_history[0]
		self.assertEqual(entry["outlet"], self.outlet_a.name)
		self.assertEqual(entry["product"], created["name"])
		self.assertEqual(entry["old_hpp"], 4000)
		self.assertEqual(entry["new_hpp"], 5500)
		self.assertEqual(entry["source"], "Manual")
		self.assertEqual(entry["changed_by"], self.manager_a.name)
		self.assertTrue(entry["changed_at"])

	def test_delete_product_archives_when_referenced_and_deletes_when_unused(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		p_pkg_item = self._make_product(self.outlet_a.name, "In Pkg Item")
		p_pkg_opt = self._make_product(self.outlet_a.name, "In Pkg Option")
		p_order = self._make_product(self.outlet_a.name, "In Order")
		p_promo = self._make_product(self.outlet_a.name, "In Promo")
		p_unused = self._make_product(self.outlet_a.name, "Unused Product")

		frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Ref",
				"base_price": 30000,
				"items": [{"product": p_pkg_item.name, "qty": 1}],
				"groups": [{"group_title": "Pilih", "min_select": 1, "max_select": 1}],
				"options": [{"group_title": "Pilih", "product": p_pkg_opt.name, "extra_price": 0}],
			}
		).insert(ignore_permissions=True)
		make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			items=[{"product": p_order.name, "qty": 1, "unit_price": 15000, "line_total": 15000}],
		)
		frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": self.outlet_a.name,
				"promo_name": "Promo Prod",
				"discount_type": "Amount",
				"discount_value": 1000,
				"scope": "Product",
				"target_product": p_promo.name,
			}
		).insert(ignore_permissions=True)

		for prod in (p_pkg_item, p_pkg_opt, p_order, p_promo):
			res = catalog.delete_product(self.outlet_a.name, prod.name)
			self.assertEqual(res["action"], "archived", prod.product_name)
			self.assertEqual(frappe.db.get_value("POS 2 Product", prod.name, "is_active"), 0)

		res_unused = catalog.delete_product(self.outlet_a.name, p_unused.name)
		self.assertEqual(res_unused, {"action": "deleted", "name": p_unused.name})
		self.assertFalse(frappe.db.exists("POS 2 Product", p_unused.name))

	def test_packages_crud_batch_list_idor_and_delete_or_archive(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		p1 = self._make_product(self.outlet_a.name, "Roti A1")
		p2 = self._make_product(self.outlet_a.name, "Roti A2")
		cat = self._make_category(self.outlet_a.name, "Bundle")

		pkg1 = catalog.save_package(
			self.outlet_a.name,
			{
				"outlet": self.outlet_b.name,
				"package_name": "Paket Hemat 1",
				"category": cat.name,
				"base_price": 25000,
				"items": [{"product": p1.name, "qty": 2}],
				"groups": [{"group_title": "Minuman", "min_select": 1, "max_select": 1, "sort_order": 1}],
				"options": [
					{"group_title": "Minuman", "product": p1.name, "extra_price": 0},
					{"group_title": "Minuman", "product": p2.name, "extra_price": 3000},
				],
			},
		)
		self.assertEqual(pkg1["outlet"], self.outlet_a.name)
		self.assertEqual(len(pkg1["items"]), 1)
		self.assertEqual(len(pkg1["groups"]), 1)
		self.assertEqual(len(pkg1["options"]), 2)

		pkg2 = catalog.save_package(
			self.outlet_a.name,
			{
				"package_name": "Paket Hemat 2",
				"base_price": 18000,
				"items": [{"product": p2.name, "qty": 1}],
			},
		)

		# Atomic child replacement on update.
		pkg1_updated = catalog.save_package(
			self.outlet_a.name,
			{
				"name": pkg1["name"],
				"items": [{"product": p2.name, "qty": 3}],
				"options": [{"group_title": "Minuman", "product": p2.name, "extra_price": 5000}],
			},
		)
		self.assertEqual(len(pkg1_updated["items"]), 1)
		self.assertEqual(pkg1_updated["items"][0]["product"], p2.name)
		self.assertEqual(pkg1_updated["items"][0]["qty"], 3)
		self.assertEqual(len(pkg1_updated["groups"]), 1)
		self.assertEqual(len(pkg1_updated["options"]), 1)

		# Verify list_packages uses 1 header query + 3 batch child queries (zero N+1).
		frappe.set_user(self.cashier_a.name)
		with patch.object(frappe, "get_all", wraps=frappe.get_all) as get_all_spy:
			listed = catalog.list_packages(self.outlet_a.name)
		catalog_calls = [
			call.args[0]
			for call in get_all_spy.call_args_list
			if call.args and str(call.args[0]).startswith("POS 2 Package")
		]
		self.assertEqual(
			catalog_calls,
			["POS 2 Package", "POS 2 Package Item", "POS 2 Package Group", "POS 2 Package Option"],
		)
		self.assertEqual([row["name"] for row in listed], [pkg1["name"], pkg2["name"]])
		self.assertEqual(len(listed[0]["items"]), 1)
		self.assertEqual(len(listed[0]["groups"]), 1)
		self.assertEqual(len(listed[0]["options"]), 1)
		self.assertEqual(listed[1]["groups"], [])
		self.assertEqual(listed[1]["options"], [])

		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_package(self.outlet_b.name, {"name": pkg1["name"], "package_name": "Steal"})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_package(self.outlet_b.name, pkg1["name"])

		frappe.set_user(self.manager_a.name)
		make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			items=[
				{
					"package": pkg1["name"],
					"is_package": 1,
					"qty": 1,
					"unit_price": 25000,
					"line_total": 25000,
				}
			],
		)
		self.assertEqual(
			catalog.delete_package(self.outlet_a.name, pkg1["name"]),
			{"action": "archived", "name": pkg1["name"]},
		)
		self.assertEqual(
			catalog.delete_package(self.outlet_a.name, pkg2["name"]),
			{"action": "deleted", "name": pkg2["name"]},
		)

	def test_package_max_select_default_and_strict_numeric_validation(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		prod = self._make_product(self.outlet_a.name, "Roti Numerik", price=12000, hpp=5000)

		pkg = catalog.save_package(
			self.outlet_a.name,
			{
				"package_name": "Paket Default Max",
				"base_price": "25000.5",
				"items": [{"product": prod.name}],
				"groups": [
					{"group_title": "Omitted", "min_select": 0},
					{"group_title": "NullMax", "min_select": 0, "max_select": None},
					{"group_title": "BlankMax", "min_select": 0, "max_select": "  "},
					{"group_title": "Unlimited", "min_select": 0, "max_select": 0},
					{"group_title": "UnlimitedStr", "min_select": 0, "max_select": "0"},
					{"group_title": "MandatoryExact", "min_select": 6, "max_select": 0},
				],
				"options": [{"group_title": "Omitted", "product": prod.name}],
			},
		)
		max_by_title = {row["group_title"]: row["max_select"] for row in pkg["groups"]}
		self.assertEqual(max_by_title["Omitted"], 1)
		self.assertEqual(max_by_title["NullMax"], 1)
		self.assertEqual(max_by_title["BlankMax"], 1)
		self.assertEqual(max_by_title["Unlimited"], 0)
		self.assertEqual(max_by_title["UnlimitedStr"], 0)
		self.assertEqual(max_by_title["MandatoryExact"], 6)
		self.assertEqual(pkg["items"][0]["qty"], 1)
		self.assertEqual(pkg["options"][0]["extra_price"], 0)

		for bad_int in (True, "abc", "2x", 1.5):
			with self.assertRaises(frappe.ValidationError, msg=f"max_select={bad_int!r}"):
				catalog.save_package(
					self.outlet_a.name,
					{
						"package_name": "Paket Bad Max",
						"base_price": 10000,
						"groups": [{"group_title": "G", "max_select": bad_int}],
					},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"min_select={bad_int!r}"):
				catalog.save_package(
					self.outlet_a.name,
					{
						"package_name": "Paket Bad Min",
						"base_price": 10000,
						"groups": [{"group_title": "G", "min_select": bad_int}],
					},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"sort_order={bad_int!r}"):
				catalog.save_package(
					self.outlet_a.name,
					{
						"package_name": "Paket Bad Sort",
						"base_price": 10000,
						"groups": [{"group_title": "G", "sort_order": bad_int}],
					},
				)

		bad_numbers = ("abc", "15000x", "", None, True, float("nan"), float("inf"), {"a": 1}, [1])
		for bad in bad_numbers:
			with self.assertRaises(frappe.ValidationError, msg=f"price={bad!r}"):
				catalog.save_product(
					self.outlet_a.name,
					{"name": prod.name, "price": bad},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"hpp={bad!r}"):
				catalog.save_product(
					self.outlet_a.name,
					{"name": prod.name, "hpp": bad},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"base_price={bad!r}"):
				catalog.save_package(
					self.outlet_a.name,
					{"package_name": "Paket Bad Base", "base_price": bad},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"extra_price={bad!r}"):
				catalog.save_package(
					self.outlet_a.name,
					{
						"package_name": "Paket Bad Extra",
						"base_price": 10000,
						"groups": [{"group_title": "G"}],
						"options": [{"group_title": "G", "product": prod.name, "extra_price": bad}],
					},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"qty={bad!r}"):
				catalog.save_package(
					self.outlet_a.name,
					{
						"package_name": "Paket Bad Qty",
						"base_price": 10000,
						"items": [{"product": prod.name, "qty": bad}],
					},
				)

		# Confirm invalid hpp updates left stored hpp untouched.
		self.assertEqual(frappe.db.get_value("POS 2 Product", prod.name, "hpp"), 5000)

	def test_upload_media_and_cross_outlet_image_hijack_and_reattach(self):
		from ropi_pos_2.api import catalog
		from ropi_pos_2.api.common import MAX_UPLOAD_BYTES

		def _fake_request(filename: str | None, content: bytes):
			req = MagicMock()
			if filename is None:
				req.files = {}
			else:
				mock_file = MagicMock()
				mock_file.filename = filename
				mock_file.read.side_effect = lambda size=-1: content if size == -1 else content[:size]
				req.files = {"file": mock_file}
			return req

		frappe.set_user(self.manager_a.name)
		with patch.object(frappe, "request", _fake_request(None, b"")):
			with self.assertRaises(frappe.ValidationError):
				catalog.upload_media(self.outlet_a.name)

		with patch.object(frappe, "request", _fake_request("bad.png", b"not-png")):
			with self.assertRaises(frappe.ValidationError):
				catalog.upload_media(self.outlet_a.name)

		oversized = PNG_BYTES + b"\x00" * (MAX_UPLOAD_BYTES + 1 - len(PNG_BYTES))
		with patch.object(frappe, "request", _fake_request("huge.png", oversized)):
			with self.assertRaises(frappe.ValidationError):
				catalog.upload_media(self.outlet_a.name)

		# Valid upload attaches to outlet first, then reattaches to product on save_product.
		with patch.object(frappe, "request", _fake_request("roti.png", PNG_BYTES + b"prod-img")):
			uploaded_a = catalog.upload_media(self.outlet_a.name)
		self._track(uploaded_a["file_url"])
		self.assertTrue(uploaded_a["file_url"].startswith("/private/files/"))
		self.assertEqual(frappe.db.get_value("File", uploaded_a["name"], "attached_to_doctype"), "POS 2 Outlet")
		self.assertEqual(frappe.db.get_value("File", uploaded_a["name"], "attached_to_name"), self.outlet_a.name)

		prod_a = catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Roti Foto", "price": 12000, "image": uploaded_a["file_url"]},
		)
		self.assertEqual(prod_a["image"], uploaded_a["file_url"])
		self.assertEqual(frappe.db.get_value("File", uploaded_a["name"], "attached_to_doctype"), "POS 2 Product")
		self.assertEqual(frappe.db.get_value("File", uploaded_a["name"], "attached_to_name"), prod_a["name"])

		# Upload for package reattachment check.
		with patch.object(frappe, "request", _fake_request("paket.png", PNG_BYTES + b"pkg-img")):
			uploaded_pkg = catalog.upload_media(self.outlet_a.name)
		self._track(uploaded_pkg["file_url"])
		pkg_a = catalog.save_package(
			self.outlet_a.name,
			{"package_name": "Paket Foto", "base_price": 20000, "image": uploaded_pkg["file_url"]},
		)
		self.assertEqual(frappe.db.get_value("File", uploaded_pkg["name"], "attached_to_doctype"), "POS 2 Package")
		self.assertEqual(frappe.db.get_value("File", uploaded_pkg["name"], "attached_to_name"), pkg_a["name"])

		# Manager B cannot hijack Outlet A's private image URL via save_product or save_package.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_product(
				self.outlet_b.name,
				{"product_name": "Hijack Prod", "price": 1000, "image": uploaded_a["file_url"]},
			)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_package(
				self.outlet_b.name,
				{"package_name": "Hijack Pkg", "base_price": 1000, "image": uploaded_pkg["file_url"]},
			)

	def test_show_in_pos_filter_hq_unit_autocreate_duplicate_hq_code_and_hq_catalog_endpoint(self):
		from ropi_pos_2 import hq_bridge
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		p_pos = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Roti Jual",
				"price": 15000,
				"hpp": 7000,
				"hq_item_code": "HQ-ROTI-01",
				"hq_unit_name": "Box Baru",
			},
		)
		self.assertEqual(p_pos["show_in_pos"], 1)
		self.assertEqual(
			frappe.db.get_value("POS 2 Unit", p_pos["unit"], "unit_name"),
			"Box Baru",
		)

		p_raw = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Adonan Frozen",
				"price": 0,
				"hpp": 42000,
				"show_in_pos": 0,
				"hq_item_code": "HQ-DOUGH-01",
			},
		)
		self.assertEqual(p_raw["show_in_pos"], 0)

		# Case-insensitive duplicate hq_item_code in same outlet is rejected.
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{"product_name": "Duplikat HQ", "price": 10000, "hq_item_code": "hq-roti-01"},
			)

		# Same hq_item_code in another outlet is allowed.
		frappe.set_user(self.manager_b.name)
		p_other = catalog.save_product(
			self.outlet_b.name,
			{"product_name": "Roti Jual B", "price": 16000, "hq_item_code": "hq-roti-01"},
		)
		self.assertEqual(p_other["hq_item_code"], "hq-roti-01")

		# Filter list_products by show_in_pos.
		frappe.set_user(self.manager_a.name)
		pos_only = catalog.list_products(self.outlet_a.name, show_in_pos=1)
		raw_only = catalog.list_products(self.outlet_a.name, show_in_pos=0)
		self.assertIn(p_pos["name"], [r["name"] for r in pos_only])
		self.assertNotIn(p_raw["name"], [r["name"] for r in pos_only])
		self.assertEqual([r["name"] for r in raw_only], [p_raw["name"]])

		# HQ catalog endpoint: Off returns bridge_enabled=False without error.
		off_res = catalog.list_hq_catalog_items(self.outlet_a.name)
		self.assertEqual(off_res, {"bridge_enabled": False, "items": [], "error": None})

		# Cashier cannot read HQ catalog.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.list_hq_catalog_items(self.outlet_a.name)

		# Bridge active: enriches local_product match and handles HQBridgeError gracefully.
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{"hq_bridge_mode": "Remote REST API", "hq_base_url": "https://hq.juri.example"},
		)
		frappe.set_user(self.manager_a.name)
		mock_hq_rows = [
			{
				"hq_item_code": "HQ-ROTI-01",
				"item_name": "Roti Jual Pusat",
				"item_group": "Produk Jadi FRC",
				"stock_uom": "Box Baru",
				"hq_rate": 8000.0,
			},
			{
				"hq_item_code": "HQ-SELAI-02",
				"item_name": "Selai Coklat 1kg",
				"item_group": "Bahan Baku FRC",
				"stock_uom": "Pack",
				"hq_rate": 35000.0,
			},
		]
		with patch("ropi_pos_2.api.catalog.hq_bridge.list_hq_catalog_items", return_value=mock_hq_rows):
			active_res = catalog.list_hq_catalog_items(self.outlet_a.name, search="roti", limit=20)
		self.assertTrue(active_res["bridge_enabled"])
		self.assertIsNone(active_res["error"])
		self.assertEqual(active_res["items"][0]["local_product"]["name"], p_pos["name"])
		self.assertIsNone(active_res["items"][1]["local_product"])

		with patch(
			"ropi_pos_2.api.catalog.hq_bridge.list_hq_catalog_items",
			side_effect=hq_bridge.HQBridgeError("Server HQ timeout"),
		):
			err_res = catalog.list_hq_catalog_items(self.outlet_a.name)
		self.assertTrue(err_res["bridge_enabled"])
		self.assertEqual(err_res["items"], [])
		self.assertIn("Server HQ timeout", err_res["error"])

	def test_product_purchase_uom_and_stock_components_crud_and_guards(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		unit_g = catalog.save_unit(self.outlet_a.name, {"unit_name": "g"})
		unit_pcs = catalog.save_unit(self.outlet_a.name, {"unit_name": "Pcs"})
		unit_cup = catalog.save_unit(self.outlet_a.name, {"unit_name": "Cup"})

		# 1. Purchase UOM & conversion factor persistence + normalization.
		coffee = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Coffee Latte (500 g)",
				"unit": unit_g["name"],
				"purchase_uom": "Pack",
				"purchase_conversion_factor": 500,
				"hpp": 150,
				"show_in_pos": 0,
			},
		)
		self.assertEqual(coffee["purchase_uom"], "Pack")
		self.assertEqual(coffee["purchase_conversion_factor"], 500.0)

		gelas = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Gelas 14 oz",
				"unit": unit_pcs["name"],
				"purchase_uom": "slop",
				"purchase_conversion_factor": 50,
				"hpp": 800,
				"show_in_pos": 0,
			},
		)
		# Blank purchase_uom normalizes factor to 1; non-positive factor when purchase_uom set is rejected.
		plain = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Air Mineral",
				"unit": unit_pcs["name"],
				"purchase_uom": "",
				"purchase_conversion_factor": 24,
			},
		)
		self.assertEqual(plain["purchase_uom"], "")
		self.assertEqual(plain["purchase_conversion_factor"], 1.0)
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{
					"product_name": "Bad Conv",
					"unit": unit_pcs["name"],
					"purchase_uom": "ctn",
					"purchase_conversion_factor": 0,
				},
			)

		# Give ingredients stock so availability & HPP enrichment can be verified.
		frappe.db.set_value("POS 2 Product", coffee["name"], "current_stock", 500)
		frappe.db.set_value("POS 2 Product", gelas["name"], "current_stock", 50)

		# 2. Save multi-ingredient composite product.
		drink = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Es Coffee Latte",
				"unit": unit_cup["name"],
				"show_in_pos": 1,
				"components": [
					{"ingredient": coffee["name"], "qty": 25},
					{"ingredient": gelas["name"], "qty": 1},
				],
			},
		)
		self.assertEqual(drink["has_components"], 1)
		self.assertEqual(len(drink["components"]), 2)
		self.assertEqual(drink["estimated_component_hpp"], 4550.0)
		self.assertEqual(drink["available_from_components"], 20.0)

		listed = {row["name"]: row for row in catalog.list_products(self.outlet_a.name)}
		self.assertEqual(listed[drink["name"]]["has_components"], 1)
		self.assertEqual(listed[drink["name"]]["estimated_component_hpp"], 4550.0)
		self.assertEqual(listed[drink["name"]]["available_from_components"], 20.0)
		self.assertEqual(listed[drink["name"]]["components"][0]["unit_name"], "g")

		# Bulk loader returns active component map.
		comp_map = catalog.load_product_components(self.outlet_a.name, [drink["name"], coffee["name"]])
		self.assertIn(drink["name"], comp_map)
		self.assertNotIn(coffee["name"], comp_map)
		self.assertEqual(len(comp_map[drink["name"]]), 2)

		# 3. Validation guards: self-ref, duplicates, qty <= 0, chaining (both directions), archive/delete protection.
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{"name": drink["name"], "components": [{"ingredient": drink["name"], "qty": 1}]},
			)
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{
					"name": drink["name"],
					"components": [
						{"ingredient": coffee["name"], "qty": 10},
						{"ingredient": coffee["name"], "qty": 15},
					],
				},
			)
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{"name": drink["name"], "components": [{"ingredient": coffee["name"], "qty": 0}]},
			)
		# Forward chaining: using `drink` (which has components) as an ingredient of another product.
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{
					"product_name": "Combo Berantai",
					"components": [{"ingredient": drink["name"], "qty": 1}],
				},
			)
		# Reverse chaining: adding components to `coffee` (already used as an ingredient by active `drink`).
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet_a.name,
				{
					"name": coffee["name"],
					"components": [{"ingredient": plain["name"], "qty": 1}],
				},
			)
		# Archive & delete protection on active ingredient.
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(self.outlet_a.name, {"name": coffee["name"], "is_active": 0})
		with self.assertRaises(frappe.ValidationError):
			catalog.delete_product(self.outlet_a.name, coffee["name"])

		# Partial update omitting `components` preserves existing components.
		updated_drink = catalog.save_product(
			self.outlet_a.name,
			{"name": drink["name"], "description": "Segar"},
		)
		self.assertEqual(len(updated_drink["components"]), 2)


class TestCatalogMediaWSGI(IntegrationTestCase):
	"""Separate class so multipart WSGI requests never collide with uncommitted setUp() locks."""

	def setUp(self):
		self.orig_user = frappe.session.user

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def _login_client(self, site: str, email: str, password: str) -> Client:
		client = Client(frappe.app.application, Response)
		resp = client.post(
			"/api/method/ropi_pos_2.api.auth.login",
			data={"usr": email, "pwd": password},
			headers={"X-Frappe-Site-Name": site, "Accept": "application/json"},
		)
		self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
		return client

	def test_multipart_upload_media_wsgi_isolation(self):
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		outlet_a_code = "CAT-WSGI-A"
		outlet_b_code = "CAT-WSGI-B"
		mgr_a_email = "pos2-cat-wsgi-mgr-a@example.com"
		mgr_b_email = "pos2-cat-wsgi-mgr-b@example.com"
		password = "Pos2-Catalog-Password-123!"
		file_name = None
		file_url = None

		try:
			frappe.set_user("Administrator")
			outlet_a = make_outlet(outlet_a_code, "Catalog WSGI Outlet A")
			outlet_b = make_outlet(outlet_b_code, "Catalog WSGI Outlet B")
			mgr_a = make_user(mgr_a_email)
			mgr_b = make_user(mgr_b_email)
			update_password(mgr_a.name, password)
			update_password(mgr_b.name, password)
			make_user_access(mgr_a.name, ROLE_MANAGER, [outlet_a.name])
			make_user_access(mgr_b.name, ROLE_MANAGER, [outlet_b.name])
			frappe.db.commit()

			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				client_a = self._login_client(site, mgr_a_email, password)
				client_b = self._login_client(site, mgr_b_email, password)
				payload_bytes = PNG_BYTES + b"catalog-wsgi-upload"

				resp = client_a.post(
					"/api/method/ropi_pos_2.api.catalog.upload_media",
					data={
						"outlet": outlet_a.name,
						"purpose": "image",
						"file": (io.BytesIO(payload_bytes), "menu.png", "image/png"),
					},
					content_type="multipart/form-data",
					headers={"X-Frappe-Site-Name": site, "Accept": "application/json"},
				)
				self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
				message = resp.get_json()["message"]
				file_name = message["name"]
				file_url = message["file_url"]
				self.assertTrue(file_url.startswith("/private/files/"))

				dl_a = client_a.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(dl_a.status_code, 200)
				self.assertEqual(dl_a.get_data(), payload_bytes)

				dl_b = client_b.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(dl_b.status_code, 403)

				frappe.init(site, sites_path=sites_path, force=True)
				frappe.connect()
				frappe.set_user("Administrator")
				self.assertEqual(frappe.db.get_value("File", file_name, "owner"), "Administrator")
		finally:
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user("Administrator")
			for email in (mgr_a_email, mgr_b_email):
				clear_sessions(user=email, force=True)
				frappe.db.delete("Activity Log", {"user": email})
				if frappe.db.exists("POS 2 User Access", email):
					frappe.delete_doc("POS 2 User Access", email, ignore_permissions=True, force=True)
				if frappe.db.exists("User", email):
					frappe.delete_doc("User", email, ignore_permissions=True, force=True)
			if file_name and frappe.db.exists("File", file_name):
				frappe.delete_doc("File", file_name, ignore_permissions=True, force=True)
			if file_url:
				disk = _disk_path(file_url)
				if disk.exists():
					disk.unlink()
			for code in (outlet_a_code, outlet_b_code):
				if frappe.db.exists("POS 2 Outlet", code):
					frappe.delete_doc("POS 2 Outlet", code, ignore_permissions=True, force=True)
			frappe.db.commit()
			frappe.set_user(self.orig_user)
