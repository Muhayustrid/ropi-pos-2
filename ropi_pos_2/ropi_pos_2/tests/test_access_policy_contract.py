import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import today

from ropi_pos_2.access_policy import (
	CAPABILITY_KEYS,
	can_access_desk,
	get_capabilities,
	get_user_access,
	has_capability,
	require_capability,
)
from ropi_pos_2.api import admin, auth, cashier, catalog, finance, inventory, purchasing, reports, shifts
from ropi_pos_2.desk_guard import is_pos2_desk_blocked
from ropi_pos_2.install import (
	PROFILE_ADMIN,
	PROFILE_ADMIN_OUTLET,
	PROFILE_CASHIER,
	ROLE_ADMIN,
	ROLE_CASHIER,
	ROLE_OUTLET_ADMIN,
	ensure_default_role_profiles,
	ensure_roles,
)
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.security import get_permission_query_conditions, has_permission


class TestAccessPolicyContractAndEndToEnd(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		self.addCleanup(frappe.db.rollback)
		frappe.set_user("Administrator")
		ensure_roles()
		ensure_default_role_profiles()

		self.outlet_a = make_outlet("POL-A", "Policy Outlet A")
		self.outlet_b = make_outlet("POL-B", "Policy Outlet B")

		self.global_admin = make_user("pos2-pol-gadmin@example.com")
		self.outlet_admin = make_user("pos2-pol-oadmin@example.com")
		self.cashier = make_user("pos2-pol-cashier@example.com")

		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.outlet_admin.name, ROLE_OUTLET_ADMIN, [self.outlet_a.name], all_outlets=0)
		make_user_access(self.cashier.name, ROLE_CASHIER, [self.outlet_a.name, self.outlet_b.name], all_outlets=0)

		self.prod_a = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti Policy",
				"price": 15000,
				"hpp": 6000,
				"track_stock": 1,
				"current_stock": 3,
				"show_in_pos": 1,
			}
		).insert(ignore_permissions=True)
		self.exp_cat_a = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_a.name,
				"category_name": "Listrik Policy",
			}
		).insert(ignore_permissions=True)
		self.exp_a = frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"outlet": self.outlet_a.name,
				"expense_no": "EXP-POL-001",
				"expense_date": today(),
				"category": self.exp_cat_a.name,
				"description": "Token Listrik",
				"amount": 50000,
				"payment_method_name": "Tunai",
			}
		).insert(ignore_permissions=True)
		self.stock_entry_a = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"outlet": self.outlet_a.name,
				"entry_no": "SE-POL-001",
				"entry_type": "Stock In",
				"status": "Posted",
				"items": [
					{
						"product": self.prod_a.name,
						"product_name": self.prod_a.product_name,
						"qty": 2,
						"unit_cost": 6000,
						"total_cost": 12000,
					}
				],
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		frappe.clear_document_cache("POS 2 Settings", "POS 2 Settings")

	def test_custom_role_staff_gudang_contract_parity_and_live_switching(self):
		# Create a custom non-Cashier role profile: Staff Gudang (inventory only, no HPP, no Desk, no selling).
		staff_role = frappe.get_doc(
			{
				"doctype": "POS 2 Role Profile",
				"role_name": "Staff Gudang",
				"allow_desk_access": 0,
				"can_sell": 0,
				"can_join_shift": 0,
				"can_view_hpp": 0,
				"can_manage_catalog": 0,
				"can_manage_inventory": 1,
				"can_manage_purchasing": 0,
				"can_manage_expenses": 0,
				"can_view_reports": 0,
				"can_manage_outlet_settings": 0,
				"can_manage_outlet_users": 0,
				"can_manage_global_admin": 0,
			}
		).insert()

		# Global Admin sees all profiles (including Admin, Admin Outlet, Cashier, Staff Gudang);
		# Outlet Admin sees Cashier + Staff Gudang (excludes Admin and peer Admin Outlet).
		frappe.set_user(self.global_admin.name)
		global_profiles = {row["name"] for row in admin.list_role_profiles()}
		self.assertTrue({PROFILE_ADMIN, PROFILE_ADMIN_OUTLET, PROFILE_CASHIER, staff_role.name}.issubset(global_profiles))

		frappe.set_user(self.outlet_admin.name)
		outlet_profiles = {row["name"] for row in admin.list_role_profiles()}
		self.assertIn(PROFILE_CASHIER, outlet_profiles)
		self.assertIn(staff_role.name, outlet_profiles)
		self.assertNotIn(PROFILE_ADMIN, outlet_profiles)
		self.assertNotIn(PROFILE_ADMIN_OUTLET, outlet_profiles)

		# Outlet Admin provisions a user directly with custom Role Profile "Staff Gudang".
		created = admin.create_user(
			email="pos2-pol-gudang@example.com",
			full_name="Budi Gudang",
			password="StrongPassword123!",
			role_profile=staff_role.name,
			outlets=[self.outlet_a.name],
		)
		gudang_user = created["user"]
		self.assertEqual(created["role_profile"], staff_role.name)

		# Verify access_policy == security == desk_guard == auth.get_context == API guards parity.
		frappe.set_user(gudang_user)
		access = get_user_access(gudang_user)
		self.assertEqual(access["role_profile"], staff_role.name)
		caps = get_capabilities(gudang_user, self.outlet_a.name)
		ctx = auth.get_context(outlet=self.outlet_a.name)

		self.assertEqual(set(caps.keys()), set(CAPABILITY_KEYS))
		self.assertEqual(ctx["user"]["capabilities"], caps)
		self.assertEqual(ctx["user"]["role_profile"], staff_role.name)
		self.assertFalse(ctx["user"]["allow_desk_access"])
		self.assertFalse(can_access_desk(gudang_user))
		self.assertTrue(is_pos2_desk_blocked(gudang_user))
		self.assertTrue(caps["can_manage_inventory"])
		self.assertFalse(caps["can_sell"])
		self.assertFalse(caps["can_view_hpp"])
		self.assertFalse(caps["can_manage_expenses"])
		self.assertFalse(caps["can_manage_catalog"])
		self.assertFalse(caps["can_manage_purchasing"])
		self.assertFalse(caps["can_view_reports"])
		self.assertEqual(get_capabilities(gudang_user, self.outlet_b.name), {})

		# Security DocType parity: Stock Entry allowed, Expense & HPP History denied.
		self.assertIs(has_permission(self.stock_entry_a, "read", gudang_user), True)
		self.assertIs(has_permission(self.stock_entry_a, "write", gudang_user), True)
		self.assertIs(has_permission(self.exp_a, "read", gudang_user), False)
		self.assertEqual(get_permission_query_conditions(gudang_user, "POS 2 Expense"), "1=0")
		self.assertEqual(get_permission_query_conditions(gudang_user, "POS 2 HPP History"), "1=0")
		self.assertIn(self.outlet_a.name, get_permission_query_conditions(gudang_user, "POS 2 Stock Entry"))

		# API parity: Inventory allowed with HPP masked; Cashier/Finance/Catalog/Reports/Admin/HPP History denied.
		bal = inventory.get_stock_balance(self.outlet_a.name)
		self.assertEqual(len(bal["items"]), 1)
		self.assertNotIn("hpp", bal["items"][0])
		self.assertNotIn("stock_value", bal["items"][0])
		self.assertNotIn("total_stock_value", bal["summary"])

		prods = catalog.list_products(self.outlet_a.name)
		self.assertEqual(len(prods), 1)
		self.assertNotIn("hpp", prods[0])

		summary = auth.get_dashboard_summary(self.outlet_a.name)
		self.assertEqual(summary["outlet"], self.outlet_a.name)
		self.assertEqual(len(summary["low_stock_products"]), 1)
		self.assertEqual(summary["low_stock_products"][0]["name"], self.prod_a.name)

		with self.assertRaises(frappe.PermissionError):
			cashier.get_catalog(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.open_shift(self.outlet_a.name, opening_cash=100000)
		with self.assertRaises(frappe.PermissionError):
			finance.list_expenses(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_product(self.outlet_a.name, {"product_name": "Blocked", "price": 5000})
		with self.assertRaises(frappe.PermissionError):
			inventory.get_hpp_history(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.list_purchase_orders(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			reports.get_sales_report(self.outlet_a.name, today(), today())
		with self.assertRaises(frappe.PermissionError):
			admin.list_users()
		with self.assertRaises(frappe.PermissionError):
			require_capability(self.outlet_a.name, "can_manage_expenses", user=gudang_user)

		# Live role switch: Staff Gudang -> Admin Outlet immediately unlocks Desk, HPP, Expenses, Users.
		frappe.set_user(self.global_admin.name)
		admin.update_user(user=gudang_user, role_profile=PROFILE_ADMIN_OUTLET)

		frappe.set_user(gudang_user)
		self.assertTrue(can_access_desk(gudang_user))
		self.assertFalse(is_pos2_desk_blocked(gudang_user))
		self.assertEqual(frappe.db.get_value("User", gudang_user, "user_type"), "System User")
		ctx_oadmin = auth.get_context(outlet=self.outlet_a.name)
		self.assertTrue(ctx_oadmin["user"]["allow_desk_access"])
		self.assertTrue(ctx_oadmin["user"]["capabilities"]["can_view_hpp"])
		self.assertTrue(ctx_oadmin["user"]["capabilities"]["can_manage_expenses"])
		self.assertTrue(ctx_oadmin["user"]["capabilities"]["can_manage_outlet_users"])
		self.assertFalse(ctx_oadmin["user"]["capabilities"]["can_manage_global_admin"])
		self.assertIn("hpp", inventory.get_stock_balance(self.outlet_a.name)["items"][0])
		self.assertIsInstance(finance.list_expenses(self.outlet_a.name), dict)
		self.assertIsInstance(admin.list_users(), list)

		# Live role switch: Admin Outlet -> Cashier revokes Desk & management immediately while enabling selling.
		frappe.set_user(self.global_admin.name)
		admin.update_user(user=gudang_user, role_profile=PROFILE_CASHIER)

		frappe.set_user(gudang_user)
		self.assertFalse(can_access_desk(gudang_user))
		self.assertTrue(is_pos2_desk_blocked(gudang_user))
		self.assertEqual(frappe.db.get_value("User", gudang_user, "user_type"), "Website User")
		self.assertTrue(has_capability(get_user_access(gudang_user), "can_sell"))
		self.assertIsInstance(cashier.get_catalog(self.outlet_a.name), dict)
		with self.assertRaises(frappe.PermissionError):
			inventory.get_stock_balance(self.outlet_a.name)

	def test_multi_outlet_cashier_can_switch_outlets_and_zero_to_first_sale_flow(self):
		# Multi-outlet Cashier sees both outlets in get_context and can switch cleanly.
		frappe.set_user(self.cashier.name)
		ctx_a = auth.get_context(outlet=self.outlet_a.name)
		self.assertEqual([o["name"] for o in ctx_a["outlets"]], [self.outlet_a.name, self.outlet_b.name])
		self.assertEqual(ctx_a["active_outlet"]["name"], self.outlet_a.name)
		ctx_b = auth.switch_outlet(self.outlet_b.name)
		self.assertEqual(ctx_b["active_outlet"]["name"], self.outlet_b.name)

		# Zero-to-first-sale: create brand-new outlet (auto-seeds payment methods, units, categories, expense cats).
		frappe.set_user(self.global_admin.name)
		new_outlet = admin.create_outlet({"outlet_code": "Z2S-1", "outlet_name": "Outlet Cepat 1"})
		outlet_code = new_outlet["name"]
		fresh_cashier = admin.create_user(
			email="pos2-z2s-cashier@example.com",
			full_name="Kasir Cepat",
			password="StrongPassword123!",
			role_profile=PROFILE_CASHIER,
			outlets=[outlet_code],
		)["user"]

		# Readiness starts false (missing product), then flips true as soon as 1 priced product is added.
		frappe.set_user(self.global_admin.name)
		ctx_before = auth.get_context(outlet=outlet_code)
		self.assertFalse(ctx_before["readiness"]["ready"])
		self.assertEqual(ctx_before["readiness"]["next_step"], "products")

		prod = catalog.save_product(
			outlet_code,
			{
				"product_name": "Roti Kopi Cepat",
				"price": 15000,
				"hpp": 6000,
				"track_stock": 1,
				"show_in_pos": 1,
			},
		)
		inventory.create_stock_entry(
			outlet_code,
			{
				"entry_type": "Stock In",
				"items": [{"product": prod["name"], "qty": 10, "unit_cost": 6000}],
			},
		)
		summary_ready = auth.get_dashboard_summary(outlet_code)
		self.assertTrue(summary_ready["readiness"]["ready"])
		self.assertEqual(summary_ready["kpis"]["today_sales"], 0.0)

		# Cashier opens shift -> saves Draft -> pays Draft -> records shift cash expense -> closes shift.
		frappe.set_user(fresh_cashier)
		shift_doc = shifts.open_shift(outlet_code, opening_cash=100000, shift_label="Shift Pagi")
		pay_methods = catalog.list_payment_methods(outlet_code)
		cash_pm = next(pm["name"] for pm in pay_methods if pm["payment_category"] == "Tunai")

		draft = cashier.save_draft_order(
			outlet_code,
			{
				"table_label": "Meja 3",
				"items": [{"item_type": "Product", "product": prod["name"], "qty": 2}],
			},
		)["order"]
		self.assertEqual(draft["status"], "Draft")
		self.assertEqual(auth.get_dashboard_summary(outlet_code)["kpis"]["pending_drafts"], 1)

		paid = cashier.pay_draft_order(
			outlet_code,
			draft["name"],
			{
				"client_request_id": "z2s-pay-001",
				"payment_method": cash_pm,
				"tender_amount": 50000,
				"items": [{"item_type": "Product", "product": prod["name"], "qty": 2}],
			},
		)["order"]
		self.assertEqual(paid["status"], "Paid")
		self.assertEqual(paid["grand_total"], 30000.0)

		exp_cat = frappe.get_all(
			"POS 2 Expense Category", filters={"outlet": outlet_code}, pluck="name", limit=1
		)[0]
		shifts.record_shift_expense(
			outlet_code,
			{
				"category": exp_cat,
				"description": "Es Batu Shift Pagi",
				"amount": 10000,
			},
		)

		dash = auth.get_dashboard_summary(outlet_code)
		self.assertEqual(dash["kpis"]["today_sales"], 30000.0)
		self.assertEqual(dash["kpis"]["today_orders"], 1)
		self.assertEqual(dash["kpis"]["today_expenses"], 10000.0)
		self.assertEqual(dash["kpis"]["pending_drafts"], 0)
		self.assertEqual(len(dash["recent_orders"]), 1)
		self.assertNotIn("total_hpp", dash["recent_orders"][0])

		# Close shift: opening 100k + cash sales 30k - cash expense 10k = 120k expected.
		closed = shifts.close_shift(outlet_code, shift_doc["name"], closing_cash=120000)
		self.assertEqual(closed["status"], "Closed")
		self.assertEqual(closed["cash_difference"], 0.0)

		# Global Admin verifies P&L report reconciles 100% (30k sales, 12k HPP, 10k expense -> 8k net profit).
		frappe.set_user(self.global_admin.name)
		pnl = finance.get_pnl_report(outlet_code, today(), today())
		self.assertEqual(pnl["net_sales_excl_tax"], 30000.0)
		self.assertEqual(pnl["total_hpp"], 12000.0)
		self.assertEqual(pnl["total_expenses"], 10000.0)
		self.assertEqual(pnl["net_profit"], 8000.0)

		# Custom supervisor with can_view_reports=1, can_view_hpp=0 must never receive HPP/profit data.
		import io
		import openpyxl

		sup_profile = frappe.get_doc(
			{
				"doctype": "POS 2 Role Profile",
				"role_name": "Supervisor No HPP",
				"can_sell": 1,
				"can_join_shift": 1,
				"can_view_reports": 1,
				"can_view_hpp": 0,
				"allow_desk_access": 0,
			}
		).insert(ignore_permissions=True)
		sup_email = f"sup-nohpp-{frappe.generate_hash(length=6)}@example.com"
		admin.create_user(
			email=sup_email,
			full_name="Supervisor No HPP",
			password=f"SupPass!{frappe.generate_hash(length=8)}",
			role_profile=sup_profile.name,
			outlets=[outlet_code],
		)

		frappe.set_user(sup_email)
		with self.assertRaises(frappe.PermissionError):
			finance.get_pnl_report(outlet_code, today(), today())

		sales_rep = reports.get_sales_report(outlet_code, today(), today())
		for forbidden in ("total_hpp", "gross_profit", "net_profit", "gross_margin_pct", "net_margin_pct"):
			self.assertNotIn(forbidden, sales_rep["pnl"])
			for row in sales_rep["daily_series"]:
				self.assertNotIn(forbidden, row)
		for row in sales_rep["top_items"]:
			self.assertNotIn("hpp", row)
			self.assertNotIn("gross_profit", row)

		thermal = reports.get_daily_thermal_summary(outlet_code, today())
		for forbidden in ("total_hpp", "gross_profit", "net_profit"):
			self.assertNotIn(forbidden, thermal)

		reports.export_sales_csv(outlet_code, today(), today())
		csv_text = frappe.local.response["filecontent"].decode("utf-8-sig")
		self.assertNotIn("Total HPP", csv_text)
		self.assertNotIn("Laba Kotor", csv_text)
		self.assertNotIn("Laba Bersih", csv_text)

		finance.export_report_xlsx(outlet_code, today(), today())
		wb = openpyxl.load_workbook(io.BytesIO(frappe.local.response["filecontent"]))
		ringkasan_labels = [row[0] for row in wb["Ringkasan"].iter_rows(values_only=True)]
		self.assertNotIn("Total HPP", ringkasan_labels)
		self.assertNotIn("Laba Kotor", ringkasan_labels)
		self.assertNotIn("Laba Bersih", ringkasan_labels)
		sales_headers = list(next(wb["Penjualan"].iter_rows(values_only=True)))
		self.assertNotIn("Total HPP", sales_headers)
		self.assertNotIn("Laba Kotor", sales_headers)
