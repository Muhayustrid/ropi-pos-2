from uuid import uuid4

import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.api import admin, cashier, catalog
from ropi_pos_2.install import ROLE_ADMIN, ROLE_OUTLET_ADMIN
from ropi_pos_2.pricing_policy import match_global_item_to_outlet_products
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def _suffix() -> str:
	return uuid4().hex[:6].upper()


def _make_role_profile(role_name: str, **caps):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Role Profile",
			"role_name": role_name,
			"is_system_default": 0,
			"is_cashier_role": 0,
			"all_outlets": 0,
			"allow_desk_access": 0,
			"can_sell": 1,
			**caps,
		}
	).insert(ignore_permissions=True)
	return doc


def _assign_profile(user: str, profile_name: str, outlets: list[str]):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 User Access",
			"user": user,
			"role_profile": profile_name,
			"all_outlets": 0,
			"is_active": 1,
			"outlets": [{"outlet": code} for code in outlets],
		}
	).insert(ignore_permissions=True)
	return doc


def _make_product(
	outlet: str,
	name: str,
	price: float,
	*,
	sku: str | None = None,
	hq_item_code: str | None = None,
	show_in_pos: int = 1,
	hpp: float = 5000,
):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Product",
			"outlet": outlet,
			"product_name": name,
			"sku": sku,
			"hq_item_code": hq_item_code,
			"price": price,
			"hpp": hpp,
			"track_stock": 0,
			"show_in_pos": show_in_pos,
			"is_active": 1,
		}
	).insert(ignore_permissions=True)


def _make_package(outlet: str, name: str, base_price: float, prod_name: str):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Package",
			"outlet": outlet,
			"package_name": name,
			"base_price": base_price,
			"is_active": 1,
			"items": [{"product": prod_name, "qty": 1}],
		}
	).insert(ignore_permissions=True)


