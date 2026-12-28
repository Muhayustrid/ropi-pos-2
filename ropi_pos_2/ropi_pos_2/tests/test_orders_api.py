import csv
import inspect
import io
import math
from decimal import Decimal
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import today

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import activate_outlet_price_list
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestOrdersApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet(
			"ORD-A",
			"Orders Outlet A",
			is_active=1,
			require_shift=1,
			enable_inventory=1,
			allow_cashier_void=0,
			allow_negative_stock=0,
			enable_tax=1,
			tax_label="PB1",
			tax_pct=10,
			enable_service_charge=1,
			service_charge_label="Service",
			service_charge_pct=5,
			rounding_step="500",
		)
		self.outlet_b = make_outlet("ORD-B", "Orders Outlet B", is_active=1, require_shift=1)

		self.cashier_a = make_user("pos2-ord-cashier-a@example.com")
		self.manager_a = make_user("pos2-ord-manager-a@example.com")
		self.manager_b = make_user("pos2-ord-manager-b@example.com")
		self.admin = make_user("pos2-ord-admin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.admin.name, ROLE_ADMIN, [], all_outlets=1)

		for user_doc, display_name in (
			(self.cashier_a, "Kasir Order A"),
			(self.manager_a, "Manajer Order A"),
			(self.manager_b, "Manajer Order B"),
			(self.admin, "Admin Order"),
		):
			frappe.db.set_value(
				"User",
				user_doc.name,
				{"first_name": display_name, "full_name": display_name},
			)

		self.cat_a = frappe.get_doc(
			{
				"doctype": "POS 2 Category",
				"outlet": self.outlet_a.name,
				"category_name": "Roti",
				"color": "#0070cc",
				"icon": "bakery_dining",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		self.prod_bread = self._make_product(
			self.outlet_a.name,
			"Roti Manis",
			price=10300,
			hpp=4100,
			track_stock=1,
			current_stock=20,
		)
		self.prod_topping = self._make_product(
			self.outlet_a.name,
			"Keju Parut",
			price=3000,
			hpp=1200,
			track_stock=1,
			current_stock=15,
		)
		self.prod_drink = self._make_product(
			self.outlet_a.name,
			"Teh Hangat",
			price=5000,
			hpp=1500,
			track_stock=0,
			current_stock=0,
		)
		self.pkg_bundle = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Hemat",
				"category": self.cat_a.name,
				"base_price": 15000,
				"is_active": 1,
				"items": [{"product": self.prod_bread.name, "qty": 1}],
				"groups": [{"group_title": "Topping", "min_select": 1, "max_select": 1, "sort_order": 1}],
				"options": [
					{"group_title": "Topping", "product": self.prod_topping.name, "extra_price": 2000}
				],
			}
		).insert(ignore_permissions=True)

		self.pm_tunai_a = self._make_payment(self.outlet_a.name, "Tunai", "Tunai", is_default=1)
		self.pm_qris_a = self._make_payment(self.outlet_a.name, "QRIS", "QRIS")
		self.pm_tunai_b = self._make_payment(self.outlet_b.name, "Tunai B", "Tunai", is_default=1)

		self.cust_a = frappe.get_doc(
			{
				"doctype": "POS 2 Customer",
				"outlet": self.outlet_a.name,
				"customer_name": "Budi Santoso",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		self.coupon_a = frappe.get_doc(
			{
				"doctype": "POS 2 Coupon",
				"outlet": self.outlet_a.name,
				"coupon_code": "HEMAT10",
				"discount_type": "Percentage",
				"discount_value": 10,
				"max_uses": 5,
				"used_count": 0,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		activate_outlet_price_list(
			self.outlet_a.name,
			products=[self.prod_bread, self.prod_topping, self.prod_drink],
			packages=[self.pkg_bundle],
		)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def _make_product(self, outlet: str, name: str, **overrides):
		doc = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": name,
				"category": self.cat_a.name if outlet == self.outlet_a.name else None,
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

	def _open_shift(self, user: str, outlet: str, opening_cash: float = 100000):
		from ropi_pos_2.api import shifts

		prev = frappe.session.user
		frappe.set_user(user)
		try:
			return shifts.open_shift(outlet, opening_cash=opening_cash, shift_label="Shift Uji")
		finally:
			frappe.set_user(prev)

	def _submit_order(
		self,
		user: str,
		outlet: str,
		*,
		req_id: str,
		items: list[dict],
		payment_method: str,
		tender_amount: float = 500000,
		buyer_name: str | None = None,
		customer: str | None = None,
		coupon_code: str | None = None,
		order_note: str | None = None,
	) -> dict:
		from ropi_pos_2.api import cashier

		prev = frappe.session.user
		frappe.set_user(user)
		try:
			payload = {
				"client_request_id": req_id,
				"items": items,
				"payment_method": payment_method,
				"tender_amount": tender_amount,
			}
			if buyer_name is not None:
				payload["buyer_name"] = buyer_name
			if customer is not None:
				payload["customer"] = customer
			if coupon_code is not None:
				payload["coupon_code"] = coupon_code
			if order_note is not None:
				payload["order_note"] = order_note
			return cashier.submit_order(outlet, payload)["order"]
		finally:
			frappe.set_user(prev)

	def _stock_of(self, product_name: str) -> float:
		return float(frappe.db.get_value("POS 2 Product", product_name, "current_stock"))

	def test_whitelist_hardening_all_endpoints(self):
		from ropi_pos_2.api import common, orders

		expected = {
			orders.list_orders: ({"GET", "POST", "QUERY"}, list),
			orders.get_order_detail: ({"GET", "POST", "QUERY"}, dict),
			orders.void_order: ({"POST"}, dict),
			orders.create_return: ({"POST"}, dict),
			orders.export_orders_csv: ({"GET", "POST", "QUERY"}, None),
		}
		self.assertEqual(len(expected), 5)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertEqual(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

		self.assertEqual(common.escape_spreadsheet_cell("=SUM(A1)"), "'=SUM(A1)")
		self.assertEqual(common.escape_spreadsheet_cell("+1+1"), "'+1+1")
		self.assertEqual(common.escape_spreadsheet_cell("-100"), "'-100")
		self.assertEqual(common.escape_spreadsheet_cell("@cmd"), "'@cmd")
		self.assertEqual(common.escape_spreadsheet_cell("\tfoo"), "'\tfoo")
		self.assertEqual(common.escape_spreadsheet_cell("\rbar"), "'\rbar")
		self.assertEqual(common.escape_spreadsheet_cell("\n=1+1"), "'\n=1+1")
		self.assertEqual(common.escape_spreadsheet_cell("  =1+1"), "'  =1+1")
		self.assertEqual(common.escape_spreadsheet_cell("\x00=1+1"), "'=1+1")
		self.assertEqual(common.escape_spreadsheet_cell("\x0b=1+1"), "'=1+1")
		self.assertEqual(common.escape_spreadsheet_cell("\x0c=1+1"), "'=1+1")
		self.assertEqual(common.escape_spreadsheet_cell("\x00=HYPERLINK(\"https://evil.example\",\"x\")"), "'=HYPERLINK(\"https://evil.example\",\"x\")")
		self.assertIs(common.escape_spreadsheet_cell(True), True)
		self.assertIs(common.escape_spreadsheet_cell(False), False)
		self.assertEqual(common.escape_spreadsheet_cell(-12500.0), -12500.0)
		self.assertEqual(common.escape_spreadsheet_cell(Decimal("-500")), Decimal("-500"))
		self.assertEqual(common.escape_spreadsheet_cell(42), 42)
		self.assertEqual(common.escape_spreadsheet_cell("Roti Coklat"), "Roti Coklat")

	def test_list_and_detail_permissions_idor_search_and_hpp_masking(self):
		from ropi_pos_2.api import orders

		self._open_shift(self.cashier_a.name, self.outlet_a.name)
		order_a = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-list-1",
			items=[{"product": self.prod_bread.name, "qty": 2}],
			payment_method=self.pm_tunai_a.name,
			customer=self.cust_a.name,
			buyer_name="Pembeli 100%_Uji",
		)

		# Foreign manager cannot list or read outlet A order (IDOR guard).
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			orders.list_orders(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			orders.get_order_detail(self.outlet_b.name, order_a["name"])

		# Cashier search matches customer_name and escapes LIKE wildcards.
		frappe.set_user(self.cashier_a.name)
		by_cust = orders.list_orders(self.outlet_a.name, search="Budi Santoso")
		self.assertEqual([r["name"] for r in by_cust], [order_a["name"]])

		by_wildcard = orders.list_orders(self.outlet_a.name, search="100%_")
		self.assertEqual([r["name"] for r in by_wildcard], [order_a["name"]])
		self.assertEqual(orders.list_orders(self.outlet_a.name, search="100XX"), [])

		# Strict ISO dates reject sentinel 0001-01-01 and accept 9999-12-31.
		with self.assertRaises(frappe.ValidationError):
			orders.list_orders(self.outlet_a.name, date_from="0001-01-01")
		with self.assertRaises(frappe.ValidationError):
			orders.list_orders(self.outlet_a.name, date_to="2026-02-30")
		far_future = orders.list_orders(self.outlet_a.name, date_from=today(), date_to="9999-12-31")
		self.assertEqual(len(far_future), 1)

		# Cashier strictly never receives HPP/gross_profit keys in list or detail.
		for field in ("total_hpp", "gross_profit"):
			self.assertNotIn(field, by_cust[0])
		detail_cashier = orders.get_order_detail(self.outlet_a.name, order_a["name"])
		for field in ("total_hpp", "gross_profit"):
			self.assertNotIn(field, detail_cashier)
		for item in detail_cashier["items"]:
			self.assertNotIn("unit_hpp_snapshot", item)
			self.assertNotIn("total_hpp", item)
		self.assertFalse(detail_cashier["can_void"])
		self.assertTrue(detail_cashier["can_return"])

		# Manager receives exact HPP/gross_profit and can void on open shift.
		frappe.set_user(self.manager_a.name)
		mgr_list = orders.list_orders(self.outlet_a.name)
		self.assertIn("total_hpp", mgr_list[0])
		self.assertIn("gross_profit", mgr_list[0])
		detail_mgr = orders.get_order_detail(self.outlet_a.name, order_a["name"])
		self.assertEqual(detail_mgr["total_hpp"], 8200.0)
		self.assertEqual(detail_mgr["items"][0]["unit_hpp_snapshot"], 4100.0)
		self.assertEqual(detail_mgr["items"][0]["total_hpp"], 8200.0)
		self.assertTrue(detail_mgr["can_void"])

	def test_void_order_cashier_policy_stock_coupon_and_guards(self):
		from ropi_pos_2.api import orders, shifts

		shift_a = self._open_shift(self.cashier_a.name, self.outlet_a.name)
		order = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-void-1",
			items=[
				{"product": self.prod_bread.name, "qty": 2},
				{
					"package": self.pkg_bundle.name,
					"qty": 1,
					"selected_options": [{"group_title": "Topping", "product": self.prod_topping.name}],
				},
			],
			payment_method=self.pm_tunai_a.name,
			coupon_code="HEMAT10",
		)
		self.assertEqual(self._stock_of(self.prod_bread.name), 17.0)  # 20 - 2 - 1
		self.assertEqual(self._stock_of(self.prod_topping.name), 14.0)  # 15 - 1
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", self.coupon_a.name, "used_count"), 1)

		# Cashier blocked when allow_cashier_void=0.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			orders.void_order(self.outlet_a.name, order["name"], "Salah input")

		# Cashier allowed when allow_cashier_void=1.
		frappe.set_user("Administrator")
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "allow_cashier_void", 1)
		frappe.set_user(self.cashier_a.name)
		voided = orders.void_order(self.outlet_a.name, order["name"], "Salah input kasir")
		self.assertEqual(voided["status"], "Voided")
		self.assertEqual(voided["void_reason"], "Salah input kasir")
		self.assertEqual(voided["voided_by"], self.cashier_a.name)
		self.assertNotIn("total_hpp", voided)
		self.assertEqual(self._stock_of(self.prod_bread.name), 20.0)
		self.assertEqual(self._stock_of(self.prod_topping.name), 15.0)
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", self.coupon_a.name, "used_count"), 0)

		# Second void rejected.
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, order["name"], "Void ulang")

		# Order with an existing return cannot be voided.
		order_ret = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-void-ret-guard",
			items=[{"product": self.prod_bread.name, "qty": 2}],
			payment_method=self.pm_tunai_a.name,
		)
		orders.create_return(
			self.outlet_a.name,
			order_ret["name"],
			[{"order_item": order_ret["items"][0]["name"], "qty": 1}],
			"Retur sebagian",
		)
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, order_ret["name"], "Coba void setelah retur")

		# Void on a Closed shift is rejected.
		order_closed = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-void-closed",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
		)
		frappe.set_user(self.cashier_a.name)
		shifts.close_shift(self.outlet_a.name, shift_a["name"], closing_cash=100000)
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, order_closed["name"], "Shift sudah tutup")

	def test_create_return_partial_then_full_exact_residual_closed_shift(self):
		from ropi_pos_2.api import orders, shifts

		shift_1 = self._open_shift(self.cashier_a.name, self.outlet_a.name)
		orig = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-ret-1",
			items=[
				{"product": self.prod_bread.name, "qty": 3},
				{"product": self.prod_drink.name, "qty": 1},
			],
			payment_method=self.pm_tunai_a.name,
			coupon_code="HEMAT10",
		)
		self.assertEqual(self._stock_of(self.prod_bread.name), 17.0)
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", self.coupon_a.name, "used_count"), 1)

		# Close original shift and open a new shift before creating returns.
		frappe.set_user(self.cashier_a.name)
		shifts.close_shift(self.outlet_a.name, shift_1["name"], closing_cash=100000)
		shift_2 = self._open_shift(self.manager_a.name, self.outlet_a.name, opening_cash=50000)

		frappe.set_user(self.manager_a.name)
		orig_detail = orders.get_order_detail(self.outlet_a.name, orig["name"])
		bread_item_id = orig_detail["items"][0]["name"]
		drink_item_id = orig_detail["items"][1]["name"]

		ret_1 = orders.create_return(
			self.outlet_a.name,
			orig["name"],
			[{"order_item": bread_item_id, "qty": 1}],
			"Roti kurang fresh",
		)
		self.assertTrue(ret_1["order_no"].startswith(f"{self.outlet_a.name}-RET-"))
		self.assertEqual(ret_1["status"], "Returned")
		self.assertEqual(ret_1["is_return"], 1)
		self.assertEqual(ret_1["shift"], shift_2["name"])
		self.assertEqual(ret_1["change_amount"], 0.0)
		self.assertLess(ret_1["grand_total"], 0)
		self.assertLess(ret_1["items"][0]["qty"], 0)
		self.assertEqual(ret_1["items"][0]["source_order_item"], bread_item_id)
		self.assertEqual(self._stock_of(self.prod_bread.name), 18.0)

		# Over-return guard.
		with self.assertRaises(frappe.ValidationError):
			orders.create_return(
				self.outlet_a.name,
				orig["name"],
				[{"order_item": bread_item_id, "qty": 3}],
				"Kelebihan qty",
			)

		# Complete the remaining quantities across both items.
		ret_2 = orders.create_return(
			self.outlet_a.name,
			orig["name"],
			[
				{"order_item": bread_item_id, "qty": 2},
				{"order_item": drink_item_id, "qty": 1},
			],
			"Tutup semua sisa",
		)
		self.assertEqual(self._stock_of(self.prod_bread.name), 20.0)

		# Cumulative sum across original + partial + final return must equal exact Rp 0.
		for field in (
			"subtotal",
			"discount_amount",
			"service_charge_amount",
			"tax_amount",
			"rounding_adjustment",
			"grand_total",
			"total_hpp",
			"gross_profit",
		):
			total = Decimal(str(orig_detail[field])) + Decimal(str(ret_1[field])) + Decimal(str(ret_2[field]))
			self.assertEqual(total, Decimal("0"), f"Mismatch on {field}: {total}")

		# Coupon used_count must NEVER be decremented by full Return.
		self.assertEqual(frappe.db.get_value("POS 2 Coupon", self.coupon_a.name, "used_count"), 1)

		final_detail = orders.get_order_detail(self.outlet_a.name, orig["name"])
		self.assertFalse(final_detail["can_return"])
		self.assertEqual(len(final_detail["returns"]), 2)
		self.assertEqual(final_detail["items"][0]["remaining_returnable_qty"], 0.0)
		self.assertEqual(final_detail["items"][1]["remaining_returnable_qty"], 0.0)

		# Shift 2 cash expected reflects cash out from both returns.
		summary = shifts.get_shift_summary(self.outlet_a.name, shift_2["name"])
		self.assertEqual(summary["total_returns"], orig_detail["grand_total"])
		self.assertEqual(summary["expected_cash"], 50000.0 - orig_detail["grand_total"])

	def test_create_return_refund_method_override_and_restore_stock_toggle(self):
		from ropi_pos_2.api import orders

		self._open_shift(self.cashier_a.name, self.outlet_a.name)
		self._open_shift(self.manager_a.name, self.outlet_a.name)
		order = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-ret-pm-1",
			items=[{"product": self.prod_bread.name, "qty": 2}],
			payment_method=self.pm_tunai_a.name,
		)
		item_id = order["items"][0]["name"]
		self.assertEqual(self._stock_of(self.prod_bread.name), 18.0)

		# Cashier blocked from overriding refund payment method.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			orders.create_return(
				self.outlet_a.name,
				order["name"],
				[{"order_item": item_id, "qty": 1}],
				"Ganti ke QRIS",
				payment_method=self.pm_qris_a.name,
			)

		# restore_stock_on_return=0 skips stock ledger restoration.
		ret_no_stock = orders.create_return(
			self.outlet_a.name,
			order["name"],
			[{"order_item": item_id, "qty": 1}],
			"Roti rusak/dibuang",
			restore_stock_on_return=0,
		)
		self.assertEqual(ret_no_stock["restore_stock_on_return"], 0)
		self.assertEqual(self._stock_of(self.prod_bread.name), 18.0)
		self.assertFalse(
			frappe.db.exists(
				"POS 2 Stock Ledger",
				{"voucher_type": "POS 2 Order", "voucher_no": ret_no_stock["name"]},
			)
		)
		self.assertNotIn("total_hpp", ret_no_stock)

		# Manager can override refund payment method and restore stock on the remaining qty.
		frappe.set_user(self.manager_a.name)
		ret_qris = orders.create_return(
			self.outlet_a.name,
			order["name"],
			[{"order_item": item_id, "qty": 1}],
			"Refund via QRIS",
			restore_stock_on_return=1,
			payment_method=self.pm_qris_a.name,
		)
		self.assertEqual(ret_qris["payment_method"], self.pm_qris_a.name)
		self.assertEqual(ret_qris["payment_category"], "QRIS")
		self.assertEqual(ret_qris["restore_stock_on_return"], 1)
		self.assertEqual(self._stock_of(self.prod_bread.name), 19.0)
		self.assertTrue(
			frappe.db.exists(
				"POS 2 Stock Ledger",
				{"voucher_type": "POS 2 Order", "voucher_no": ret_qris["name"]},
			)
		)

	def test_export_orders_csv_bom_hpp_masking_and_formula_escape(self):
		from ropi_pos_2.api import orders

		self._open_shift(self.cashier_a.name, self.outlet_a.name)
		orig = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-csv-1",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
			buyer_name="=SUM(A1)",
			order_note="@cmd|test",
		)
		frappe.set_user(self.cashier_a.name)
		orders.create_return(
			self.outlet_a.name,
			orig["name"],
			[{"order_item": orig["items"][0]["name"], "qty": 1}],
			"+refund note",
		)

		ctrl = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-csv-ctrl",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
			buyer_name="placeholder",
			order_note="placeholder",
		)
		frappe.db.set_value(
			"POS 2 Order",
			ctrl["name"],
			{
				"buyer_name": "\x00=1+1",
				"order_note": '\x00=HYPERLINK("https://evil.example","klik")',
			},
			update_modified=False,
		)

		# Cashier CSV omits HPP/profit columns, has UTF-8 BOM, escapes formula cells, leaves numbers raw.
		orders.export_orders_csv(self.outlet_a.name)
		cashier_bytes = frappe.local.response["filecontent"]
		self.assertTrue(cashier_bytes.startswith(b"\xef\xbb\xbf"))
		self.assertNotIn(b"\x00", cashier_bytes)
		self.assertEqual(frappe.local.response["type"], "download")
		self.assertEqual(frappe.local.response["filename"], "transaksi-ord-a.csv")
		cashier_rows = list(csv.reader(io.StringIO(cashier_bytes.decode("utf-8-sig"))))
		self.assertNotIn("Total HPP", cashier_rows[0])
		self.assertNotIn("Laba Kotor", cashier_rows[0])
		header_idx = {col: idx for idx, col in enumerate(cashier_rows[0])}
		ret_row = next(r for r in cashier_rows[1:] if r[header_idx["Status"]] == "Returned")
		paid_row = next(r for r in cashier_rows[1:] if r[header_idx["No Order"]] == orig["order_no"])
		ctrl_row = next(r for r in cashier_rows[1:] if r[header_idx["No Order"]] == ctrl["order_no"])
		self.assertEqual(paid_row[header_idx["Pembeli"]], "'=SUM(A1)")
		self.assertEqual(paid_row[header_idx["Catatan"]], "'@cmd|test")
		self.assertEqual(ctrl_row[header_idx["Pembeli"]], "'=1+1")
		self.assertEqual(
			ctrl_row[header_idx["Catatan"]],
			'\'=HYPERLINK("https://evil.example","klik")',
		)
		self.assertEqual(ret_row[header_idx["Alasan Retur"]], "'+refund note")
		# Negative return numeric column must NOT be prefixed with apostrophe.
		self.assertTrue(ret_row[header_idx["Grand Total"]].startswith("-"))

		# Manager CSV includes HPP and Laba Kotor columns.
		frappe.set_user(self.manager_a.name)
		orders.export_orders_csv(self.outlet_a.name)
		mgr_bytes = frappe.local.response["filecontent"]
		self.assertTrue(mgr_bytes.startswith(b"\xef\xbb\xbf"))
		mgr_rows = list(csv.reader(io.StringIO(mgr_bytes.decode("utf-8-sig"))))
		self.assertIn("Total HPP", mgr_rows[0])
		self.assertIn("Laba Kotor", mgr_rows[0])

		# Foreign manager blocked from exporting outlet A orders (IDOR guard).
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			orders.export_orders_csv(self.outlet_a.name)

	def test_return_rounding_zero_clamp_negative_profit_and_cashier_returns_masking(self):
		from ropi_pos_2.api import orders

		frappe.set_user("Administrator")
		# Configure 1000 rounding step with zero tax/service so small subtotal rounds down to 0.
		outlet_round = make_outlet(
			"ORD-RND",
			"Rounding Outlet",
			is_active=1,
			require_shift=0,
			enable_tax=0,
			enable_service_charge=0,
			rounding_step="1000",
		)
		for user_name in (self.cashier_a.name, self.manager_a.name):
			access_doc = frappe.get_doc("POS 2 User Access", user_name)
			access_doc.append("outlets", {"outlet": outlet_round.name})
			access_doc.save(ignore_permissions=True)
		pm_rnd = self._make_payment(outlet_round.name, "Tunai", "Tunai", is_default=1)
		# Sell below HPP (price=200 < hpp=500) so gross_profit is negative, and 2*200=400 rounds down to 0!
		prod_loss = self._make_product(
			outlet_round.name,
			"Sample Rugi",
			price=200,
			hpp=500,
			track_stock=1,
			current_stock=10,
		)
		activate_outlet_price_list(outlet_round.name, products=[prod_loss])
		orig = self._submit_order(
			self.cashier_a.name,
			outlet_round.name,
			req_id="ord-rnd-zero-1",
			items=[{"product": prod_loss.name, "qty": 2}],
			payment_method=pm_rnd.name,
			tender_amount=0,
		)
		self.assertEqual(orig["grand_total"], 0.0)
		self.assertEqual(orig["rounding_adjustment"], -400.0)

		frappe.set_user(self.cashier_a.name)
		ret_1 = orders.create_return(
			outlet_round.name,
			orig["name"],
			[{"order_item": orig["items"][0]["name"], "qty": 1}],
			"Retur 1",
		)
		self.assertLessEqual(ret_1["grand_total"], 0.0)
		self.assertEqual(ret_1["grand_total"], 0.0)
		self.assertEqual(math.copysign(1.0, ret_1["grand_total"]), 1.0)
		self.assertEqual(math.copysign(1.0, ret_1["tax_amount"]), 1.0)

		# Cashier detail strictly masks HPP/gross_profit inside linked returns summary too.
		cashier_detail = orders.get_order_detail(outlet_round.name, orig["name"])
		self.assertEqual(len(cashier_detail["returns"]), 1)
		for field in ("total_hpp", "gross_profit"):
			self.assertNotIn(field, cashier_detail["returns"][0])

		frappe.set_user(self.manager_a.name)
		orig_mgr = orders.get_order_detail(outlet_round.name, orig["name"])
		self.assertEqual(orig_mgr["gross_profit"], -600.0)
		self.assertIn("total_hpp", orig_mgr["returns"][0])
		self.assertIn("gross_profit", orig_mgr["returns"][0])

		ret_2 = orders.create_return(
			outlet_round.name,
			orig["name"],
			[{"order_item": orig["items"][0]["name"], "qty": 1}],
			"Retur 2",
		)
		for field in ("subtotal", "rounding_adjustment", "grand_total", "total_hpp", "gross_profit"):
			ret_1_val = (
				orig_mgr["returns"][0][field]
				if field in orig_mgr["returns"][0]
				else frappe.db.get_value("POS 2 Order", ret_1["name"], field)
			)
			total = (
				Decimal(str(orig_mgr[field]))
				+ Decimal(str(ret_1_val))
				+ Decimal(str(ret_2[field]))
			)
			self.assertEqual(total, Decimal("0"), f"Mismatch on {field}: {total}")

		# Partial return with rounding_step=500 where grand_total=0 must never return positive grand_total.
		frappe.set_user("Administrator")
		frappe.db.set_value("POS 2 Outlet", outlet_round.name, "rounding_step", "500")
		prod_rnd500 = self._make_product(
			outlet_round.name,
			"Sample 500",
			price=100,
			hpp=50,
			track_stock=0,
		)
		orig_500 = self._submit_order(
			self.manager_a.name,
			outlet_round.name,
			req_id="ord-rnd-500-1",
			items=[{"product": prod_rnd500.name, "qty": 2}],
			payment_method=pm_rnd.name,
			tender_amount=0,
		)
		self.assertEqual(orig_500["grand_total"], 0.0)
		frappe.set_user(self.manager_a.name)
		ret_500 = orders.create_return(
			outlet_round.name,
			orig_500["name"],
			[{"order_item": orig_500["items"][0]["name"], "qty": 1}],
			"Cek clamp 500",
		)
		self.assertLessEqual(ret_500["grand_total"], 0.0)
		self.assertEqual(ret_500["grand_total"], 0.0)

	def test_component_order_partial_return_and_void_restore_exact_snapshot_after_edit(self):
		from ropi_pos_2.api import catalog, orders

		frappe.set_user(self.manager_a.name)
		coffee = catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Bubuk Kopi", "hpp": 150, "track_stock": 1, "show_in_pos": 0},
		)
		gelas = catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Gelas Cup", "hpp": 800, "track_stock": 1, "show_in_pos": 0},
		)
		frappe.db.set_value("POS 2 Product", coffee["name"], "current_stock", 500)
		frappe.db.set_value("POS 2 Product", gelas["name"], "current_stock", 50)
		drink = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Es Kopi Susu",
				"price": 18000,
				"show_in_pos": 1,
				"components": [
					{"ingredient": coffee["name"], "qty": 25},
					{"ingredient": gelas["name"], "qty": 1},
				],
			},
		)
		drink_doc = frappe.get_doc("POS 2 Product", drink["name"])
		activate_outlet_price_list(self.outlet_a.name, products=[drink_doc])
		self._open_shift(self.cashier_a.name, self.outlet_a.name)
		self._open_shift(self.manager_a.name, self.outlet_a.name)

		ord_ret = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-comp-ret-1",
			items=[{"product": drink["name"], "qty": 2}],
			payment_method=self.pm_qris_a.name,
		)
		ord_void = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-comp-void-1",
			items=[{"product": drink["name"], "qty": 2}],
			payment_method=self.pm_qris_a.name,
		)
		# 4 cups sold -> -100 g coffee (400), -4 pcs gelas (46)
		self.assertEqual(frappe.db.get_value("POS 2 Product", coffee["name"], "current_stock"), 400.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", gelas["name"], "current_stock"), 46.0)

		# Edit product components AFTER checkout (change coffee from 25 g to 40 g).
		frappe.set_user(self.manager_a.name)
		catalog.save_product(
			self.outlet_a.name,
			{
				"name": drink["name"],
				"components": [
					{"ingredient": coffee["name"], "qty": 40},
					{"ingredient": gelas["name"], "qty": 1},
				],
			},
		)

		# Partial return of 1 cup restores exact snapshot (+25 g coffee, +1 gelas), NOT 40 g.
		orders.create_return(
			self.outlet_a.name,
			ord_ret["name"],
			[{"order_item": ord_ret["items"][0]["name"], "qty": 1}],
			"Salah pesan",
		)
		self.assertEqual(frappe.db.get_value("POS 2 Product", coffee["name"], "current_stock"), 425.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", gelas["name"], "current_stock"), 47.0)

		# Void of 2-cup order restores exact snapshot (+50 g coffee, +2 gelas).
		orders.void_order(self.outlet_a.name, ord_void["name"], "Batal pelanggan")
		self.assertEqual(frappe.db.get_value("POS 2 Product", coffee["name"], "current_stock"), 475.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", gelas["name"], "current_stock"), 49.0)

	def test_void_shiftless_order_idor_and_return_input_validation_and_package_restore(self):
		from ropi_pos_2.api import orders

		# Create shiftless Tunai and QRIS orders while require_shift=0, then enable require_shift=1.
		frappe.set_user("Administrator")
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "require_shift", 0)
		order_cash = self._submit_order(
			self.manager_a.name,
			self.outlet_a.name,
			req_id="ord-noshift-cash",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
		)
		order_qris = self._submit_order(
			self.manager_a.name,
			self.outlet_a.name,
			req_id="ord-noshift-qris",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_qris_a.name,
		)
		order_pkg = self._submit_order(
			self.manager_a.name,
			self.outlet_a.name,
			req_id="ord-pkg-ret",
			items=[
				{
					"package": self.pkg_bundle.name,
					"qty": 2,
					"selected_options": [{"group_title": "Topping", "product": self.prod_topping.name}],
				}
			],
			payment_method=self.pm_qris_a.name,
		)
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "require_shift", 1)

		# Foreign manager IDOR guards on void_order and create_return.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			orders.void_order(self.outlet_b.name, order_cash["name"], "IDOR void")
		with self.assertRaises(frappe.PermissionError):
			orders.create_return(
				self.outlet_b.name,
				order_pkg["name"],
				[{"order_item": order_pkg["items"][0]["name"], "qty": 1}],
				"IDOR return",
			)

		# Shiftless non-Tunai voids cleanly with require_shift=1 and no Open shift.
		frappe.set_user(self.manager_a.name)
		voided_qris = orders.void_order(self.outlet_a.name, order_qris["name"], "Void QRIS tanpa shift")
		self.assertEqual(voided_qris["status"], "Voided")
		self.assertIsNone(voided_qris["shift"])

		# Shiftless Tunai requires an Open shift when require_shift=1, then links that shift.
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, order_cash["name"], "Void Tunai tanpa shift")
		mgr_shift = self._open_shift(self.manager_a.name, self.outlet_a.name)
		voided_cash = orders.void_order(self.outlet_a.name, order_cash["name"], "Void Tunai dengan shift")
		self.assertEqual(voided_cash["status"], "Voided")
		self.assertEqual(voided_cash["shift"], mgr_shift["name"])

		# create_return input validation guards.
		pkg_item_id = order_pkg["items"][0]["name"]
		with self.assertRaises(frappe.ValidationError):
			orders.create_return(
				self.outlet_a.name,
				order_pkg["name"],
				[{"order_item": pkg_item_id, "qty": 1}],
				"Flag invalid",
				restore_stock_on_return="maybe",
			)
		with self.assertRaises(frappe.ValidationError):
			orders.create_return(
				self.outlet_a.name,
				order_pkg["name"],
				[{"order_item": pkg_item_id, "qty": 1}, {"order_item": pkg_item_id, "qty": 1}],
				"Duplikat item",
			)
		with self.assertRaises(frappe.ValidationError):
			orders.create_return(
				self.outlet_a.name,
				order_pkg["name"],
				[{"order_item": pkg_item_id, "qty": 0}],
				"Qty nol",
			)
		with self.assertRaises(frappe.ValidationError):
			orders.create_return(
				self.outlet_a.name,
				order_pkg["name"],
				[{"order_item": pkg_item_id, "qty": "0.1234567891"}],
				"Presisi berlebih",
			)

		# Package return restores fixed component + selected option stock.
		bread_before = self._stock_of(self.prod_bread.name)
		topping_before = self._stock_of(self.prod_topping.name)
		orders.create_return(
			self.outlet_a.name,
			order_pkg["name"],
			[{"order_item": pkg_item_id, "qty": 1}],
			"Retur paket",
			restore_stock_on_return=1,
		)
		self.assertEqual(self._stock_of(self.prod_bread.name), bread_before + 1.0)
		self.assertEqual(self._stock_of(self.prod_topping.name), topping_before + 1.0)

	def test_for_update_lock_order_and_composite_indexes(self):
		from ropi_pos_2.api import orders

		# Verify required composite indexes exist on tabPOS 2 Order after migrate.
		index_rows = frappe.db.sql("SHOW INDEX FROM `tabPOS 2 Order`", as_dict=True)
		cols_by_key: dict[str, list[tuple[int, str]]] = {}
		for row in index_rows:
			cols_by_key.setdefault(row.Key_name, []).append((int(row.Seq_in_index), row.Column_name))
		indexed_tuples = {
			tuple(col for _, col in sorted(cols))
			for cols in cols_by_key.values()
		}
		self.assertIn(("outlet", "is_return", "return_against"), indexed_tuples)
		self.assertIn(("outlet", "order_no"), indexed_tuples)
		self.assertIn(("outlet", "order_datetime"), indexed_tuples)

		self._open_shift(self.manager_a.name, self.outlet_a.name)
		order_void = self._submit_order(
			self.manager_a.name,
			self.outlet_a.name,
			req_id="ord-lock-void",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
			coupon_code="HEMAT10",
		)
		order_ret = self._submit_order(
			self.manager_a.name,
			self.outlet_a.name,
			req_id="ord-lock-ret",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
		)

		real_sql = frappe.db.sql

		def _capture_locks(queries: list[str]):
			def _wrapped(query, *args, **kwargs):
				if isinstance(query, str) and "FOR UPDATE" in query:
					queries.append(query)
				return real_sql(query, *args, **kwargs)

			return _wrapped

		void_locks: list[str] = []
		frappe.set_user(self.manager_a.name)
		with patch.object(frappe.db, "sql", side_effect=_capture_locks(void_locks)):
			orders.void_order(self.outlet_a.name, order_void["name"], "Cek lock void")
		void_tables = [self._extract_locked_table(q) for q in void_locks]
		self.assertEqual(
			void_tables,
			[
				"tabPOS 2 Outlet",
				"tabPOS 2 Shift",
				"tabPOS 2 Order",
				"tabPOS 2 Order",  # return_against existence check
				"tabPOS 2 Order Item",
				"tabPOS 2 Coupon",
				"tabPOS 2 Product",
			],
		)

		ret_locks: list[str] = []
		with patch.object(frappe.db, "sql", side_effect=_capture_locks(ret_locks)):
			orders.create_return(
				self.outlet_a.name,
				order_ret["name"],
				[{"order_item": order_ret["items"][0]["name"], "qty": 1}],
				"Cek lock retur",
			)
		ret_tables = [self._extract_locked_table(q) for q in ret_locks]
		self.assertEqual(
			ret_tables,
			[
				"tabPOS 2 Outlet",
				"tabPOS 2 Shift",
				"tabPOS 2 Order",
				"tabPOS 2 Order Item",
				"tabPOS 2 Order",  # existing returns check
				"tabPOS 2 Outlet",  # next_document_number re-entrant outlet lock
				"tabPOS 2 Order",  # next_document_number sequence scan
				"tabPOS 2 Product",
			],
		)

	def test_cashier_void_and_return_require_refund_code_when_policy_enabled(self):
		from ropi_pos_2.api import orders, refund_codes

		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{"allow_cashier_void": 1, "require_cashier_refund_code": 1},
		)
		frappe.set_user(self.manager_a.name)
		inactive_code = refund_codes.create_refund_code(
			self.outlet_a.name,
			refund_code="OFF001",
			max_uses=0,
		)
		# Creating a newer code automatically deactivates OFF001.
		single_use = refund_codes.create_refund_code(
			self.outlet_a.name,
			refund_code="ONE001",
			description="Sekali pakai",
			max_uses=1,
		)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", inactive_code["name"], "is_active"), 0)

		self._open_shift(self.cashier_a.name, self.outlet_a.name)
		ord_void = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-rfc-void",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
		)
		ord_ret = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-rfc-ret",
			items=[{"product": self.prod_bread.name, "qty": 2}],
			payment_method=self.pm_tunai_a.name,
		)
		ord_mgr = self._submit_order(
			self.cashier_a.name,
			self.outlet_a.name,
			req_id="ord-rfc-mgr",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
		)

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, ord_void["name"], "Salah input")
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, ord_void["name"], "Salah input", refund_code="WRONG9")
		with self.assertRaises(frappe.ValidationError):
			orders.void_order(self.outlet_a.name, ord_void["name"], "Salah input", refund_code="OFF001")
		self.assertEqual(frappe.db.get_value("POS 2 Order", ord_void["name"], "status"), "Paid")

		voided = orders.void_order(
			self.outlet_a.name,
			ord_void["name"],
			"Salah input",
			refund_code="one001",
		)
		self.assertEqual(voided["status"], "Voided")
		self.assertEqual(voided["refund_code_used"], "ONE001")
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", single_use["name"], "used_count"), 1)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", single_use["name"], "is_active"), 0)

		# Exhausted single-use code must fail on subsequent return.
		with self.assertRaises(frappe.ValidationError):
			orders.create_return(
				self.outlet_a.name,
				ord_ret["name"],
				[{"order_item": ord_ret["items"][0]["name"], "qty": 1}],
				"Rusak",
				refund_code="ONE001",
			)

		# Manager issues a fresh code for the return after ONE001 is exhausted.
		frappe.set_user(self.manager_a.name)
		ret_code = refund_codes.create_refund_code(
			self.outlet_a.name,
			refund_code="RET002",
			max_uses=2,
		)
		frappe.set_user(self.cashier_a.name)

		returned = orders.create_return(
			self.outlet_a.name,
			ord_ret["name"],
			[{"order_item": ord_ret["items"][0]["name"], "qty": 1}],
			"Rusak",
			refund_code=ret_code["refund_code"],
		)
		self.assertEqual(returned["status"], "Returned")
		self.assertEqual(returned["refund_code_used"], "RET002")

		# Manager bypasses refund code requirement.
		frappe.set_user(self.manager_a.name)
		mgr_voided = orders.void_order(self.outlet_a.name, ord_mgr["name"], "Manager override")
		self.assertEqual(mgr_voided["status"], "Voided")
		self.assertEqual(mgr_voided["refund_code_used"], "")

	def test_list_orders_includes_shift_label_and_refund_code_used(self):
		from ropi_pos_2.api import orders, shifts

		frappe.set_user(self.manager_a.name)
		shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Shift 1 05.00 - 13.00")
		created = self._submit_order(
			self.manager_a.name,
			self.outlet_a.name,
			req_id="ord-shift-label",
			items=[{"product": self.prod_bread.name, "qty": 1}],
			payment_method=self.pm_tunai_a.name,
		)
		frappe.set_user(self.manager_a.name)
		rows = orders.list_orders(self.outlet_a.name)
		match = next((row for row in rows if row["name"] == created["name"]), None)
		self.assertIsNotNone(match)
		self.assertEqual(match["shift_label"], "Shift 1 05.00 - 13.00")
		self.assertEqual(match["refund_code_used"], "")

	@staticmethod
	def _extract_locked_table(sql: str) -> str:
		after_from = sql.split("FROM `", 1)[1]
		return after_from.split("`", 1)[0]
