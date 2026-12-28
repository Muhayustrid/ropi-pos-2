import csv
import inspect
import io

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, nowdate

from ropi_pos_2.api import finance, reports
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import make_category, make_product
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestReportsApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet(
			"RPT-A",
			"Report Outlet A",
			address="Jl. Roti No. 1",
			phone="081234567890",
			is_training=0,
		)
		self.outlet_b = make_outlet("RPT-B", "Report Outlet B", is_training=0)
		self.outlet_tr = make_outlet("RPT-TR", "Report Outlet Training", is_training=1)

		self.cashier_a = make_user("pos2-rpt-cashier-a@example.com")
		self.manager_a = make_user("pos2-rpt-manager-a@example.com")
		self.manager_b = make_user("pos2-rpt-manager-b@example.com")
		self.scoped_admin = make_user("pos2-rpt-sadmin@example.com")
		self.empty_admin = make_user("pos2-rpt-eadmin@example.com")
		self.global_admin = make_user("pos2-rpt-gadmin@example.com")
		self.inactive_admin = make_user("pos2-rpt-iadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(
			self.scoped_admin.name,
			ROLE_ADMIN,
			[self.outlet_a.name, self.outlet_tr.name],
			all_outlets=0,
		)
		empty_access = make_user_access(self.empty_admin.name, ROLE_ADMIN, [self.outlet_a.name], all_outlets=0)
		frappe.db.delete(
			"POS 2 User Access Outlet",
			{"parent": empty_access.name, "parenttype": "POS 2 User Access"},
		)
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.inactive_admin.name, ROLE_ADMIN, [], all_outlets=1, is_active=0)

		frappe.db.set_value(
			"User",
			self.manager_a.name,
			{"first_name": "Manajer Laporan A", "full_name": "Manajer Laporan A"},
		)

		self.cat_bread = make_category(self.outlet_a.name, "Roti")
		self.cat_drink = make_category(self.outlet_a.name, "Minuman")
		self.cat_b = make_category(self.outlet_b.name, "Kategori B")

		self.unit_pcs = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_a.name, "unit_name": "pcs"}
		).insert(ignore_permissions=True)
		self.prod_a1 = make_product(
			self.outlet_a.name,
			"Roti Coklat",
			sku="RC-1",
			category=self.cat_bread.name,
			unit=self.unit_pcs.name,
			price=10000,
			hpp=4000,
			track_stock=1,
			current_stock=20,
		)
		self.prod_a2 = make_product(
			self.outlet_a.name,
			"Kopi Susu",
			sku="KS-1",
			category=self.cat_drink.name,
			unit=self.unit_pcs.name,
			price=15000,
			hpp=6000,
			track_stock=1,
			current_stock=3,
		)
		self.prod_a3 = make_product(
			self.outlet_a.name,
			"Kantong Belanja",
			sku="KB-1",
			category=None,
			unit=self.unit_pcs.name,
			price=2000,
			hpp=500,
			track_stock=1,
			current_stock=0,
		)
		self.prod_untracked = make_product(
			self.outlet_a.name,
			"Jasa Bungkus",
			sku="JB-1",
			category=None,
			unit=self.unit_pcs.name,
			price=5000,
			hpp=1000,
			track_stock=0,
			current_stock=0,
		)
		self.pkg_a = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Sarapan",
				"category": self.cat_bread.name,
				"base_price": 22000,
			}
		).insert(ignore_permissions=True)

		self.exp_cat_a = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_a.name,
				"category_name": "Operasional",
				"sort_order": 1,
			}
		).insert(ignore_permissions=True)
		self.exp_cat_b = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_b.name,
				"category_name": "Operasional B",
				"sort_order": 1,
			}
		).insert(ignore_permissions=True)
		self.sup_a = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_a.name, "supplier_name": "Sup A"}
		).insert(ignore_permissions=True)
		self.sup_b = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_b.name, "supplier_name": "Sup B"}
		).insert(ignore_permissions=True)
		self.sup_tr = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_tr.name, "supplier_name": "Sup TR"}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.local.response.clear()
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		super().tearDown()

	def _make_order(
		self,
		*,
		outlet: str,
		order_no: str,
		order_datetime: str,
		status: str = "Paid",
		is_return: int = 0,
		return_against: str | None = None,
		subtotal: float = 0,
		discount_amount: float = 0,
		service_charge_amount: float = 0,
		tax_amount: float = 0,
		rounding_adjustment: float = 0,
		grand_total: float = 0,
		total_hpp: float = 0,
		payment_method_name: str = "Tunai",
		payment_category: str = "Tunai",
		items: list[dict] | None = None,
	):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Order",
				"order_no": order_no,
				"outlet": outlet,
				"cashier": self.cashier_a.name,
				"order_datetime": order_datetime,
				"status": status,
				"is_return": is_return,
				"return_against": return_against,
				"subtotal": subtotal,
				"discount_amount": discount_amount,
				"service_charge_amount": service_charge_amount,
				"tax_amount": tax_amount,
				"rounding_adjustment": rounding_adjustment,
				"grand_total": grand_total,
				"total_hpp": total_hpp,
				"gross_profit": subtotal - discount_amount - total_hpp,
				"payment_method_name": payment_method_name,
				"payment_category": payment_category,
				"void_reason": "Void test" if status == "Voided" else "",
				"return_reason": "Retur test" if (is_return or status == "Returned") else "",
				"items": items or [],
			}
		).insert(ignore_permissions=True)

	def _make_expense(self, outlet: str, expense_no: str, category: str, expense_date: str, amount: float):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"expense_no": expense_no,
				"outlet": outlet,
				"expense_date": expense_date,
				"category": category,
				"description": f"Biaya {expense_no}",
				"amount": amount,
				"payment_method_name": "Tunai",
			}
		).insert(ignore_permissions=True)

	def test_whitelist_hardening_all_endpoints(self):
		expected = {
			reports.get_sales_report: ({"GET", "POST", "QUERY"}, dict),
			reports.get_daily_thermal_summary: ({"GET", "POST", "QUERY"}, dict),
			reports.export_sales_csv: ({"GET", "POST", "QUERY"}, None),
			reports.get_stock_report: ({"GET", "POST", "QUERY"}, dict),
			reports.get_multi_outlet_summary: ({"GET", "POST", "QUERY"}, dict),
		}
		self.assertEqual(len(expected), 5)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertIs(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_permissions_and_idor_all_endpoints(self):
		for user in ("Guest", self.cashier_a.name, self.inactive_admin.name):
			frappe.set_user(user)
			for call in (
				lambda: reports.get_sales_report(self.outlet_a.name, "2026-12-01", "2026-12-02"),
				lambda: reports.get_daily_thermal_summary(self.outlet_a.name, "2026-12-01"),
				lambda: reports.export_sales_csv(self.outlet_a.name, "2026-12-01", "2026-12-02"),
				lambda: reports.get_stock_report(self.outlet_a.name),
				lambda: reports.get_multi_outlet_summary("2026-12-01", "2026-12-02"),
			):
				with self.assertRaises(frappe.PermissionError, msg=f"Should block {user}"):
					call()

		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			reports.get_multi_outlet_summary("2026-12-01", "2026-12-02")

		frappe.set_user(self.manager_b.name)
		for call in (
			lambda: reports.get_sales_report(self.outlet_a.name, "2026-12-01", "2026-12-02"),
			lambda: reports.get_daily_thermal_summary(self.outlet_a.name, "2026-12-01"),
			lambda: reports.export_sales_csv(self.outlet_a.name, "2026-12-01", "2026-12-02"),
			lambda: reports.get_stock_report(self.outlet_a.name),
			lambda: reports.get_stock_report(self.outlet_b.name, category=self.cat_bread.name),
			lambda: reports.get_multi_outlet_summary("2026-12-01", "2026-12-02"),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

	def test_date_validation_all_endpoints(self):
		frappe.set_user(self.global_admin.name)
		for bad_from, bad_to in (
			("0001-01-01", "2026-12-02"),
			("2026-13-01", "2026-12-02"),
			("2026-12-05", "2026-12-01"),
			("2026/12/01", "2026-12-02"),
		):
			with self.assertRaises(frappe.ValidationError):
				reports.get_sales_report(self.outlet_a.name, bad_from, bad_to)
			with self.assertRaises(frappe.ValidationError):
				reports.export_sales_csv(self.outlet_a.name, bad_from, bad_to)
			with self.assertRaises(frappe.ValidationError):
				reports.get_stock_report(self.outlet_a.name, date_from=bad_from, date_to=bad_to)
			with self.assertRaises(frappe.ValidationError):
				reports.get_multi_outlet_summary(bad_from, bad_to)

		# Single invalid bound on optional stock date range must also fail.
		with self.assertRaises(frappe.ValidationError):
			reports.get_stock_report(self.outlet_a.name, date_from="invalid")
		with self.assertRaises(frappe.ValidationError):
			reports.get_stock_report(self.outlet_a.name, date_to="0001-01-01")

		for bad_date in ("0001-01-01", "2026-02-30", "invalid", ""):
			with self.assertRaises(frappe.ValidationError):
				reports.get_daily_thermal_summary(self.outlet_a.name, bad_date)

		# 9999-12-31 upper bound must not overflow.
		max_rep = reports.get_sales_report(self.outlet_a.name, "9999-12-31", "9999-12-31")
		self.assertEqual(max_rep["date_to"], "9999-12-31")
		self.assertEqual(max_rep["pnl"]["order_count"], 0)
		max_thermal = reports.get_daily_thermal_summary(self.outlet_a.name, "9999-12-31")
		self.assertEqual(max_thermal["date"], "9999-12-31")
		self.assertEqual(max_thermal["order_count"], 0)

	def test_get_sales_report_reconciles_with_finance_and_breakdowns(self):
		ord1 = self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-ORD-1",
			order_datetime="2026-12-01 09:00:00",
			status="Paid",
			subtotal=57000,
			discount_amount=2000,
			service_charge_amount=0,
			tax_amount=5500,
			grand_total=60500,
			total_hpp=22000,
			payment_method_name="Tunai",
			payment_category="Tunai",
			items=[
				{
					"product": self.prod_a1.name,
					"is_package": 0,
					"item_name_snapshot": "Roti Coklat",
					"qty": 2,
					"unit_price": 10000,
					"line_discount": 0,
					"line_total": 20000,
					"total_hpp": 8000,
				},
				{
					"product": self.prod_a2.name,
					"is_package": 0,
					"item_name_snapshot": "Kopi Susu",
					"qty": 1,
					"unit_price": 15000,
					"line_discount": 0,
					"line_total": 15000,
					"total_hpp": 6000,
				},
				{
					"package": self.pkg_a.name,
					"is_package": 1,
					"item_name_snapshot": "Paket Sarapan",
					"qty": 1,
					"unit_price": 22000,
					"line_discount": 0,
					"line_total": 22000,
					"total_hpp": 8000,
				},
			],
		)
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-ORD-2",
			order_datetime="2026-12-02 12:00:00",
			status="Paid",
			subtotal=2000,
			grand_total=2000,
			total_hpp=500,
			payment_method_name="QRIS",
			payment_category="QRIS",
			items=[
				{
					"product": self.prod_a3.name,
					"is_package": 0,
					"item_name_snapshot": "Kantong Belanja",
					"qty": 1,
					"unit_price": 2000,
					"line_discount": 0,
					"line_total": 2000,
					"total_hpp": 500,
				}
			],
		)
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-RET-1",
			order_datetime="2026-12-02 14:00:00",
			status="Returned",
			is_return=1,
			return_against=ord1.name,
			subtotal=-10000,
			grand_total=-10000,
			total_hpp=-4000,
			payment_method_name="Tunai",
			payment_category="Tunai",
			items=[
				{
					"product": self.prod_a1.name,
					"is_package": 0,
					"item_name_snapshot": "Roti Coklat",
					"qty": -1,
					"unit_price": 10000,
					"line_discount": 0,
					"line_total": -10000,
					"total_hpp": -4000,
				}
			],
		)
		# Return-only payment method (no Paid order) must still appear with negative net_amount.
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-RET-TRANSFER",
			order_datetime="2026-12-02 15:00:00",
			status="Returned",
			is_return=1,
			return_against=ord1.name,
			subtotal=-5000,
			grand_total=-5000,
			total_hpp=0,
			payment_method_name="Transfer Refund",
			payment_category="Transfer",
		)
		# Voided order must be excluded from payment breakdown, top items, and category breakdown.
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-VOID-1",
			order_datetime="2026-12-02 16:00:00",
			status="Voided",
			subtotal=99000,
			grand_total=99000,
			total_hpp=30000,
			payment_method_name="Kartu Void",
			payment_category="Kartu",
			items=[
				{
					"product": self.prod_a1.name,
					"is_package": 0,
					"item_name_snapshot": "Roti Coklat",
					"qty": 9,
					"unit_price": 11000,
					"line_discount": 0,
					"line_total": 99000,
					"total_hpp": 30000,
				}
			],
		)
		self._make_expense(self.outlet_a.name, "RPT-EXP-1", self.exp_cat_a.name, "2026-12-01", 8000)

		frappe.set_user(self.manager_a.name)
		rep_with_exp = reports.get_sales_report(
			self.outlet_a.name, "2026-12-01", "2026-12-03", include_expenses=1
		)
		pnl_ref = finance.get_pnl_report(
			self.outlet_a.name, "2026-12-01", "2026-12-03", include_expenses=1
		)
		cf_ref = finance.get_cashflow_summary(self.outlet_a.name, "2026-12-01", "2026-12-03")
		self.assertEqual(rep_with_exp["outlet"], self.outlet_a.name)
		self.assertEqual(rep_with_exp["outlet_name"], "Report Outlet A")
		self.assertEqual(rep_with_exp["pnl"], pnl_ref)
		self.assertEqual(rep_with_exp["cashflow"], cf_ref)
		self.assertEqual(rep_with_exp["daily_series"], pnl_ref["daily_series"])

		# Payment breakdown reconciles with cashflow & excludes voided orders.
		pm_by_name = {row["payment_method_name"]: row for row in rep_with_exp["payment_breakdown"]}
		self.assertEqual(set(pm_by_name.keys()), {"Tunai", "QRIS", "Transfer Refund"})
		self.assertEqual(pm_by_name["Tunai"]["order_count"], 1)
		self.assertEqual(pm_by_name["Tunai"]["return_count"], 1)
		self.assertEqual(pm_by_name["Tunai"]["gross_amount"], 60500.0)
		self.assertEqual(pm_by_name["Tunai"]["return_amount"], 10000.0)
		self.assertEqual(pm_by_name["Tunai"]["net_amount"], 50500.0)
		self.assertEqual(pm_by_name["QRIS"]["net_amount"], 2000.0)
		self.assertEqual(pm_by_name["Transfer Refund"]["order_count"], 0)
		self.assertEqual(pm_by_name["Transfer Refund"]["return_count"], 1)
		self.assertEqual(pm_by_name["Transfer Refund"]["net_amount"], -5000.0)

		# Top items sorted by revenue DESC: Paket Sarapan (22k) > Kopi Susu (15k) > Roti Coklat (10k) > Kantong (2k).
		top_names = [row["item_name"] for row in rep_with_exp["top_items"]]
		self.assertEqual(top_names, ["Paket Sarapan", "Kopi Susu", "Roti Coklat", "Kantong Belanja"])
		roti = next(row for row in rep_with_exp["top_items"] if row["item_name"] == "Roti Coklat")
		self.assertEqual(roti["qty"], 1.0)
		self.assertEqual(roti["revenue"], 10000.0)
		self.assertEqual(roti["hpp"], 4000.0)
		self.assertEqual(roti["gross_profit"], 6000.0)

		# Category breakdown merges product + package under "Roti", falls back to "Tanpa Kategori".
		cat_by_name = {row["category_name"]: row for row in rep_with_exp["category_breakdown"]}
		self.assertEqual(cat_by_name["Roti"]["revenue"], 32000.0)
		self.assertEqual(cat_by_name["Roti"]["qty"], 2.0)
		self.assertEqual(cat_by_name["Minuman"]["revenue"], 15000.0)
		self.assertEqual(cat_by_name["Tanpa Kategori"]["revenue"], 2000.0)
		self.assertIsNone(cat_by_name["Tanpa Kategori"]["category"])

		# include_expenses=0 toggle excludes expenses from net_profit while keeping raw total_expenses.
		rep_no_exp = reports.get_sales_report(
			self.outlet_a.name, "2026-12-01", "2026-12-03", include_expenses=0
		)
		self.assertEqual(rep_no_exp["include_expenses"], 0)
		self.assertEqual(rep_no_exp["pnl"]["applied_expenses"], 0.0)
		self.assertEqual(rep_no_exp["pnl"]["total_expenses"], 8000.0)
		self.assertEqual(rep_no_exp["pnl"]["net_profit"], rep_no_exp["pnl"]["gross_profit"])

	def test_get_daily_thermal_summary_bounds_and_shifts(self):
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-DAY-END",
			order_datetime="2026-12-05 23:59:59.999999",
			status="Paid",
			subtotal=30000,
			discount_amount=5000,
			service_charge_amount=1000,
			tax_amount=2600,
			rounding_adjustment=400,
			grand_total=29000,
			total_hpp=10000,
			payment_method_name="QRIS",
			payment_category="QRIS",
			items=[
				{
					"product": self.prod_a1.name,
					"is_package": 0,
					"item_name_snapshot": "Roti Coklat",
					"qty": 3,
					"unit_price": 10000,
					"line_discount": 0,
					"line_total": 30000,
					"total_hpp": 10000,
				}
			],
		)
		# Next day midnight must NOT be included.
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-NEXT-DAY",
			order_datetime="2026-12-06 00:00:00",
			status="Paid",
			subtotal=50000,
			grand_total=50000,
			total_hpp=20000,
		)
		self._make_expense(self.outlet_a.name, "RPT-DAY-EXP", self.exp_cat_a.name, "2026-12-05", 4000)

		# Closed shift opened previous evening, closed on target date.
		frappe.get_doc(
			{
				"doctype": "POS 2 Shift",
				"outlet": self.outlet_a.name,
				"cashier": self.cashier_a.name,
				"status": "Closed",
				"opened_at": "2026-12-04 20:00:00",
				"closed_at": "2026-12-05 06:00:00",
				"closed_by": self.cashier_a.name,
				"opening_cash": 100000,
				"closing_cash": 125000,
				"cash_difference": -5000,
			}
		).insert(ignore_permissions=True)
		# Shift opened AND closed on target date must be counted only once.
		frappe.get_doc(
			{
				"doctype": "POS 2 Shift",
				"outlet": self.outlet_a.name,
				"cashier": self.cashier_a.name,
				"status": "Closed",
				"opened_at": "2026-12-05 07:00:00",
				"closed_at": "2026-12-05 15:00:00",
				"closed_by": self.cashier_a.name,
				"opening_cash": 20000,
				"closing_cash": 35000,
				"cash_difference": 1000,
			}
		).insert(ignore_permissions=True)
		# Open shift opened on target date with stale closing values (must be ignored in closed sums).
		frappe.get_doc(
			{
				"doctype": "POS 2 Shift",
				"outlet": self.outlet_a.name,
				"cashier": self.manager_a.name,
				"status": "Open",
				"opened_at": "2026-12-05 08:00:00",
				"opening_cash": 50000,
				"closing_cash": 999999,
				"cash_difference": 888888,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		summary = reports.get_daily_thermal_summary(self.outlet_a.name, "2026-12-05")
		pnl = finance.get_pnl_report(self.outlet_a.name, "2026-12-05", "2026-12-05", include_expenses=1)

		self.assertEqual(summary["outlet"], self.outlet_a.name)
		self.assertEqual(summary["outlet_address"], "Jl. Roti No. 1")
		self.assertEqual(summary["outlet_phone"], "081234567890")
		self.assertEqual(summary["date"], "2026-12-05")
		self.assertTrue(summary["printed_at"])
		self.assertEqual(summary["order_count"], 1)
		self.assertEqual(summary["gross_sales"], pnl["gross_sales"])
		self.assertEqual(summary["net_sales_excl_tax"], pnl["net_sales_excl_tax"])
		self.assertEqual(summary["net_sales_incl_tax"], pnl["net_sales_incl_tax"])
		self.assertEqual(summary["total_hpp"], pnl["total_hpp"])
		self.assertEqual(summary["gross_profit"], pnl["gross_profit"])
		self.assertEqual(summary["total_expenses"], pnl["total_expenses"])
		self.assertEqual(summary["net_profit"], pnl["net_profit"])
		self.assertEqual(summary["payment_methods"][0]["payment_method_name"], "QRIS")
		self.assertEqual(summary["payment_methods"][0]["net_amount"], 29000.0)
		self.assertEqual(summary["top_items"], [{"item_name": "Roti Coklat", "qty": 3.0, "revenue": 30000.0}])
		self.assertEqual(
			summary["shifts"],
			{
				"shift_count": 3,
				"open_count": 1,
				"closed_count": 2,
				"total_opening_cash": 170000.0,
				"total_closing_cash": 160000.0,
				"total_cash_difference": -4000.0,
			},
		)

	def test_export_sales_csv_utf8_bom_filename_and_formula_escape(self):
		payloads = [
			"=SUM(A1:A2)",
			"+1+1",
			"-2+3",
			"@cmd",
			"\t=1",
			"\r=2",
			"\n=3",
			"  =4",
			"\x00=1+1",
		]
		ord_csv = self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-CSV-1",
			order_datetime="2026-12-07 10:00:00",
			status="Paid",
			subtotal=22500,
			grand_total=22500,
			total_hpp=9000,
			payment_method_name=payloads[0],
			payment_category="Tunai",
			items=[
				{
					"product": self.prod_a1.name,
					"is_package": 0,
					"item_name_snapshot": p,
					"qty": 1,
					"unit_price": 2500,
					"line_discount": 0,
					"line_total": 2500,
					"total_hpp": 1000,
				}
				for p in payloads
			],
		)
		# Add a negative return so CSV preserves negative numeric cells unescaped.
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="RPT-CSV-RET",
			order_datetime="2026-12-07 11:00:00",
			status="Returned",
			is_return=1,
			return_against=ord_csv.name,
			subtotal=-10000,
			grand_total=-10000,
			total_hpp=0,
			payment_method_name="Refund CSV",
			payment_category="Transfer",
		)
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "outlet_name", "  +Outlet Evil")

		frappe.set_user(self.manager_a.name)
		reports.export_sales_csv(self.outlet_a.name, "2026-12-07", "2026-12-07", include_expenses=1)
		resp = frappe.local.response
		self.assertEqual(resp["type"], "download")
		self.assertEqual(resp["content_type"], "text/csv; charset=utf-8")
		self.assertEqual(resp["filename"], "laporan-penjualan-rpt-a-2026-12-07-2026-12-07.csv")
		raw = resp["filecontent"]
		self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))

		rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig"))))
		flat_by_label = {r[1]: r[2] for r in rows if len(r) == 3}
		self.assertEqual(flat_by_label["Nama Outlet"], "'  +Outlet Evil")
		self.assertEqual(flat_by_label["Penjualan Kotor"], "22500.0")
		self.assertEqual(flat_by_label["Total HPP"], "9000.0")

		pm_idx = rows.index(["Metode Pembayaran"])
		pm_rows = {r[0]: r for r in rows[pm_idx + 2 : pm_idx + 4]}
		self.assertEqual(pm_rows["'=SUM(A1:A2)"][4], "22500.0")
		self.assertEqual(pm_rows["Refund CSV"][6], "-10000.0")

		top_idx = rows.index(["Top Item"])
		self.assertEqual(rows[top_idx + 1][4], "Penjualan Item (sebelum Diskon Order)")
		item_names = [r[2] for r in rows[top_idx + 2 : top_idx + 2 + len(payloads)]]
		expected_names = {"'=1+1" if p == "\x00=1+1" else f"'{p}" for p in payloads}
		self.assertEqual(set(item_names), expected_names)

		cat_idx = rows.index(["Kategori"])
		self.assertEqual(rows[cat_idx + 1][2], "Penjualan Item (sebelum Diskon Order)")

	def test_get_stock_report_movements_category_filter_and_hpp_changes(self):
		# Ledger movements: inside range and outside range.
		for dt, qty in (
			("2026-12-01 08:00:00", 15),
			("2026-12-02 10:00:00", -5),
			("2026-11-01 08:00:00", 99),
		):
			frappe.get_doc(
				{
					"doctype": "POS 2 Stock Ledger",
					"outlet": self.outlet_a.name,
					"product": self.prod_a1.name,
					"posting_datetime": dt,
					"voucher_type": "POS 2 Stock Entry",
					"voucher_no": f"SE-{dt[:10]}",
					"qty_change": qty,
					"balance_after": 20,
				}
			).insert(ignore_permissions=True)

		# HPP changes: one bread in range, one drink in range, one bread out of range.
		frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"old_hpp": 3500,
				"new_hpp": 4000,
				"source": "Manual",
				"changed_at": "2026-12-02 09:00:00",
				"changed_by": self.manager_a.name,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": self.prod_a2.name,
				"old_hpp": 5000,
				"new_hpp": 6000,
				"source": "Stock In",
				"changed_at": "2026-12-02 10:00:00",
				"changed_by": self.manager_a.name,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"old_hpp": 3000,
				"new_hpp": 3500,
				"source": "Manual",
				"changed_at": "2026-10-01 09:00:00",
				"changed_by": self.manager_a.name,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		rep_tracked = reports.get_stock_report(
			self.outlet_a.name, date_from="2026-12-01", date_to="2026-12-05", tracked_only=1
		)
		# Tracked: prod_a1 (20 * 4000 = 80k), prod_a2 (3 * 6000 = 18k, low stock), prod_a3 (0, out of stock).
		self.assertEqual(rep_tracked["summary"]["sku_count"], 3)
		self.assertEqual(rep_tracked["summary"]["tracked_count"], 3)
		self.assertEqual(rep_tracked["summary"]["low_stock_count"], 1)
		self.assertEqual(rep_tracked["summary"]["out_of_stock_count"], 1)
		self.assertEqual(rep_tracked["summary"]["total_qty_on_hand"], 23.0)
		self.assertEqual(rep_tracked["summary"]["total_stock_value"], 98000.0)
		self.assertEqual(rep_tracked["summary"]["total_qty_in"], 15.0)
		self.assertEqual(rep_tracked["summary"]["total_qty_out"], 5.0)

		items_by_id = {row["name"]: row for row in rep_tracked["items"]}
		self.assertEqual(items_by_id[self.prod_a1.name]["qty_in"], 15.0)
		self.assertEqual(items_by_id[self.prod_a1.name]["qty_out"], 5.0)
		self.assertEqual(items_by_id[self.prod_a1.name]["stock_value"], 80000.0)
		self.assertTrue(items_by_id[self.prod_a2.name]["is_low_stock"])
		self.assertTrue(items_by_id[self.prod_a3.name]["is_out_of_stock"])
		self.assertEqual(len(rep_tracked["hpp_changes"]), 2)
		self.assertEqual(rep_tracked["hpp_changes"][0]["changed_by_name"], "Manajer Laporan A")

		val_by_cat = {row["category_name"]: row for row in rep_tracked["category_valuation"]}
		self.assertEqual(val_by_cat["Roti"]["total_stock_value"], 80000.0)
		self.assertEqual(val_by_cat["Minuman"]["total_stock_value"], 18000.0)
		self.assertEqual(val_by_cat["Tanpa Kategori"]["total_stock_value"], 0.0)

		# tracked_only=0 includes untracked product.
		rep_all = reports.get_stock_report(
			self.outlet_a.name, date_from="2026-12-01", date_to="2026-12-05", tracked_only=0
		)
		self.assertEqual(rep_all["summary"]["sku_count"], 4)
		self.assertEqual(rep_all["summary"]["tracked_count"], 3)
		self.assertEqual(rep_all["summary"]["total_stock_value"], 98000.0)

		# Category filter narrows items, valuation, and HPP history.
		rep_bread = reports.get_stock_report(
			self.outlet_a.name,
			date_from="2026-12-01",
			date_to="2026-12-05",
			category=self.cat_bread.name,
		)
		self.assertEqual([r["name"] for r in rep_bread["items"]], [self.prod_a1.name])
		self.assertEqual(len(rep_bread["hpp_changes"]), 1)
		self.assertEqual(rep_bread["hpp_changes"][0]["product"], self.prod_a1.name)

		# Default date range spans 30 days ending today.
		rep_default = reports.get_stock_report(self.outlet_a.name)
		self.assertEqual(rep_default["date_to"], nowdate())
		self.assertEqual(rep_default["date_from"], add_days(nowdate(), -29))

		# Single-bound dates and minimum valid date_to clamp without OverflowError.
		rep_min = reports.get_stock_report(self.outlet_a.name, date_to="0001-01-02")
		self.assertEqual(rep_min["date_from"], "0001-01-02")
		self.assertEqual(rep_min["date_to"], "0001-01-02")

		future_date = add_days(nowdate(), 10)
		rep_from_only = reports.get_stock_report(self.outlet_a.name, date_from=future_date)
		self.assertEqual(rep_from_only["date_from"], future_date)
		self.assertEqual(rep_from_only["date_to"], future_date)

		# Negative current_stock counts as out_of_stock with stock_value = 0.0.
		frappe.db.set_value("POS 2 Product", self.prod_a3.name, "current_stock", -3)
		rep_neg = reports.get_stock_report(self.outlet_a.name, date_from="2026-12-01", date_to="2026-12-05")
		neg_item = next(r for r in rep_neg["items"] if r["name"] == self.prod_a3.name)
		self.assertTrue(neg_item["is_out_of_stock"])
		self.assertEqual(neg_item["stock_value"], 0.0)
		self.assertEqual(rep_neg["summary"]["total_stock_value"], 98000.0)

	def test_get_multi_outlet_summary_scopes_payables_training_and_totals(self):
		# Outlet A: paid 100k (disc 10k, after 90k, tax 9k, grand 99k, HPP 40k), expense 15k, pay 30k, PO 50k, linked rcpt 999k (ignored), standalone rcpt 20k, 1 open shift.
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="MO-A-1",
			order_datetime="2026-12-01 10:00:00",
			status="Paid",
			subtotal=100000,
			discount_amount=10000,
			tax_amount=9000,
			grand_total=99000,
			total_hpp=40000,
		)
		self._make_expense(self.outlet_a.name, "MO-EXP-A", self.exp_cat_a.name, "2026-12-01", 15000)
		po_a = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "MO-PO-A",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"order_date": "2026-12-01",
				"status": "Ordered",
				"grand_total": 80000,
				"paid_amount": 30000,
				"outstanding_amount": 50000,
			}
		).insert(ignore_permissions=True)
		# PO-linked receipt must NOT be double-counted.
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "MO-RC-LINKED",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po_a.name,
				"receipt_date": "2026-12-01",
				"status": "Posted",
				"grand_total": 999000,
				"outstanding_amount": 999000,
			}
		).insert(ignore_permissions=True)
		# Standalone receipt IS counted.
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "MO-RC-STANDALONE",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"receipt_date": "2026-12-01",
				"status": "Posted",
				"grand_total": 20000,
				"outstanding_amount": 20000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"payment_no": "MO-PAY-A",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po_a.name,
				"payment_date": "2026-12-01",
				"amount": 30000,
				"payment_method_name": "Transfer",
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Shift",
				"outlet": self.outlet_a.name,
				"cashier": self.cashier_a.name,
				"status": "Open",
				"opened_at": "2026-12-01 08:00:00",
				"opening_cash": 100000,
			}
		).insert(ignore_permissions=True)

		# Outlet B: paid 50k (HPP 20k), expense 5k, return -10k (HPP -4k), PO 10k.
		ord_b = self._make_order(
			outlet=self.outlet_b.name,
			order_no="MO-B-1",
			order_datetime="2026-12-01 11:00:00",
			status="Paid",
			subtotal=50000,
			grand_total=50000,
			total_hpp=20000,
		)
		self._make_order(
			outlet=self.outlet_b.name,
			order_no="MO-B-RET",
			order_datetime="2026-12-01 12:00:00",
			status="Returned",
			is_return=1,
			return_against=ord_b.name,
			subtotal=-10000,
			grand_total=-10000,
			total_hpp=-4000,
		)
		self._make_expense(self.outlet_b.name, "MO-EXP-B", self.exp_cat_b.name, "2026-12-01", 5000)
		# Voided order counts in void_count only; Cancelled PO/Receipt excluded from payables.
		self._make_order(
			outlet=self.outlet_b.name,
			order_no="MO-B-VOID",
			order_datetime="2026-12-01 13:00:00",
			status="Voided",
			subtotal=77000,
			grand_total=77000,
			total_hpp=10000,
		)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "MO-PO-B-CANCEL",
				"outlet": self.outlet_b.name,
				"supplier": self.sup_b.name,
				"order_date": "2026-12-01",
				"status": "Cancelled",
				"grand_total": 555000,
				"outstanding_amount": 555000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Receipt",
				"receipt_no": "MO-RC-B-CANCEL",
				"outlet": self.outlet_b.name,
				"supplier": self.sup_b.name,
				"receipt_date": "2026-12-01",
				"status": "Cancelled",
				"grand_total": 444000,
				"outstanding_amount": 444000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": "MO-PO-B",
				"outlet": self.outlet_b.name,
				"supplier": self.sup_b.name,
				"order_date": "2026-12-01",
				"status": "Completed",
				"grand_total": 10000,
				"outstanding_amount": 10000,
			}
		).insert(ignore_permissions=True)

		# Training outlet: paid 200k (HPP 50k).
		self._make_order(
			outlet=self.outlet_tr.name,
			order_no="MO-TR-1",
			order_datetime="2026-12-01 13:00:00",
			status="Paid",
			subtotal=200000,
			grand_total=200000,
			total_hpp=50000,
		)

		# Global admin without training.
		frappe.set_user(self.global_admin.name)
		res_global = reports.get_multi_outlet_summary(
			"2026-12-01", "2026-12-01", include_training=0, include_expenses=1
		)
		# Only check our test outlets (other fixtures may not exist, still safe).
		by_outlet = {row["outlet"]: row for row in res_global["outlets"]}
		self.assertIn(self.outlet_a.name, by_outlet)
		self.assertIn(self.outlet_b.name, by_outlet)
		self.assertNotIn(self.outlet_tr.name, by_outlet)
		self.assertEqual(by_outlet[self.outlet_a.name]["outstanding_payables"], 70000.0)
		self.assertEqual(by_outlet[self.outlet_a.name]["cash_out_purchases"], 30000.0)
		self.assertEqual(by_outlet[self.outlet_a.name]["open_shift_count"], 1)
		self.assertEqual(by_outlet[self.outlet_a.name]["net_sales_excl_tax"], 90000.0)
		self.assertEqual(by_outlet[self.outlet_a.name]["gross_profit"], 50000.0)
		self.assertEqual(by_outlet[self.outlet_a.name]["net_profit"], 35000.0)
		self.assertEqual(by_outlet[self.outlet_b.name]["net_sales_excl_tax"], 40000.0)
		self.assertEqual(by_outlet[self.outlet_b.name]["total_returns"], 10000.0)
		self.assertEqual(by_outlet[self.outlet_b.name]["gross_profit"], 24000.0)
		self.assertEqual(by_outlet[self.outlet_b.name]["net_profit"], 19000.0)
		self.assertEqual(by_outlet[self.outlet_b.name]["void_count"], 1)
		self.assertEqual(by_outlet[self.outlet_b.name]["outstanding_payables"], 10000.0)

		# Outlet with zero/negative net_sales_excl_tax reports 0.0 margins.
		res_empty_day = reports.get_multi_outlet_summary("2026-11-01", "2026-11-01")
		zero_outlet = next(r for r in res_empty_day["outlets"] if r["outlet"] == self.outlet_a.name)
		self.assertEqual(zero_outlet["gross_margin_pct"], 0.0)
		self.assertEqual(zero_outlet["net_margin_pct"], 0.0)

		# Global totals equal exact sum of per-outlet rows.
		for field in (
			"order_count",
			"void_count",
			"return_count",
			"gross_sales",
			"total_discounts",
			"total_returns",
			"net_sales_excl_tax",
			"net_sales_incl_tax",
			"total_hpp",
			"gross_profit",
			"total_expenses",
			"applied_expenses",
			"net_profit",
			"cash_out_purchases",
			"outstanding_payables",
			"open_shift_count",
		):
			self.assertEqual(
				res_global["totals"][field],
				sum(row[field] for row in res_global["outlets"]),
				f"Mismatch for totals.{field}",
			)

		# Global admin with training & include_expenses=0.
		res_tr = reports.get_multi_outlet_summary(
			"2026-12-01", "2026-12-01", include_training=1, include_expenses=0
		)
		tr_by_outlet = {row["outlet"]: row for row in res_tr["outlets"]}
		self.assertIn(self.outlet_tr.name, tr_by_outlet)
		self.assertEqual(res_tr["totals"]["applied_expenses"], 0.0)
		self.assertEqual(res_tr["totals"]["net_profit"], res_tr["totals"]["gross_profit"])

		# Scoped admin sees ONLY assigned outlets (A + TR), never B.
		frappe.set_user(self.scoped_admin.name)
		res_scoped_no_tr = reports.get_multi_outlet_summary(
			"2026-12-01", "2026-12-01", include_training=0, include_expenses=1
		)
		self.assertEqual(res_scoped_no_tr["all_outlets"], 0)
		self.assertEqual([r["outlet"] for r in res_scoped_no_tr["outlets"]], [self.outlet_a.name])

		res_scoped_tr = reports.get_multi_outlet_summary(
			"2026-12-01", "2026-12-01", include_training=1, include_expenses=1
		)
		self.assertEqual(
			[r["outlet"] for r in res_scoped_tr["outlets"]],
			[self.outlet_tr.name, self.outlet_a.name],
		)

		# Admin with empty outlets list returns empty list and zeroed totals.
		frappe.set_user(self.empty_admin.name)
		res_empty = reports.get_multi_outlet_summary("2026-12-01", "2026-12-01")
		self.assertEqual(res_empty["outlets"], [])
		self.assertEqual(res_empty["totals"]["outlet_count"], 0)
		self.assertEqual(res_empty["totals"]["net_sales_excl_tax"], 0.0)
		self.assertEqual(res_empty["totals"]["outstanding_payables"], 0.0)

	def test_composite_report_indexes_exist(self):
		expected = {
			"POS 2 Stock Ledger": {("outlet", "posting_datetime")},
			"POS 2 HPP History": {("outlet", "changed_at")},
			"POS 2 Shift": {
				("outlet", "status"),
				("outlet", "opened_at"),
				("outlet", "closed_at"),
			},
		}
		for doctype, required_prefixes in expected.items():
			rows = frappe.db.sql(f"SHOW INDEX FROM `tab{doctype}`", as_dict=True)
			by_key: dict[str, list[tuple[int, str]]] = {}
			for row in rows:
				by_key.setdefault(row.Key_name, []).append((int(row.Seq_in_index), row.Column_name))
			existing_cols = {
				tuple(col for _, col in sorted(cols)) for cols in by_key.values()
			}
			for prefix in required_prefixes:
				self.assertIn(prefix, existing_cols, f"Missing index {prefix} on {doctype}")

	def test_get_stock_prediction_computes_days_of_stock_and_restock(self):
		from frappe.utils import now_datetime

		from ropi_pos_2.api import reports

		frappe.db.set_value("POS 2 Product", self.prod_a1.name, {"current_stock": 4, "hpp": 5000})
		frappe.db.set_value("POS 2 Product", self.prod_a2.name, {"current_stock": 0, "hpp": 3000})
		frappe.get_doc(
			{
				"doctype": "POS 2 Stock Ledger",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"posting_datetime": now_datetime(),
				"voucher_type": "POS 2 Order",
				"voucher_no": "PRED-ORD-1",
				"qty_change": -14,
				"balance_after": 4,
				"unit_cost": 5000,
				"hpp_after": 5000,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		pred = reports.get_stock_prediction(self.outlet_a.name, lookback_days=7, target_days=14)
		by_name = {row["name"]: row for row in pred["items"]}
		self.assertIn(self.prod_a1.name, by_name)
		self.assertIn(self.prod_a2.name, by_name)
		# prod_a1 sold 14 in 7 days => 2/day, current_stock=4 => 2 days (critical), target 14d => need 28 - 4 = 24
		p1 = by_name[self.prod_a1.name]
		self.assertEqual(p1["sold_qty"], 14.0)
		self.assertEqual(p1["avg_daily_sales"], 2.0)
		self.assertEqual(p1["days_of_stock"], 2.0)
		self.assertEqual(p1["status"], "critical")
		self.assertEqual(p1["recommended_restock_qty"], 24)
		self.assertEqual(p1["estimated_restock_cost"], 120000.0)
		# prod_a2 has 0 stock => out
		self.assertEqual(by_name[self.prod_a2.name]["status"], "out")
		self.assertGreaterEqual(pred["summary"]["critical_count"], 1)
		self.assertGreaterEqual(pred["summary"]["out_count"], 1)
		self.assertGreaterEqual(pred["summary"]["order_today_count"], 2)
		self.assertGreaterEqual(pred["summary"]["stockout_within_7d_count"], 2)
		self.assertEqual(p1["days_to_order"], -3.0)
		self.assertEqual(p1["incoming_qty"], 0.0)
		self.assertTrue(pred["generated_at"])

	def test_get_sales_report_hourly_category_items_and_monthly_pnl(self):
		from ropi_pos_2.api import reports

		orig = self._make_order(
			outlet=self.outlet_a.name,
			order_no="HR-ORD-1",
			order_datetime="2026-12-20 14:15:00",
			status="Paid",
			subtotal=20000,
			grand_total=20000,
			total_hpp=8000,
			payment_method_name="Tunai",
			payment_category="Tunai",
			items=[
				{
					"is_package": 0,
					"product": self.prod_a1.name,
					"item_name_snapshot": "Roti Coklat",
					"qty": 2,
					"unit_price": 10000,
					"line_total": 20000,
					"total_hpp": 8000,
				}
			],
		)
		self._make_order(
			outlet=self.outlet_a.name,
			order_no="HR-RET-1",
			order_datetime="2026-12-20 15:00:00",
			status="Returned",
			is_return=1,
			return_against=orig.name,
			subtotal=-10000,
			grand_total=-10000,
			total_hpp=-4000,
			payment_method_name="Tunai",
			payment_category="Tunai",
			items=[
				{
					"is_package": 0,
					"product": self.prod_a1.name,
					"item_name_snapshot": "Roti Coklat",
					"qty": -1,
					"unit_price": 10000,
					"line_total": -10000,
					"total_hpp": -4000,
				}
			],
		)
		frappe.set_user(self.manager_a.name)
		rep = reports.get_sales_report(self.outlet_a.name, "2026-12-20", "2026-12-20", include_expenses=1)
		self.assertEqual(len(rep["hourly_series"]), 24)
		hr14 = rep["hourly_series"][14]
		self.assertEqual(hr14["order_count"], 1)
		self.assertEqual(hr14["net_sales_excl_tax"], 20000.0)
		self.assertEqual(rep["refund_summary"]["invoice_count"], 1)
		self.assertEqual(rep["refund_summary"]["total_amount"], 10000.0)
		self.assertEqual(rep["void_summary"]["invoice_count"], 0)
		self.assertTrue(len(rep["category_items"]) >= 1)
		self.assertEqual(len(rep["pnl"]["monthly_series"]), 1)
		self.assertEqual(rep["pnl"]["monthly_series"][0]["month"], "2026-12")
		self.assertEqual(rep["pnl"]["monthly_series"][0]["net_sales_excl_tax"], 10000.0)
