import inspect

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, now_datetime, today

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_order, make_shift


class TestShiftsApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("SHF-A", "Shift Outlet A", receipt_paper_width="80mm")
		self.outlet_b = make_outlet("SHF-B", "Shift Outlet B", receipt_paper_width="58mm")

		self.cashier_a1 = make_user("pos2-shf-cashier-a1@example.com")
		self.cashier_a2 = make_user("pos2-shf-cashier-a2@example.com")
		self.manager_a = make_user("pos2-shf-manager-a@example.com")
		self.manager_b = make_user("pos2-shf-manager-b@example.com")
		self.global_admin = make_user("pos2-shf-gadmin@example.com")

		make_user_access(self.cashier_a1.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.cashier_a2.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		# Set display names after make_user_access() so User role-sync save does not reset full_name.
		for user_doc, display_name in (
			(self.cashier_a1, "Kasir Satu"),
			(self.cashier_a2, "Kasir Dua"),
			(self.manager_a, "Manajer A"),
			(self.manager_b, "Manajer B"),
			(self.global_admin, "Admin Global"),
		):
			frappe.db.set_value(
				"User",
				user_doc.name,
				{"first_name": display_name, "full_name": display_name},
			)

		self.pm_tunai_a = self._make_payment_method(self.outlet_a.name, "Tunai", "Tunai", is_default=1)
		self.pm_qris_a = self._make_payment_method(self.outlet_a.name, "QRIS", "QRIS")
		self.pm_transfer_a = self._make_payment_method(self.outlet_a.name, "Transfer BCA", "Transfer")

		# Isolate from any site-level global shift slots so free-label shift tests stay deterministic.
		settings = frappe.get_single("POS 2 Settings")
		if settings.get("shift_slots"):
			settings.set("shift_slots", [])
			settings.save(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def _make_payment_method(self, outlet: str, name: str, category: str, **overrides):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": outlet,
				"method_name": name,
				"payment_category": category,
				**overrides,
			}
		).insert(ignore_permissions=True)

	def test_whitelist_hardening_all_endpoints(self):
		from ropi_pos_2.api import shifts

		expected = {
			shifts.get_active_shift: ({"GET", "POST", "QUERY"}, dict | None),
			shifts.open_shift: ({"POST"}, dict),
			shifts.get_shift_summary: ({"GET", "POST", "QUERY"}, dict),
			shifts.close_shift: ({"POST"}, dict),
			shifts.force_close_shift: ({"POST"}, dict),
			shifts.list_shifts: ({"GET", "POST", "QUERY"}, list),
			shifts.get_shift_detail: ({"GET", "POST", "QUERY"}, dict),
		}
		self.assertEqual(len(expected), 7)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertEqual(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_common_coercion_promotion_aliases_and_api_context(self):
		from ropi_pos_2.api import catalog, common

		self.assertIs(catalog._parse_float, common.parse_float)
		self.assertIs(catalog._parse_optional_int, common.parse_optional_int)
		self.assertIs(catalog._parse_flag, common.parse_flag)

		self.assertEqual(common.parse_float("15000.5", "Nominal"), 15000.5)
		self.assertEqual(common.parse_optional_int(None, "Limit"), 0)
		self.assertEqual(common.parse_optional_int("  ", "Limit", default=50), 50)
		self.assertEqual(common.parse_flag("true", "Flag"), 1)
		self.assertEqual(common.parse_flag(0, "Flag"), 0)

		for bad in (True, None, "", "abc", float("nan"), float("inf"), 10**400, "1e400"):
			with self.assertRaises(frappe.ValidationError):
				common.parse_float(bad, "Nominal")
		for bad_int in (True, 1.5, "2x"):
			with self.assertRaises(frappe.ValidationError):
				common.parse_optional_int(bad_int, "Limit")

		frappe.flags.pop("in_pos2_api", None)
		with common.pos2_api_context():
			self.assertTrue(frappe.flags.get("in_pos2_api"))
		self.assertNotIn("in_pos2_api", frappe.flags)

		frappe.flags.in_pos2_api = False
		with self.assertRaises(RuntimeError):
			with common.pos2_api_context():
				self.assertTrue(frappe.flags.get("in_pos2_api"))
				raise RuntimeError("boom")
		self.assertIs(frappe.flags.in_pos2_api, False)
		frappe.flags.pop("in_pos2_api", None)

	def test_controller_hardenings_order_and_shift(self):
		# Order datetime defaults when omitted.
		order = make_order(self.outlet_a.name, self.cashier_a1.name, order_no="SHF-CTRL-1")
		self.assertIsNotNone(order.order_datetime)

		# Self-return must be rejected.
		order.status = "Returned"
		order.is_return = 1
		order.return_against = order.name
		order.return_reason = "Self return"
		with self.assertRaises(frappe.ValidationError):
			order.save(ignore_permissions=True)
		order.reload()

		# is_return=1 with non-Returned status must be rejected.
		with self.assertRaises(frappe.ValidationError):
			make_order(
				self.outlet_a.name,
				self.cashier_a1.name,
				status="Paid",
				is_return=1,
				return_against=order.name,
				return_reason="Status mismatch",
			)
		with self.assertRaises(frappe.ValidationError):
			make_order(
				self.outlet_a.name,
				self.cashier_a1.name,
				status="Voided",
				void_reason="Voided return",
				is_return=1,
				return_against=order.name,
				return_reason="Status mismatch",
			)

		# is_return=0 with status="Returned" must be rejected.
		with self.assertRaises(frappe.ValidationError):
			make_order(
				self.outlet_a.name,
				self.cashier_a1.name,
				status="Returned",
				is_return=0,
			)

		# Shift closed defaults closed_by and closed_at.
		shift = make_shift(self.outlet_a.name, self.cashier_a1.name)
		frappe.set_user(self.cashier_a1.name)
		from ropi_pos_2.api.common import pos2_api_context

		with pos2_api_context():
			shift.status = "Closed"
			shift.closed_by = None
			shift.closed_at = None
			shift.save()
		shift.reload()
		self.assertEqual(shift.closed_by, self.cashier_a1.name)
		self.assertIsNotNone(shift.closed_at)

		# Defaulting closed_by also enforces force-close notes when saved by another user.
		shift2 = make_shift(self.outlet_a.name, self.cashier_a1.name)
		frappe.set_user(self.manager_a.name)
		shift2.status = "Closed"
		shift2.closed_by = None
		shift2.closing_notes = ""
		with self.assertRaises(frappe.ValidationError):
			shift2.save(ignore_permissions=True)

	def test_open_shift_and_get_active_shift(self):
		from ropi_pos_2.api import shifts

		frappe.set_user(self.cashier_a1.name)
		self.assertIsNone(shifts.get_active_shift("  shf-a  "))

		# Direct write outside pos2_api_context must still be blocked for Cashier.
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Shift",
					"outlet": self.outlet_a.name,
					"cashier": self.cashier_a1.name,
					"opening_cash": 50000,
				}
			).insert()

		# Validation rejects negative and malformed opening_cash.
		for bad_cash in (-1, "-500", "abc", True, float("nan"), float("inf")):
			with self.assertRaises(frappe.ValidationError, msg=f"opening_cash={bad_cash!r}"):
				shifts.open_shift(self.outlet_a.name, opening_cash=bad_cash)
		with self.assertRaises((frappe.ValidationError, frappe.FrappeTypeError)):
			shifts.open_shift(self.outlet_a.name, opening_cash=None)

		# Cross-outlet access denied.
		with self.assertRaises(frappe.PermissionError):
			shifts.open_shift(self.outlet_b.name, opening_cash=100000)

		opened = shifts.open_shift("  shf-a ", opening_cash="100000", shift_label="  Pagi  ")
		self.assertEqual(opened["outlet"], self.outlet_a.name)
		self.assertEqual(opened["cashier"], self.cashier_a1.name)
		self.assertEqual(opened["shift_label"], "Pagi")
		self.assertEqual(opened["status"], "Open")
		self.assertEqual(opened["opening_cash"], 100000)
		self.assertEqual(opened["cashier_name"], "Kasir Satu")

		active = shifts.get_active_shift(self.outlet_a.name)
		self.assertIsNotNone(active)
		self.assertEqual(active["name"], opened["name"])

		# Duplicate Open shift for same outlet & cashier is rejected.
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet_a.name, opening_cash=50000, shift_label="Kedua")

		# Single-drawer (ADR-0003): second cashier cannot open a concurrent shift at the same outlet.
		frappe.set_user(self.cashier_a2.name)
		self.assertIsNone(shifts.get_active_shift(self.outlet_a.name))
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet_a.name, opening_cash=75000, shift_label="Siang")

		# Once Cashier 1 closes their shift, Cashier 2 can open the next shift cleanly.
		frappe.set_user(self.cashier_a1.name)
		shifts.close_shift(self.outlet_a.name, opened["name"], closing_cash=100000)
		frappe.set_user(self.cashier_a2.name)
		opened_2 = shifts.open_shift(self.outlet_a.name, opening_cash=75000, shift_label="Siang")
		self.assertNotEqual(opened_2["name"], opened["name"])

	def test_get_shift_summary_metrics_spec_6_3(self):
		from ropi_pos_2.api import shifts

		frappe.set_user(self.cashier_a1.name)
		with self.assertRaises(frappe.ValidationError):
			shifts.get_shift_summary(self.outlet_a.name)

		shift = shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Pagi")

		# Paid Tunai order with discount.
		order_tunai = make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			subtotal=50000,
			discount_amount=5000,
			grand_total=45000,
			total_hpp=20000,
			gross_profit=25000,
			payment_method=self.pm_tunai_a.name,
			payment_method_name=self.pm_tunai_a.method_name,
			payment_category="Tunai",
		)
		# Paid QRIS order with tax/service raising grand_total above subtotal.
		order_qris = make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			subtotal=30000,
			discount_amount=0,
			tax_amount=3000,
			grand_total=33000,
			total_hpp=12000,
			gross_profit=18000,
			payment_method=self.pm_qris_a.name,
			payment_method_name=self.pm_qris_a.method_name,
			payment_category="QRIS",
		)
		# Voided Tunai order must only affect total_voids.
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			status="Voided",
			void_reason="Salah ketik",
			subtotal=20000,
			discount_amount=2000,
			grand_total=18000,
			payment_method=self.pm_tunai_a.name,
			payment_method_name=self.pm_tunai_a.method_name,
			payment_category="Tunai",
		)
		# Voided Transfer order should not create an empty payment bucket.
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			status="Voided",
			void_reason="Batal bayar",
			subtotal=15000,
			grand_total=15000,
			payment_method=self.pm_transfer_a.name,
			payment_method_name=self.pm_transfer_a.method_name,
			payment_category="Transfer",
		)
		# Returned Tunai & QRIS orders (negative grand_total).
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			status="Returned",
			is_return=1,
			return_against=order_tunai.name,
			return_reason="Roti penyok",
			subtotal=-10000,
			grand_total=-10000,
			payment_method=self.pm_tunai_a.name,
			payment_method_name=self.pm_tunai_a.method_name,
			payment_category="Tunai",
		)
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			status="Returned",
			is_return=1,
			return_against=order_qris.name,
			return_reason="Salah varian",
			subtotal=-5000,
			tax_amount=-500,
			grand_total=-5500,
			payment_method=self.pm_qris_a.name,
			payment_method_name=self.pm_qris_a.method_name,
			payment_category="QRIS",
		)

		summary = shifts.get_shift_summary(" shf-a ")
		self.assertEqual(summary["total_orders"], 2)
		self.assertEqual(summary["total_gross_sales"], 80000)
		self.assertEqual(summary["total_discounts"], 5000)
		self.assertEqual(summary["total_voids"], 33000)
		self.assertEqual(summary["total_returns"], 15500)
		self.assertEqual(summary["total_net_sales"], 62500)
		self.assertEqual(summary["expected_cash"], 135000)

		payments_by_cat = {row["payment_category"]: row for row in summary["payments"]}
		self.assertEqual(set(payments_by_cat.keys()), {"Tunai", "QRIS"})
		self.assertEqual(payments_by_cat["Tunai"]["order_count"], 1)
		self.assertEqual(payments_by_cat["Tunai"]["total_amount"], 35000)
		self.assertEqual(payments_by_cat["QRIS"]["order_count"], 1)
		self.assertEqual(payments_by_cat["QRIS"]["total_amount"], 27500)

		# Safe outlet info included, HQ secrets strictly absent.
		outlet_info = summary["outlet_info"]
		self.assertEqual(outlet_info["name"], self.outlet_a.name)
		self.assertEqual(outlet_info["receipt_paper_width"], "80mm")
		self.assertNotIn("hq_api_key", outlet_info)
		self.assertNotIn("hq_api_secret", outlet_info)
		self.assertNotIn("total_hpp", summary)
		self.assertNotIn("gross_profit", summary)

		# Another cashier cannot read Cashier A1's shift summary.
		frappe.set_user(self.cashier_a2.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.get_shift_summary(self.outlet_a.name, shift=shift["name"])

		# Foreign outlet denied even for Manager B.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.get_shift_summary(self.outlet_b.name, shift=shift["name"])

		# Return-only payment method bucket creates negative total with order_count=0.
		pm_ewallet = self._make_payment_method(self.outlet_a.name, "GoPay", "E-Wallet")
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			status="Returned",
			is_return=1,
			return_against=order_tunai.name,
			return_reason="Refund beda metode",
			subtotal=-4000,
			grand_total=-4000,
			payment_method=pm_ewallet.name,
			payment_method_name=pm_ewallet.method_name,
			payment_category="E-Wallet",
		)
		frappe.set_user(self.manager_a.name)
		summary_mgr = shifts.get_shift_summary(self.outlet_a.name, shift=shift["name"])
		by_cat = {row["payment_category"]: row for row in summary_mgr["payments"]}
		self.assertEqual(by_cat["E-Wallet"]["order_count"], 0)
		self.assertEqual(by_cat["E-Wallet"]["total_amount"], -4000)
		self.assertEqual(summary_mgr["total_returns"], 19500)
		self.assertEqual(summary_mgr["total_net_sales"], 58500)
		self.assertEqual(summary_mgr["expected_cash"], 135000)

	def test_close_shift_and_force_close_shift(self):
		from ropi_pos_2.api import shifts

		frappe.set_user(self.cashier_a1.name)
		shift = shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Pagi")
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			subtotal=40000,
			grand_total=40000,
			payment_method=self.pm_tunai_a.name,
			payment_method_name=self.pm_tunai_a.method_name,
			payment_category="Tunai",
		)
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=shift["name"],
			subtotal=25000,
			grand_total=25000,
			payment_method=self.pm_qris_a.name,
			payment_method_name=self.pm_qris_a.method_name,
			payment_category="QRIS",
		)

		# Negative and boolean closing_cash rejected.
		for bad_cash in (-1000, True):
			with self.assertRaises(frappe.ValidationError, msg=f"closing_cash={bad_cash!r}"):
				shifts.close_shift(self.outlet_a.name, shift["name"], closing_cash=bad_cash)

		# Cashier cannot force_close_shift.
		with self.assertRaises(frappe.PermissionError):
			shifts.force_close_shift(self.outlet_a.name, shift["name"], closing_cash=140000, closing_notes="Alasan")

		# Cashier A2 cannot close Cashier A1's shift.
		frappe.set_user(self.cashier_a2.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.close_shift(self.outlet_a.name, shift["name"], closing_cash=140000)

		# Manager A cannot use close_shift on Cashier A1's shift (must use force_close_shift).
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.close_shift(self.outlet_a.name, shift["name"], closing_cash=140000)

		# Cross-outlet close denied.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.force_close_shift(self.outlet_b.name, shift["name"], closing_cash=140000, closing_notes="Cross")

		# Cashier A1 closes own shift with shortage (-5000).
		frappe.set_user(self.cashier_a1.name)
		closed = shifts.close_shift(
			self.outlet_a.name,
			shift["name"],
			closing_cash="135000",
			closing_notes="Kurang uang receh",
		)
		self.assertEqual(closed["status"], "Closed")
		self.assertEqual(closed["closed_by"], self.cashier_a1.name)
		self.assertEqual(closed["expected_cash"], 140000)
		self.assertEqual(closed["closing_cash"], 135000)
		self.assertEqual(closed["cash_difference"], -5000)
		self.assertEqual(closed["closing_notes"], "Kurang uang receh")
		self.assertEqual(len(closed["payments"]), 2)

		persisted = frappe.get_doc("POS 2 Shift", shift["name"])
		self.assertEqual(persisted.status, "Closed")
		self.assertEqual(len(persisted.payments), 2)
		self.assertEqual(persisted.cash_difference, -5000)
		self.assertIsNotNone(persisted.closed_at)

		# Double close rejected.
		with self.assertRaises(frappe.ValidationError):
			shifts.close_shift(self.outlet_a.name, shift["name"], closing_cash=135000)

		# Force-close flow for Manager A.
		shift2 = shifts.open_shift(self.outlet_a.name, opening_cash=50000, shift_label="Sore")
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.ValidationError):
			shifts.force_close_shift(self.outlet_a.name, shift2["name"], closing_cash=50000, closing_notes="   ")

		forced = shifts.force_close_shift(
			self.outlet_a.name,
			shift2["name"],
			closing_cash=52000,
			closing_notes="Kasir lupa tutup shift",
		)
		self.assertEqual(forced["status"], "Closed")
		self.assertEqual(forced["closed_by"], self.manager_a.name)
		self.assertEqual(forced["closed_by_name"], "Manajer A")
		self.assertEqual(forced["cash_difference"], 2000)
		self.assertEqual(forced["closing_notes"], "Kasir lupa tutup shift")

		# Already-closed shift rejected on force_close_shift.
		with self.assertRaises(frappe.ValidationError):
			shifts.force_close_shift(
				self.outlet_a.name,
				shift2["name"],
				closing_cash=52000,
				closing_notes="Tutup ulang",
			)

	def test_list_shifts_and_get_shift_detail_permissions_and_hpp_masking(self):
		from ropi_pos_2.api import shifts

		yesterday = add_days(today(), -1)
		s1 = make_shift(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift_label="Kemarin",
			status="Closed",
			opened_at=f"{yesterday} 08:00:00",
			closed_at=f"{yesterday} 16:00:00",
			closed_by=self.cashier_a1.name,
			opening_cash=100000,
			expected_cash=120000,
			closing_cash=120000,
			total_orders=1,
			total_gross_sales=20000,
			total_net_sales=20000,
			payments=[
				{
					"payment_method": self.pm_tunai_a.name,
					"payment_method_name": "Tunai",
					"payment_category": "Tunai",
					"order_count": 1,
					"total_amount": 20000,
				}
			],
		)
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=s1.name,
			order_no="SHF-DET-1",
			subtotal=20000,
			grand_total=20000,
			total_hpp=8000,
			gross_profit=12000,
			payment_method=self.pm_tunai_a.name,
			payment_method_name="Tunai",
			payment_category="Tunai",
		)
		s2 = make_shift(
			self.outlet_a.name,
			self.cashier_a2.name,
			shift_label="Hari Ini",
			status="Open",
			opened_at=now_datetime(),
			opening_cash=80000,
		)
		make_order(
			self.outlet_a.name,
			self.cashier_a2.name,
			shift=s2.name,
			order_no="SHF-DET-2",
			subtotal=30000,
			grand_total=30000,
			total_hpp=11000,
			gross_profit=19000,
			payment_method=self.pm_qris_a.name,
			payment_method_name="QRIS",
			payment_category="QRIS",
		)
		s_other = make_shift(self.outlet_b.name, self.manager_b.name, shift_label="Outlet B")

		# Cashier denied list_shifts.
		frappe.set_user(self.cashier_a1.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.list_shifts(self.outlet_a.name)

		# Cashier can view own Closed shift detail without HPP/gross_profit.
		detail_own = shifts.get_shift_detail(self.outlet_a.name, s1.name)
		self.assertEqual(detail_own["name"], s1.name)
		self.assertEqual(len(detail_own["payments"]), 1)
		self.assertEqual(len(detail_own["orders"]), 1)
		self.assertNotIn("total_hpp", detail_own)
		self.assertNotIn("gross_profit", detail_own)
		self.assertNotIn("total_hpp", detail_own["orders"][0])
		self.assertNotIn("gross_profit", detail_own["orders"][0])

		# Cashier denied foreign cashier's shift detail and foreign outlet shift.
		with self.assertRaises(frappe.PermissionError):
			shifts.get_shift_detail(self.outlet_a.name, s2.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.get_shift_detail(self.outlet_b.name, s_other.name)

		# Manager filters list_shifts by status, cashier, date, and limit.
		frappe.set_user(self.manager_a.name)
		all_rows = shifts.list_shifts(" shf-a ")
		self.assertEqual([r["name"] for r in all_rows], [s2.name, s1.name])
		self.assertTrue(all_rows[0]["cashier_name"])

		open_rows = shifts.list_shifts(self.outlet_a.name, status="Open")
		self.assertEqual([r["name"] for r in open_rows], [s2.name])

		cashier_rows = shifts.list_shifts(self.outlet_a.name, cashier=self.cashier_a1.name)
		self.assertEqual([r["name"] for r in cashier_rows], [s1.name])

		date_rows = shifts.list_shifts(self.outlet_a.name, date_from=yesterday, date_to=yesterday)
		self.assertEqual([r["name"] for r in date_rows], [s1.name])

		limited_rows = shifts.list_shifts(self.outlet_a.name, limit=1)
		self.assertEqual(len(limited_rows), 1)

		with self.assertRaises(frappe.ValidationError):
			shifts.list_shifts(self.outlet_a.name, status="Paused")
		with self.assertRaises(frappe.ValidationError):
			shifts.list_shifts(self.outlet_a.name, date_from="not-a-date")
		with self.assertRaises(frappe.ValidationError):
			shifts.list_shifts(self.outlet_a.name, date_from=today(), date_to=yesterday)

		# Manager can view any shift detail in own outlet, Open uses live metrics.
		detail_open = shifts.get_shift_detail(self.outlet_a.name, s2.name)
		self.assertEqual(detail_open["total_orders"], 1)
		self.assertEqual(detail_open["total_net_sales"], 30000)
		self.assertEqual(len(detail_open["orders"]), 1)
		self.assertEqual(detail_open["orders"][0]["order_no"], "SHF-DET-2")
		self.assertNotIn("total_hpp", detail_open)
		self.assertNotIn("gross_profit", detail_open["orders"][0])

		# Manager denied cross-outlet list and detail.
		with self.assertRaises(frappe.PermissionError):
			shifts.list_shifts(self.outlet_b.name)
		with self.assertRaises(frappe.PermissionError):
			shifts.get_shift_detail(self.outlet_a.name, s_other.name)

	def test_phase3_final_shift_hardening_regressions(self):
		from decimal import Decimal
		from unittest.mock import patch

		from ropi_pos_2.api import shifts

		# Closed get_shift_summary must reuse persisted snapshot, not diverged live orders.
		closed_shift = make_shift(
			self.outlet_a.name,
			self.cashier_a1.name,
			status="Closed",
			closed_by=self.cashier_a1.name,
			opening_cash=100000,
			expected_cash=150000,
			closing_cash=148000,
			cash_difference=-2000,
			total_orders=2,
			total_gross_sales=50000,
			total_discounts=0,
			total_voids=0,
			total_returns=0,
			total_net_sales=50000,
			payments=[
				{
					"payment_method": self.pm_tunai_a.name,
					"payment_method_name": "Tunai",
					"payment_category": "Tunai",
					"order_count": 2,
					"total_amount": 50000,
				}
			],
		)
		detail_order = make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=closed_shift.name,
			subtotal=99000,
			grand_total=99000.126,
			payment_method=self.pm_tunai_a.name,
			payment_method_name="Tunai",
			payment_category="Tunai",
		)
		frappe.db.set_value("POS 2 Order", detail_order.name, "grand_total", 99000.126, update_modified=False)

		frappe.set_user(self.cashier_a1.name)
		closed_summary = shifts.get_shift_summary(self.outlet_a.name, shift=closed_shift.name)
		self.assertEqual(closed_summary["total_orders"], 2)
		self.assertEqual(closed_summary["total_net_sales"], 50000)
		self.assertEqual(closed_summary["expected_cash"], 150000)
		self.assertEqual(closed_summary["cash_difference"], -2000)
		self.assertEqual(closed_summary["payments"][0]["total_amount"], 50000)

		# get_shift_detail normalizes order grand_total via _money().
		closed_detail = shifts.get_shift_detail(self.outlet_a.name, closed_shift.name)
		self.assertEqual(closed_detail["orders"][0]["grand_total"], 99000.13)
		self.assertIsInstance(closed_detail["orders"][0]["grand_total"], float)

		# list_shifts(limit=True) must be rejected before Pydantic coerces bool to int.
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.ValidationError):
			shifts.list_shifts(self.outlet_a.name, limit=True)

		# Extreme numbers raise ValidationError instead of InvalidOperation/OverflowError.
		for extreme in ("1e30", 10**400, "not-a-number"):
			with self.assertRaises(frappe.ValidationError, msg=f"_to_decimal({extreme!r})"):
				shifts._to_decimal(extreme)
		with self.assertRaises(frappe.ValidationError):
			shifts._money(Decimal("1e30"))
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet_a.name, opening_cash="1e30")
		with self.assertRaises(frappe.ValidationError):
			shifts.open_shift(self.outlet_a.name, opening_cash=10**400)

		# _lock_and_load_shift rejects missing and foreign-outlet shifts BEFORE issuing FOR UPDATE.
		sql_queries: list[str] = []
		real_sql = frappe.db.sql

		def spy_sql(query, *args, **kwargs):
			sql_queries.append(query)
			return real_sql(query, *args, **kwargs)

		with patch.object(frappe.db, "sql", side_effect=spy_sql):
			with self.assertRaises(frappe.DoesNotExistError):
				shifts._lock_and_load_shift(self.outlet_a.name, "nonexistent-shift-id")
			with self.assertRaises(frappe.PermissionError):
				shifts._lock_and_load_shift(self.outlet_b.name, closed_shift.name)
		self.assertFalse(any("FOR UPDATE" in q for q in sql_queries))

	def test_get_shift_report_aggregates_summary_daily_and_payments(self):
		from ropi_pos_2.api import shifts

		s1 = make_shift(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift_label="Shift Pagi",
			status="Closed",
			opened_at="2026-12-20 08:00:00",
			closed_at="2026-12-20 15:00:00",
			closed_by=self.cashier_a1.name,
			opening_cash=100000,
			expected_cash=150000,
			closing_cash=150000,
			cash_difference=0,
			total_orders=1,
			total_net_sales=50000,
		)
		make_order(
			self.outlet_a.name,
			self.cashier_a1.name,
			shift=s1.name,
			subtotal=50000,
			grand_total=50000,
			payment_method=self.pm_tunai_a.name,
			payment_method_name="Tunai",
			payment_category="Tunai",
		)
		s2 = make_shift(
			self.outlet_a.name,
			self.cashier_a2.name,
			shift_label="Shift Sore",
			status="Open",
			opened_at="2026-12-21 15:00:00",
			opening_cash=200000,
		)
		make_order(
			self.outlet_a.name,
			self.cashier_a2.name,
			shift=s2.name,
			subtotal=75000,
			grand_total=75000,
			payment_method=self.pm_qris_a.name,
			payment_method_name="QRIS",
			payment_category="QRIS",
		)

		frappe.set_user(self.manager_a.name)
		res = shifts.get_shift_report(
			self.outlet_a.name,
			date_from="2026-12-20",
			date_to="2026-12-21",
		)
		self.assertEqual(res["summary"]["shift_count"], 2)
		self.assertEqual(res["summary"]["closed_count"], 1)
		self.assertEqual(res["summary"]["open_count"], 1)
		self.assertEqual(res["summary"]["total_opening_cash"], 300000.0)
		self.assertEqual(res["summary"]["total_net_sales"], 125000.0)
		self.assertEqual(len(res["daily_sales"]), 2)
		pm_map = {r["payment_method_name"]: r["net_amount"] for r in res["payment_breakdown"]}
		self.assertEqual(pm_map["Tunai"], 50000.0)
		self.assertEqual(pm_map["QRIS"], 75000.0)

		# Search filters by shift label
		filtered = shifts.get_shift_report(
			self.outlet_a.name,
			date_from="2026-12-20",
			date_to="2026-12-21",
			search="Sore",
		)
		self.assertEqual(filtered["summary"]["shift_count"], 1)
		self.assertEqual(filtered["shifts"][0]["name"], s2.name)
