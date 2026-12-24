import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestRefundCodesApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("RFC-A", "Refund Code Outlet A", is_active=1)
		self.outlet_b = make_outlet("RFC-B", "Refund Code Outlet B", is_active=1)

		self.cashier_a = make_user("pos2-rfc-cashier-a@example.com")
		self.manager_a = make_user("pos2-rfc-manager-a@example.com")
		self.manager_b = make_user("pos2-rfc-manager-b@example.com")
		self.admin = make_user("pos2-rfc-admin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.admin.name, ROLE_ADMIN, [], all_outlets=1)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_cashier_cannot_access_refund_code_management_endpoints(self):
		from ropi_pos_2.api import refund_codes

		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			refund_codes.get_refund_code_overview(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			refund_codes.update_refund_code_settings(self.outlet_a.name, require_cashier_refund_code=1)
		with self.assertRaises(frappe.PermissionError):
			refund_codes.create_refund_code(self.outlet_a.name, refund_code="ABCD12")
		with self.assertRaises(frappe.PermissionError):
			refund_codes.rotate_refund_code_now(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			refund_codes.delete_refund_code(self.outlet_a.name, "NONEXISTENT")

	def test_manual_and_auto_generate_crud_and_outlet_isolation(self):
		from ropi_pos_2.api import refund_codes

		frappe.set_user(self.manager_a.name)
		created = refund_codes.create_refund_code(
			self.outlet_a.name,
			refund_code="rf-1001",
			description="Kode darurat",
			max_uses=2,
		)
		self.assertEqual(created["refund_code"], "RF-1001")
		self.assertEqual(created["max_uses"], 2)
		self.assertEqual(created["effective_status"], "Active")
		self.assertEqual(created["is_auto_generated"], 0)

		with self.assertRaises(frappe.ValidationError):
			refund_codes.create_refund_code(self.outlet_a.name, refund_code="RF-1001")

		auto_manual = refund_codes.create_refund_code(
			self.outlet_a.name,
			auto_generate=1,
			description="Acak",
			max_uses=1,
		)
		self.assertEqual(len(auto_manual["refund_code"]), 6)
		self.assertEqual(auto_manual["effective_status"], "Active")
		# Creating a new code automatically expires the previous active code.
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", created["name"], "is_active"), 0)

		toggled_on = refund_codes.toggle_refund_code(self.outlet_a.name, created["name"], 1)
		self.assertEqual(toggled_on["is_active"], 1)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", auto_manual["name"], "is_active"), 0)

		toggled = refund_codes.toggle_refund_code(self.outlet_a.name, created["name"], 0)
		self.assertEqual(toggled["is_active"], 0)
		self.assertEqual(toggled["effective_status"], "Inactive")

		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			refund_codes.toggle_refund_code(self.outlet_b.name, created["name"], 0)
		with self.assertRaises(frappe.PermissionError):
			refund_codes.delete_refund_code(self.outlet_b.name, created["name"])

		frappe.set_user(self.manager_a.name)
		deleted = refund_codes.delete_refund_code(self.outlet_a.name, created["name"])
		self.assertEqual(deleted["deleted"], created["name"])
		self.assertFalse(frappe.db.exists("POS 2 Refund Code", created["name"]))

	def test_daily_auto_rotation_creates_once_and_deactivates_stale(self):
		from ropi_pos_2.api import refund_codes

		frappe.set_user("Administrator")
		stale = frappe.get_doc(
			{
				"doctype": "POS 2 Refund Code",
				"outlet": self.outlet_a.name,
				"refund_code": "OLD999",
				"description": "Kemarin",
				"is_auto_generated": 1,
				"rotation_date": add_days(today(), -1),
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		res = refund_codes.update_refund_code_settings(
			self.outlet_a.name,
			require_cashier_refund_code=1,
			refund_code_auto_mode="Daily",
			refund_code_length=6,
		)
		self.assertEqual(res["settings"]["require_cashier_refund_code"], 1)
		self.assertEqual(res["settings"]["refund_code_auto_mode"], "Daily")
		self.assertIsNotNone(res["active_auto_code"])
		self.assertEqual(str(res["active_auto_code"]["rotation_date"]), str(today()))
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", stale.name, "is_active"), 0)

		overview_1 = refund_codes.get_refund_code_overview(self.outlet_a.name)
		overview_2 = refund_codes.get_refund_code_overview(self.outlet_a.name)
		active_autos_1 = [c for c in overview_1["codes"] if c["is_auto_generated"] and c["is_active"]]
		active_autos_2 = [c for c in overview_2["codes"] if c["is_auto_generated"] and c["is_active"]]
		self.assertEqual(len(active_autos_1), 1)
		self.assertEqual(active_autos_1[0]["name"], active_autos_2[0]["name"])

	def test_per_shift_rotation_on_open_shift(self):
		from ropi_pos_2.api import refund_codes, shifts

		frappe.set_user(self.manager_a.name)
		refund_codes.update_refund_code_settings(
			self.outlet_a.name,
			require_cashier_refund_code=1,
			refund_code_auto_mode="Per Shift",
			refund_code_length=6,
		)
		first_auto = refund_codes.rotate_refund_code_now(self.outlet_a.name)
		self.assertEqual(first_auto["is_active"], 1)

		frappe.set_user(self.cashier_a.name)
		opened = shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Shift Pagi")
		self.assertEqual(opened["status"], "Open")

		frappe.set_user(self.manager_a.name)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", first_auto["name"], "is_active"), 0)
		overview = refund_codes.get_refund_code_overview(self.outlet_a.name)
		active_autos = [c for c in overview["codes"] if c["is_auto_generated"] and c["is_active"]]
		self.assertEqual(len(active_autos), 1)
		self.assertEqual(active_autos[0]["shift"], opened["name"])

	def test_rotate_now_and_length_bounds(self):
		from ropi_pos_2.api import refund_codes

		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.ValidationError):
			refund_codes.update_refund_code_settings(self.outlet_a.name, refund_code_length=3)
		with self.assertRaises(frappe.ValidationError):
			refund_codes.update_refund_code_settings(self.outlet_a.name, refund_code_length=11)
		with self.assertRaises(frappe.ValidationError):
			refund_codes.update_refund_code_settings(self.outlet_a.name, refund_code_auto_mode="Weekly")

		refund_codes.update_refund_code_settings(
			self.outlet_a.name,
			refund_code_auto_mode="Off",
			refund_code_length=8,
		)
		first = refund_codes.rotate_refund_code_now(self.outlet_a.name)
		second = refund_codes.rotate_refund_code_now(self.outlet_a.name)
		self.assertEqual(len(first["refund_code"]), 8)
		self.assertEqual(len(second["refund_code"]), 8)
		self.assertNotEqual(first["name"], second["name"])
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", first["name"], "is_active"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", second["name"], "is_active"), 1)
		for ch in second["refund_code"]:
			self.assertNotIn(ch, "0O1I")

	def test_rotate_now_expires_previous_code_for_cashier_and_overview_supports_date_filter(self):
		from ropi_pos_2.api import refund_codes

		frappe.set_user(self.manager_b.name)
		code_b = refund_codes.rotate_refund_code_now(self.outlet_b.name)

		frappe.set_user(self.manager_a.name)
		manual_a = refund_codes.create_refund_code(
			self.outlet_a.name,
			refund_code="OLDMANUAL",
			description="Manual lama",
		)
		rotated_a = refund_codes.rotate_refund_code_now(self.outlet_a.name)

		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", manual_a["name"], "is_active"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", rotated_a["name"], "is_active"), 1)
		self.assertEqual(frappe.db.get_value("POS 2 Refund Code", code_b["name"], "is_active"), 1)

		with self.assertRaises(frappe.ValidationError):
			refund_codes.validate_and_consume_refund_code(
				self.outlet_a.name,
				manual_a["refund_code"],
				order_name="ORD-TEST-1",
				actor=self.cashier_a.name,
			)
		consumed = refund_codes.validate_and_consume_refund_code(
			self.outlet_a.name,
			rotated_a["refund_code"],
			order_name="ORD-TEST-2",
			actor=self.cashier_a.name,
		)
		self.assertEqual(consumed, rotated_a["refund_code"])

		# Backdate manual_a creation so date_from=today excludes it while keeping rotated_a.
		yesterday_ts = f"{add_days(today(), -1)} 10:00:00"
		frappe.db.sql(
			"UPDATE `tabPOS 2 Refund Code` SET creation = %s WHERE name = %s",
			(yesterday_ts, manual_a["name"]),
		)

		overview_today = refund_codes.get_refund_code_overview(
			self.outlet_a.name,
			date_from=str(today()),
			date_to=str(today()),
		)
		self.assertIsNotNone(overview_today.get("active_code"))
		self.assertEqual(overview_today["active_code"]["name"], rotated_a["name"])
		today_names = [row["name"] for row in overview_today["codes"]]
		self.assertIn(rotated_a["name"], today_names)
		self.assertNotIn(manual_a["name"], today_names)

		overview_past = refund_codes.get_refund_code_overview(
			self.outlet_a.name,
			date_from=str(add_days(today(), -2)),
			date_to=str(add_days(today(), -1)),
		)
		# active_code still reports the current active code independent of the history period filter.
		self.assertEqual(overview_past["active_code"]["name"], rotated_a["name"])
		past_names = [row["name"] for row in overview_past["codes"]]
		self.assertIn(manual_a["name"], past_names)
		self.assertNotIn(rotated_a["name"], past_names)
