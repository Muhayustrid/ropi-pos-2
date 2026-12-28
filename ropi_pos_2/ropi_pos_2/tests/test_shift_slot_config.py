import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.api import admin, shifts
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_OUTLET_ADMIN
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestConfigurableShiftSlots(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("SHC-A", "Outlet Shift A")
		self.outlet_b = make_outlet("SHC-B", "Outlet Shift B")

		self.cashier_a = make_user("pos2-shc-cashier@example.com")
		self.outlet_admin_a = make_user("pos2-shc-oadmin@example.com")
		self.global_admin = make_user("pos2-shc-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.outlet_admin_a.name, ROLE_OUTLET_ADMIN, [self.outlet_a.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		settings = frappe.get_single("POS 2 Settings")
		settings.set("shift_slots", [])
		settings.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_global_shift_slots_crud_validation_and_inheritance(self):
		frappe.set_user(self.global_admin.name)

		# Validation rejects duplicate names, half-filled time pairs, invalid time, and negative sort order.
		with self.assertRaises(frappe.ValidationError):
			admin.update_site_settings(
				{
					"shift_slots": [
						{"slot_name": "Shift 1", "start_time": "07:00", "end_time": "15:00"},
						{"slot_name": "shift 1", "start_time": "15:00", "end_time": "22:00"},
					]
				}
			)
		with self.assertRaises(frappe.ValidationError):
			admin.update_site_settings(
				{"shift_slots": [{"slot_name": "Pagi", "start_time": "07:00", "end_time": ""}]}
			)
		with self.assertRaises(frappe.ValidationError):
			admin.update_site_settings(
				{"shift_slots": [{"slot_name": "Pagi", "start_time": "25:00", "end_time": "15:00"}]}
			)
		with self.assertRaises(frappe.ValidationError):
			admin.update_site_settings(
				{"shift_slots": [{"slot_name": "Pagi", "sort_order": -5}]}
			)

		# Save valid global shift slots including overnight shift and optional cash slot.
		saved = admin.update_site_settings(
			{
				"shift_slots": [
					{
						"slot_name": "Shift Malam",
						"start_time": "22:00",
						"end_time": "06:00",
						"require_opening_cash": 0,
						"sort_order": 30,
					},
					{
						"slot_name": "Shift 1",
						"start_time": "07:00",
						"end_time": "15:00",
						"require_opening_cash": 1,
						"sort_order": 10,
					},
				]
			}
		)
		self.assertEqual([s["slot_name"] for s in saved["shift_slots"]], ["Shift 1", "Shift Malam"])
		self.assertEqual(saved["shift_slots"][0]["start_time"], "07:00")
		self.assertEqual(saved["shift_slots"][0]["require_opening_cash"], 1)
		self.assertEqual(saved["shift_slots"][1]["require_opening_cash"], 0)

		# Outlet without enable_shift_slots automatically inherits global default slots.
		frappe.set_user(self.cashier_a.name)
		ctx = shifts.get_opening_context(self.outlet_a.name)
		self.assertEqual(ctx["slot_source"], "global")
		self.assertEqual([s["slot_name"] for s in ctx["slots"]], ["Shift 1", "Shift Malam"])

		# Unregistered slot name is rejected; valid slot forces shift_label == slot_name.
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_slot="Shift Palsu")

		# Slot with require_opening_cash=1 rejects blank string, accepts explicit 0.
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet_a.name, opening_cash="", shift_slot="Shift 1")

		opened = shifts.open_shift(
			self.outlet_a.name,
			opening_cash=0,
			shift_slot="Shift 1",
			shift_label="Teks Bebas Diabaikan",
		)
		self.assertEqual(opened["shift_slot"], "Shift 1")
		self.assertEqual(opened["shift_label"], "Shift 1")
		self.assertEqual(opened["opening_cash"], 0)

		shifts.close_shift(self.outlet_a.name, opened["name"], closing_cash=0)

		# Slot with require_opening_cash=0 accepts blank opening_cash as 0.
		opened_night = shifts.open_shift(self.outlet_a.name, opening_cash="", shift_slot="Shift Malam")
		self.assertEqual(opened_night["shift_slot"], "Shift Malam")
		self.assertEqual(opened_night["opening_cash"], 0)

	def test_outlet_override_slots_and_fallback_to_global_and_empty(self):
		frappe.set_user(self.global_admin.name)
		admin.update_site_settings(
			{
				"shift_slots": [
					{"slot_name": "Global Pagi", "start_time": "06:00", "end_time": "14:00", "sort_order": 10},
				]
			}
		)

		# Outlet Admin can inspect global_shift_slots and save custom override slots for their outlet.
		frappe.set_user(self.outlet_admin_a.name)
		outlet_info = admin.get_outlet(self.outlet_a.name)
		self.assertEqual([s["slot_name"] for s in outlet_info["global_shift_slots"]], ["Global Pagi"])
		self.assertEqual(outlet_info["shift_slots"], [])

		updated = admin.update_outlet(
			self.outlet_a.name,
			{
				"enable_shift_slots": 1,
				"shift_slots": [
					{"slot_name": "Mall Sesi 1", "start_time": "10:00", "end_time": "16:00", "sort_order": 10},
					{"slot_name": "Mall Sesi 2", "start_time": "16:00", "end_time": "22:00", "sort_order": 20},
				],
			},
		)
		self.assertEqual([s["slot_name"] for s in updated["shift_slots"]], ["Mall Sesi 1", "Mall Sesi 2"])

		listed = admin.list_outlets()
		row_a = next(row for row in listed if row["name"] == self.outlet_a.name)
		self.assertEqual([s["slot_name"] for s in row_a["shift_slots"]], ["Mall Sesi 1", "Mall Sesi 2"])

		# Cashier at outlet A sees outlet override slots; outlet B still inherits global slots.
		frappe.set_user(self.cashier_a.name)
		ctx_a = shifts.get_opening_context(self.outlet_a.name)
		self.assertEqual(ctx_a["slot_source"], "outlet")
		self.assertEqual([s["slot_name"] for s in ctx_a["slots"]], ["Mall Sesi 1", "Mall Sesi 2"])

		frappe.set_user(self.global_admin.name)
		ctx_b = shifts.get_opening_context(self.outlet_b.name)
		self.assertEqual(ctx_b["slot_source"], "global")
		self.assertEqual([s["slot_name"] for s in ctx_b["slots"]], ["Global Pagi"])

		# Disabling custom override on outlet A falls back to global default immediately.
		admin.update_outlet(self.outlet_a.name, {"enable_shift_slots": 0})
		ctx_a_reverted = shifts.get_opening_context(self.outlet_a.name)
		self.assertEqual(ctx_a_reverted["slot_source"], "global")
		self.assertEqual([s["slot_name"] for s in ctx_a_reverted["slots"]], ["Global Pagi"])

		# Clearing global slots too yields slot_source="none" and permits free-form shift label.
		admin.update_site_settings({"shift_slots": []})
		ctx_none = shifts.get_opening_context(self.outlet_a.name)
		self.assertEqual(ctx_none["slot_source"], "none")
		self.assertEqual(ctx_none["slots"], [])
		free_shift = shifts.open_shift(self.outlet_a.name, opening_cash=50000, shift_label="Khusus Event")
		self.assertEqual(free_shift["shift_label"], "Khusus Event")
		self.assertEqual(free_shift["shift_slot"], "")

		# Opening a shift without configured slots or explicit label auto-assigns a readable sequence label.
		shifts.close_shift(self.outlet_a.name, free_shift["name"], closing_cash=50000)
		auto_shift = shifts.open_shift(self.outlet_a.name, opening_cash=50000)
		self.assertRegex(auto_shift["shift_label"], r"^Shift \d+$")
		self.assertNotEqual(auto_shift["shift_label"], auto_shift["name"])
		self.assertEqual(auto_shift["shift_slot"], "")
