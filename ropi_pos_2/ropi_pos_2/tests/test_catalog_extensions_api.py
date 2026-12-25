import inspect
import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_order, make_shift


class TestCatalogExtensionsApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("EXT-A", "Ext Outlet A")
		self.outlet_b = make_outlet("EXT-B", "Ext Outlet B")

		self.cashier_a = make_user("pos2-ext-cashier-a@example.com")
		self.manager_a = make_user("pos2-ext-manager-a@example.com")
		self.manager_b = make_user("pos2-ext-manager-b@example.com")
		self.global_admin = make_user("pos2-ext-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def _make_category(self, outlet: str, category_name: str):
		return frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": outlet, "category_name": category_name}
		).insert(ignore_permissions=True)

	def _make_product(self, outlet: str, product_name: str):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": product_name,
				"price": 15000,
				"hpp": 7000,
			}
		).insert(ignore_permissions=True)

	def test_whitelist_hardening_all_endpoints(self):
		from ropi_pos_2.api import catalog, finance, purchasing

		expected = {
			catalog.list_payment_methods: ({"GET", "POST", "QUERY"}, list),
			catalog.save_payment_method: ({"POST"}, dict),
			catalog.reorder_payment_methods: ({"POST"}, list),
			catalog.delete_payment_method: ({"POST"}, dict),
			catalog.list_promos: ({"GET", "POST", "QUERY"}, list),
			catalog.save_promo: ({"POST"}, dict),
			catalog.delete_promo: ({"POST"}, dict),
			catalog.list_coupons: ({"GET", "POST", "QUERY"}, list),
			catalog.save_coupon: ({"POST"}, dict),
			catalog.delete_coupon: ({"POST"}, dict),
			catalog.list_customers: ({"GET", "POST", "QUERY"}, list),
			catalog.save_customer: ({"POST"}, dict),
			catalog.delete_customer: ({"POST"}, dict),
			catalog.get_customer_history: ({"GET", "POST", "QUERY"}, list),
			purchasing.list_suppliers: ({"GET", "POST", "QUERY"}, list),
			purchasing.save_supplier: ({"POST"}, dict),
			purchasing.delete_supplier: ({"POST"}, dict),
			finance.list_expense_categories: ({"GET", "POST", "QUERY"}, list),
			finance.save_expense_category: ({"POST"}, dict),
			finance.delete_expense_category: ({"POST"}, dict),
		}
		self.assertEqual(len(expected), 20)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertIs(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_payment_methods_crud_default_reorder_idor_and_archive(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		tunai = catalog.save_payment_method(
			self.outlet_a.name,
			json.dumps(
				{
					"outlet": self.outlet_b.name,
					"method_name": "Tunai Kasir",
					"payment_category": "Tunai",
					"is_default": 1,
					"icon": "cash",
					"sort_order": 30,
				}
			),
		)
		self.assertEqual(tunai["outlet"], self.outlet_a.name)
		self.assertEqual(tunai["is_default"], 1)

		transfer = catalog.save_payment_method(
			self.outlet_a.name,
			{"method_name": "BCA Transfer", "payment_category": "Transfer", "sort_order": 20},
		)
		ewallet = catalog.save_payment_method(
			self.outlet_a.name,
			{"method_name": "GoPay", "payment_category": "E-Wallet", "sort_order": 10},
		)
		qris = catalog.save_payment_method(
			self.outlet_a.name,
			{"method_name": "QRIS Statis", "payment_category": "QRIS", "is_default": 1, "sort_order": 5},
		)
		kartu = catalog.save_payment_method(
			self.outlet_a.name,
			{"method_name": "Debit EDC", "payment_category": "Kartu", "is_active": 0, "sort_order": 40},
		)

		# Default switch clears previous default in the same outlet.
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", tunai["name"], "is_default"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", qris["name"], "is_default"), 1)

		# Invalid category rejected.
		with self.assertRaises(frappe.ValidationError):
			catalog.save_payment_method(
				self.outlet_a.name,
				{"method_name": "Crypto", "payment_category": "Kripto"},
			)

		# Cashier can list active methods only, and cannot write/reorder/delete.
		frappe.set_user(self.cashier_a.name)
		active = catalog.list_payment_methods(self.outlet_a.name)
		self.assertEqual(
			[row["name"] for row in active],
			[qris["name"], ewallet["name"], transfer["name"], tunai["name"]],
		)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_payment_method(
				self.outlet_a.name,
				{"method_name": "Ilegal", "payment_category": "Tunai"},
			)
		with self.assertRaises(frappe.PermissionError):
			catalog.reorder_payment_methods(self.outlet_a.name, [tunai["name"]])
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_payment_method(self.outlet_a.name, tunai["name"])

		# Foreign outlet payment method for reorder/IDOR checks.
		frappe.set_user(self.manager_b.name)
		other_pm = catalog.save_payment_method(
			self.outlet_b.name,
			{"method_name": "Tunai B", "payment_category": "Tunai"},
		)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_payment_method(
				self.outlet_b.name,
				{"name": tunai["name"], "method_name": "Hijack"},
			)
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_payment_method(self.outlet_b.name, tunai["name"])

		# Reorder validations reject empty lists, invalid types, blanks, duplicates, missing, and foreign names.
		frappe.set_user(self.manager_a.name)
		for bad_list in (
			[],
			"[]",
			[123],
			[""],
			["   "],
			[tunai["name"], tunai["name"]],
			[tunai["name"], f" {tunai['name']} "],
		):
			with self.assertRaises(frappe.ValidationError, msg=f"bad_list={bad_list!r}"):
				catalog.reorder_payment_methods(self.outlet_a.name, bad_list)

		# Strict sort_order and Check flag parsing reject malformed inputs.
		for bad_sort in ("abc", "10x", True):
			with self.assertRaises(frappe.ValidationError, msg=f"sort_order={bad_sort!r}"):
				catalog.save_payment_method(
					self.outlet_a.name,
					{"name": tunai["name"], "sort_order": bad_sort},
				)
		for flag_field in ("is_default", "is_active"):
			for bad_flag in ("abc", 2, [], {}):
				with self.assertRaises(frappe.ValidationError, msg=f"{flag_field}={bad_flag!r}"):
					catalog.save_payment_method(
						self.outlet_a.name,
						{"name": tunai["name"], flag_field: bad_flag},
					)
		# Valid string/boolean flag representations are accepted cleanly.
		kartu = catalog.save_payment_method(
			self.outlet_a.name,
			{"name": kartu["name"], "is_active": "FALSE"},
		)
		self.assertEqual(kartu["is_active"], 0)
		kartu = catalog.save_payment_method(
			self.outlet_a.name,
			{"name": kartu["name"], "is_active": "true"},
		)
		self.assertEqual(kartu["is_active"], 1)
		kartu = catalog.save_payment_method(
			self.outlet_a.name,
			{"name": kartu["name"], "is_active": "0"},
		)
		self.assertEqual(kartu["is_active"], 0)

		with self.assertRaises(frappe.DoesNotExistError):
			catalog.reorder_payment_methods(self.outlet_a.name, [tunai["name"], "MISSING-PM"])

		with self.assertRaises(frappe.PermissionError):
			catalog.reorder_payment_methods(self.outlet_a.name, [tunai["name"], other_pm["name"]])

		# Valid reorder assigns sort_order = idx * 10 and returns refreshed list incl. inactive.
		reordered = catalog.reorder_payment_methods(
			self.outlet_a.name,
			json.dumps([tunai["name"], transfer["name"], qris["name"], ewallet["name"], kartu["name"]]),
		)
		self.assertEqual(
			[row["name"] for row in reordered],
			[tunai["name"], transfer["name"], qris["name"], ewallet["name"], kartu["name"]],
		)
		self.assertEqual(
			[row["sort_order"] for row in reordered],
			[10, 20, 30, 40, 50],
		)

		# Order reference archives default method and clears is_default = 0.
		make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			payment_method=qris["name"],
			payment_method_name=qris["method_name"],
			payment_category=qris["payment_category"],
		)
		archived_order = catalog.delete_payment_method(self.outlet_a.name, qris["name"])
		self.assertEqual(archived_order, {"action": "archived", "name": qris["name"]})
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", qris["name"], "is_active"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", qris["name"], "is_default"), 0)

		# Shift Payment reference also archives.
		make_shift(
			self.outlet_a.name,
			self.cashier_a.name,
			payments=[
				{
					"payment_method": transfer["name"],
					"payment_method_name": transfer["method_name"],
					"payment_category": transfer["payment_category"],
					"order_count": 1,
					"total_amount": 20000,
				}
			],
		)
		archived_shift = catalog.delete_payment_method(self.outlet_a.name, transfer["name"])
		self.assertEqual(archived_shift, {"action": "archived", "name": transfer["name"]})
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", transfer["name"], "is_active"), 0)

		# Unused method deletes cleanly.
		deleted = catalog.delete_payment_method(self.outlet_a.name, ewallet["name"])
		self.assertEqual(deleted, {"action": "deleted", "name": ewallet["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Payment Method", ewallet["name"]))

	def test_promos_crud_scope_clearing_numeric_validation_idor_and_archive(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.list_promos(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_promo(self.outlet_a.name, {"promo_name": "Ilegal"})

		frappe.set_user(self.manager_a.name)
		cat = self._make_category(self.outlet_a.name, "Roti Manis")
		prod = self._make_product(self.outlet_a.name, "Roti Susu")

		promo_cat = catalog.save_promo(
			self.outlet_a.name,
			{
				"outlet": self.outlet_b.name,
				"promo_name": "Diskon Kategori",
				"discount_type": "Percentage",
				"discount_value": "15.5",
				"max_discount_amount": "10000",
				"scope": "Category",
				"target_category": cat.name,
				"target_product": prod.name,
				"min_order_amount": "20000",
				"auto_apply": 1,
				"valid_from": "2026-12-01",
				"valid_upto": "2026-12-31",
			},
		)
		self.assertEqual(promo_cat["outlet"], self.outlet_a.name)
		self.assertEqual(promo_cat["target_category"], cat.name)
		self.assertIsNone(promo_cat["target_product"])
		self.assertEqual(promo_cat["discount_value"], 15.5)

		# Switching scope to Order clears target_category, and empty dates clear to None.
		promo_order = catalog.save_promo(
			self.outlet_a.name,
			{
				"name": promo_cat["name"],
				"scope": "Order",
				"valid_from": "",
				"valid_upto": None,
			},
		)
		self.assertIsNone(promo_order["target_category"])
		self.assertIsNone(promo_order["target_product"])
		self.assertIsNone(promo_order["valid_from"])
		self.assertIsNone(promo_order["valid_upto"])

		promo_unused = catalog.save_promo(
			self.outlet_a.name,
			{
				"promo_name": "Promo Produk",
				"discount_type": "Amount",
				"discount_value": 2000,
				"scope": "Product",
				"target_product": prod.name,
				"is_active": 0,
			},
		)
		self.assertEqual(len(catalog.list_promos(self.outlet_a.name)), 1)
		self.assertEqual(len(catalog.list_promos(self.outlet_a.name, include_inactive=1)), 2)

		# Strict numeric validation rejects malformed values.
		for field in ("discount_value", "max_discount_amount", "min_order_amount"):
			for bad in ("abc", "100x", "", None, True, float("nan"), float("inf")):
				with self.assertRaises(frappe.ValidationError, msg=f"{field}={bad!r}"):
					catalog.save_promo(
						self.outlet_a.name,
						{"name": promo_cat["name"], field: bad},
					)
		with self.assertRaises(frappe.ValidationError):
			catalog.save_promo(self.outlet_a.name, {"name": promo_cat["name"], "auto_apply": "abc"})

		# Cross-outlet IDOR rejected.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_promo(self.outlet_b.name, {"name": promo_cat["name"], "promo_name": "Hijack"})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_promo(self.outlet_b.name, promo_cat["name"])

		# Order reference archives; unused deletes.
		frappe.set_user(self.manager_a.name)
		make_order(self.outlet_a.name, self.cashier_a.name, promo=promo_cat["name"])
		self.assertEqual(
			catalog.delete_promo(self.outlet_a.name, promo_cat["name"]),
			{"action": "archived", "name": promo_cat["name"]},
		)
		self.assertEqual(frappe.db.get_value("POS 2 Promo", promo_cat["name"], "is_active"), 0)

		self.assertEqual(
			catalog.delete_promo(self.outlet_a.name, promo_unused["name"]),
			{"action": "deleted", "name": promo_unused["name"]},
		)
		self.assertFalse(frappe.db.exists("POS 2 Promo", promo_unused["name"]))

	def test_coupons_crud_used_count_guard_numeric_validation_idor_and_delete(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.list_coupons(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_coupon(self.outlet_a.name, {"coupon_code": "NOPE"})

		frappe.set_user(self.manager_a.name)
		coupon = catalog.save_coupon(
			self.outlet_a.name,
			{
				"outlet": self.outlet_b.name,
				"coupon_code": " hemat10 ",
				"description": "Promo opening",
				"discount_type": "Percentage",
				"discount_value": 10,
				"max_discount_amount": 5000,
				"min_order_amount": 15000,
				"max_uses": "20",
				"used_count": 99,
				"valid_from": "2026-12-01",
				"valid_upto": "2026-12-31",
			},
		)
		self.assertEqual(coupon["outlet"], self.outlet_a.name)
		self.assertEqual(coupon["coupon_code"], "HEMAT10")
		self.assertEqual(coupon["max_uses"], 20)
		self.assertEqual(coupon["used_count"], 0)

		coupon_unused = catalog.save_coupon(
			self.outlet_a.name,
			{
				"coupon_code": "UNUSED",
				"discount_type": "Amount",
				"discount_value": 3000,
				"max_uses": None,
				"is_active": 0,
			},
		)
		self.assertEqual(coupon_unused["max_uses"], 0)
		self.assertEqual(len(catalog.list_coupons(self.outlet_a.name)), 1)
		self.assertEqual(len(catalog.list_coupons(self.outlet_a.name, include_inactive=1)), 2)

		# used_count cannot be overridden on update either.
		frappe.db.set_value("POS 2 Coupon", coupon["name"], "used_count", 3)
		updated = catalog.save_coupon(
			self.outlet_a.name,
			{"name": coupon["name"], "description": "Diperbarui", "used_count": 0},
		)
		self.assertEqual(updated["description"], "Diperbarui")
		self.assertEqual(updated["used_count"], 3)

		for field in ("discount_value", "max_discount_amount", "min_order_amount"):
			for bad in ("abc", "50x", "", None, True, float("nan"), float("inf")):
				with self.assertRaises(frappe.ValidationError, msg=f"{field}={bad!r}"):
					catalog.save_coupon(self.outlet_a.name, {"name": coupon["name"], field: bad})

		for bad_int in (True, "abc", "10x", 1.5, -1):
			with self.assertRaises(frappe.ValidationError, msg=f"max_uses={bad_int!r}"):
				catalog.save_coupon(self.outlet_a.name, {"name": coupon["name"], "max_uses": bad_int})

		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_coupon(self.outlet_b.name, {"name": coupon["name"], "description": "Hijack"})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_coupon(self.outlet_b.name, coupon["name"])

		# used_count > 0 forces archive even with no POS 2 Order row.
		frappe.set_user(self.manager_a.name)
		archived_used = catalog.delete_coupon(self.outlet_a.name, coupon["name"])
		self.assertEqual(archived_used, {"action": "archived", "name": coupon["name"]})
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", coupon["name"], "is_active"), 0)

		# Unused coupon deletes cleanly.
		deleted = catalog.delete_coupon(self.outlet_a.name, coupon_unused["name"])
		self.assertEqual(deleted, {"action": "deleted", "name": coupon_unused["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Coupon", coupon_unused["name"]))

	def test_customers_cashier_create_only_manager_update_delete_search_and_history(self):
		from ropi_pos_2.api import catalog

		# Cashier can create a new customer and list/search customers.
		frappe.set_user(self.cashier_a.name)
		cust_a = catalog.save_customer(
			self.outlet_a.name,
			{
				"outlet": self.outlet_b.name,
				"customer_name": "Budi 50% Santoso",
				"phone": "0812_3456_7890",
				"notes": "Langganan pagi",
			},
		)
		self.assertEqual(cust_a["outlet"], self.outlet_a.name)

		# Cashier is DENIED updating an existing customer or deleting.
		with self.assertRaises(frappe.PermissionError):
			catalog.save_customer(
				self.outlet_a.name,
				{"name": cust_a["name"], "customer_name": "Budi Edit"},
			)
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_customer(self.outlet_a.name, cust_a["name"])

		# Manager can create/update customers and search escapes LIKE wildcards.
		frappe.set_user(self.manager_a.name)
		cust_a2 = catalog.save_customer(
			self.outlet_a.name,
			{"customer_name": "Siti Aminah", "phone": "081299990000", "is_active": 0},
		)
		updated = catalog.save_customer(
			self.outlet_a.name,
			{"name": cust_a["name"], "notes": "Updated note"},
		)
		self.assertEqual(updated["notes"], "Updated note")

		frappe.set_user(self.cashier_a.name)
		self.assertEqual([r["name"] for r in catalog.list_customers(self.outlet_a.name)], [cust_a["name"]])
		self.assertEqual(
			len(catalog.list_customers(self.outlet_a.name, include_inactive=1)),
			2,
		)
		self.assertEqual(
			[r["name"] for r in catalog.list_customers(self.outlet_a.name, search="50%")],
			[cust_a["name"]],
		)
		self.assertEqual(
			[r["name"] for r in catalog.list_customers(self.outlet_a.name, search="0812_3456")],
			[cust_a["name"]],
		)
		self.assertEqual(
			catalog.list_customers(self.outlet_a.name, search="' OR 1=1 --"),
			[],
		)

		# Create another outlet customer to verify cross-outlet guards.
		frappe.set_user(self.manager_b.name)
		cust_b = catalog.save_customer(
			self.outlet_b.name,
			{"customer_name": "Pelanggan B", "phone": "0899"},
		)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_customer(self.outlet_b.name, {"name": cust_a["name"], "customer_name": "Hijack"})
		with self.assertRaises(frappe.PermissionError):
			catalog.delete_customer(self.outlet_b.name, cust_a["name"])
		with self.assertRaises(frappe.PermissionError):
			catalog.get_customer_history(self.outlet_b.name, cust_a["name"])

		# Customer history omits total_hpp & gross_profit, respects ordering & strict limit clamping.
		o1 = make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			customer=cust_a["name"],
			order_datetime="2026-12-20 09:00:00",
			grand_total=25000,
			total_hpp=10000,
			gross_profit=15000,
			payment_method_name="Tunai",
		)
		o2 = make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			customer=cust_a["name"],
			order_datetime="2026-12-21 10:00:00",
			grand_total=40000,
			total_hpp=18000,
			gross_profit=22000,
			payment_method_name="QRIS",
		)

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.get_customer_history(self.outlet_a.name, cust_b["name"])

		with patch.object(frappe, "get_all", wraps=frappe.get_all) as get_all_spy:
			history = catalog.get_customer_history(self.outlet_a.name, cust_a["name"], limit=500)
		order_call = next(
			call for call in get_all_spy.call_args_list if call.args and call.args[0] == "POS 2 Order"
		)
		self.assertEqual(order_call.kwargs["limit"], 200)
		self.assertEqual([r["name"] for r in history], [o2.name, o1.name])
		expected_keys = {
			"name",
			"order_no",
			"order_datetime",
			"status",
			"is_return",
			"grand_total",
			"payment_method_name",
		}
		for row in history:
			self.assertEqual(set(row.keys()), expected_keys)
			self.assertNotIn("total_hpp", row)
			self.assertNotIn("gross_profit", row)

		clamped_low = catalog.get_customer_history(self.outlet_a.name, cust_a["name"], limit=0)
		self.assertEqual(len(clamped_low), 1)
		self.assertEqual(clamped_low[0]["name"], o2.name)

		clamped_neg = catalog.get_customer_history(self.outlet_a.name, cust_a["name"], limit=-10)
		self.assertEqual(len(clamped_neg), 1)

		for bad_limit in ("abc", 1.5):
			with self.assertRaises(
				(frappe.ValidationError, frappe.exceptions.FrappeTypeError),
				msg=f"limit={bad_limit!r}",
			):
				catalog.get_customer_history(self.outlet_a.name, cust_a["name"], limit=bad_limit)

		# Frappe v16 whitelist Pydantic coercion turns bool True -> 1 before entry; guard body directly too.
		for bad_limit in (True, "abc", 1.5):
			with self.assertRaises(frappe.ValidationError, msg=f"unwrapped limit={bad_limit!r}"):
				catalog.get_customer_history.__wrapped__(self.outlet_a.name, cust_a["name"], limit=bad_limit)

		# Order reference archives; unused deletes.
		frappe.set_user(self.manager_a.name)
		self.assertEqual(
			catalog.delete_customer(self.outlet_a.name, cust_a["name"]),
			{"action": "archived", "name": cust_a["name"]},
		)
		self.assertEqual(frappe.db.get_value("POS 2 Customer", cust_a["name"], "is_active"), 0)
		self.assertEqual(
			catalog.delete_customer(self.outlet_a.name, cust_a2["name"]),
			{"action": "deleted", "name": cust_a2["name"]},
		)
		self.assertFalse(frappe.db.exists("POS 2 Customer", cust_a2["name"]))

	def test_suppliers_crud_permissions_search_idor_and_future_archive_checks(self):
		from ropi_pos_2.api import purchasing

		# Cashier denied all supplier endpoints.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.list_suppliers(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(self.outlet_a.name, {"supplier_name": "Nope"})
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(self.outlet_a.name, "ANY")

		# Manager can list suppliers (read-only) but cannot create or delete suppliers.
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(self.outlet_a.name, {"supplier_name": "Nope Manager"})
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(self.outlet_a.name, "ANY")

		# Global Admin performs supplier CRUD.
		frappe.set_user(self.global_admin.name)
		sup1 = purchasing.save_supplier(
			self.outlet_a.name,
			{
				"outlet": self.outlet_b.name,
				"supplier_name": "PT Tepung 100%",
				"phone": "021_555_0101",
				"address": "Jakarta",
				"notes": "Pemasok utama",
				"is_hq_supplier": 1,
			},
		)
		self.assertEqual(sup1["outlet"], self.outlet_a.name)
		self.assertEqual(sup1["is_hq_supplier"], 1)

		sup2 = purchasing.save_supplier(
			self.outlet_a.name,
			{"supplier_name": "CV Mentega", "phone": "021999", "is_active": 0},
		)
		updated = purchasing.save_supplier(
			self.outlet_a.name,
			{"name": sup1["name"], "address": "Bandung", "is_hq_supplier": 0},
		)
		self.assertEqual(updated["address"], "Bandung")
		self.assertEqual(updated["is_hq_supplier"], 0)
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_supplier(
				self.outlet_a.name,
				{"name": sup1["name"], "is_hq_supplier": "abc"},
			)

		frappe.set_user(self.manager_a.name)
		self.assertEqual([r["name"] for r in purchasing.list_suppliers(self.outlet_a.name)], [sup1["name"]])
		self.assertEqual(len(purchasing.list_suppliers(self.outlet_a.name, include_inactive=1)), 2)
		self.assertEqual(
			[r["name"] for r in purchasing.list_suppliers(self.outlet_a.name, search="100%")],
			[sup1["name"]],
		)
		self.assertEqual(
			[r["name"] for r in purchasing.list_suppliers(self.outlet_a.name, search="021_555")],
			[sup1["name"]],
		)
		self.assertEqual(purchasing.list_suppliers(self.outlet_a.name, search="' OR 1=1 --"), [])

		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(self.outlet_b.name, {"name": sup1["name"], "supplier_name": "Hijack"})
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(self.outlet_b.name, sup1["name"])

		# Future Phase 4 reference tables trigger archive when present (Admin).
		frappe.set_user(self.global_admin.name)
		real_table_exists = frappe.db.table_exists
		real_exists = frappe.db.exists
		for ref_doctype in ("POS 2 Purchase Order", "POS 2 Purchase Receipt", "POS 2 Purchase Payment"):
			frappe.db.set_value("POS 2 Supplier", sup1["name"], "is_active", 1)

			def fake_table_exists(dt, *args, _ref=ref_doctype, **kwargs):
				if dt == _ref:
					return True
				return real_table_exists(dt, *args, **kwargs)

			def fake_exists(dt, filters=None, *args, _ref=ref_doctype, **kwargs):
				if dt == _ref and filters == {"supplier": sup1["name"]}:
					return "REF-1"
				return real_exists(dt, filters, *args, **kwargs)

			with (
				patch.object(frappe.db, "table_exists", side_effect=fake_table_exists),
				patch.object(frappe.db, "exists", side_effect=fake_exists),
			):
				res = purchasing.delete_supplier(self.outlet_a.name, sup1["name"])
			self.assertEqual(res, {"action": "archived", "name": sup1["name"]}, ref_doctype)
			self.assertEqual(frappe.db.get_value("POS 2 Supplier", sup1["name"], "is_active"), 0)

		# Unused supplier deletes cleanly when Phase 4 tables are absent.
		deleted = purchasing.delete_supplier(self.outlet_a.name, sup2["name"])
		self.assertEqual(deleted, {"action": "deleted", "name": sup2["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Supplier", sup2["name"]))

	def test_expense_categories_crud_permissions_idor_and_future_archive_check(self):
		from ropi_pos_2.api import finance

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			finance.list_expense_categories(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			finance.save_expense_category(self.outlet_a.name, {"category_name": "Nope"})
		with self.assertRaises(frappe.PermissionError):
			finance.delete_expense_category(self.outlet_a.name, "ANY")

		frappe.set_user(self.manager_a.name)
		ec1 = finance.save_expense_category(
			self.outlet_a.name,
			{"outlet": self.outlet_b.name, "category_name": "Listrik", "sort_order": 2},
		)
		self.assertEqual(ec1["outlet"], self.outlet_a.name)
		ec2 = finance.save_expense_category(
			self.outlet_a.name,
			{"category_name": "Gas", "sort_order": 1, "is_active": 0},
		)
		updated = finance.save_expense_category(
			self.outlet_a.name,
			{"name": ec1["name"], "category_name": "Listrik & Air", "sort_order": 5},
		)
		self.assertEqual(updated["category_name"], "Listrik & Air")
		self.assertEqual(updated["sort_order"], 5)
		for bad_sort in ("abc", "10x", True):
			with self.assertRaises(frappe.ValidationError, msg=f"expense sort_order={bad_sort!r}"):
				finance.save_expense_category(
					self.outlet_a.name,
					{"name": ec1["name"], "sort_order": bad_sort},
				)
		with self.assertRaises(frappe.ValidationError):
			finance.save_expense_category(
				self.outlet_a.name,
				{"name": ec1["name"], "is_active": "abc"},
			)

		self.assertEqual(
			[r["name"] for r in finance.list_expense_categories(self.outlet_a.name)],
			[ec1["name"]],
		)
		self.assertEqual(
			[r["name"] for r in finance.list_expense_categories(self.outlet_a.name, include_inactive=1)],
			[ec2["name"], ec1["name"]],
		)

		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			finance.save_expense_category(
				self.outlet_b.name,
				{"name": ec1["name"], "category_name": "Hijack"},
			)
		with self.assertRaises(frappe.PermissionError):
			finance.delete_expense_category(self.outlet_b.name, ec1["name"])

		# Future Phase 5 POS 2 Expense table triggers archive when present.
		frappe.set_user(self.manager_a.name)
		real_table_exists = frappe.db.table_exists
		real_exists = frappe.db.exists

		def fake_table_exists(dt, *args, **kwargs):
			if dt == "POS 2 Expense":
				return True
			return real_table_exists(dt, *args, **kwargs)

		def fake_exists(dt, filters=None, *args, **kwargs):
			if dt == "POS 2 Expense" and filters == {"category": ec1["name"]}:
				return "EXP-1"
			return real_exists(dt, filters, *args, **kwargs)

		with (
			patch.object(frappe.db, "table_exists", side_effect=fake_table_exists),
			patch.object(frappe.db, "exists", side_effect=fake_exists),
		):
			archived = finance.delete_expense_category(self.outlet_a.name, ec1["name"])
		self.assertEqual(archived, {"action": "archived", "name": ec1["name"]})
		self.assertEqual(frappe.db.get_value("POS 2 Expense Category", ec1["name"], "is_active"), 0)

		deleted = finance.delete_expense_category(self.outlet_a.name, ec2["name"])
		self.assertEqual(deleted, {"action": "deleted", "name": ec2["name"]})
		self.assertFalse(frappe.db.exists("POS 2 Expense Category", ec2["name"]))
