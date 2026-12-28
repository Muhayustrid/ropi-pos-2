import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import nowdate

from ropi_pos_2.api import admin, auth, catalog
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_OUTLET_ADMIN
from ropi_pos_2.provisioning import compute_outlet_readiness, ensure_outlet_defaults
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_order


class TestSkuDashboardAndReadiness(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("SKU-A", "SKU Outlet A", enable_inventory=1)
		self.outlet_b = make_outlet("SKU-B", "SKU Outlet B", enable_inventory=0)
		ensure_outlet_defaults(self.outlet_a.name)

		self.cashier_a = make_user("pos2-sku-cashier@example.com")
		self.outlet_admin_a = make_user("pos2-sku-oadmin@example.com")
		self.global_admin = make_user("pos2-sku-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.outlet_admin_a.name, ROLE_OUTLET_ADMIN, [self.outlet_a.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		settings = frappe.get_single("POS 2 Settings")
		settings.set("sku_prefixes", [])
		settings.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_global_sku_prefix_crud_permissions_and_generation(self):
		# Global Admin configures SKU prefixes via update_site_settings and inline create_sku_prefix.
		frappe.set_user(self.global_admin.name)
		updated = admin.update_site_settings(
			{
				"sku_prefixes": [
					{"prefix": "rot", "label": "Roti", "separator": "-", "digits": 4, "is_default": 1},
					{"prefix": "mnm", "label": "Minuman", "separator": "", "digits": 3, "is_default": 0},
				]
			}
		)
		self.assertEqual([r["prefix"] for r in updated["sku_prefixes"]], ["ROT", "MNM"])
		self.assertEqual(updated["sku_prefixes"][0]["preview"], "ROT-0001")
		self.assertEqual(updated["sku_prefixes"][1]["preview"], "MNM001")

		inline = catalog.create_sku_prefix("bhn", label="Bahan Baku", separator="_", digits=4)
		self.assertEqual(inline["prefix"]["prefix"], "BHN")
		self.assertEqual(inline["prefix"]["preview"], "BHN_0001")
		self.assertEqual(len(inline["prefixes"]), 3)

		# Duplicate and invalid prefixes rejected.
		with self.assertRaises(frappe.DuplicateEntryError):
			catalog.create_sku_prefix("ROT")
		with self.assertRaises(frappe.ValidationError):
			catalog.create_sku_prefix("ROT BAD!")

		# Outlet Admin can list & generate SKU for their outlet, but cannot create global prefixes.
		frappe.set_user(self.outlet_admin_a.name)
		listed = catalog.list_sku_prefixes()
		self.assertEqual([r["prefix"] for r in listed], ["ROT", "MNM", "BHN"])

		with self.assertRaises(frappe.PermissionError):
			catalog.create_sku_prefix("NEW")

		first = catalog.generate_next_sku(self.outlet_a.name, "ROT")
		self.assertEqual(first["sku"], "ROT-0001")

		# Creating a manual higher SKU jumps the next generated sequence past it.
		catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Roti Manual", "sku": "ROT-0005", "price": 12000, "hpp": 5000},
		)
		next_a = catalog.generate_next_sku(self.outlet_a.name, "ROT")
		self.assertEqual(next_a["sku"], "ROT-0006")

		# Outlet B has its own isolated sequence.
		frappe.set_user(self.global_admin.name)
		first_b = catalog.generate_next_sku(self.outlet_b.name, "ROT")
		self.assertEqual(first_b["sku"], "ROT-0001")
		mnm_b = catalog.generate_next_sku(self.outlet_b.name, "MNM")
		self.assertEqual(mnm_b["sku"], "MNM001")

		# Cashier is denied list/create/generate SKU prefix endpoints.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.list_sku_prefixes()
		with self.assertRaises(frappe.PermissionError):
			catalog.generate_next_sku(self.outlet_a.name, "ROT")

	def test_dashboard_summary_four_kpis_and_cashier_hpp_masking(self):
		frappe.set_user(self.outlet_admin_a.name)
		prod = catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Roti Coklat", "sku": "ROT-0001", "price": 15000, "hpp": 6000},
		)
		paid_order = make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			status="Paid",
			subtotal=30000,
			grand_total=30000,
			total_hpp=12000,
			gross_profit=18000,
			items=[
				{
					"product": prod["name"],
					"qty": 2,
					"unit_price": 15000,
					"line_total": 30000,
					"unit_hpp": 6000,
					"total_hpp": 12000,
				}
			],
		)
		exp_cat = frappe.get_all(
			"POS 2 Expense Category",
			filters={"outlet": self.outlet_a.name},
			pluck="name",
			limit=1,
		)[0]
		frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"outlet": self.outlet_a.name,
				"expense_date": nowdate(),
				"category": exp_cat,
				"description": "Es batu",
				"amount": 5000,
				"payment_method_name": "Tunai",
				"payment_category": "Tunai",
			}
		).insert(ignore_permissions=True)

		# Outlet Admin sees all 4 KPIs including gross & net profit.
		admin_summary = auth.get_dashboard_summary(self.outlet_a.name)
		kpis = admin_summary["kpis"]
		self.assertEqual(kpis["today_sales"], 30000.0)
		self.assertEqual(kpis["today_expenses"], 5000.0)
		self.assertEqual(kpis["today_hpp"], 12000.0)
		self.assertEqual(kpis["today_gross_profit"], 18000.0)
		self.assertEqual(kpis["today_net_profit"], 13000.0)
		self.assertGreater(kpis["gross_margin_pct"], 0)
		self.assertGreater(kpis["net_margin_pct"], 0)

		# Cashier must never receive HPP or profit fields.
		frappe.set_user(self.cashier_a.name)
		cashier_summary = auth.get_dashboard_summary(self.outlet_a.name)
		for forbidden in (
			"today_hpp",
			"today_gross_profit",
			"today_net_profit",
			"gross_margin_pct",
			"net_margin_pct",
		):
			self.assertNotIn(forbidden, cashier_summary["kpis"])

		# Return orders reduce today_sales so Beranda matches net sales in Transactions & Shift closing.
		frappe.set_user(self.outlet_admin_a.name)
		make_order(
			self.outlet_a.name,
			self.cashier_a.name,
			status="Returned",
			is_return=1,
			return_against=paid_order.name,
			return_reason="Uji retur sebagian",
			subtotal=-15000,
			grand_total=-15000,
			total_hpp=-6000,
			gross_profit=-9000,
			items=[
				{
					"product": prod["name"],
					"qty": -1,
					"unit_price": 15000,
					"line_total": -15000,
					"unit_hpp": 6000,
					"total_hpp": -6000,
				}
			],
		)
		after_return = auth.get_dashboard_summary(self.outlet_a.name)["kpis"]
		self.assertEqual(after_return["today_sales"], 15000.0)
		self.assertEqual(after_return["today_orders"], 1)
		self.assertEqual(after_return["today_gross_profit"], 9000.0)
		self.assertEqual(after_return["today_net_profit"], 4000.0)

	def test_expanded_outlet_readiness_tracks_required_and_optional_checks(self):
		frappe.set_user(self.global_admin.name)
		# Outlet A has inventory enabled -> 7 checks (includes initial_stock).
		r_inv = compute_outlet_readiness(self.outlet_a.name)
		keys_a = [c["key"] for c in r_inv["checks"]]
		self.assertIn("initial_stock", keys_a)
		self.assertIn("outlet_profile", keys_a)
		self.assertIn("taxonomy", keys_a)
		self.assertIn("team_access", keys_a)
		self.assertEqual(r_inv["total_count"], 7)
		self.assertEqual(r_inv["required_total"], 3)
		self.assertFalse(r_inv["ready"])

		# Outlet B has inventory disabled -> 6 checks (no initial_stock).
		r_no_inv = compute_outlet_readiness(self.outlet_b.name)
		self.assertNotIn("initial_stock", [c["key"] for c in r_no_inv["checks"]])
		self.assertEqual(r_no_inv["total_count"], 6)

		# Adding 1 priced active product makes Outlet A required-ready while optional checks remain visible.
		catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Roti Siap", "price": 10000, "hpp": 4000, "show_in_pos": 1},
		)
		r_ready = compute_outlet_readiness(self.outlet_a.name)
		self.assertTrue(r_ready["ready"])
		self.assertEqual(r_ready["required_completed"], 3)
		self.assertLess(r_ready["completed_count"], r_ready["total_count"])
