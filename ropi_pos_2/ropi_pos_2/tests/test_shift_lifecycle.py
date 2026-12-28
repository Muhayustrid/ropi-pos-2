import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.api import cashier, finance, orders, shifts
from ropi_pos_2.install import PROFILE_ADMIN_OUTLET, PROFILE_CASHIER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_user


def _grant_profile(user: str, profile: str, outlets: list[str]):
	return frappe.get_doc(
		{
			"doctype": "POS 2 User Access",
			"user": user,
			"role_profile": profile,
			"is_active": 1,
			"outlets": [{"outlet": code} for code in outlets],
		}
	).insert(ignore_permissions=True)


class TestShiftLifecycleAndDraftOrders(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet = frappe.get_doc(
			{
				"doctype": "POS 2 Outlet",
				"outlet_code": "SHL-1",
				"outlet_name": "Outlet Shift Lifecycle",
				"is_active": 1,
				"require_shift": 1,
				"enable_shift_slots": 0,
				"enable_blind_closing": 0,
			}
		).insert(ignore_permissions=True)
		self.cashier_1 = make_user("pos2-shl-cashier1@example.com")
		self.cashier_2 = make_user("pos2-shl-cashier2@example.com")
		self.outlet_admin = make_user("pos2-shl-admin@example.com")

		_grant_profile(self.cashier_1.name, PROFILE_CASHIER, [self.outlet.name])
		_grant_profile(self.cashier_2.name, PROFILE_CASHIER, [self.outlet.name])
		_grant_profile(self.outlet_admin.name, PROFILE_ADMIN_OUTLET, [self.outlet.name])

		self.pm_tunai = frappe.db.get_value(
			"POS 2 Payment Method", {"outlet": self.outlet.name, "method_name": "Tunai"}, "name"
		)
		self.pm_qris = frappe.db.get_value(
			"POS 2 Payment Method", {"outlet": self.outlet.name, "method_name": "QRIS"}, "name"
		)
		self.exp_cat = frappe.db.get_value(
			"POS 2 Expense Category", {"outlet": self.outlet.name}, "name"
		)
		cat = frappe.db.get_value("POS 2 Category", {"outlet": self.outlet.name}, "name")
		unit = frappe.db.get_value("POS 2 Unit", {"outlet": self.outlet.name}, "name")
		self.product = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet.name,
				"product_name": "Roti Kopi Shift",
				"category": cat,
				"unit": unit,
				"price": 15000,
				"hpp": 6000,
				"track_stock": 1,
				"current_stock": 20,
				"is_active": 1,
				"show_in_pos": 1,
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_single_drawer_blocks_second_cashier_and_allows_admin_outlet_join(self):
		frappe.set_user(self.cashier_1.name)
		ctx_before = shifts.get_opening_context(self.outlet.name)
		self.assertTrue(ctx_before["can_open"])
		self.assertFalse(ctx_before["can_join"])
		self.assertIsNone(ctx_before["active_shift"])
		self.assertTrue(ctx_before["server_now"])

		opened = shifts.open_shift(self.outlet.name, opening_cash=200000, shift_label="Pagi")
		self.assertEqual(opened["status"], "Open")
		self.assertEqual(opened["opening_cash"], 200000.0)
		self.assertEqual(opened["cashier"], self.cashier_1.name)

		# Second Cashier sees occupied drawer, cannot open and cannot join.
		frappe.set_user(self.cashier_2.name)
		ctx_c2 = shifts.get_opening_context(self.outlet.name)
		self.assertFalse(ctx_c2["can_open"])
		self.assertFalse(ctx_c2["can_join"])
		self.assertEqual(ctx_c2["active_shift"]["name"], opened["name"])
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet.name, opening_cash=100000)
		with self.assertRaises(frappe.PermissionError):
			shifts.join_shift(self.outlet.name)
		with self.assertRaises(frappe.PermissionError):
			cashier.submit_order(
				self.outlet.name,
				{
					"client_request_id": "shl-c2-blocked",
					"items": [{"product": self.product.name, "qty": 1}],
					"payment_method": self.pm_tunai,
					"tender_amount": 15000,
				},
			)

		# Admin Outlet can join the active shift, ring up a sale on the single drawer, and close it.
		frappe.set_user(self.outlet_admin.name)
		ctx_admin = shifts.get_opening_context(self.outlet.name)
		self.assertFalse(ctx_admin["can_open"])
		self.assertTrue(ctx_admin["can_join"])
		self.assertTrue(ctx_admin["can_force_close"])

		joined = shifts.join_shift(self.outlet.name)
		self.assertEqual(joined["name"], opened["name"])
		self.assertTrue(joined["is_joined"])

		active_for_admin = shifts.get_active_shift(self.outlet.name)
		self.assertEqual(active_for_admin["name"], opened["name"])
		self.assertTrue(active_for_admin["is_joined"])

		order_res = cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "shl-admin-joined-1",
				"items": [{"product": self.product.name, "qty": 2}],
				"payment_method": self.pm_tunai,
				"tender_amount": 30000,
			},
		)
		self.assertEqual(order_res["order"]["shift"], opened["name"])
		self.assertEqual(order_res["order"]["grand_total"], 30000.0)

		closed = shifts.close_shift(self.outlet.name, opened["name"], closing_cash=230000)
		self.assertEqual(closed["status"], "Closed")
		self.assertEqual(closed["expected_cash"], 230000.0)
		self.assertEqual(closed["cash_difference"], 0.0)
		self.assertIsNone(shifts.get_active_shift(self.outlet.name))

	def test_handover_cash_shift_slots_cash_expenses_and_blind_closing(self):
		frappe.set_user("Administrator")
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet.name)
		outlet_doc.enable_shift_slots = 1
		outlet_doc.enable_blind_closing = 1
		outlet_doc.set(
			"shift_slots",
			[
				{
					"slot_name": "Shift Pagi",
					"start_time": "06:00:00",
					"end_time": "14:00:00",
					"require_opening_cash": 1,
					"sort_order": 10,
				},
				{
					"slot_name": "Shift Sore",
					"start_time": "14:00:00",
					"end_time": "22:00:00",
					"require_opening_cash": 1,
					"sort_order": 20,
				},
			],
		)
		outlet_doc.save(ignore_permissions=True)

		frappe.set_user(self.cashier_1.name)
		ctx1 = shifts.get_opening_context(self.outlet.name)
		self.assertEqual(len(ctx1["slots"]), 2)
		self.assertEqual(ctx1["slots"][0]["slot_name"], "Shift Pagi")

		# Open Shift Pagi with invalid slot fails cleanly.
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet.name, opening_cash=100000, shift_slot="Slot Tidak Ada")

		s1 = shifts.open_shift(self.outlet.name, opening_cash=100000, shift_slot="Shift Pagi")
		self.assertEqual(s1["shift_slot"], "Shift Pagi")
		self.assertEqual(s1["shift_label"], "Shift Pagi")
		self.assertIsNotNone(s1["schedule_start"])
		self.assertIsNotNone(s1["schedule_end"])

		# Sell Rp 45.000 Tunai + record Rp 15.000 cash drawer expense + Rp 20.000 non-cash expense.
		cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "shl-slot-sale-1",
				"items": [{"product": self.product.name, "qty": 3}],
				"payment_method": self.pm_tunai,
				"tender_amount": 50000,
			},
		)
		exp_cash = shifts.record_shift_expense(
			self.outlet.name,
			{
				"category": self.exp_cat,
				"description": "Beli es batu",
				"amount": 15000,
			},
		)
		self.assertEqual(exp_cash["shift"], s1["name"])
		self.assertEqual(exp_cash["deduct_from_drawer"], 1)

		frappe.set_user(self.outlet_admin.name)
		finance.save_expense(
			self.outlet.name,
			{
				"category": self.exp_cat,
				"shift": s1["name"],
				"expense_date": frappe.utils.today(),
				"description": "Bayar plastik via transfer",
				"amount": 20000,
				"payment_method_name": "Transfer BCA",
				"payment_category": "Transfer",
				"deduct_from_drawer": 1,
			},
		)

		# Blind closing masks expected_cash on open summary, then reveals it on close!
		frappe.set_user(self.cashier_1.name)
		open_summary = shifts.get_shift_summary(self.outlet.name, s1["name"])
		self.assertTrue(open_summary["blind_closing"])
		self.assertIsNone(open_summary["expected_cash"])
		self.assertEqual(open_summary["total_cash_expenses"], 15000.0)
		self.assertEqual(len(open_summary["cash_expenses"]), 1)

		# Expected cash = 100.000 + 45.000 - 15.000 = 130.000 (transfer expense does NOT deduct from drawer).
		closed_1 = shifts.close_shift(self.outlet.name, s1["name"], closing_cash=135000)
		self.assertFalse(closed_1["blind_closing"])
		self.assertEqual(closed_1["total_cash_expenses"], 15000.0)
		self.assertEqual(closed_1["expected_cash"], 130000.0)
		self.assertEqual(closed_1["closing_cash"], 135000.0)
		self.assertEqual(closed_1["cash_difference"], 5000.0)

		# Second shift today receives handover context from Shift Pagi (closing_cash = 135.000).
		frappe.set_user(self.cashier_2.name)
		ctx2 = shifts.get_opening_context(self.outlet.name)
		self.assertIsNotNone(ctx2["handover"])
		self.assertEqual(ctx2["handover"]["shift"], s1["name"])
		self.assertEqual(ctx2["handover"]["closing_cash"], 135000.0)

		s2 = shifts.open_shift(self.outlet.name, opening_cash=130000, shift_slot="Shift Sore")
		self.assertEqual(s2["handover_from"], s1["name"])
		self.assertEqual(s2["handover_expected_cash"], 135000.0)
		self.assertEqual(s2["handover_difference"], -5000.0)

		# Filter list_orders by shift_slot returns only Shift Pagi order.
		pagi_orders = orders.list_orders(self.outlet.name, shift_slot="Shift Pagi")
		self.assertEqual(len(pagi_orders), 1)
		self.assertEqual(pagi_orders[0]["shift_slot"], "Shift Pagi")
		sore_orders = orders.list_orders(self.outlet.name, shift_slot="Shift Sore")
		self.assertEqual(sore_orders, [])

	def test_draft_open_bill_lifecycle_and_shift_close_draft_actions(self):
		frappe.set_user(self.cashier_1.name)
		s1 = shifts.open_shift(self.outlet.name, opening_cash=50000, shift_label="Shift 1")

		# Save draft -> does NOT deduct stock and does NOT enter sales totals.
		d1_res = cashier.save_draft_order(
			self.outlet.name,
			{
				"table_label": "Meja 4",
				"buyer_name": "Pak Budi",
				"items": [{"product": self.product.name, "qty": 2}],
			},
		)
		d1 = d1_res["order"]
		self.assertEqual(d1["status"], "Draft")
		self.assertEqual(d1["table_label"], "Meja 4")
		self.assertEqual(d1["grand_total"], 30000.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.product.name, "current_stock"), 20.0)

		# Update existing draft -> still Draft, stock still untouched.
		d1_upd = cashier.save_draft_order(
			self.outlet.name,
			{
				"table_label": "Meja 4 VIP",
				"buyer_name": "Pak Budi",
				"items": [{"product": self.product.name, "qty": 3}],
			},
			draft_order=d1["name"],
		)["order"]
		self.assertEqual(d1_upd["name"], d1["name"])
		self.assertEqual(d1_upd["grand_total"], 45000.0)
		self.assertEqual(d1_upd["table_label"], "Meja 4 VIP")

		# Pay draft atomically -> status becomes Paid, stock deducted (20 -> 17), idempotent replay works.
		paid = cashier.pay_draft_order(
			self.outlet.name,
			d1["name"],
			{
				"client_request_id": "shl-pay-draft-1",
				"payment_method": self.pm_qris,
			},
		)
		self.assertFalse(paid["idempotent_replay"])
		self.assertEqual(paid["order"]["status"], "Paid")
		self.assertEqual(paid["order"]["grand_total"], 45000.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.product.name, "current_stock"), 17.0)

		replay = cashier.pay_draft_order(
			self.outlet.name,
			d1["name"],
			{"client_request_id": "shl-pay-draft-1", "payment_method": self.pm_qris},
		)
		self.assertTrue(replay["idempotent_replay"])
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.product.name, "current_stock"), 17.0)

		# Create 2 pending drafts -> closing without draft_action MUST block.
		d2 = cashier.save_draft_order(
			self.outlet.name,
			{"table_label": "Meja 7", "items": [{"product": self.product.name, "qty": 1}]},
		)["order"]
		d3 = cashier.save_draft_order(
			self.outlet.name,
			{"table_label": "Meja 8", "items": [{"product": self.product.name, "qty": 1}]},
		)["order"]

		# Delete one draft directly.
		del_res = cashier.delete_draft_order(self.outlet.name, d3["name"])
		self.assertTrue(del_res["deleted"])
		self.assertEqual(len(cashier.list_draft_orders(self.outlet.name)), 1)

		# Summary shows 1 pending draft; close without draft_action raises ValidationError.
		summary = shifts.get_shift_summary(self.outlet.name, s1["name"])
		self.assertEqual(summary["pending_draft_count"], 1)
		with self.assertRaises(frappe.ValidationError):
			shifts.close_shift(self.outlet.name, s1["name"], closing_cash=50000)

		# Close with draft_action="transfer_next_shift" detaches d2 cleanly.
		closed_s1 = shifts.close_shift(
			self.outlet.name,
			s1["name"],
			closing_cash=50000,
			draft_action="transfer_next_shift",
		)
		self.assertEqual(closed_s1["drafts_handled"], {"action": "transfer_next_shift", "count": 1})
		d2_after = frappe.db.get_value(
			"POS 2 Order", d2["name"], ["status", "shift", "transferred_from_shift"], as_dict=True
		)
		self.assertEqual(d2_after.status, "Draft")
		self.assertFalse(d2_after.shift)
		self.assertEqual(d2_after.transferred_from_shift, s1["name"])

		# Next shift auto-adopts the transferred draft!
		s2 = shifts.open_shift(self.outlet.name, opening_cash=50000, shift_label="Shift 2")
		self.assertEqual(s2["adopted_drafts"], 1)
		self.assertEqual(frappe.db.get_value("POS 2 Order", d2["name"], "shift"), s2["name"])

		# Close s2 with draft_action="cancel_all" removes the remaining draft without inflating total_voids.
		closed_s2 = shifts.close_shift(
			self.outlet.name,
			s2["name"],
			closing_cash=50000,
			draft_action="cancel_all",
		)
		self.assertEqual(closed_s2["drafts_handled"], {"action": "cancel_all", "count": 1})
		self.assertEqual(closed_s2["total_voids"], 0.0)
		self.assertFalse(frappe.db.exists("POS 2 Order", d2["name"]))
