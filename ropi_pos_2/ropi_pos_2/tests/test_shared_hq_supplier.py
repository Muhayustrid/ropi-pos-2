from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase
from frappe.utils import add_days, today

from ropi_pos_2.api import admin, purchasing
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER, ROLE_OUTLET_ADMIN
from ropi_pos_2.suppliers import DEFAULT_HQ_SUPPLIER_NAME, ensure_default_hq_supplier


class TestSharedHQSupplier(FrappeTestCase):
	def setUp(self):
		super().setUp()
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user("Administrator")
		super().tearDown()

	def _create_user(self, email: str, role: str, *, all_outlets: int = 0, outlets: list[str] | None = None):
		if not frappe.db.exists("User", email):
			user = frappe.get_doc(
				{
					"doctype": "User",
					"email": email,
					"first_name": email.split("@")[0],
					"enabled": 1,
					"user_type": "Website User",
					"roles": [{"role": role}],
				}
			).insert(ignore_permissions=True)
		else:
			user = frappe.get_doc("User", email)
		access = frappe.get_doc(
			{
				"doctype": "POS 2 User Access",
				"user": user.name,
				"role_level": role,
				"all_outlets": all_outlets,
				"is_active": 1,
				"outlets": [{"outlet": code} for code in (outlets or [])],
			}
		).insert(ignore_permissions=True)
		return user, access

	def _create_outlet(
		self,
		code: str,
		name: str,
		*,
		hq_bridge_mode: str = "Off",
		hq_customer_name: str = "",
		enable_inventory: int = 0,
		enable_supplier_payables: int = 0,
	):
		return frappe.get_doc(
			{
				"doctype": "POS 2 Outlet",
				"outlet_code": code,
				"outlet_name": name,
				"is_active": 1,
				"enable_inventory": enable_inventory,
				"enable_supplier_payables": enable_supplier_payables,
				"hq_bridge_mode": hq_bridge_mode,
				"hq_customer_name": hq_customer_name,
			}
		).insert(ignore_permissions=True)

	def _create_product(self, outlet: str, name: str, *, price: float = 15000):
		existing_unit = frappe.db.get_value("POS 2 Unit", {"outlet": outlet, "unit_name": "pcs"}, "name")
		if existing_unit:
			unit_name = existing_unit
		else:
			unit_name = frappe.get_doc(
				{"doctype": "POS 2 Unit", "outlet": outlet, "unit_name": "Pcs", "is_active": 1}
			).insert(ignore_permissions=True).name
		existing_cat = frappe.db.get_value("POS 2 Category", {"outlet": outlet, "category_name": "Roti"}, "name")
		if existing_cat:
			cat_name = existing_cat
		else:
			cat_name = frappe.get_doc(
				{"doctype": "POS 2 Category", "outlet": outlet, "category_name": "Roti", "is_active": 1}
			).insert(ignore_permissions=True).name
		return frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet,
				"product_name": name,
				"category": cat_name,
				"unit": unit_name,
				"price": price,
				"cost_price": 8000,
				"track_stock": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

	def test_ensure_default_hq_supplier_idempotent_and_respects_manual_removal(self):
		# Remove any pre-existing global HQ supplier within this test transaction.
		for name in frappe.get_all(
			"POS 2 Supplier", filters={"is_global": 1, "is_hq_supplier": 1}, pluck="name"
		):
			frappe.delete_doc("POS 2 Supplier", name, ignore_permissions=True, force=True)

		frc_outlet = self._create_outlet(
			"SHQ-FRC-1",
			"Outlet FRC Satu",
			hq_bridge_mode="Same-Site",
			hq_customer_name="CUST-SHQ-1",
		)
		local_outlet = self._create_outlet("SHQ-LOC-1", "Outlet Lokal Satu", hq_bridge_mode="Off")

		sup_name = ensure_default_hq_supplier(seed_existing_frc=True)
		self.assertTrue(sup_name)
		sup_doc = frappe.get_doc("POS 2 Supplier", sup_name)
		self.assertEqual(sup_doc.supplier_name, DEFAULT_HQ_SUPPLIER_NAME)
		self.assertEqual(sup_doc.is_global, 1)
		self.assertEqual(sup_doc.is_hq_supplier, 1)
		self.assertFalse(sup_doc.outlet)
		allowed = [row.outlet for row in sup_doc.allowed_outlets]
		self.assertIn(frc_outlet.name, allowed)
		self.assertNotIn(local_outlet.name, allowed)

		# Admin manually removes frc_outlet; re-running migrate seed must not re-add it.
		sup_doc.set("allowed_outlets", [r for r in sup_doc.allowed_outlets if r.outlet != frc_outlet.name])
		sup_doc.save(ignore_permissions=True)

		second = ensure_default_hq_supplier(seed_existing_frc=True)
		self.assertEqual(second, sup_name)
		sup_doc.reload()
		self.assertNotIn(frc_outlet.name, [row.outlet for row in sup_doc.allowed_outlets])

		# Activating a brand-new FRC outlet auto-enrolls it into the default HQ supplier.
		fake_customer = frappe._dict(
			name="CUST-SHQ-NEW",
			customer_name="FRC Baru Test",
			mobile_no="0812345678",
			disabled=0,
		)
		orig_get_value = frappe.db.get_value

		def _fake_get_value(doctype, filters=None, fieldname=None, *args, **kwargs):
			if doctype == "Customer" and filters == "CUST-SHQ-NEW":
				if fieldname == "default_price_list":
					return None
				return fake_customer
			return orig_get_value(doctype, filters, fieldname, *args, **kwargs)

		with (
			patch.object(admin, "has_erpnext_customer_doctype", return_value=True),
			patch.object(frappe.db, "get_value", side_effect=_fake_get_value),
		):
			res = admin.set_frc_outlet_access("CUST-SHQ-NEW", 1)
		self.assertEqual(res["action"], "created")
		new_outlet_code = res["outlet"]["name"]
		sup_doc.reload()
		self.assertIn(new_outlet_code, [row.outlet for row in sup_doc.allowed_outlets])

	def test_permissions_privacy_and_scope_flip_guards(self):
		outlet_a = self._create_outlet(
			"SHQ-PERM-A", "Outlet Perm A", hq_bridge_mode="Same-Site", hq_customer_name="CUST-PERM-A"
		)
		outlet_b = self._create_outlet(
			"SHQ-PERM-B", "Outlet Perm B", hq_bridge_mode="Same-Site", hq_customer_name="CUST-PERM-B"
		)
		outlet_c = self._create_outlet("SHQ-PERM-C", "Outlet Perm C", hq_bridge_mode="Off")

		admin_user, _ = self._create_user("shq-admin@example.com", ROLE_ADMIN, all_outlets=1)
		mgr_a, _ = self._create_user("shq-mgra@example.com", ROLE_MANAGER, outlets=[outlet_a.name])
		mgr_c, _ = self._create_user("shq-mgrc@example.com", ROLE_MANAGER, outlets=[outlet_c.name])
		cashier_a, _ = self._create_user("shq-csra@example.com", ROLE_CASHIER, outlets=[outlet_a.name])

		frappe.set_user(admin_user.name)
		global_sup = purchasing.save_supplier(
			outlet_a.name,
			{
				"supplier_name": "Vendor Pusat Bersama",
				"is_global": 1,
				"is_hq_supplier": 0,
				"is_active": 1,
				"allowed_outlets": [outlet_a.name, outlet_b.name, outlet_a.name],
			},
		)
		self.assertEqual(global_sup["is_global"], 1)
		self.assertEqual(global_sup["allowed_outlets"], [outlet_a.name, outlet_b.name])
		self.assertEqual(global_sup["allowed_outlet_count"], 2)
		self.assertEqual(global_sup["can_edit"], 1)

		local_sup = purchasing.save_supplier(
			outlet_a.name,
			{"supplier_name": "Supplier Lokal Perm A", "is_global": 0, "is_active": 1},
		)

		# Flipping is_global on existing supplier is forbidden.
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_supplier(outlet_a.name, {"name": global_sup["name"], "is_global": 0})
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_supplier(outlet_a.name, {"name": local_sup["name"], "is_global": 1})

		# Global Admin with include_all_global=1 sees global supplier even from outlet_c.
		admin_list_c = purchasing.list_suppliers(outlet_c.name, include_all_global=1)
		admin_global_row = next((r for r in admin_list_c if r["name"] == global_sup["name"]), None)
		self.assertIsNotNone(admin_global_row)
		self.assertEqual(admin_global_row["allowed_outlets"], [outlet_a.name, outlet_b.name])

		# Manager A sees allowed global supplier read-only and does NOT see outlet_b in allowed_outlets.
		frappe.set_user(mgr_a.name)
		mgr_a_list = purchasing.list_suppliers(outlet_a.name, include_all_global=1)
		mgr_a_row = next((r for r in mgr_a_list if r["name"] == global_sup["name"]), None)
		self.assertIsNotNone(mgr_a_row)
		self.assertEqual(mgr_a_row["can_edit"], 0)
		self.assertEqual(mgr_a_row["allowed_outlets"], [outlet_a.name])
		self.assertNotIn(outlet_b.name, mgr_a_row["allowed_outlets"])

		# Manager A cannot create/edit/delete ANY supplier (global or local) — Admin-only master.
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(
				outlet_a.name, {"supplier_name": "Illegal Global", "is_global": 1}
			)
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(
				outlet_a.name, {"supplier_name": "Illegal Local", "is_global": 0}
			)
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(
				outlet_a.name, {"name": global_sup["name"], "supplier_name": "Hijack"}
			)
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(
				outlet_a.name, {"name": local_sup["name"], "supplier_name": "Hijack Local"}
			)
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(outlet_a.name, global_sup["name"])
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(outlet_a.name, local_sup["name"])

		# Global HQ supplier automatically applies to ALL FRC outlets even when allowed_outlets is empty,
		# and does not auto-apply to non-FRC outlets.
		frappe.set_user(admin_user.name)
		hq_global = purchasing.save_supplier(
			outlet_a.name,
			{
				"supplier_name": "PT. JUARA ROTI TEST AUTO",
				"is_global": 1,
				"is_hq_supplier": 1,
				"is_active": 1,
				"allowed_outlets": [],
			},
		)
		self.assertEqual(hq_global["applies_to_all_frc"], 1)
		frappe.set_user(mgr_a.name)
		mgr_a_hq_list = purchasing.list_suppliers(outlet_a.name)
		mgr_a_hq_row = next((r for r in mgr_a_hq_list if r["name"] == hq_global["name"]), None)
		self.assertIsNotNone(mgr_a_hq_row)
		self.assertEqual(mgr_a_hq_row["applies_to_all_frc"], 1)
		self.assertEqual(mgr_a_hq_row["can_edit"], 0)
		frappe.set_user(mgr_c.name)
		mgr_c_hq_list = purchasing.list_suppliers(outlet_c.name)
		self.assertFalse(any(r["name"] == hq_global["name"] for r in mgr_c_hq_list))

		# Manager C (not in allowed_outlets) never sees the non-HQ global supplier even with include_all_global=1.
		mgr_c_list = purchasing.list_suppliers(outlet_c.name, include_all_global=1)
		self.assertFalse(any(r["name"] == global_sup["name"] for r in mgr_c_list))

		# Cashier remains denied.
		frappe.set_user(cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.list_suppliers(outlet_a.name)

	def test_purchasing_lifecycle_revocation_safety_and_delete_archive(self):
		outlet_a = self._create_outlet(
			"SHQ-TX-A",
			"Outlet Transaksi A",
			hq_bridge_mode="Off",
			enable_inventory=1,
			enable_supplier_payables=1,
		)
		outlet_b = self._create_outlet("SHQ-TX-B", "Outlet Transaksi B", hq_bridge_mode="Off")
		prod_a = self._create_product(outlet_a.name, "Roti Keju A")
		prod_b = self._create_product(outlet_b.name, "Roti Keju B")

		admin_user, _ = self._create_user("shq-tx-admin@example.com", ROLE_ADMIN, all_outlets=1)
		mgr_a, _ = self._create_user("shq-tx-mgra@example.com", ROLE_MANAGER, outlets=[outlet_a.name])
		mgr_b, _ = self._create_user("shq-tx-mgrb@example.com", ROLE_MANAGER, outlets=[outlet_b.name])

		frappe.set_user(admin_user.name)
		global_sup = purchasing.save_supplier(
			outlet_a.name,
			{
				"supplier_name": "PT. Shared Transaksi",
				"is_global": 1,
				"is_hq_supplier": 0,
				"is_active": 1,
				"allowed_outlets": [outlet_a.name],
			},
		)

		# Outlet B is NOT allowed -> blocked from creating PO.
		frappe.set_user(mgr_b.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_purchase_order(
				outlet_b.name,
				{
					"supplier": global_sup["name"],
					"order_date": today(),
					"items": [{"product": prod_b.name, "qty": 2, "unit_cost": 5000}],
				},
			)

		# Outlet A IS allowed -> creates & submits PO.
		frappe.set_user(mgr_a.name)
		po = purchasing.save_purchase_order(
			outlet_a.name,
			{
				"supplier": global_sup["name"],
				"order_date": today(),
				"expected_date": add_days(today(), 1),
				"submit": 1,
				"items": [{"product": prod_a.name, "qty": 4, "unit_cost": 5000}],
			},
		)
		self.assertEqual(po["status"], "Ordered")
		self.assertEqual(po["supplier_name"], "PT. Shared Transaksi")

		# Global Admin revokes Outlet A from allowed_outlets.
		frappe.set_user(admin_user.name)
		purchasing.save_supplier(
			outlet_a.name,
			{"name": global_sup["name"], "allowed_outlets": []},
		)

		# Outlet A can no longer create a NEW PO with the revoked global supplier.
		frappe.set_user(mgr_a.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_purchase_order(
				outlet_a.name,
				{
					"supplier": global_sup["name"],
					"order_date": today(),
					"items": [{"product": prod_a.name, "qty": 1, "unit_cost": 5000}],
				},
			)

		# In-flight Ordered PO can STILL complete Receipt & Payment and display supplier name cleanly.
		rcpt = purchasing.create_purchase_receipt(
			outlet_a.name,
			{
				"purchase_order": po["name"],
				"supplier": global_sup["name"],
				"receipt_date": today(),
				"items": [{"product": prod_a.name, "qty": 4, "unit_cost": 5000}],
			},
		)
		self.assertEqual(rcpt["supplier_name"], "PT. Shared Transaksi")

		pay = purchasing.create_purchase_payment(
			outlet_a.name,
			{
				"purchase_order": po["name"],
				"supplier": global_sup["name"],
				"payment_date": today(),
				"amount": 20000,
				"payment_method_name": "Transfer",
			},
		)
		self.assertEqual(pay["supplier_name"], "PT. Shared Transaksi")

		listed_pos = purchasing.list_purchase_orders(outlet_a.name, supplier=global_sup["name"])
		self.assertEqual(len(listed_pos), 1)
		self.assertEqual(listed_pos[0]["supplier_name"], "PT. Shared Transaksi")

		payables = purchasing.list_payables(outlet_a.name, supplier=global_sup["name"], include_paid=1)
		self.assertEqual(len(payables["items"]), 1)
		self.assertEqual(payables["items"][0]["supplier_name"], "PT. Shared Transaksi")

		# Deleting a referenced global supplier archives it instead of hard-deleting.
		frappe.set_user(admin_user.name)
		del_res = purchasing.delete_supplier(outlet_a.name, global_sup["name"])
		self.assertEqual(del_res["action"], "archived")
		self.assertEqual(frappe.db.get_value("POS 2 Supplier", global_sup["name"], "is_active"), 0)

		# duplicate_outlet_catalog never copies global suppliers.
		dup_res = admin.duplicate_outlet_catalog(outlet_a.name, outlet_b.name, include_suppliers=1)
		self.assertEqual(dup_res["copied"].get("suppliers", 0), 0)

	def test_outlet_admin_can_manage_own_local_suppliers_but_not_global_or_hq(self):
		outlet_a = self._create_outlet("SHQ-OA-A", "Outlet Admin A", hq_bridge_mode="Off")
		outlet_b = self._create_outlet("SHQ-OA-B", "Outlet Admin B", hq_bridge_mode="Off")

		admin_user, _ = self._create_user("shq-oa-global@example.com", ROLE_ADMIN, all_outlets=1)
		oa_a, _ = self._create_user("shq-oa-a@example.com", ROLE_OUTLET_ADMIN, outlets=[outlet_a.name])

		frappe.set_user(admin_user.name)
		global_sup = purchasing.save_supplier(
			outlet_a.name,
			{
				"supplier_name": "Global Vendor OA",
				"is_global": 1,
				"is_hq_supplier": 0,
				"allowed_outlets": [outlet_a.name],
			},
		)
		local_hq_sup = purchasing.save_supplier(
			outlet_a.name,
			{"supplier_name": "Local HQ Vendor OA", "is_global": 0, "is_hq_supplier": 1},
		)
		other_local_sup = purchasing.save_supplier(
			outlet_b.name,
			{"supplier_name": "Other Outlet Vendor", "is_global": 0, "is_hq_supplier": 0},
		)

		frappe.set_user(oa_a.name)
		created = purchasing.save_supplier(
			outlet_a.name,
			{"supplier_name": "Supplier Lokal OA", "phone": "081312345678", "is_active": 1},
		)
		self.assertEqual(created["is_global"], 0)
		self.assertEqual(created["is_hq_supplier"], 0)
		self.assertEqual(created["can_edit"], 1)

		updated = purchasing.save_supplier(
			outlet_a.name,
			{"name": created["name"], "supplier_name": "Supplier Lokal OA Edited", "is_active": 1},
		)
		self.assertEqual(updated["supplier_name"], "Supplier Lokal OA Edited")

		rows = {row["name"]: row for row in purchasing.list_suppliers(outlet_a.name)}
		self.assertEqual(rows[created["name"]]["can_edit"], 1)
		self.assertEqual(rows[global_sup["name"]]["can_edit"], 0)
		self.assertEqual(rows[local_hq_sup["name"]]["can_edit"], 0)

		# Outlet Admin cannot create/edit/delete global, HQ, or other-outlet suppliers.
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(outlet_a.name, {"supplier_name": "Bad Global", "is_global": 1})
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(outlet_a.name, {"supplier_name": "Bad HQ", "is_hq_supplier": 1})
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(outlet_a.name, {"name": global_sup["name"], "supplier_name": "Hijack"})
		with self.assertRaises(frappe.PermissionError):
			purchasing.save_supplier(outlet_a.name, {"name": local_hq_sup["name"], "supplier_name": "Hijack HQ"})
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(outlet_a.name, global_sup["name"])
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(outlet_a.name, local_hq_sup["name"])
		with self.assertRaises(frappe.PermissionError):
			purchasing.delete_supplier(outlet_b.name, other_local_sup["name"])

		# Outlet Admin can delete their own unused local supplier.
		del_res = purchasing.delete_supplier(outlet_a.name, created["name"])
		self.assertEqual(del_res["action"], "deleted")
