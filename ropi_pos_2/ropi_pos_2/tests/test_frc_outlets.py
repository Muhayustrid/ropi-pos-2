from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def make_erpnext_customer(
	customer_name: str,
	*,
	customer_group: str = "Outlet Franchise",
	territory: str = "Indonesia",
	mobile_no: str = "",
	disabled: int = 0,
):
	doc = frappe.new_doc("Customer")
	doc.customer_name = customer_name
	doc.customer_type = "Company"
	if customer_group and frappe.db.exists("Customer Group", customer_group):
		doc.customer_group = customer_group
	if territory and frappe.db.exists("Territory", territory):
		doc.territory = territory
	if mobile_no:
		doc.mobile_no = mobile_no
	doc.disabled = disabled
	doc.insert(ignore_permissions=True)
	return doc


class TestFrcOutlets(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def test_is_frc_customer_name_and_code_derivation(self):
		from ropi_pos_2.frc_sync import derive_frc_outlet_code, is_frc_customer_name

		self.assertTrue(is_frc_customer_name("Jambi (FRC)"))
		self.assertTrue(is_frc_customer_name("bandung frc"))
		self.assertFalse(is_frc_customer_name("UOM Probe"))
		self.assertFalse(is_frc_customer_name("RS PKU MUHAMMADIYAH"))
		self.assertFalse(is_frc_customer_name(None))

		self.assertEqual(derive_frc_outlet_code("CUST-990204", "Jambi (FRC)"), "CUST-990204")
		self.assertEqual(
			derive_frc_outlet_code("Bandung Selatan (FRC)", "Bandung Selatan (FRC)"),
			"FRC-BANDUNG-SELATAN",
		)

		make_outlet("CUST-COLLIDE", "Existing Outlet")
		self.assertEqual(derive_frc_outlet_code("CUST-COLLIDE", "Bandung (FRC)"), "FRC-BANDUNG")

		make_outlet("FRC-BANDUNG", "Existing FRC Bandung")
		self.assertEqual(derive_frc_outlet_code("CUST-COLLIDE", "Bandung (FRC)"), "FRC-BANDUNG-2")

	def test_customer_rename_hook_updates_linked_outlet_name(self):
		cust = make_erpnext_customer("Tes Rename (FRC)")
		outlet = make_outlet(
			"FRC-RENAME-1",
			"Tes Rename (FRC)",
			hq_bridge_mode="Same-Site",
			hq_customer_name=cust.name,
		)

		cust.customer_name = "Tes Rename Baru (FRC)"
		cust.save(ignore_permissions=True)

		updated = frappe.db.get_value(
			"POS 2 Outlet",
			outlet.name,
			["outlet_name", "hq_customer_name"],
			as_dict=True,
		)
		self.assertEqual(updated.outlet_name, "Tes Rename Baru (FRC)")
		self.assertEqual(updated.hq_customer_name, cust.name)

	def test_fetch_frc_customers_graceful_without_customer_doctype(self):
		from ropi_pos_2.frc_sync import fetch_frc_customers

		with patch("ropi_pos_2.frc_sync.has_erpnext_customer_doctype", return_value=False):
			self.assertEqual(fetch_frc_customers(), [])

	def test_list_and_toggle_frc_outlets_require_global_admin(self):
		from ropi_pos_2.api.admin import list_frc_customers, set_frc_outlet_access

		outlet = make_outlet("FRC-PERM-1", "Outlet Perm")
		cashier = make_user("pos2-frc-cashier@example.com")
		manager = make_user("pos2-frc-manager@example.com")
		scoped_admin = make_user("pos2-frc-sadmin@example.com")
		make_user_access(cashier.name, ROLE_CASHIER, [outlet.name])
		make_user_access(manager.name, ROLE_MANAGER, [outlet.name])
		make_user_access(scoped_admin.name, ROLE_ADMIN, [outlet.name], all_outlets=0)

		for user in (cashier.name, manager.name, scoped_admin.name):
			frappe.set_user(user)
			with self.assertRaises(frappe.PermissionError):
				list_frc_customers()
			with self.assertRaises(frappe.PermissionError):
				set_frc_outlet_access("ANY-CUST", 1)

	def test_list_frc_customers_filters_strictly_and_reflects_new_customer(self):
		from ropi_pos_2.api.admin import list_frc_customers, set_frc_outlet_access

		non_frc = make_erpnext_customer("Uji Probe Reguler", customer_group="Outlet Franchise")
		new_frc = make_erpnext_customer("Uji Baru (FRC)", customer_group="Outlet Franchise")

		res = list_frc_customers()
		self.assertTrue(res["available"])
		by_id = {row["customer_id"]: row for row in res["items"]}
		self.assertIn(new_frc.name, by_id)
		self.assertNotIn(non_frc.name, by_id)
		self.assertEqual(by_id[new_frc.name]["pos_status"], "unregistered")
		self.assertIsNone(by_id[new_frc.name]["outlet"])
		self.assertGreaterEqual(res["summary"]["total"], 1)

		unreg_ids = {row["customer_id"] for row in list_frc_customers(status="unregistered")["items"]}
		active_ids = {row["customer_id"] for row in list_frc_customers(status="active")["items"]}
		self.assertIn(new_frc.name, unreg_ids)
		self.assertNotIn(new_frc.name, active_ids)

		with self.assertRaises(frappe.ValidationError):
			list_frc_customers(status="bogus")

		with self.assertRaises(frappe.ValidationError):
			set_frc_outlet_access(non_frc.name, 1)

	def test_activate_deactivate_reactivate_idempotent_and_disabled_guard(self):
		from ropi_pos_2.api.admin import list_frc_customers, set_frc_outlet_access

		cust = make_erpnext_customer("Uji Aktif (FRC)", mobile_no="08123456789")

		created = set_frc_outlet_access(cust.name, 1)
		self.assertEqual(created["action"], "created")
		outlet = created["outlet"]
		self.assertEqual(outlet["is_active"], 1)
		self.assertEqual(outlet["hq_bridge_mode"], "Same-Site")
		self.assertEqual(outlet["hq_auto_submit_so"], 1)
		self.assertEqual(outlet["hq_customer_name"], cust.name)
		self.assertEqual(outlet["outlet_name"], "Uji Aktif (FRC)")
		self.assertEqual(outlet["phone"], "08123456789")

		active_list = list_frc_customers(search="Uji Aktif", status="active")["items"]
		self.assertEqual(len(active_list), 1)
		self.assertEqual(active_list[0]["outlet"]["name"], outlet["name"])

		deactivated = set_frc_outlet_access(cust.name, 0)
		self.assertEqual(deactivated["action"], "deactivated")
		self.assertEqual(deactivated["outlet"]["name"], outlet["name"])
		self.assertEqual(deactivated["outlet"]["is_active"], 0)

		reactivated = set_frc_outlet_access(cust.name, 1)
		self.assertEqual(reactivated["action"], "activated")
		self.assertEqual(reactivated["outlet"]["name"], outlet["name"])
		self.assertEqual(reactivated["outlet"]["is_active"], 1)

		linked_count = frappe.db.count("POS 2 Outlet", {"hq_customer_name": cust.name})
		self.assertEqual(linked_count, 1)

		disabled_cust = make_erpnext_customer("Uji Tutup (FRC)", disabled=1)
		with self.assertRaises(frappe.ValidationError):
			set_frc_outlet_access(disabled_cust.name, 1)
		noop = set_frc_outlet_access(disabled_cust.name, 0)
		self.assertEqual(noop["action"], "noop")
		self.assertIsNone(noop["outlet"])

	def test_list_frc_customers_unavailable_when_erpnext_absent(self):
		from ropi_pos_2.api.admin import list_frc_customers, set_frc_outlet_access

		with patch("ropi_pos_2.api.admin.has_erpnext_customer_doctype", return_value=False):
			res = list_frc_customers()
			self.assertEqual(
				res,
				{
					"available": False,
					"items": [],
					"summary": {"total": 0, "active": 0, "inactive": 0, "unregistered": 0},
				},
			)
			with self.assertRaises(frappe.ValidationError):
				set_frc_outlet_access("CUST-1", 1)