class TestErpnextCopyGlobalPriceListAndRoles(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")
		sfx = _suffix()
		self.outlet_a = make_outlet(f"GPLA{sfx}", f"Outlet Alpha {sfx}")
		self.outlet_b = make_outlet(f"GPLB{sfx}", f"Outlet Beta {sfx}")
		frappe.db.set_value(
			"POS 2 Outlet", self.outlet_a.name, {"hq_bridge_mode": "Off", "enable_inventory": 1}
		)
		frappe.db.set_value(
			"POS 2 Outlet", self.outlet_b.name, {"hq_bridge_mode": "Off", "enable_inventory": 0}
		)

		self.global_admin_user = make_user(f"gadmin_{sfx.lower()}@example.com").name
		make_user_access(self.global_admin_user, ROLE_ADMIN, all_outlets=1)

		self.outlet_admin_user = make_user(f"oadmin_{sfx.lower()}@example.com").name
		make_user_access(self.outlet_admin_user, ROLE_OUTLET_ADMIN, outlets=[self.outlet_a.name])

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def test_role_profile_crud_and_anti_escalation(self):
		sfx = _suffix()
		frappe.set_user(self.global_admin_user)
		all_roles = admin.list_all_role_profiles()
		by_name = {row["name"]: row for row in all_roles}
		self.assertTrue(by_name["Admin"]["capabilities"]["can_copy_erpnext_items"])
		self.assertTrue(by_name["Admin"]["capabilities"]["can_manage_global_price_lists"])
		self.assertFalse(by_name["Admin Outlet"]["capabilities"]["can_copy_erpnext_items"])
		self.assertFalse(by_name["Admin Outlet"]["capabilities"]["can_manage_global_price_lists"])
		self.assertFalse(by_name["Cashier"]["capabilities"]["can_copy_erpnext_items"])

		custom_name = f"Staff Katalog {sfx}"
		created = admin.save_role_profile(
			{
				"role_name": custom_name,
				"notes": "Boleh salin item dan atur global price list",
				"capabilities": {
					"can_sell": 1,
					"can_manage_catalog": 1,
					"can_copy_erpnext_items": 1,
					"can_manage_global_price_lists": 1,
				},
			}
		)
		self.assertEqual(created["name"], custom_name)
		self.assertTrue(created["capabilities"]["can_copy_erpnext_items"])
		self.assertTrue(created["capabilities"]["can_manage_global_price_lists"])

		# Outlet Admin without those opt-in capabilities must NOT see or manage Staff Katalog.
		frappe.set_user(self.outlet_admin_user)
		visible_names = {row["name"] for row in admin.list_role_profiles()}
		self.assertNotIn(custom_name, visible_names)
		with self.assertRaises(frappe.PermissionError):
			admin.list_all_role_profiles()
		with self.assertRaises(frappe.PermissionError):
			admin.save_role_profile({"role_name": f"Sneaky {sfx}", "capabilities": {"can_sell": 1}})
		with self.assertRaises(frappe.PermissionError):
			admin.create_user(
				email=f"escalate_{sfx.lower()}@example.com",
				full_name="Escalate Test",
				password="Password123!",
				role_profile=custom_name,
				outlets=[self.outlet_a.name],
			)

		# Global Admin cannot delete default roles, can delete unused custom role.
		frappe.set_user(self.global_admin_user)
		with self.assertRaises(frappe.ValidationError):
			admin.delete_role_profile("Admin")
		deleted = admin.delete_role_profile(custom_name)
		self.assertEqual(deleted["action"], "deleted")

	def test_erpnext_bulk_item_copy_and_price_group_with_permissions(self):
		if not frappe.db.exists("DocType", "Item"):
			self.skipTest("ERPNext Item DocType not installed on this site")

		sfx = _suffix()
		# Pick 2 real active ERPNext items from this site.
		sample_items = frappe.get_all(
			"Item",
			filters={"disabled": 0},
			fields=["item_code", "item_name", "item_group", "stock_uom"],
			limit=2,
		)
		self.assertGreaterEqual(len(sample_items), 2)
		codes = [row.item_code for row in sample_items]

		# Outlet Admin lacks can_copy_erpnext_items -> blocked.
		frappe.set_user(self.outlet_admin_user)
		with self.assertRaises(frappe.PermissionError):
			catalog.get_erpnext_import_options(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.copy_erpnext_items(self.outlet_a.name, codes, {})

		# Custom role WITH can_copy_erpnext_items + can_manage_catalog, WITHOUT can_view_hpp.
		frappe.set_user("Administrator")
		copier_profile = _make_role_profile(
			f"CopierNoHpp {sfx}",
			can_manage_catalog=1,
			can_copy_erpnext_items=1,
			can_view_hpp=0,
		)
		copier_user = make_user(f"copier_{sfx.lower()}@example.com").name
		_assign_profile(copier_user, copier_profile.name, [self.outlet_a.name, self.outlet_b.name])

		frappe.set_user(copier_user)
		opts = catalog.get_erpnext_import_options(self.outlet_a.name)
		self.assertTrue(opts["available"])
		self.assertEqual(opts["source_mode"], "same_site")
		self.assertFalse(opts["can_view_hpp"])
		self.assertEqual(opts["hpp_price_lists"], [])

		listed = catalog.list_erpnext_import_items(
			self.outlet_a.name,
			search=sample_items[0].item_code,
			limit=20,
		)
		self.assertTrue(listed["items"])
		first_row = next(r for r in listed["items"] if r["item_code"] == sample_items[0].item_code)
		self.assertIsNone(first_row["hpp_price"])
		self.assertFalse(first_row["already_exists"])

		# Copy to outlet_a (enable_inventory=1) as raw material (show_in_pos=0) -> HPP forced 0.
		res1 = catalog.copy_erpnext_items(
			self.outlet_a.name,
			codes,
			{
				"source_type": "item_master",
				"show_in_pos": 0,
				"track_stock": 1,
				"hpp_price_list": "Standard Buying",
			},
		)
		self.assertEqual(res1["created_count"], 2)
		self.assertEqual(res1["skipped_count"], 0)
		copied_doc = frappe.get_doc("POS 2 Product", res1["created"][0]["name"])
		self.assertEqual(copied_doc.show_in_pos, 0)
		self.assertEqual(copied_doc.track_stock, 1)
		self.assertEqual(float(copied_doc.hpp or 0), 0.0)
		self.assertEqual(copied_doc.hq_item_code, sample_items[0].item_code)
		self.assertEqual(copied_doc.sku, sample_items[0].item_code)

		# Customize local price; re-copy MUST skip and never overwrite local price.
		frappe.db.set_value("POS 2 Product", copied_doc.name, "price", 99000)
		res_dup = catalog.copy_erpnext_items(self.outlet_a.name, codes, {"show_in_pos": 1})
		self.assertEqual(res_dup["created_count"], 0)
		self.assertEqual(res_dup["skipped_count"], 2)
		self.assertEqual(float(frappe.db.get_value("POS 2 Product", copied_doc.name, "price")), 99000.0)

		# Copy to outlet_b (enable_inventory=0) forces show_in_pos=1 even if caller passes 0.
		res_b = catalog.copy_erpnext_items(self.outlet_b.name, [codes[0]], {"show_in_pos": 0})
		self.assertEqual(res_b["created_count"], 1)
		self.assertEqual(frappe.db.get_value("POS 2 Product", res_b["created"][0]["name"], "show_in_pos"), 1)

		# Test Price Group source if available on this site.
		if opts["price_groups"]:
			pg = opts["price_groups"][0]
			pg_data = catalog.get_price_group_items(pg["name"])
			self.assertEqual(pg_data["name"], pg["name"])
			pg_listed = catalog.list_erpnext_import_items(
				self.outlet_b.name,
				source_type="price_group",
				price_group=pg["name"],
				limit=20,
			)
			self.assertGreater(pg_listed["total_count"], 0)

	def test_global_price_list_4_tier_cascade_and_scoping(self):
		sfx = _suffix()
		# Pure matcher priority test: hq_item_code > sku > product_name.
		matched = match_global_item_to_outlet_products(
			{"match_code": "RP001", "item_name": "Nama Beda"},
			by_hq={"rp001": ["P-HQ"]},
			by_sku={"rp001": ["P-SKU"]},
			by_name={"nama beda": ["P-NAME"]},
		)
		self.assertEqual(matched, ["P-HQ"])
		matched_sku = match_global_item_to_outlet_products(
			{"match_code": "SKU-1", "item_name": "Nama Beda"},
			by_hq={},
			by_sku={"sku-1": ["P-SKU"]},
			by_name={"nama beda": ["P-NAME"]},
		)
		self.assertEqual(matched_sku, ["P-SKU"])
		matched_name = match_global_item_to_outlet_products(
			{"match_code": "", "item_name": "Roti Kopi"},
			by_hq={},
			by_sku={},
			by_name={"roti kopi": ["P-NAME"]},
		)
		self.assertEqual(matched_name, ["P-NAME"])

		# Seed matching products & packages on both outlets.
		prod_a1 = _make_product(self.outlet_a.name, f"Ropi Butter {sfx}", 10000, sku=f"RP01-{sfx}", hq_item_code=f"HQ01-{sfx}")
		prod_a2 = _make_product(self.outlet_a.name, f"Es Teh {sfx}", 6000, sku=f"ET01-{sfx}")
		pkg_a = _make_package(self.outlet_a.name, f"Paket Hemat {sfx}", 20000, prod_a1.name)

		prod_b1 = _make_product(self.outlet_b.name, f"Ropi Butter {sfx}", 10000, sku=f"RP01-{sfx}", hq_item_code=f"HQ01-{sfx}")
		prod_b2 = _make_product(self.outlet_b.name, f"Es Teh {sfx}", 6000, sku=f"ET01-{sfx}")
		pkg_b = _make_package(self.outlet_b.name, f"Paket Hemat {sfx}", 20000, prod_b1.name)

		frappe.set_user(self.global_admin_user)
		# Tier 3a: All-outlet Global Price List (priority=10)
		gpl_all_low = catalog.save_global_price_list(
			{
				"price_list_name": f"Global All Low {sfx}",
				"apply_to_all_outlets": 1,
				"priority": 10,
				"is_active": 1,
				"items": [
					{"item_type": "Product", "match_code": f"HQ01-{sfx}", "item_name": f"Ropi Butter {sfx}", "price": 12000},
					{"item_type": "Product", "match_code": f"ET01-{sfx}", "item_name": f"Es Teh {sfx}", "price": 7500},
					{"item_type": "Package", "item_name": f"Paket Hemat {sfx}", "price": 22000},
				],
			}
		)
		# Tier 3b: Higher priority All-outlet Global Price List (priority=20) overrides only Ropi Butter
		catalog.save_global_price_list(
			{
				"price_list_name": f"Global All High {sfx}",
				"apply_to_all_outlets": 1,
				"priority": 20,
				"is_active": 1,
				"items": [
					{"item_type": "Product", "match_code": f"HQ01-{sfx}", "item_name": f"Ropi Butter {sfx}", "price": 12500},
				],
			}
		)
		# Tier 2: Selected-Outlet Global Price List ONLY on outlet_a (priority=5, lower number, still beats All-Outlet!)
		gpl_sel_a = catalog.save_global_price_list(
			{
				"price_list_name": f"Global Selected A {sfx}",
				"apply_to_all_outlets": 0,
				"priority": 5,
				"is_active": 1,
				"outlets": [self.outlet_a.name],
				"items": [
					{"item_type": "Product", "match_code": f"HQ01-{sfx}", "item_name": f"Ropi Butter {sfx}", "price": 13500},
					{"item_type": "Product", "match_code": f"ET01-{sfx}", "item_name": f"Es Teh {sfx}", "price": 8500},
				],
			}
		)

		# Verify Outlet A gets Selected-Outlet (13500, 8500) + All-Outlet Package (22000).
		cat_a = cashier.get_catalog(self.outlet_a.name)
		prices_a = {row["name"]: row["price"] for row in cat_a["products"]}
		pkg_prices_a = {row["name"]: row["base_price"] for row in cat_a["packages"]}
		self.assertEqual(prices_a[prod_a1.name], 13500.0)
		self.assertEqual(prices_a[prod_a2.name], 8500.0)
		self.assertEqual(pkg_prices_a[pkg_a.name], 22000.0)

		# Verify Outlet B gets All-Outlet High (12500) + All-Outlet Low (7500, 22000).
		cat_b = cashier.get_catalog(self.outlet_b.name)
		prices_b = {row["name"]: row["price"] for row in cat_b["products"]}
		pkg_prices_b = {row["name"]: row["base_price"] for row in cat_b["packages"]}
		self.assertEqual(prices_b[prod_b1.name], 12500.0)
		self.assertEqual(prices_b[prod_b2.name], 7500.0)
		self.assertEqual(pkg_prices_b[pkg_b.name], 22000.0)

		# Tier 1: Active Local Price List on Outlet A overrides ONLY Ropi Butter to 15000; Es Teh remains 8500 (Global).
		catalog.save_price_list(
			self.outlet_a.name,
			{
				"price_list_name": f"Local Override A {sfx}",
				"activate": 1,
				"items": [{"item_type": "Product", "product": prod_a1.name, "price": 15000}],
			},
		)
		prods_a = {row["name"]: row for row in catalog.list_products(self.outlet_a.name)}
		self.assertEqual(prods_a[prod_a1.name]["active_price"], 15000.0)
		self.assertEqual(prods_a[prod_a1.name]["price_source"], "price_list")
		self.assertEqual(prods_a[prod_a2.name]["active_price"], 8500.0)
		self.assertEqual(prods_a[prod_a2.name]["price_source"], "global_price_list")
		self.assertEqual(prods_a[prod_a2.name]["price_list_label"], f"Global Selected A {sfx}")

		# Outlet tab list_price_lists includes read-only applicable_global_price_lists.
		pl_res = catalog.list_price_lists(self.outlet_a.name)
		applicable_names = [row["price_list_name"] for row in pl_res["applicable_global_price_lists"]]
		self.assertIn(f"Global Selected A {sfx}", applicable_names)
		self.assertIn(f"Global All Low {sfx}", applicable_names)

		# Non-global user with can_manage_global_price_lists scoped only to outlet_a.
		frappe.set_user("Administrator")
		pricer_profile = _make_role_profile(
			f"PricerA {sfx}",
			can_manage_catalog=1,
			can_manage_global_price_lists=1,
		)
		pricer_user = make_user(f"pricer_{sfx.lower()}@example.com").name
		_assign_profile(pricer_user, pricer_profile.name, [self.outlet_a.name])

		frappe.set_user(pricer_user)
		listed_gpl = catalog.list_global_price_lists()
		listed_names = {row["name"] for row in listed_gpl["items"]}
		self.assertIn(gpl_sel_a["name"], listed_names)
		self.assertNotIn(gpl_all_low["name"], listed_names)

		# Non-global pricer cannot create All-Outlet list or target outlet_b.
		with self.assertRaises(frappe.PermissionError):
			catalog.save_global_price_list(
				{"price_list_name": f"Illegal All {sfx}", "apply_to_all_outlets": 1, "items": []}
			)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_global_price_list(
				{
					"price_list_name": f"Illegal B {sfx}",
					"apply_to_all_outlets": 0,
					"outlets": [self.outlet_b.name],
					"items": [],
				}
			)

		# Can create & delete Selected-Outlet list for outlet_a.
		own_gpl = catalog.save_global_price_list(
			{
				"price_list_name": f"Allowed A {sfx}",
				"apply_to_all_outlets": 0,
				"outlets": [self.outlet_a.name],
				"items": [
					{"item_type": "Product", "match_code": f"ET01-{sfx}", "item_name": f"Es Teh {sfx}", "price": 9000}
				],
			}
		)
		self.assertEqual(own_gpl["outlet_count"], 1)
		del_res = catalog.delete_global_price_list(own_gpl["name"])
		self.assertEqual(del_res["action"], "deleted")
