import inspect
import json
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ropi_pos_2.api import inventory
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.inventory_engine import apply_stock_movements
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import make_category, make_product
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def _make_unit(outlet: str, name: str):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Unit",
			"outlet": outlet,
			"unit_name": name,
		}
	).insert(ignore_permissions=True)


class TestInventoryApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet(
			"INVA-A",
			"Inventory API Outlet A",
			enable_inventory=1,
			enable_production_bom=1,
			allow_negative_stock=0,
		)
		self.outlet_b = make_outlet(
			"INVA-B",
			"Inventory API Outlet B",
			enable_inventory=1,
			enable_production_bom=1,
			allow_negative_stock=1,
		)

		self.cashier_a = make_user("pos2-inva-cashier-a@example.com")
		self.manager_a = make_user("pos2-inva-manager-a@example.com")
		self.manager_b = make_user("pos2-inva-manager-b@example.com")
		self.global_admin = make_user("pos2-inva-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		for user_doc, display_name in (
			(self.cashier_a, "Kasir Inventori"),
			(self.manager_a, "Manajer Inventori A"),
			(self.manager_b, "Manajer Inventori B"),
			(self.global_admin, "Admin Inventori"),
		):
			frappe.db.set_value(
				"User",
				user_doc.name,
				{"first_name": display_name, "full_name": display_name},
			)

		self.cat_roti_a = make_category(self.outlet_a.name, "Roti Manis")
		self.cat_minum_a = make_category(self.outlet_a.name, "Minuman")
		self.unit_pcs_a = _make_unit(self.outlet_a.name, "Pcs")
		self.unit_box_a = _make_unit(self.outlet_a.name, "Box")

		self.prod_a1 = make_product(
			self.outlet_a.name,
			"Roti Coklat",
			sku="RC-01",
			barcode="8990001",
			category=self.cat_roti_a.name,
			unit=self.unit_pcs_a.name,
			price=10000,
			hpp=4000,
			track_stock=1,
			current_stock=10,
		)
		self.prod_a2 = make_product(
			self.outlet_a.name,
			"Roti Keju 100%_Special",
			sku="RK-02",
			barcode="8990002",
			category=self.cat_roti_a.name,
			unit=self.unit_box_a.name,
			price=15000,
			hpp=6000,
			track_stock=1,
			current_stock=3,
		)
		self.prod_a_zero = make_product(
			self.outlet_a.name,
			"Kopi Susu",
			sku="KS-03",
			barcode="8990003",
			category=self.cat_minum_a.name,
			unit=self.unit_pcs_a.name,
			price=18000,
			hpp=7000,
			track_stock=1,
			current_stock=0,
		)
		self.prod_a_neg = make_product(
			self.outlet_a.name,
			"Donat Gula",
			sku="DG-04",
			category=self.cat_roti_a.name,
			unit=self.unit_pcs_a.name,
			price=8000,
			hpp=3000,
			track_stock=1,
			current_stock=-2,
		)
		self.prod_a_untracked = make_product(
			self.outlet_a.name,
			"Jasa Antar",
			sku="JA-05",
			category=self.cat_minum_a.name,
			unit=self.unit_pcs_a.name,
			price=5000,
			hpp=2000,
			track_stock=0,
			current_stock=99,
		)
		self.prod_b1 = make_product(
			self.outlet_b.name,
			"Roti Outlet B",
			sku="RB-01",
			price=12000,
			hpp=5000,
			track_stock=1,
			current_stock=4,
		)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_whitelist_hardening_all_endpoints(self):
		expected = {
			inventory.get_stock_balance: ({"GET", "POST", "QUERY"}, dict),
			inventory.get_stock_ledger: ({"GET", "POST", "QUERY"}, list),
			inventory.get_stock_movement_summary: ({"GET", "POST", "QUERY"}, dict),
			inventory.list_stock_entries: ({"GET", "POST", "QUERY"}, list),
			inventory.get_stock_entry: ({"GET", "POST", "QUERY"}, dict),
			inventory.create_stock_entry: ({"POST"}, dict),
			inventory.get_stock_report: ({"GET", "POST", "QUERY"}, dict),
			inventory.get_stock_opname_state: ({"GET", "POST", "QUERY"}, dict),
			inventory.start_stock_opname: ({"POST"}, dict),
			inventory.update_stock_opname_draft: ({"POST"}, dict),
			inventory.delete_stock_opname_draft: ({"POST"}, dict),
			inventory.finalize_stock_opname: ({"POST"}, dict),
			inventory.export_stock_opname_template: ({"GET", "POST", "QUERY"}, dict),
			inventory.import_stock_opname_template: ({"POST"}, dict),
			inventory.get_hpp_history: ({"GET", "POST", "QUERY"}, list),
		}
		self.assertEqual(len(expected), 15)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertEqual(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_permissions_and_idor_all_endpoints(self):
		frappe.set_user(self.manager_a.name)
		entry_a = inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock In",
				"reason": "Restock awal",
				"items": [{"product": self.prod_a1.name, "qty": 2, "unit_cost": 4000}],
			},
		)

		# Cashier is rejected across every inventory endpoint.
		frappe.set_user(self.cashier_a.name)
		for call in (
			lambda: inventory.get_stock_balance(self.outlet_a.name),
			lambda: inventory.get_stock_ledger(self.outlet_a.name),
			lambda: inventory.get_stock_movement_summary(self.outlet_a.name),
			lambda: inventory.list_stock_entries(self.outlet_a.name),
			lambda: inventory.get_stock_entry(self.outlet_a.name, entry_a["name"]),
			lambda: inventory.create_stock_entry(
				self.outlet_a.name,
				{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: inventory.get_hpp_history(self.outlet_a.name),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

		# Foreign manager B cannot access outlet A endpoints or resources.
		frappe.set_user(self.manager_b.name)
		for call in (
			lambda: inventory.get_stock_balance(self.outlet_a.name),
			lambda: inventory.get_stock_ledger(self.outlet_a.name),
			lambda: inventory.get_stock_movement_summary(self.outlet_a.name),
			lambda: inventory.get_stock_movement_summary(self.outlet_b.name, product=self.prod_a1.name),
			lambda: inventory.list_stock_entries(self.outlet_a.name),
			lambda: inventory.get_stock_entry(self.outlet_a.name, entry_a["name"]),
			lambda: inventory.get_stock_entry(self.outlet_b.name, entry_a["name"]),
			lambda: inventory.get_stock_ledger(self.outlet_b.name, product=self.prod_a1.name),
			lambda: inventory.get_hpp_history(self.outlet_b.name, product=self.prod_a1.name),
			lambda: inventory.create_stock_entry(
				self.outlet_b.name,
				{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: inventory.get_hpp_history(self.outlet_a.name),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

		# Missing resources raise DoesNotExistError for authorized manager.
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.DoesNotExistError):
			inventory.get_stock_entry(self.outlet_a.name, "nonexistent-entry")
		with self.assertRaises(frappe.DoesNotExistError):
			inventory.get_stock_ledger(self.outlet_a.name, product="nonexistent-product")
		with self.assertRaises(frappe.DoesNotExistError):
			inventory.get_hpp_history(self.outlet_a.name, product="nonexistent-product")

		# Foreign manager probing a nonexistent outlet still receives PermissionError.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			inventory.get_stock_balance("NO-SUCH-OUTLET")

	def test_get_stock_balance_filtering_summary_and_untracked(self):
		frappe.set_user(self.manager_a.name)

		res = inventory.get_stock_balance("  inva-a  ")
		names = {row["name"] for row in res["items"]}
		self.assertEqual(
			names,
			{self.prod_a1.name, self.prod_a2.name, self.prod_a_zero.name, self.prod_a_neg.name},
		)
		self.assertEqual(
			res["summary"],
			{
				"tracked_count": 4,
				"out_of_stock_count": 2,
				"low_stock_count": 1,
				# 10 * 4000 + 3 * 6000; zero and negative stock contribute 0.
				"total_stock_value": 58000.0,
			},
		)

		by_name = {row["name"]: row for row in res["items"]}
		self.assertEqual(by_name[self.prod_a1.name]["category_name"], "Roti Manis")
		self.assertEqual(by_name[self.prod_a1.name]["unit_name"], "Pcs")
		self.assertEqual(by_name[self.prod_a1.name]["stock_value"], 40000.0)
		self.assertFalse(by_name[self.prod_a1.name]["is_low_stock"])
		self.assertFalse(by_name[self.prod_a1.name]["is_out_of_stock"])

		self.assertEqual(by_name[self.prod_a2.name]["unit_name"], "Box")
		self.assertTrue(by_name[self.prod_a2.name]["is_low_stock"])
		self.assertFalse(by_name[self.prod_a2.name]["is_out_of_stock"])

		self.assertTrue(by_name[self.prod_a_zero.name]["is_out_of_stock"])
		self.assertFalse(by_name[self.prod_a_zero.name]["is_low_stock"])
		self.assertEqual(by_name[self.prod_a_neg.name]["stock_value"], 0.0)
		self.assertTrue(by_name[self.prod_a_neg.name]["is_out_of_stock"])

		# tracked_only=0 includes untracked items without inflating summary counts or stock value.
		with_untracked = inventory.get_stock_balance(self.outlet_a.name, tracked_only=0)
		untracked_row = {r["name"]: r for r in with_untracked["items"]}[self.prod_a_untracked.name]
		self.assertEqual(untracked_row["track_stock"], 0)
		self.assertEqual(untracked_row["stock_value"], 0.0)
		self.assertFalse(untracked_row["is_out_of_stock"])
		self.assertFalse(untracked_row["is_low_stock"])
		self.assertEqual(with_untracked["summary"]["tracked_count"], 4)
		self.assertEqual(with_untracked["summary"]["total_stock_value"], 58000.0)

		# Custom low_stock_threshold adjusts low_stock_count accurately.
		high_thresh = inventory.get_stock_balance(self.outlet_a.name, low_stock_threshold="10")
		self.assertEqual(high_thresh["summary"]["low_stock_count"], 2)
		zero_thresh = inventory.get_stock_balance(self.outlet_a.name, low_stock_threshold=0)
		self.assertEqual(zero_thresh["summary"]["low_stock_count"], 0)

		# Category filter + escaped LIKE wildcards.
		minum_res = inventory.get_stock_balance(self.outlet_a.name, category=self.cat_minum_a.name)
		self.assertEqual([r["name"] for r in minum_res["items"]], [self.prod_a_zero.name])
		self.assertEqual(minum_res["summary"]["tracked_count"], 1)

		wild_res = inventory.get_stock_balance(self.outlet_a.name, search="100%_")
		self.assertEqual([r["name"] for r in wild_res["items"]], [self.prod_a2.name])
		barcode_res = inventory.get_stock_balance(self.outlet_a.name, search="8990001")
		self.assertEqual([r["name"] for r in barcode_res["items"]], [self.prod_a1.name])

		for bad_thresh in (True, False, -1, "abc", "1e30", "1e12", "NaN", "Inf"):
			with self.assertRaises(frappe.ValidationError, msg=f"threshold={bad_thresh!r}"):
				inventory.get_stock_balance(self.outlet_a.name, low_stock_threshold=bad_thresh)

		# Blank and None thresholds fall back to the default (5).
		self.assertEqual(
			inventory.get_stock_balance(self.outlet_a.name, low_stock_threshold="")["summary"]["low_stock_count"],
			1,
		)
		self.assertEqual(
			inventory.get_stock_balance(self.outlet_a.name, low_stock_threshold=None)["summary"]["low_stock_count"],
			1,
		)

		# Foreign category returns empty result instead of leaking other outlet items.
		cat_b = make_category(self.outlet_b.name, "Kategori B")
		foreign_cat = inventory.get_stock_balance(self.outlet_a.name, category=cat_b.name)
		self.assertEqual(foreign_cat["items"], [])
		self.assertEqual(foreign_cat["summary"]["tracked_count"], 0)

		# Backslash search is escaped safely.
		self.assertEqual(inventory.get_stock_balance(self.outlet_a.name, search="\\")["items"], [])

	def test_create_stock_entry_stock_in_updates_weighted_hpp_and_history(self):
		frappe.set_user(self.manager_a.name)
		posting_dt = f"{today()} 09:15:00"

		# Weighted average + old_stock <= 0 replacement + multiple rows for same product + unchanged HPP.
		entry_1 = inventory.create_stock_entry(
			self.outlet_a.name,
			json.dumps(
				{
					"entry_type": "Stock In",
					"posting_datetime": posting_dt,
					"reason": "Belanja pasar",
					"notes": "Pagi",
					"items": [
						# old_stock=10 @ 4000, +5 @ 5500 -> (40000 + 27500)/15 = 4500
						{"product": self.prod_a1.name, "qty": 5, "unit_cost": 5500},
						# Second row same product: 15 @ 4500, +1 @ 4500 -> HPP unchanged, skip history.
						{"product": self.prod_a1.name, "qty": 1, "unit_cost": 4500},
						# old_stock=0 @ 7000, +4 @ 8200.5 -> rounded IDR 8201 (ROUND_HALF_UP)
						{"product": self.prod_a_zero.name, "qty": 4, "unit_cost": 8200.5},
						# old_stock=-2 @ 3000, +5 @ 3500 -> replaces HPP to 3500, stock=3
						{"product": self.prod_a_neg.name, "qty": 5, "unit_cost": 3500},
					],
				}
			),
		)
		date_token = today().replace("-", "")
		self.assertEqual(entry_1["entry_no"], f"{self.outlet_a.name}-SE-{date_token}-0001")
		self.assertEqual(entry_1["status"], "Posted")
		self.assertEqual(entry_1["created_by_name"], "Manajer Inventori A")
		self.assertEqual(entry_1["item_count"], 4)
		# 5*5500=27500 + 1*4500=4500 + 4*8200.5=32802 + 5*3500=17500 = 82302
		self.assertEqual(entry_1["total_amount"], 82302.0)

		self.prod_a1.reload()
		self.prod_a_zero.reload()
		self.prod_a_neg.reload()
		self.assertEqual(self.prod_a1.current_stock, 16.0)
		self.assertEqual(self.prod_a1.hpp, 4500.0)
		self.assertEqual(self.prod_a_zero.current_stock, 4.0)
		self.assertEqual(self.prod_a_zero.hpp, 8201.0)
		self.assertEqual(self.prod_a_neg.current_stock, 3.0)
		self.assertEqual(self.prod_a_neg.hpp, 3500.0)

		# HPP history skipped for the unchanged second row on prod_a1.
		a1_hpp_rows = inventory.get_hpp_history(self.outlet_a.name, product=self.prod_a1.name)
		self.assertEqual(len(a1_hpp_rows), 1)
		self.assertEqual(a1_hpp_rows[0]["old_hpp"], 4000.0)
		self.assertEqual(a1_hpp_rows[0]["new_hpp"], 4500.0)
		self.assertEqual(a1_hpp_rows[0]["source"], "Stock In")
		self.assertEqual(a1_hpp_rows[0]["reference_doctype"], "POS 2 Stock Entry")
		self.assertEqual(a1_hpp_rows[0]["reference_name"], entry_1["name"])

		# Stock ledger records both sequential rows for prod_a1.
		a1_ledger = frappe.get_all(
			"POS 2 Stock Ledger",
			filters={"outlet": self.outlet_a.name, "product": self.prod_a1.name, "voucher_no": entry_1["name"]},
			fields=["qty_change", "balance_after", "unit_cost", "hpp_after", "notes"],
			order_by="creation asc, name asc",
		)
		self.assertEqual(len(a1_ledger), 2)
		self.assertEqual(a1_ledger[0]["balance_after"], 15.0)
		self.assertEqual(a1_ledger[1]["balance_after"], 16.0)
		self.assertEqual(a1_ledger[0]["notes"], "Belanja pasar: Pagi")

		# Zero unit_cost is valid for bonus stock and list_stock_entries reports item_count.
		entry_2 = inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock In",
				"reason": "Bonus supplier",
				"items": [{"product": self.prod_a1.name, "qty": 4, "unit_cost": 0}],
			},
		)
		self.assertEqual(entry_2["entry_no"], f"{self.outlet_a.name}-SE-{date_token}-0002")
		self.prod_a1.reload()
		self.assertEqual(self.prod_a1.current_stock, 20.0)
		# (16 * 4500 + 4 * 0) / 20 = 3600
		self.assertEqual(self.prod_a1.hpp, 3600.0)

		listed = inventory.list_stock_entries(self.outlet_a.name, entry_type="Stock In", status="Posted")
		self.assertEqual(len(listed), 2)
		by_entry = {row["name"]: row for row in listed}
		self.assertEqual(by_entry[entry_1["name"]]["item_count"], 4)
		self.assertEqual(by_entry[entry_2["name"]]["item_count"], 1)

		fetched = inventory.get_stock_entry(self.outlet_a.name, entry_1["name"])
		self.assertEqual(fetched["name"], entry_1["name"])
		self.assertEqual(len(fetched["items"]), 4)
		self.assertEqual(fetched["items"][0]["product_name"], "Roti Coklat")
		self.assertEqual(fetched["items"][0]["unit_name"], "Pcs")

	def test_create_stock_entry_stock_out_negative_stock_policy(self):
		frappe.set_user(self.manager_a.name)
		before_entries = frappe.db.count("POS 2 Stock Entry", {"outlet": self.outlet_a.name})
		before_ledger = frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name})

		# Outlet A has allow_negative_stock=0: multi-row failure must roll back entirely
		# and read allow_negative_stock with FOR UPDATE.
		sql_queries: list[str] = []
		real_sql = frappe.db.sql

		def spy_sql(query, *args, **kwargs):
			sql_queries.append(query)
			return real_sql(query, *args, **kwargs)

		with patch.object(frappe.db, "sql", side_effect=spy_sql):
			with self.assertRaises(frappe.ValidationError):
				inventory.create_stock_entry(
					self.outlet_a.name,
					{
						"entry_type": "Stock Out",
						"reason": "Rusak",
						"items": [
							{"product": self.prod_a1.name, "qty": 6},
							{"product": self.prod_a1.name, "qty": 5},
						],
					},
				)
		self.assertTrue(
			any(
				"allow_negative_stock" in q and "tabPOS 2 Outlet" in q and "FOR UPDATE" in q
				for q in sql_queries
			)
		)
		self.assertEqual(frappe.db.count("POS 2 Stock Entry", {"outlet": self.outlet_a.name}), before_entries)
		self.assertEqual(frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name}), before_ledger)
		self.prod_a1.reload()
		self.assertEqual(self.prod_a1.current_stock, 10.0)

		# Valid Stock Out reduces stock, stores negative qty, and preserves HPP.
		out_entry = inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock Out",
				"reason": "Expired",
				"items": [{"product": self.prod_a1.name, "qty": 3}],
			},
		)
		self.assertEqual(out_entry["total_amount"], 12000.0)
		self.assertEqual(out_entry["items"][0]["qty"], -3.0)
		self.assertEqual(out_entry["items"][0]["unit_cost"], 4000.0)
		self.prod_a1.reload()
		self.assertEqual(self.prod_a1.current_stock, 7.0)
		self.assertEqual(self.prod_a1.hpp, 4000.0)
		self.assertEqual(frappe.db.count("POS 2 HPP History", {"reference_name": out_entry["name"]}), 0)

		# Outlet B has allow_negative_stock=1: Stock Out below zero succeeds without changing HPP.
		frappe.set_user(self.manager_b.name)
		out_b = inventory.create_stock_entry(
			self.outlet_b.name,
			{
				"entry_type": "Stock Out",
				"reason": "Sample",
				"items": [{"product": self.prod_b1.name, "qty": 6}],
			},
		)
		self.prod_b1.reload()
		self.assertEqual(self.prod_b1.current_stock, -2.0)
		self.assertEqual(self.prod_b1.hpp, 5000.0)
		self.assertEqual(out_b["items"][0]["qty"], -6.0)
		self.assertEqual(out_b["total_amount"], 30000.0)

	def test_create_stock_entry_adjustment_diff_duplicate_rejection_and_zero_delta(self):
		frappe.set_user(self.manager_a.name)

		# Duplicate product in one Adjustment (including case variant) is rejected.
		for dup_second in (self.prod_a1.name, self.prod_a1.name.upper() if self.prod_a1.name != self.prod_a1.name.upper() else self.prod_a1.name.lower()):
			with self.assertRaises(frappe.ValidationError, msg=f"dup={dup_second}"):
				inventory.create_stock_entry(
					self.outlet_a.name,
					{
						"entry_type": "Adjustment",
						"reason": "Opname",
						"items": [
							{"product": self.prod_a1.name, "actual_qty": 8},
							{"product": dup_second, "actual_qty": 9},
						],
					},
				)

		# Negative actual_qty is rejected.
		with self.assertRaises(frappe.ValidationError):
			inventory.create_stock_entry(
				self.outlet_a.name,
				{
					"entry_type": "Adjustment",
					"reason": "Opname",
					"items": [{"product": self.prod_a1.name, "actual_qty": -1}],
				},
			)

		# Valid adjustment: negative delta, zero delta (skips ledger), positive delta from negative stock.
		adj = inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Adjustment",
				"reason": "Stock opname bulanan",
				"items": [
					{"product": self.prod_a1.name, "actual_qty": 7},
					{"product": self.prod_a2.name, "actual_qty": 3},
					{"product": self.prod_a_neg.name, "actual_qty": 0},
				],
			},
		)
		items_by_prod = {row["product"]: row for row in adj["items"]}
		self.assertEqual(items_by_prod[self.prod_a1.name]["system_qty"], 10.0)
		self.assertEqual(items_by_prod[self.prod_a1.name]["actual_qty"], 7.0)
		self.assertEqual(items_by_prod[self.prod_a1.name]["qty"], -3.0)
		self.assertEqual(items_by_prod[self.prod_a1.name]["total_cost"], 12000.0)

		self.assertEqual(items_by_prod[self.prod_a2.name]["system_qty"], 3.0)
		self.assertEqual(items_by_prod[self.prod_a2.name]["actual_qty"], 3.0)
		self.assertEqual(items_by_prod[self.prod_a2.name]["qty"], 0.0)
		self.assertEqual(items_by_prod[self.prod_a2.name]["total_cost"], 0.0)

		self.assertEqual(items_by_prod[self.prod_a_neg.name]["system_qty"], -2.0)
		self.assertEqual(items_by_prod[self.prod_a_neg.name]["actual_qty"], 0.0)
		self.assertEqual(items_by_prod[self.prod_a_neg.name]["qty"], 2.0)
		self.assertEqual(items_by_prod[self.prod_a_neg.name]["total_cost"], 6000.0)
		self.assertEqual(adj["total_amount"], 18000.0)

		self.prod_a1.reload()
		self.prod_a2.reload()
		self.prod_a_neg.reload()
		self.assertEqual(self.prod_a1.current_stock, 7.0)
		self.assertEqual(self.prod_a1.hpp, 4000.0)
		self.assertEqual(self.prod_a2.current_stock, 3.0)
		self.assertEqual(self.prod_a_neg.current_stock, 0.0)
		self.assertEqual(self.prod_a_neg.hpp, 3000.0)

		# Zero-delta product (prod_a2) must NOT emit a ledger row; HPP never changes.
		ledger_rows = frappe.get_all(
			"POS 2 Stock Ledger",
			filters={"voucher_type": "POS 2 Stock Entry", "voucher_no": adj["name"]},
			fields=["product", "qty_change", "balance_after"],
		)
		self.assertEqual({r.product for r in ledger_rows}, {self.prod_a1.name, self.prod_a_neg.name})
		self.assertEqual(frappe.db.count("POS 2 HPP History", {"reference_name": adj["name"]}), 0)

	def test_get_stock_ledger_and_hpp_history_filters_and_bool_limits(self):
		frappe.set_user(self.manager_a.name)
		yesterday = add_days(today(), -1)

		e1 = inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock In",
				"posting_datetime": f"{yesterday} 23:59:59.999999",
				"items": [{"product": self.prod_a1.name, "qty": 5, "unit_cost": 5500}],
			},
		)
		e2 = inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock Out",
				"posting_datetime": f"{today()} 00:00:00",
				"items": [{"product": self.prod_a2.name, "qty": 1}],
			},
		)
		# Insert a Manual HPP History row for source filter check.
		frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": self.prod_a2.name,
				"old_hpp": 5000,
				"new_hpp": 6000,
				"source": "Manual",
				"changed_at": f"{today()} 12:00:00",
				"changed_by": self.manager_a.name,
			}
		).insert(ignore_permissions=True)

		ledger_all = inventory.get_stock_ledger(self.outlet_a.name)
		self.assertEqual([r["voucher_no"] for r in ledger_all], [e2["name"], e1["name"]])
		self.assertEqual(ledger_all[0]["product_name"], "Roti Keju 100%_Special")
		self.assertEqual(ledger_all[0]["unit_name"], "Box")
		self.assertEqual(ledger_all[1]["unit_name"], "Pcs")
		self.assertEqual(ledger_all[0]["created_by_name"], "Manajer Inventori A")
		self.assertIsNotNone(ledger_all[0]["creation"])
		self.assertIsNotNone(ledger_all[0]["modified"])
		self.assertEqual(ledger_all[0]["modified_by_name"], "Manajer Inventori A")

		ledger_filtered = inventory.get_stock_ledger(
			self.outlet_a.name,
			product=self.prod_a1.name,
			voucher_type="POS 2 Stock Entry",
			date_from=yesterday,
			date_to=yesterday,
			limit=10,
		)
		self.assertEqual([r["voucher_no"] for r in ledger_filtered], [e1["name"]])
		self.assertEqual(len(inventory.get_stock_ledger(self.outlet_a.name, limit=0)), 1)
		self.assertEqual(len(inventory.get_stock_ledger(self.outlet_a.name, limit=999)), 2)

		entries_yesterday = inventory.list_stock_entries(
			self.outlet_a.name,
			date_from=yesterday,
			date_to=yesterday,
		)
		self.assertEqual([r["name"] for r in entries_yesterday], [e1["name"]])
		self.assertEqual(len(inventory.list_stock_entries(self.outlet_a.name, limit=0)), 1)
		self.assertEqual(len(inventory.list_stock_entries(self.outlet_a.name, limit=999)), 2)

		# 9999-12-31 must not overflow date arithmetic.
		entries_max_date = inventory.list_stock_entries(self.outlet_a.name, date_to="9999-12-31")
		self.assertEqual(len(entries_max_date), 2)

		hpp_all = inventory.get_hpp_history(self.outlet_a.name)
		self.assertEqual(len(hpp_all), 2)
		self.assertEqual(hpp_all[0]["source"], "Manual")
		self.assertEqual(hpp_all[0]["changed_by_name"], "Manajer Inventori A")

		hpp_stock_in = inventory.get_hpp_history(
			self.outlet_a.name,
			product=self.prod_a1.name,
			source="Stock In",
			date_from=yesterday,
			date_to=yesterday,
		)
		self.assertEqual(len(hpp_stock_in), 1)
		self.assertEqual(hpp_stock_in[0]["product_name"], "Roti Coklat")

		# Bool limits, invalid enums, invalid/0001-01-01 dates, and reversed date ranges fail cleanly.
		for call in (
			lambda: inventory.get_stock_ledger(self.outlet_a.name, limit=True),
			lambda: inventory.list_stock_entries(self.outlet_a.name, limit=True),
			lambda: inventory.get_hpp_history(self.outlet_a.name, limit=True),
			lambda: inventory.get_stock_ledger(self.outlet_a.name, voucher_type="Invalid"),
			lambda: inventory.list_stock_entries(self.outlet_a.name, entry_type="Transfer"),
			lambda: inventory.list_stock_entries(self.outlet_a.name, status="Invalid"),
			lambda: inventory.get_hpp_history(self.outlet_a.name, source="Adjustment"),
			lambda: inventory.get_stock_ledger(self.outlet_a.name, date_from="bad-date"),
			lambda: inventory.get_stock_ledger(self.outlet_a.name, date_from="0001-01-01"),
			lambda: inventory.list_stock_entries(self.outlet_a.name, date_to="0001-01-01"),
			lambda: inventory.get_stock_ledger(self.outlet_a.name, date_from=today(), date_to=yesterday),
			lambda: inventory.get_hpp_history(self.outlet_a.name, date_from=today(), date_to=yesterday),
		):
			with self.assertRaises(frappe.ValidationError):
				call()

	def test_extreme_numeric_and_untracked_product_guards(self):
		frappe.set_user(self.manager_a.name)

		# Untracked products are rejected with Indonesian message naming the product.
		for payload in (
			{"entry_type": "Stock In", "items": [{"product": self.prod_a_untracked.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock Out", "items": [{"product": self.prod_a_untracked.name, "qty": 1}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a_untracked.name, "actual_qty": 1}]},
		):
			with self.assertRaises(frappe.ValidationError) as ctx:
				inventory.create_stock_entry(self.outlet_a.name, payload)
			self.assertIn("Jasa Antar", str(ctx.exception))

		bad_payloads = (
			{"entry_type": "Transfer", "items": [{"product": self.prod_a1.name, "qty": 1}]},
			{"entry_type": "Stock In", "items": []},
			{"entry_type": "Stock In", "posting_datetime": "not-a-datetime", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock In", "posting_datetime": "123", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock In", "posting_datetime": "10:00:00", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock In", "posting_datetime": "2026-12-21T10:00:00Z", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock In", "posting_datetime": "2026-12-21T10:00:00+07:00", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock In", "posting_datetime": "0001-01-01", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 0, "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": -2, "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": True, "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "1e-10", "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "1e-400", "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "1.0000000001", "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "1e12", "unit_cost": 1}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "999999999999.999999999", "unit_cost": 1}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": "1e12"}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": "999999999999.999999999"}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1000000, "unit_cost": 1000000}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": -5}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": True}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "1e30", "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 10**400}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "NaN", "unit_cost": 100}]},
			{"entry_type": "Stock In", "items": [{"product": self.prod_a1.name, "qty": "Inf", "unit_cost": 100}]},
			{"entry_type": "Stock Out", "items": [{"product": self.prod_a1.name, "qty": 0}]},
			{"entry_type": "Stock Out", "items": [{"product": self.prod_a1.name, "qty": "1e-10"}]},
			{"entry_type": "Stock Out", "items": [{"product": self.prod_a1.name, "qty": "1e12"}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a1.name}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a1.name, "actual_qty": True}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a1.name, "actual_qty": "1e-10"}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a1.name, "actual_qty": "1e12"}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a1.name, "actual_qty": "999999999999.999999999"}]},
			{"entry_type": "Adjustment", "items": [{"product": self.prod_a1.name, "actual_qty": "1e30"}]},
		)
		for bad in bad_payloads:
			with self.assertRaises(frappe.ValidationError, msg=f"payload={bad!r}"):
				inventory.create_stock_entry(self.outlet_a.name, bad)

		# Defense-in-depth inside inventory_engine against decimal(21,9) overflow and sub-scale qty.
		for engine_move in (
			{"product": self.prod_a1.name, "qty_change": "1e12", "unit_cost": 1},
			{"product": self.prod_a1.name, "qty_change": "999999999999.999999999", "unit_cost": 1},
			{"product": self.prod_a1.name, "qty_change": "1e-10", "unit_cost": 1},
			{"product": self.prod_a1.name, "qty_change": 1, "unit_cost": "1e12"},
			{"product": self.prod_a1.name, "qty_change": 1, "unit_cost": "999999999999.999999999"},
		):
			with self.assertRaises(frappe.ValidationError, msg=f"engine_move={engine_move!r}"):
				apply_stock_movements(
					self.outlet_a.name,
					[engine_move],
					voucher_type="POS 2 Stock Entry",
					voucher_no="SE-TEST-GUARD",
				)

	def test_get_stock_movement_summary_aggregates_in_out_and_deep_link(self):
		frappe.set_user(self.manager_a.name)
		inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock In",
				"posting_datetime": "2026-12-20 08:00:00",
				"reason": "Restok",
				"items": [{"product": self.prod_a1.name, "qty": 10, "unit_cost": 4000}],
			},
		)
		inventory.create_stock_entry(
			self.outlet_a.name,
			{
				"entry_type": "Stock Out",
				"posting_datetime": "2026-12-20 11:00:00",
				"reason": "Sample",
				"items": [{"product": self.prod_a1.name, "qty": 3}],
			},
		)

		res = inventory.get_stock_movement_summary(self.outlet_a.name)
		self.assertEqual(res["summary"]["product_count"], 1)
		self.assertEqual(res["summary"]["total_qty_in"], 10.0)
		self.assertEqual(res["summary"]["total_qty_out"], 3.0)
		self.assertEqual(res["summary"]["total_movements"], 2)
		row = res["items"][0]
		self.assertEqual(row["product"], self.prod_a1.name)
		self.assertEqual(row["unit_name"], "Pcs")
		self.assertEqual(row["qty_in"], 10.0)
		self.assertEqual(row["qty_out"], 3.0)
		self.assertEqual(row["net_change"], 7.0)
		self.assertEqual(row["ending_qty"], row["current_stock"])
		self.assertEqual(row["beginning_qty"], row["ending_qty"] - row["net_change"])
		self.assertGreater(row["value_in"], 0.0)
		self.assertGreater(row["value_out"], 0.0)
		self.assertGreaterEqual(res["summary"]["total_ending_value"], 0.0)
		self.assertEqual(row["in_count"], 1)
		self.assertEqual(row["out_count"], 1)
		self.assertEqual(row["movement_count"], 2)

		# Deep-link for product with 0 movements still returns 1 row with zeroed totals.
		zero_res = inventory.get_stock_movement_summary(self.outlet_a.name, product=self.prod_a2.name)
		self.assertEqual(len(zero_res["items"]), 1)
		self.assertEqual(zero_res["items"][0]["product"], self.prod_a2.name)
		self.assertEqual(zero_res["items"][0]["movement_count"], 0)

	def test_stock_balance_marks_component_products_and_blocks_direct_stock_entry(self):
		from ropi_pos_2.api import catalog

		frappe.set_user(self.manager_a.name)
		menu_comp = catalog.save_product(
			self.outlet_a.name,
			{
				"product_name": "Roti Komposit",
				"track_stock": 1,
				"show_in_pos": 1,
				"components": [{"ingredient": self.prod_a1.name, "qty": 2}],
			},
		)
		# prod_a1 has current_stock = 10 -> menu_comp available_from_components = 5.
		bal = inventory.get_stock_balance(self.outlet_a.name)
		by_id = {row["name"]: row for row in bal["items"]}
		self.assertEqual(by_id[menu_comp["name"]]["has_components"], 1)
		self.assertEqual(by_id[menu_comp["name"]]["available_from_components"], 5.0)
		self.assertEqual(by_id[self.prod_a1.name]["has_components"], 0)

		# Direct manual stock entry on a component-backed product is rejected (Review Focus #5).
		with self.assertRaises(frappe.ValidationError):
			inventory.create_stock_entry(
				self.outlet_a.name,
				{
					"entry_type": "Stock In",
					"items": [{"product": menu_comp["name"], "qty": 5, "unit_cost": 4000}],
				},
			)
