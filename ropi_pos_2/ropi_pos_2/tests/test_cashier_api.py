import inspect
import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import activate_outlet_price_list
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestCashierApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet(
			"CSH-A",
			"Cashier Outlet A",
			is_active=1,
			require_shift=1,
			enable_inventory=1,
			enable_production_bom=1,
			allow_negative_stock=0,
			allow_cashier_manual_discount=0,
			max_cashier_discount_pct=0,
			enable_queue_number=1,
			enable_kitchen_slip=1,
			enable_tax=0,
			tax_label="PB1",
			tax_pct=0,
			enable_service_charge=0,
			service_charge_label="Service",
			service_charge_pct=0,
			rounding_step="0",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.example.com",
			hq_customer_name="Cust HQ",
			hq_api_key="secret-key",
			hq_api_secret="secret-val",
		)
		self.outlet_b = make_outlet("CSH-B", "Cashier Outlet B", is_active=1)

		self.cashier_a = make_user("pos2-csh-cashier-a@example.com")
		self.manager_a = make_user("pos2-csh-manager-a@example.com")
		self.manager_b = make_user("pos2-csh-manager-b@example.com")
		self.admin = make_user("pos2-csh-admin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.admin.name, ROLE_ADMIN, [], all_outlets=1)

		for user_doc, display_name in (
			(self.cashier_a, "Kasir A"),
			(self.manager_a, "Manajer A"),
			(self.manager_b, "Manajer B"),
			(self.admin, "Admin POS"),
		):
			frappe.db.set_value(
				"User",
				user_doc.name,
				{"first_name": display_name, "full_name": display_name},
			)

		self.unit_pcs = self._make_unit(self.outlet_a.name, "pcs")
		self.cat_bread = self._make_category(self.outlet_a.name, "Roti", sort_order=1)
		self.cat_drink = self._make_category(self.outlet_a.name, "Minuman", sort_order=2)
		self.cat_combo = self._make_category(self.outlet_a.name, "Paket", sort_order=3)
		self.cat_b = self._make_category(self.outlet_b.name, "Roti B")

		self.prod_choco = self._make_product(
			self.outlet_a.name,
			"Roti Coklat",
			price=12000,
			hpp=5000,
			category=self.cat_bread.name,
			unit=self.unit_pcs.name,
			track_stock=1,
			current_stock=10,
			sort_order=1,
		)
		self.prod_coffee = self._make_product(
			self.outlet_a.name,
			"Kopi Susu",
			price=18000,
			hpp=7000,
			category=self.cat_drink.name,
			unit=self.unit_pcs.name,
			track_stock=0,
			current_stock=0,
			sort_order=2,
		)
		self.prod_cheese = self._make_product(
			self.outlet_a.name,
			"Extra Keju",
			price=5000,
			hpp=2000,
			category=self.cat_bread.name,
			unit=self.unit_pcs.name,
			track_stock=1,
			current_stock=5,
			sort_order=3,
		)
		self.prod_inactive = self._make_product(
			self.outlet_a.name,
			"Menu Arsip",
			price=10000,
			hpp=4000,
			category=self.cat_bread.name,
			is_active=0,
		)
		self.prod_b = self._make_product(
			self.outlet_b.name,
			"Roti Outlet B",
			price=15000,
			hpp=6000,
			category=self.cat_b.name,
		)

		self.pkg_morning = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Pagi",
				"category": self.cat_combo.name,
				"base_price": 25000,
				"is_active": 1,
				"items": [{"product": self.prod_choco.name, "qty": 1}],
				"groups": [
					{"group_title": "Topping", "min_select": 1, "max_select": 2, "sort_order": 2},
					{"group_title": "Minuman", "min_select": 1, "max_select": 1, "sort_order": 1},
				],
				"options": [
					{"group_title": "Minuman", "product": self.prod_coffee.name, "extra_price": 0},
					{"group_title": "Topping", "product": self.prod_cheese.name, "extra_price": 3000},
					{"group_title": "Topping", "product": self.prod_choco.name, "extra_price": 4000},
				],
			}
		).insert(ignore_permissions=True)

		self.pm_tunai = self._make_payment(self.outlet_a.name, "Tunai", "Tunai", is_default=1, sort_order=1)
		self.pm_qris = self._make_payment(self.outlet_a.name, "QRIS", "QRIS", sort_order=2)
		self.pm_inactive = self._make_payment(self.outlet_a.name, "Debit Lama", "Kartu", is_active=0)
		self.pm_b = self._make_payment(self.outlet_b.name, "Tunai B", "Tunai")

		self.cust_a = frappe.get_doc(
			{
				"doctype": "POS 2 Customer",
				"outlet": self.outlet_a.name,
				"customer_name": "Budi",
				"phone": "081234567890",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		self.cust_b = frappe.get_doc(
			{
				"doctype": "POS 2 Customer",
				"outlet": self.outlet_b.name,
				"customer_name": "Sari B",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		activate_outlet_price_list(
			self.outlet_a.name,
			products=[self.prod_choco, self.prod_coffee, self.prod_cheese, self.prod_inactive],
			packages=[self.pkg_morning],
		)
		activate_outlet_price_list(self.outlet_b.name, products=[self.prod_b])

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def _make_unit(self, outlet: str, unit_name: str):
		return frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": outlet, "unit_name": unit_name, "is_active": 1}
		).insert(ignore_permissions=True)

	def _make_category(self, outlet: str, name: str, **overrides):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Category",
				"outlet": outlet,
				"category_name": name,
				"color": "#0070cc",
				"icon": "bakery_dining",
				"is_active": 1,
				**overrides,
			}
		).insert(ignore_permissions=True)

	def _make_product(self, outlet: str, name: str, **overrides):
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": name,
				"is_active": 1,
				**overrides,
			}
		).insert(ignore_permissions=True)
		if frappe.db.get_value("POS 2 Outlet", outlet, "active_price_list"):
			activate_outlet_price_list(outlet, products=[doc])
		return doc

	def _make_payment(self, outlet: str, name: str, category: str, **overrides):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": outlet,
				"method_name": name,
				"payment_category": category,
				"is_active": 1,
				**overrides,
			}
		).insert(ignore_permissions=True)

	def _make_promo(self, outlet: str, name: str, **overrides):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": outlet,
				"promo_name": name,
				"discount_type": "Percentage",
				"discount_value": 10,
				"scope": "Order",
				"auto_apply": 1,
				"is_active": 1,
				**overrides,
			}
		).insert(ignore_permissions=True)

	def _make_coupon(self, outlet: str, code: str, **overrides):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Coupon",
				"outlet": outlet,
				"coupon_code": code,
				"discount_type": "Amount",
				"discount_value": 5000,
				"is_active": 1,
				**overrides,
			}
		).insert(ignore_permissions=True)

	def _open_shift_for(self, user: str, outlet: str | None = None):
		from ropi_pos_2.api import shifts

		prev = frappe.session.user
		frappe.set_user(user)
		try:
			return shifts.open_shift(outlet or self.outlet_a.name, opening_cash=100000, shift_label="Pagi")
		finally:
			frappe.set_user(prev)

	def _assert_no_hpp_keys(self, obj, path="root"):
		forbidden = {"hpp", "unit_hpp_snapshot", "total_hpp", "gross_profit"}
		if isinstance(obj, dict):
			for key, val in obj.items():
				self.assertNotIn(key, forbidden, f"Leaked forbidden key '{key}' at {path}.{key}")
				self._assert_no_hpp_keys(val, f"{path}.{key}")
		elif isinstance(obj, list):
			for idx, item in enumerate(obj):
				self._assert_no_hpp_keys(item, f"{path}[{idx}]")

	def test_whitelist_hardening_all_endpoints(self):
		from ropi_pos_2.api import cashier

		expected = {
			cashier.get_catalog: ({"GET", "POST", "QUERY"}, dict),
			cashier.preview_checkout: ({"POST"}, dict),
			cashier.submit_order: ({"POST"}, dict),
			cashier.check_order_attempt: ({"GET", "POST", "QUERY"}, dict),
		}
		self.assertEqual(len(expected), 4)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertEqual(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_get_catalog_filters_masks_hpp_and_batches_packages(self):
		from ropi_pos_2.api import cashier

		# Expired and future packages excluded; valid boundary today included.
		yesterday = add_days(today(), -1)
		tomorrow = add_days(today(), 1)
		frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Kadaluarsa",
				"base_price": 10000,
				"valid_upto": yesterday,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Besok",
				"base_price": 10000,
				"valid_from": tomorrow,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		pkg_today = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Hari Ini",
				"base_price": 15000,
				"valid_from": today(),
				"valid_upto": today(),
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		activate_outlet_price_list(self.outlet_a.name, packages=[pkg_today])

		promo_active = self._make_promo(
			self.outlet_a.name,
			"Promo Aktif",
			valid_from=today(),
			valid_upto=today(),
			auto_apply=1,
		)
		promo_manual = self._make_promo(self.outlet_a.name, "Promo Manual", auto_apply=0)
		self._make_promo(self.outlet_a.name, "Promo Expired", valid_upto=yesterday, auto_apply=1)

		shift = self._open_shift_for(self.cashier_a.name)

		frappe.set_user(self.cashier_a.name)
		catalog = cashier.get_catalog("  csh-a  ")

		self._assert_no_hpp_keys(catalog)

		# Outlet strips HQ credentials/config.
		self.assertEqual(catalog["outlet"]["name"], self.outlet_a.name)
		for hq_key in (
			"hq_bridge_mode",
			"hq_base_url",
			"hq_api_key",
			"hq_api_secret",
			"hq_customer_name",
			"hq_auto_submit_so",
		):
			self.assertNotIn(hq_key, catalog["outlet"])

		# Categories ordered cleanly.
		self.assertEqual([c["category_name"] for c in catalog["categories"]], ["Roti", "Minuman", "Paket"])

		# Inactive and foreign products excluded; unit_name attached.
		prod_names = [p["product_name"] for p in catalog["products"]]
		self.assertEqual(prod_names, ["Roti Coklat", "Kopi Susu", "Extra Keju"])
		self.assertEqual(catalog["products"][0]["unit_name"], "pcs")

		# Packages filtered by valid date range; groups sorted by sort_order.
		pkg_names = [p["package_name"] for p in catalog["packages"]]
		self.assertEqual(set(pkg_names), {self.pkg_morning.package_name, pkg_today.package_name})
		morning = next(p for p in catalog["packages"] if p["name"] == self.pkg_morning.name)
		self.assertEqual([g["group_title"] for g in morning["groups"]], ["Minuman", "Topping"])
		self.assertEqual(morning["items"][0]["product_name"], "Roti Coklat")
		self.assertEqual(morning["items"][0]["track_stock"], 1)
		self.assertEqual(morning["options"][0]["product_name"], "Kopi Susu")

		# Active payment methods, auto promos, and manual promos returned cleanly; active shift included.
		self.assertEqual([pm["method_name"] for pm in catalog["payment_methods"]], ["Tunai", "QRIS"])
		self.assertEqual([pr["name"] for pr in catalog["active_promos"]], [promo_active.name])
		self.assertEqual([pr["name"] for pr in catalog["manual_promos"]], [promo_manual.name])
		self.assertEqual(catalog["active_shift"]["name"], shift["name"])

		# Inactive outlet and foreign outlet rejected.
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "is_active", 0)
		with self.assertRaises(frappe.ValidationError):
			cashier.get_catalog(self.outlet_a.name)
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "is_active", 1)
		with self.assertRaises(frappe.PermissionError):
			cashier.get_catalog(self.outlet_b.name)

	def test_preview_server_pricing_package_validation_and_tampering_ignored(self):
		from ropi_pos_2.api import cashier

		frappe.set_user(self.cashier_a.name)
		opt_coffee = next(o for o in self.pkg_morning.options if o.product == self.prod_coffee.name)
		opt_cheese = next(o for o in self.pkg_morning.options if o.product == self.prod_cheese.name)

		# Mix string option row name and dict {group_title, product} matching.
		preview = cashier.preview_checkout(
			" csh-a ",
			json.dumps(
				{
					"items": [
						{
							"product": self.prod_choco.name,
							"qty": 2,
							"unit_price": 1,  # tampered price must be ignored
							"line_total": 2,
							"item_note": "Hangat",
						},
						{
							"package": self.pkg_morning.name,
							"qty": 1,
							"base_price": 1,  # tampered price must be ignored
							"selected_options": [
								opt_coffee.name,
								{"group_title": "Topping", "product": opt_cheese.product},
							],
						},
					],
					"grand_total": 1,
				}
			),
		)
		self._assert_no_hpp_keys(preview)
		# Roti Coklat: 2 * 12000 = 24000; Paket Pagi: 25000 + 0 + 3000 = 28000 -> 52000
		self.assertEqual(preview["subtotal"], 52000)
		self.assertEqual(preview["grand_total"], 52000)
		self.assertEqual(preview["items"][0]["unit_price"], 12000)
		self.assertEqual(preview["items"][0]["line_total"], 24000)
		self.assertEqual(preview["items"][0]["item_note"], "Hangat")
		self.assertEqual(preview["items"][1]["unit_price"], 28000)
		self.assertEqual(preview["items"][1]["line_total"], 28000)
		self.assertEqual(len(preview["items"][1]["package_selections"]), 2)
		self.assertEqual(preview["items"][1]["package_selections"][1]["extra_price"], 3000)

		# Enforces min_select, max_select, invalid option, both product & package, qty <= 0, foreign product.
		invalid_payloads = [
			{"items": []},
			{"items": [{"product": self.prod_choco.name, "package": self.pkg_morning.name, "qty": 1}]},
			{"items": [{"qty": 1}]},
			{"items": [{"product": self.prod_choco.name, "qty": 0}]},
			{"items": [{"product": self.prod_choco.name, "qty": -2}]},
			{"items": [{"product": self.prod_b.name, "qty": 1}]},
			{"items": [{"product": self.prod_inactive.name, "qty": 1}]},
			{"items": [{"package": self.pkg_morning.name, "qty": 1, "selected_options": [opt_coffee.name]}]},
			{
				"items": [
					{
						"package": self.pkg_morning.name,
						"qty": 1,
						"selected_options": [
							opt_coffee.name,
							{"group_title": "Minuman", "product": self.prod_coffee.name},
							opt_cheese.name,
						],
					}
				]
			},
			{
				"items": [
					{
						"package": self.pkg_morning.name,
						"qty": 1,
						"selected_options": [opt_coffee.name, "nonexistent-opt-row"],
					}
				]
			},
		]
		for bad in invalid_payloads:
			with self.assertRaises((frappe.ValidationError, frappe.PermissionError), msg=f"bad={bad}"):
				cashier.preview_checkout(self.outlet_a.name, bad)

	def test_non_stackable_discounts_promo_coupon_and_manual_policies(self):
		from ropi_pos_2.api import cashier

		# Promo 1: Order 10% (on 44000 -> 4400)
		p_order = self._make_promo(
			self.outlet_a.name,
			"Order 10%",
			discount_type="Percentage",
			discount_value=10,
			scope="Order",
		)
		# Promo 2: Category Paket Rp 10000 fixed per qualifying row (matches package row!)
		p_cat = self._make_promo(
			self.outlet_a.name,
			"Paket Hemat",
			discount_type="Amount",
			discount_value=10000,
			scope="Category",
			target_category=self.cat_combo.name,
		)
		# Promo 3: Product Roti Coklat Amount Rp 50000 -> capped at row subtotal!
		p_prod = self._make_promo(
			self.outlet_a.name,
			"Coklat Super",
			discount_type="Amount",
			discount_value=50000,
			scope="Product",
			target_product=self.prod_choco.name,
		)

		frappe.set_user(self.cashier_a.name)
		opt_coffee = next(o for o in self.pkg_morning.options if o.product == self.prod_coffee.name)
		opt_cheese = next(o for o in self.pkg_morning.options if o.product == self.prod_cheese.name)

		# Cart: 1x Roti Coklat (12000) + 1x Paket Pagi (28000) = 40000
		# p_order = 4000, p_cat = 10000, p_prod = min(50000, 12000) = 12000 -> p_prod wins!
		items = [
			{"product": self.prod_choco.name, "qty": 1},
			{"package": self.pkg_morning.name, "qty": 1, "selected_options": [opt_coffee.name, opt_cheese.name]},
		]
		res = cashier.preview_checkout(self.outlet_a.name, {"items": items})
		self.assertEqual(res["discount_source"], "Promo")
		self.assertEqual(res["promo"], p_prod.name)
		self.assertEqual(res["discount_amount"], 12000)

		# Disable p_prod; p_cat beats p_order and applies ONCE per qualifying row (2 rows -> 20000 max capped per row).
		frappe.db.set_value("POS 2 Promo", p_prod.name, "is_active", 0)
		res_cat = cashier.preview_checkout(self.outlet_a.name, {"items": items})
		self.assertEqual(res_cat["promo"], p_cat.name)
		self.assertEqual(res_cat["discount_amount"], 10000)

		# Tie-break: latest modified wins.
		p_cat_tie = self._make_promo(
			self.outlet_a.name,
			"Paket Tie Winner",
			discount_type="Amount",
			discount_value=10000,
			scope="Category",
			target_category=self.cat_combo.name,
		)
		frappe.db.set_value("POS 2 Promo", p_cat.name, "modified", "2026-01-01 08:00:00", update_modified=False)
		frappe.db.set_value("POS 2 Promo", p_cat_tie.name, "modified", "2026-12-01 09:00:00", update_modified=False)
		res_tie = cashier.preview_checkout(self.outlet_a.name, {"items": items})
		self.assertEqual(res_tie["promo"], p_cat_tie.name)

		# Coupon replaces auto-promo (non-stackable).
		coupon = self._make_coupon(
			self.outlet_a.name,
			"hemat5",
			discount_type="Percentage",
			discount_value=20,
			max_discount_amount=6000,
			min_order_amount=30000,
			max_uses=1,
			used_count=0,
		)
		res_cpn = cashier.preview_checkout(self.outlet_a.name, {"items": items, "coupon_code": " hemaT5 "})
		self.assertEqual(res_cpn["discount_source"], "Coupon")
		self.assertEqual(res_cpn["coupon"], coupon.name)
		self.assertEqual(res_cpn["discount_amount"], 6000)  # 20% of 40000 = 8000, capped at 6000

		# Min order, max uses, and expired coupon rejected.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": [{"product": self.prod_choco.name, "qty": 1}], "coupon_code": "HEMAT5"},
			)
		self._make_coupon(self.outlet_a.name, "EXPIRED", valid_upto=add_days(today(), -1))
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(self.outlet_a.name, {"items": items, "coupon_code": "EXPIRED"})
		self._make_coupon(self.outlet_a.name, "HABIS", max_uses=2, used_count=2)
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(self.outlet_a.name, {"items": items, "coupon_code": "HABIS"})

		# Manual discount: disabled -> rejected; enabled with max_pct=0 -> fail-closed rejected!
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(self.outlet_a.name, {"items": items, "manual_discount_pct": 5})

		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{"allow_cashier_manual_discount": 1, "max_cashier_discount_pct": 0},
		)
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(self.outlet_a.name, {"items": items, "manual_discount_pct": 1})

		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "max_cashier_discount_pct", 10)
		res_man = cashier.preview_checkout(self.outlet_a.name, {"items": items, "manual_discount_pct": 10})
		self.assertEqual(res_man["discount_source"], "Manual")
		self.assertEqual(res_man["discount_amount"], 4000)

		# Over cap rejected for Cashier, allowed for Manager.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(self.outlet_a.name, {"items": items, "manual_discount_pct": 11})
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(self.outlet_a.name, {"items": items, "manual_discount_amount": 4001})
		# Both manual pct & amount, or manual + coupon, rejected.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": items, "manual_discount_pct": 5, "manual_discount_amount": 1000},
			)
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": items, "manual_discount_pct": 5, "coupon_code": "HEMAT5"},
			)

		frappe.set_user(self.manager_a.name)
		res_mgr = cashier.preview_checkout(self.outlet_a.name, {"items": items, "manual_discount_pct": 25})
		self.assertEqual(res_mgr["discount_source"], "Manual")
		self.assertEqual(res_mgr["discount_amount"], 10000)
		self.assertNotIn(p_order.name, str(res_mgr.get("promo")))

	def test_service_charge_tax_and_round_half_up_steps(self):
		from ropi_pos_2.api import cashier

		# Create item priced so exact halfway rounding hits 100/500/1000 steps.
		prod_50 = self._make_product(self.outlet_a.name, "Item 10050", price=10050, hpp=4000, track_stock=0)
		prod_250 = self._make_product(self.outlet_a.name, "Item 10250", price=10250, hpp=4000, track_stock=0)
		prod_500 = self._make_product(self.outlet_a.name, "Item 10500", price=10500, hpp=4000, track_stock=0)
		prod_sc = self._make_product(self.outlet_a.name, "Item Tax Test", price=10000, hpp=4000, track_stock=0)

		frappe.set_user(self.cashier_a.name)

		# Service charge 5% on 10000 = 500; tax 10% on (10000 + 500) = 1050 -> 11550
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{
				"enable_service_charge": 1,
				"service_charge_pct": 5,
				"enable_tax": 1,
				"tax_pct": 10,
				"rounding_step": "100",
			},
		)
		res_tax = cashier.preview_checkout(self.outlet_a.name, {"items": [{"product": prod_sc.name, "qty": 1}]})
		self.assertEqual(res_tax["service_charge_amount"], 500)
		self.assertEqual(res_tax["tax_amount"], 1050)
		# 11550 / 100 = 115.5 -> ROUND_HALF_UP = 116 * 100 = 11600 (Python round() would give 11600, check 10050 too!)
		self.assertEqual(res_tax["grand_total"], 11600)
		self.assertEqual(res_tax["rounding_adjustment"], 50)

		# Disable tax & service to test pure exact halfway ROUND_HALF_UP (banker's rounding would round DOWN).
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{"enable_service_charge": 0, "enable_tax": 0},
		)
		for step, prod, expected_total, expected_adj in (
			("100", prod_50, 10100, 50),  # 100.5 -> 101
			("500", prod_250, 10500, 250),  # 20.5 -> 21 (banker's would give 20 -> 10000!)
			("1000", prod_500, 11000, 500),  # 10.5 -> 11 (banker's would give 10 -> 10000!)
		):
			frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "rounding_step", step)
			res = cashier.preview_checkout(self.outlet_a.name, {"items": [{"product": prod.name, "qty": 1}]})
			self.assertEqual(res["grand_total"], expected_total, f"step={step}")
			self.assertEqual(res["rounding_adjustment"], expected_adj, f"step={step}")

	def test_submit_order_hpp_persistence_stock_coupon_queue_payment_and_idempotency(self):
		from ropi_pos_2.api import cashier

		coupon = self._make_coupon(
			self.outlet_a.name,
			"OPEN2026",
			discount_type="Amount",
			discount_value=4000,
			max_uses=1,
			used_count=0,
		)
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "is_training", 1)

		frappe.set_user(self.cashier_a.name)
		opt_coffee = next(o for o in self.pkg_morning.options if o.product == self.prod_coffee.name)
		opt_cheese = next(o for o in self.pkg_morning.options if o.product == self.prod_cheese.name)

		payload = {
			"client_request_id": "req-abc-001",
			"items": [
				{"product": self.prod_choco.name, "qty": 2},
				{
					"package": self.pkg_morning.name,
					"qty": 1,
					"selected_options": [opt_coffee.name, opt_cheese.name],
				},
			],
			"coupon_code": "OPEN2026",
			"customer": self.cust_a.name,
			"payment_method": self.pm_tunai.name,
			"tender_amount": 50000,
			"order_note": "Bungkus terpisah",
		}

		# require_shift=1 blocks submit without Open shift.
		with self.assertRaises(frappe.ValidationError):
			cashier.submit_order(self.outlet_a.name, payload)

		shift = self._open_shift_for(self.cashier_a.name)

		# Underpayment rejected for Tunai.
		bad_pay = {**payload, "client_request_id": "req-underpay", "tender_amount": 47000}
		with self.assertRaises(frappe.ValidationError):
			cashier.submit_order(self.outlet_a.name, bad_pay)

		# Submit succeeds:
		# subtotal = 2*12000 + (25000 + 0 + 3000) = 52000
		# discount = 4000 -> after_discount = 48000 -> grand_total = 48000
		# change = 50000 - 48000 = 2000
		# HPP:
		#   Roti Coklat: 2 * 5000 = 10000
		#   Paket Pagi: fixed Roti Coklat (5000) + opt Kopi (7000) + opt Keju (2000) = 14000
		#   total_hpp = 24000; gross_profit = 48000 - 24000 = 24000
		# Stock deductions:
		#   Roti Coklat: 2 + 1 (fixed) = 3 -> 10 - 3 = 7
		#   Extra Keju: 1 (opt) -> 5 - 1 = 4
		#   Kopi Susu: track_stock=0 -> untouched (0)
		result = cashier.submit_order("  csh-a  ", payload)
		self.assertFalse(result["idempotent_replay"])
		self._assert_no_hpp_keys(result)

		order_out = result["order"]
		self.assertEqual(order_out["order_no"], f"{self.outlet_a.name}-{today().replace('-', '')}-0001")
		self.assertEqual(order_out["queue_number"], 1)
		self.assertEqual(order_out["shift"], shift["name"])
		self.assertEqual(order_out["is_training_order"], 1)
		self.assertEqual(order_out["status"], "Paid")
		self.assertEqual(order_out["subtotal"], 52000)
		self.assertEqual(order_out["discount_amount"], 4000)
		self.assertEqual(order_out["grand_total"], 48000)
		self.assertEqual(order_out["tender_amount"], 50000)
		self.assertEqual(order_out["change_amount"], 2000)
		self.assertEqual(order_out["customer_name"], "Budi")
		self.assertEqual(order_out["buyer_name"], "Budi")

		# Verify HPP persisted in DB even though submitted by Cashier (permlevel 1)!
		db_order = frappe.db.get_value(
			"POS 2 Order",
			order_out["name"],
			["total_hpp", "gross_profit"],
			as_dict=True,
		)
		self.assertEqual(db_order.total_hpp, 24000)
		self.assertEqual(db_order.gross_profit, 24000)
		db_items = frappe.get_all(
			"POS 2 Order Item",
			filters={"parent": order_out["name"]},
			fields=["is_package", "unit_hpp_snapshot", "total_hpp"],
			order_by="idx asc",
		)
		self.assertEqual(db_items[0].unit_hpp_snapshot, 5000)
		self.assertEqual(db_items[0].total_hpp, 10000)
		self.assertEqual(db_items[1].unit_hpp_snapshot, 14000)
		self.assertEqual(db_items[1].total_hpp, 14000)

		# Verify stock and coupon incremented atomically.
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), 7)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_cheese.name, "current_stock"), 4)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_coffee.name, "current_stock"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", coupon.name, "used_count"), 1)

		# Idempotent replay returns identical order with NO double stock/coupon/queue mutation!
		replay = cashier.submit_order(self.outlet_a.name, payload)
		self.assertTrue(replay["idempotent_replay"])
		self._assert_no_hpp_keys(replay)
		self.assertEqual(replay["order"]["name"], order_out["name"])
		self.assertEqual(replay["order"]["order_no"], order_out["order_no"])
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), 7)
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", coupon.name, "used_count"), 1)
		self.assertEqual(
			frappe.db.get_value(
				"POS 2 Queue Counter",
				{"outlet": self.outlet_a.name, "queue_date": today()},
				"last_number",
			),
			1,
		)

		# check_order_attempt returns found True / False cleanly without HPP.
		found = cashier.check_order_attempt(" csh-a ", "req-abc-001")
		self.assertTrue(found["found"])
		self._assert_no_hpp_keys(found)
		self.assertEqual(found["order"]["name"], order_out["name"])

		missing = cashier.check_order_attempt(self.outlet_a.name, "req-does-not-exist")
		self.assertFalse(missing["found"])
		self.assertIsNone(missing["order"])

	def test_non_tunai_stock_guards_queue_disabled_and_foreign_customer(self):
		from ropi_pos_2.api import cashier

		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{"require_shift": 0, "enable_queue_number": 0, "allow_negative_stock": 0},
		)
		frappe.set_user(self.cashier_a.name)

		# Foreign customer rejected.
		with self.assertRaises(frappe.PermissionError):
			cashier.submit_order(
				self.outlet_a.name,
				{
					"client_request_id": "req-foreign-cust",
					"items": [{"product": self.prod_choco.name, "qty": 1}],
					"customer": self.cust_b.name,
					"payment_method": self.pm_qris.name,
				},
			)

		# Non-tunai forces tender_amount == grand_total and change_amount == 0; queue_number == 0.
		res = cashier.submit_order(
			self.outlet_a.name,
			{
				"client_request_id": "req-qris-1",
				"items": [{"product": self.prod_choco.name, "qty": 2}],
				"payment_method": self.pm_qris.name,
				"tender_amount": 999999,
			},
		)
		self.assertEqual(res["order"]["queue_number"], 0)
		self.assertEqual(res["order"]["tender_amount"], 24000)
		self.assertEqual(res["order"]["change_amount"], 0)
		self.assertEqual(res["order"]["shift"], None)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), 8)

		# Insufficient stock rejected naming product when allow_negative_stock=0.
		with self.assertRaises(frappe.ValidationError) as ctx:
			cashier.submit_order(
				self.outlet_a.name,
				{
					"client_request_id": "req-short-stock",
					"items": [{"product": self.prod_choco.name, "qty": 9}],
					"payment_method": self.pm_qris.name,
				},
			)
		self.assertIn("Roti Coklat", str(ctx.exception))
		# Stock unchanged after rollback.
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), 8)

		# preview_checkout returns stock_warnings without throwing.
		preview = cashier.preview_checkout(
			self.outlet_a.name,
			{"items": [{"product": self.prod_choco.name, "qty": 9}]},
		)
		self.assertEqual(len(preview["stock_warnings"]), 1)
		self.assertEqual(preview["stock_warnings"][0]["product_name"], "Roti Coklat")
		self.assertEqual(preview["stock_warnings"][0]["available_qty"], 8)
		self.assertEqual(preview["stock_warnings"][0]["required_qty"], 9)

		# allow_negative_stock=1 permits negative stock.
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "allow_negative_stock", 1)
		neg = cashier.submit_order(
			self.outlet_a.name,
			{
				"client_request_id": "req-neg-ok",
				"items": [{"product": self.prod_choco.name, "qty": 10}],
				"payment_method": self.pm_qris.name,
			},
		)
		self.assertEqual(neg["order"]["queue_number"], 0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), -2)
		self.assertEqual(
			neg["order"]["order_no"],
			f"{self.outlet_a.name}-{today().replace('-', '')}-0002",
		)

		# Too-long client_request_id rejected.
		with self.assertRaises(frappe.ValidationError):
			cashier.check_order_attempt(self.outlet_a.name, "x" * 129)

	def test_concurrent_duplicate_replay_uses_locking_read(self):
		from ropi_pos_2.api import cashier

		shift = self._open_shift_for(self.cashier_a.name)
		frappe.set_user(self.cashier_a.name)
		initial = cashier.submit_order(
			self.outlet_a.name,
			{
				"client_request_id": "req-race-001",
				"items": [{"product": self.prod_choco.name, "qty": 1}],
				"customer": self.cust_a.name,
				"payment_method": self.pm_qris.name,
			},
		)
		self.assertEqual(initial["order"]["shift"], shift["name"])

		recorded_sql: list[tuple[str, tuple]] = []
		real_sql = frappe.db.sql
		real_get_value = frappe.db.get_value
		real_get_all = frappe.get_all
		in_replay = {"active": False}

		def spy_sql(query, *args, **kwargs):
			recorded_sql.append((query, args))
			return real_sql(query, *args, **kwargs)

		# After DuplicateEntryError, simulate a stale REPEATABLE READ snapshot where plain reads miss the row.
		def stale_get_value(doctype, *args, **kwargs):
			if in_replay["active"] and doctype in ("POS 2 Order", "POS 2 Customer", "User"):
				return None
			return real_get_value(doctype, *args, **kwargs)

		def stale_get_all(doctype, *args, **kwargs):
			if in_replay["active"] and doctype == "POS 2 Order Item":
				return []
			return real_get_all(doctype, *args, **kwargs)

		def fail_dup_and_flip_stale(*args, **kwargs):
			in_replay["active"] = True
			raise frappe.DuplicateEntryError("dup")

		with (
			patch.object(cashier, "_find_order_by_request_id", return_value=None),
			patch.object(cashier, "_insert_order_doc", side_effect=fail_dup_and_flip_stale),
			patch.object(frappe.db, "get_value", side_effect=stale_get_value),
			patch.object(frappe, "get_all", side_effect=stale_get_all),
			patch.object(frappe.db, "sql", side_effect=spy_sql),
		):
			replayed = cashier.submit_order(
				self.outlet_a.name,
				{
					"client_request_id": "req-race-001",
					"items": [{"product": self.prod_choco.name, "qty": 1}],
					"customer": self.cust_a.name,
					"payment_method": self.pm_qris.name,
				},
			)

		self.assertTrue(replayed["idempotent_replay"])
		self._assert_no_hpp_keys(replayed)
		self.assertEqual(replayed["order"]["name"], initial["order"]["name"])
		self.assertEqual(replayed["order"]["order_no"], initial["order"]["order_no"])
		self.assertEqual(replayed["order"]["customer_name"], "Budi")
		self.assertEqual(replayed["order"]["cashier_name"], "Kasir A")
		self.assertEqual(len(replayed["order"]["items"]), 1)
		self.assertEqual(replayed["order"]["items"][0]["item_name_snapshot"], "Roti Coklat")

		for table in ("tabPOS 2 Order", "tabPOS 2 Order Item", "tabPOS 2 Customer", "tabUser"):
			self.assertTrue(
				any(f"FROM `{table}`" in q and "FOR UPDATE" in q for q, _ in recorded_sql),
				f"Expected locking FOR UPDATE read on `{table}`, got: {recorded_sql}",
			)
		# Missing order name on locked path raises DoesNotExistError cleanly.
		with self.assertRaises(frappe.DoesNotExistError):
			cashier._serialize_existing_order("does-not-exist-order", locked=True)
		# Stock must remain deducted once after savepoint rollback.
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), 9)

	def test_next_daily_sequence_avoids_gap_lock_and_retries_duplicate(self):
		from ropi_pos_2.api import cashier

		q_date = today()
		# Winner row is already committed, while our stale non-locking snapshot returns None.
		frappe.get_doc(
			{
				"doctype": "POS 2 Queue Counter",
				"outlet": self.outlet_a.name,
				"queue_date": q_date,
				"last_number": 1,
			}
		).insert(ignore_permissions=True)

		sql_calls: list[str] = []
		queue_get_value_calls = {"count": 0}
		real_sql = frappe.db.sql
		real_get_value = frappe.db.get_value

		def spy_sql(query, *args, **kwargs):
			sql_calls.append(query)
			return real_sql(query, *args, **kwargs)

		def stale_queue_get_value(doctype, *args, **kwargs):
			if doctype == "POS 2 Queue Counter":
				queue_get_value_calls["count"] += 1
				return None
			return real_get_value(doctype, *args, **kwargs)

		# Returning None only for POS 2 Queue Counter models a stale REPEATABLE READ snapshot on retry too.
		with (
			patch.object(frappe.db, "get_value", side_effect=stale_queue_get_value),
			patch.object(frappe.db, "sql", side_effect=spy_sql),
		):
			seq = cashier._next_daily_sequence(self.outlet_a.name, q_date)

		self.assertEqual(seq, 2)
		self.assertEqual(queue_get_value_calls["count"], 1)
		queue_for_updates = [
			q for q in sql_calls if "tabPOS 2 Queue Counter" in q and "FOR UPDATE" in q
		]
		# Exactly one FOR UPDATE ran — on retry after duplicate insert, never on the initial empty read.
		self.assertEqual(len(queue_for_updates), 1)
		self.assertEqual(
			frappe.db.get_value(
				"POS 2 Queue Counter",
				{"outlet": self.outlet_a.name, "queue_date": q_date},
				"last_number",
			),
			2,
		)

	def test_submit_order_rejects_shift_closed_before_lock(self):
		from ropi_pos_2.api import cashier

		shift = self._open_shift_for(self.cashier_a.name)
		frappe.set_user(self.cashier_a.name)
		real_lock_shift = cashier._lock_and_verify_shift
		lock_order: list[str] = []

		def closing_shift_before_lock(shift_name: str, outlet: str):
			lock_order.append("shift")
			frappe.db.set_value("POS 2 Shift", shift_name, "status", "Closed")
			return real_lock_shift(shift_name, outlet)

		with (
			patch.object(cashier, "_lock_and_verify_shift", side_effect=closing_shift_before_lock),
			patch.object(cashier, "_lock_and_deduct_stock", side_effect=lambda *a, **kw: lock_order.append("stock")),
		):
			with self.assertRaises(frappe.ValidationError) as ctx:
				cashier.submit_order(
					self.outlet_a.name,
					{
						"client_request_id": "req-closed-shift",
						"items": [{"product": self.prod_choco.name, "qty": 1}],
						"payment_method": self.pm_qris.name,
					},
				)
		self.assertIn("Shift sudah ditutup", str(ctx.exception))
		self.assertEqual(lock_order, ["shift"])
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_choco.name, "current_stock"), 10)
		# Savepoint rollback reverts the simulated in-transaction close cleanly.
		self.assertEqual(frappe.db.get_value("POS 2 Shift", shift["name"], "status"), "Open")

	def test_lock_and_increment_coupon_rechecks_active_and_dates(self):
		from ropi_pos_2.api import cashier
		from frappe.utils import getdate

		coupon = self._make_coupon(self.outlet_a.name, "LOCKCPN", max_uses=5, used_count=0)
		today_date = getdate(today())

		frappe.db.set_value("POS 2 Coupon", coupon.name, "is_active", 0)
		with self.assertRaises(frappe.ValidationError) as ctx_inactive:
			cashier._lock_and_increment_coupon(coupon.name, today_date)
		self.assertIn("tidak aktif", str(ctx_inactive.exception))
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", coupon.name, "used_count"), 0)

		frappe.db.set_value(
			"POS 2 Coupon",
			coupon.name,
			{"is_active": 1, "valid_upto": add_days(today(), -1)},
		)
		with self.assertRaises(frappe.ValidationError) as ctx_expired:
			cashier._lock_and_increment_coupon(coupon.name, today_date)
		self.assertIn("tidak berlaku", str(ctx_expired.exception))
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", coupon.name, "used_count"), 0)

	def test_extreme_numeric_inputs_raise_validation_error(self):
		from decimal import Decimal
		from ropi_pos_2.api import cashier

		frappe.set_user(self.cashier_a.name)
		for extreme in (1e30, 1e20, "1e25"):
			with self.assertRaises(frappe.ValidationError, msg=f"qty={extreme}"):
				cashier.preview_checkout(
					self.outlet_a.name,
					{"items": [{"product": self.prod_choco.name, "qty": extreme}]},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"manual_discount_amount={extreme}"):
				cashier.preview_checkout(
					self.outlet_a.name,
					{
						"items": [{"product": self.prod_choco.name, "qty": 1}],
						"manual_discount_amount": extreme,
					},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"tender_amount={extreme}"):
				cashier.preview_checkout(
					self.outlet_a.name,
					{
						"items": [{"product": self.prod_choco.name, "qty": 1}],
						"payment_method": self.pm_tunai.name,
						"tender_amount": extreme,
					},
				)

		with self.assertRaises(frappe.ValidationError):
			cashier._round_idr(Decimal("1e30"))
		with self.assertRaises(frappe.ValidationError):
			cashier._to_decimal("1e20")

	def test_manual_discount_rounding_cap_and_ambiguous_package_option(self):
		from ropi_pos_2.api import cashier

		# Manual discount nominal rounding edge: 1000.5 rounds to 1001 > 10% of 10005 (1000.5).
		prod_round = self._make_product(self.outlet_a.name, "Item 10005", price=10005, hpp=4000, track_stock=0)
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{"allow_cashier_manual_discount": 1, "max_cashier_discount_pct": 10},
		)
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": [{"product": prod_round.name, "qty": 1}], "manual_discount_amount": 1000.5},
			)
		ok_res = cashier.preview_checkout(
			self.outlet_a.name,
			{"items": [{"product": prod_round.name, "qty": 1}], "manual_discount_amount": 1000.4},
		)
		self.assertEqual(ok_res["discount_amount"], 1000)

		# Ambiguous duplicate (group_title, product) without explicit option name is rejected.
		frappe.set_user("Administrator")
		dup_pkg = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Duplikat Opsi",
				"category": self.cat_combo.name,
				"base_price": 20000,
				"is_active": 1,
				"groups": [{"group_title": "Topping", "min_select": 1, "max_select": 1, "sort_order": 1}],
				"options": [
					{"group_title": "Topping", "product": self.prod_cheese.name, "extra_price": 2000},
					{"group_title": "Topping", "product": self.prod_cheese.name, "extra_price": 5000},
				],
			}
		).insert(ignore_permissions=True)
		activate_outlet_price_list(self.outlet_a.name, packages=[dup_pkg])

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.ValidationError) as ctx:
			cashier.preview_checkout(
				self.outlet_a.name,
				{
					"items": [
						{
							"package": dup_pkg.name,
							"qty": 1,
							"selected_options": [
								{"group_title": "Topping", "product": self.prod_cheese.name}
							],
						}
					]
				},
			)
		self.assertIn("ambigu", str(ctx.exception).lower())

		explicit = cashier.preview_checkout(
			self.outlet_a.name,
			{
				"items": [
					{
						"package": dup_pkg.name,
						"qty": 1,
						"selected_options": [{"name": dup_pkg.options[1].name}],
					}
				]
			},
		)
		self.assertEqual(explicit["items"][0]["unit_price"], 25000)

	def test_show_in_pos_hides_raw_material_from_cashier_but_allows_as_package_component(self):
		from ropi_pos_2.api import cashier, shifts

		frappe.set_user("Administrator")
		raw_box = self._make_product(
			self.outlet_a.name,
			"Box Kemasan 6",
			price=0,
			hpp=1500,
			track_stock=1,
			current_stock=10,
		)
		frappe.db.set_value("POS 2 Product", raw_box.name, "show_in_pos", 0)
		pkg_with_box = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Isi 6",
				"category": self.cat_combo.name,
				"base_price": 50000,
				"is_active": 1,
				"items": [
					{"product": self.prod_choco.name, "qty": 1},
					{"product": raw_box.name, "qty": 1},
				],
			}
		).insert(ignore_permissions=True)
		activate_outlet_price_list(self.outlet_a.name, packages=[pkg_with_box])

		frappe.set_user(self.cashier_a.name)
		cat_data = cashier.get_catalog(self.outlet_a.name)
		catalog_product_ids = [row["name"] for row in cat_data["products"]]
		self.assertNotIn(raw_box.name, catalog_product_ids)
		self.assertIn(self.prod_choco.name, catalog_product_ids)

		# Standalone checkout of show_in_pos=0 product is blocked.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": [{"product": raw_box.name, "qty": 1}]},
			)

		# Package containing show_in_pos=0 component still succeeds and deducts its stock.
		shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Shift Test")
		order = cashier.submit_order(
			self.outlet_a.name,
			{
				"client_request_id": "req-show-in-pos-pkg-1",
				"payment_method": self.pm_tunai.name,
				"tender_amount": 50000,
				"items": [{"package": pkg_with_box.name, "qty": 1}],
			},
		)
		self.assertEqual(order["order"]["grand_total"], 50000)
		self.assertEqual(frappe.db.get_value("POS 2 Product", raw_box.name, "current_stock"), 9)

	def test_product_components_end_to_end_receipt_to_cashier_package_and_negative_guard(self):
		from ropi_pos_2.api import cashier, catalog, purchasing, shifts

		frappe.set_user("Administrator")
		sup = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_a.name, "supplier_name": "Sup Bahan"}
		).insert(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		u_g = {"name": catalog.ensure_outlet_unit(self.outlet_a.name, "g")}
		u_pcs = {"name": catalog.ensure_outlet_unit(self.outlet_a.name, "Pcs")}
		u_cup = {"name": catalog.ensure_outlet_unit(self.outlet_a.name, "Cup")}

		coffee = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Coffee Latte (500 g)",
				"unit": u_g["name"],
				"purchase_uom": "Pack",
				"purchase_conversion_factor": 500,
				"track_stock": 1,
				"show_in_pos": 0,
			},
		)
		gelas = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Gelas 14 oz",
				"unit": u_pcs["name"],
				"purchase_uom": "slop",
				"purchase_conversion_factor": 50,
				"track_stock": 1,
				"show_in_pos": 0,
			},
		)
		# Receive 1 Pack Coffee (500 g @ 75,000 -> 150/g) and 1 slop Gelas (50 Pcs @ 40,000 -> 800/Pcs).
		purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"supplier": sup.name,
				"receipt_date": today(),
				"items": [
					{"product": coffee["name"], "qty": 1, "unit_cost": 75000},
					{"product": gelas["name"], "qty": 1, "unit_cost": 40000},
				],
			},
		)
		# Component-backed menu product with track_stock=0 (Review Focus #4).
		drink = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Es Coffee Latte",
				"unit": u_cup["name"],
				"track_stock": 0,
				"show_in_pos": 1,
				"components": [
					{"ingredient": coffee["name"], "qty": 25},
					{"ingredient": gelas["name"], "qty": 1},
				],
			},
		)
		pkg_drink = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Kopi Roti",
				"category": self.cat_combo.name,
				"base_price": 30000,
				"is_active": 1,
				"items": [
					{"product": self.prod_choco.name, "qty": 1},
					{"product": drink["name"], "qty": 1},
				],
			}
		).insert(ignore_permissions=True)
		drink_doc = frappe.get_doc("POS 2 Product", drink["name"])
		drink_doc.price = 18000
		drink_doc.save(ignore_permissions=True)
		activate_outlet_price_list(self.outlet_a.name, products=[self.prod_choco, drink_doc], packages=[pkg_drink])

		frappe.set_user(self.cashier_a.name)
		cat_data = cashier.get_catalog(self.outlet_a.name)
		by_id = {row["name"]: row for row in cat_data["products"]}
		self.assertEqual(by_id[drink["name"]]["track_stock"], 1)
		self.assertEqual(by_id[drink["name"]]["current_stock"], 20.0)

		shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Shift Comp")
		res = cashier.submit_order(
			self.outlet_a.name,
			{
				"client_request_id": "req-comp-1",
				"payment_method": self.pm_qris.name,
				"items": [
					{"product": drink["name"], "qty": 2},
					{"package": pkg_drink.name, "qty": 1},
				],
			},
		)
		# Total deducted: 3 Cup -> -75 g Coffee Latte (425 g left), -3 Pcs Gelas (47 Pcs left), -1 Roti Coklat
		self.assertEqual(frappe.db.get_value("POS 2 Product", coffee["name"], "current_stock"), 425.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", gelas["name"], "current_stock"), 47.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", drink["name"], "current_stock"), 0.0)
		order_doc = frappe.get_doc("POS 2 Order", res["order"]["name"])
		# Drink line HPP: 25*150 + 1*800 = 4550/cup -> 2 cups = 9100
		self.assertEqual(order_doc.items[0].unit_hpp_snapshot, 4550.0)
		self.assertEqual(order_doc.items[0].total_hpp, 9100.0)
		self.assertTrue(order_doc.items[0].recipe_deductions_json)
		self.assertTrue(order_doc.items[1].recipe_deductions_json)

		# Exceeding available coffee stock (425 g = 17 cups) rejected when allow_negative_stock=0.
		with self.assertRaises(frappe.ValidationError):
			cashier.submit_order(
				self.outlet_a.name,
				{
					"client_request_id": "req-comp-over",
					"payment_method": self.pm_qris.name,
					"items": [{"product": drink["name"], "qty": 18}],
				},
			)

	def test_manual_promo_selection_validation_and_checkout(self):
		from ropi_pos_2.api import cashier

		promo_manual = self._make_promo(
			self.outlet_a.name,
			"Promo Manual 15%",
			discount_type="Percentage",
			discount_value=15,
			min_order_amount=20000,
			auto_apply=0,
		)
		promo_product_only = self._make_promo(
			self.outlet_a.name,
			"Promo Kopi Manual",
			discount_type="Amount",
			discount_value=3000,
			scope="Product",
			target_product=self.prod_coffee.name,
			auto_apply=0,
		)
		self._open_shift_for(self.cashier_a.name)
		frappe.set_user(self.cashier_a.name)

		# Below min_order_amount rejected.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{
					"items": [{"product": self.prod_choco.name, "qty": 1}],
					"promo": promo_manual.name,
				},
			)

		# Non-matching product scope rejected.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{
					"items": [{"product": self.prod_choco.name, "qty": 2}],
					"promo": promo_product_only.name,
				},
			)

		# Stacking with coupon or manual discount rejected.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{
					"items": [{"product": self.prod_choco.name, "qty": 2}],
					"promo": promo_manual.name,
					"coupon_code": "ANYCODE",
				},
			)

		# Eligible cart applies manual promo in preview and persists on submit_order.
		preview = cashier.preview_checkout(
			self.outlet_a.name,
			{
				"items": [{"product": self.prod_choco.name, "qty": 2}],
				"promo": promo_manual.name,
			},
		)
		self.assertEqual(preview["discount_source"], "Promo")
		self.assertEqual(preview["discount_label"], "Promo Manual 15%")
		self.assertEqual(preview["discount_amount"], 3600.0)
		self.assertEqual(preview["grand_total"], 20400.0)

		res = cashier.submit_order(
			self.outlet_a.name,
			{
				"client_request_id": "req-manual-promo-1",
				"payment_method": self.pm_qris.name,
				"items": [{"product": self.prod_choco.name, "qty": 2}],
				"promo": promo_manual.name,
			},
		)
		self.assertEqual(res["order"]["discount_source"], "Promo")
		self.assertEqual(res["order"]["promo"], promo_manual.name)
		self.assertEqual(res["order"]["discount_amount"], 3600.0)
		self.assertEqual(res["order"]["grand_total"], 20400.0)
