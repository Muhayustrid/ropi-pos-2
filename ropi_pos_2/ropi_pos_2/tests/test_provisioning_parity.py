from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import cint, now

from ropi_pos_2.install import (
	PROFILE_ADMIN,
	PROFILE_ADMIN_OUTLET,
	PROFILE_CASHIER,
	ROLE_ADMIN,
	ROLE_CASHIER,
	ROLE_MANAGER,
	ROLE_OUTLET_ADMIN,
	ensure_default_role_profiles,
	ensure_roles,
)
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestProvisioningParity(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")
		ensure_roles()
		ensure_default_role_profiles()

		self.outlet_a = make_outlet("PRV-A", "Provisioning A")
		self.outlet_b = make_outlet("PRV-B", "Provisioning B")
		self.training_outlet = make_outlet("PRV-TRN", "Provisioning Training", is_training=1)

		self.global_admin = make_user("pos2-prv-gadmin@example.com")
		self.outlet_admin = make_user("pos2-prv-oadmin@example.com")
		self.sys_mgr = make_user("pos2-prv-sysmgr@example.com", roles=["System Manager"])

		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.outlet_admin.name, ROLE_OUTLET_ADMIN, [self.outlet_a.name], all_outlets=0)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.local.form_dict.pop("password", None)
		frappe.local.form_dict.pop("new_password", None)
		frappe.db.rollback()
		frappe.clear_document_cache("POS 2 Settings", "POS 2 Settings")

	def test_new_outlet_auto_seeds_defaults_and_computes_readiness(self):
		from ropi_pos_2.provisioning import get_outlet_readiness

		# Desk-style insert (without skip_default_seed) seeds baseline masters automatically.
		outlet = frappe.get_doc(
			{
				"doctype": "POS 2 Outlet",
				"outlet_code": "prv-fresh",
				"outlet_name": "Outlet Siap Cepat",
				"hq_bridge_mode": "Same-Site",
				"hq_customer_name": "FRC Fresh",
			}
		).insert()

		self.assertEqual(outlet.name, "PRV-FRESH")
		self.assertEqual(
			set(frappe.get_all("POS 2 Payment Method", filters={"outlet": outlet.name}, pluck="method_name")),
			{"Tunai", "QRIS", "Transfer"},
		)
		self.assertEqual(
			set(frappe.get_all("POS 2 Unit", filters={"outlet": outlet.name}, pluck="unit_name")),
			{"pcs", "box", "cup"},
		)
		self.assertEqual(
			set(frappe.get_all("POS 2 Category", filters={"outlet": outlet.name}, pluck="category_name")),
			{"Roti", "Minuman", "Lainnya"},
		)
		self.assertEqual(
			set(frappe.get_all("POS 2 Expense Category", filters={"outlet": outlet.name}, pluck="category_name")),
			{"Bahan Baku", "Operasional Toko"},
		)

		# Default global HQ supplier is automatically readable for FRC outlets in security.py.
		hq_supplier = frappe.get_all(
			"POS 2 Supplier",
			filters={"is_global": 1, "is_hq_supplier": 1},
			fields=["name", "is_global", "is_hq_supplier"],
			limit=1,
		)
		self.assertTrue(hq_supplier)
		self.assertTrue(
			frappe.db.exists(
				"POS 2 Supplier Outlet",
				{"parent": hq_supplier[0].name, "parenttype": "POS 2 Supplier", "outlet": outlet.name},
			)
		)

		# Before adding a product, readiness flags missing products & pricing.
		readiness_before = get_outlet_readiness(outlet.name)
		self.assertFalse(readiness_before["ready"])
		self.assertEqual(readiness_before["next_step"], "products")
		self.assertTrue(readiness_before["hq_connected"])

		# Adding 1 priced product immediately marks the outlet ready.
		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": outlet.name,
				"product_name": "Roti Kopi",
				"price": 14000,
				"hpp": 6000,
			}
		).insert()
		readiness_after = get_outlet_readiness(outlet.name)
		self.assertTrue(readiness_after["ready"])
		self.assertIsNone(readiness_after["next_step"])

	def test_flexible_role_profiles_live_switching_and_desk_isolation(self):
		from ropi_pos_2.desk_guard import is_pos2_desk_blocked
		from ropi_pos_2.provisioning import provision_new_pos2_user
		from ropi_pos_2.security import get_user_access, has_capability

		# Default profiles cannot be deleted.
		for default_name in (PROFILE_ADMIN, PROFILE_ADMIN_OUTLET, PROFILE_CASHIER):
			with self.assertRaises(frappe.ValidationError):
				frappe.delete_doc("POS 2 Role Profile", default_name)

		# Create a custom non-Cashier role profile (initially SPA-only).
		warehouse_role = frappe.get_doc(
			{
				"doctype": "POS 2 Role Profile",
				"role_name": "Staff Gudang",
				"allow_desk_access": 0,
				"can_sell": 0,
				"can_view_hpp": 1,
				"can_manage_inventory": 1,
				"can_manage_purchasing": 1,
				"can_view_reports": 1,
			}
		).insert()

		# Provision a new Cashier via the unified Desk/SPA provisioning endpoint.
		frappe.set_user(self.global_admin.name)
		created = provision_new_pos2_user(
			email="pos2-prv-flex@example.com",
			full_name="Staf Fleksibel",
			password="StrongPassword123!",
			role_profile=PROFILE_CASHIER,
			outlets=[self.outlet_a.name],
		)
		user_email = created["user"]
		self.assertEqual(created["role_profile"], PROFILE_CASHIER)
		self.assertEqual(frappe.db.get_value("User", user_email, "user_type"), "Website User")
		self.assertTrue(is_pos2_desk_blocked(user_email))
		self.assertFalse(has_capability(get_user_access(user_email), "can_manage_inventory"))

		# Switch anytime to Admin Outlet -> auto-upgrades to System User isolated to module Ropi POS 2.
		ua_doc = frappe.get_doc("POS 2 User Access", user_email)
		ua_doc.role_profile = PROFILE_ADMIN_OUTLET
		ua_doc.save()
		user_doc = frappe.get_doc("User", user_email)
		self.assertEqual(user_doc.user_type, "System User")
		self.assertIn(ROLE_OUTLET_ADMIN, {r.role for r in user_doc.roles})
		blocked_mods = {row.module for row in user_doc.block_modules}
		self.assertNotIn("Ropi POS 2", blocked_mods)
		self.assertIn("Core", blocked_mods)
		self.assertFalse(is_pos2_desk_blocked(user_email))
		self.assertTrue(has_capability(get_user_access(user_email), "can_manage_outlet_users"))
		self.assertFalse(get_user_access(user_email)["is_global_admin"])

		# Switch anytime to custom role "Staff Gudang" (SPA-only).
		ua_doc.reload()
		ua_doc.role_profile = warehouse_role.name
		ua_doc.save()
		self.assertEqual(frappe.db.get_value("User", user_email, "user_type"), "Website User")
		self.assertTrue(is_pos2_desk_blocked(user_email))
		access = get_user_access(user_email)
		self.assertTrue(has_capability(access, "can_manage_inventory"))
		self.assertTrue(has_capability(access, "can_view_hpp"))
		self.assertFalse(has_capability(access, "can_sell"))

		# Deleting a custom role while still assigned is blocked.
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("POS 2 Role Profile", warehouse_role.name)

		# Flipping allow_desk_access=1 on the custom role auto-resyncs assigned users.
		warehouse_role.reload()
		warehouse_role.allow_desk_access = 1
		warehouse_role.save()
		self.assertEqual(frappe.db.get_value("User", user_email, "user_type"), "System User")
		self.assertFalse(is_pos2_desk_blocked(user_email))

		# Switch to global Admin -> all_outlets becomes 1 automatically.
		ua_doc.reload()
		ua_doc.role_profile = PROFILE_ADMIN
		ua_doc.save()
		self.assertTrue(get_user_access(user_email)["is_global_admin"])
		self.assertIn(ROLE_ADMIN, {r.role for r in frappe.get_doc("User", user_email).roles})

		# Reassigned away from custom role -> custom role can now be deleted cleanly.
		frappe.delete_doc("POS 2 Role Profile", warehouse_role.name)
		self.assertFalse(frappe.db.exists("POS 2 Role Profile", "Staff Gudang"))

	def test_migrate_legacy_manager_to_admin_outlet(self):
		from ropi_pos_2.provisioning import migrate_existing_user_access_profiles

		legacy_mgr = make_user("pos2-prv-legacymgr@example.com")
		ua = make_user_access(legacy_mgr.name, ROLE_MANAGER, [self.outlet_a.name])
		self.assertEqual(ua.role_level, ROLE_MANAGER)

		res = migrate_existing_user_access_profiles()
		self.assertGreaterEqual(res["migrated"], 1)

		ua.reload()
		self.assertEqual(ua.role_profile, PROFILE_ADMIN_OUTLET)
		self.assertEqual(ua.role_level, ROLE_OUTLET_ADMIN)
		self.assertEqual(frappe.db.get_value("User", legacy_mgr.name, "user_type"), "System User")
		self.assertIn(ROLE_OUTLET_ADMIN, {r.role for r in frappe.get_doc("User", legacy_mgr.name).roles})

	def test_desk_vs_spa_invariants_parity(self):
		from ropi_pos_2.security import has_permission

		# 1. Non-global actor cannot toggle enable_inventory directly via Desk/DocType save.
		frappe.set_user(self.outlet_admin.name)
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet_doc.enable_inventory = 1
		with self.assertRaises(frappe.PermissionError):
			outlet_doc.save()

		# 2. POS 2 User Access requires >= 1 outlet when all_outlets = 0 even via direct DocType save.
		frappe.set_user("Administrator")
		empty_user = make_user("pos2-prv-nooutlet@example.com")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 User Access",
					"user": empty_user.name,
					"role_profile": PROFILE_CASHIER,
					"all_outlets": 0,
					"outlets": [],
				}
			).insert()

		# 3. Non-System-Manager Global Admin cannot mutate a System Manager's POS 2 User Access in Desk.
		sys_ua = make_user_access(self.sys_mgr.name, ROLE_CASHIER, [self.outlet_a.name])
		frappe.set_user(self.global_admin.name)
		self.assertIs(has_permission(sys_ua, "write", self.global_admin.name), False)
		sys_ua.is_active = 0
		with self.assertRaises(frappe.PermissionError):
			sys_ua.save(ignore_permissions=True)

		# 4. Deactivating via Desk disables pure POS 2 User and revokes active sessions.
		from frappe.sessions import get_sessions_to_clear

		frappe.set_user("Administrator")
		sess_user = make_user("pos2-prv-sess@example.com")
		sess_ua = make_user_access(sess_user.name, ROLE_CASHIER, [self.outlet_a.name])
		sid = "prv-test-sid-001"
		frappe.db.sql(
			"INSERT INTO `tabSessions` (`user`, `sid`, `sessiondata`, `ipaddress`, `lastupdate`, `status`)"
			" VALUES (%s, %s, %s, %s, %s, %s)",
			(sess_user.name, sid, "{}", "127.0.0.1", now(), "Active"),
		)
		self.assertEqual(get_sessions_to_clear(sess_user.name, force=True), [sid])
		with patch.object(frappe.db, "commit"):
			sess_ua.is_active = 0
			sess_ua.save()
		self.assertEqual(cint(frappe.db.get_value("User", sess_user.name, "enabled")), 0)
		self.assertEqual(get_sessions_to_clear(sess_user.name, force=True), [])

		# 5. POS 2 Settings validates app_logo URL prefix even via direct Desk save.
		settings = frappe.get_single("POS 2 Settings")
		settings.app_logo = "javascript:alert(1)"
		with self.assertRaises(frappe.ValidationError):
			settings.save()

		# 6. POS 2 Product enforces unique hq_item_code per outlet and logs Manual HPP History in Desk.
		prod1 = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Donat A",
				"price": 10000,
				"hpp": 4000,
				"hq_item_code": "HQ-DONAT-01",
			}
		).insert()
		with self.assertRaises(frappe.DuplicateEntryError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Product",
					"outlet": self.outlet_a.name,
					"product_name": "Donat B",
					"price": 11000,
					"hq_item_code": "hq-donat-01",
				}
			).insert()

		prod1.hpp = 4500
		prod1.save()
		hpp_rows = frappe.get_all(
			"POS 2 HPP History",
			filters={"outlet": self.outlet_a.name, "product": prod1.name, "source": "Manual"},
			fields=["old_hpp", "new_hpp"],
		)
		self.assertEqual(len(hpp_rows), 1)
		self.assertEqual((hpp_rows[0].old_hpp, hpp_rows[0].new_hpp), (4000.0, 4500.0))

	def test_training_seed_uses_inventory_engine_and_duplicate_copies_bom(self):
		from ropi_pos_2.api import admin

		frappe.set_user(self.global_admin.name)
		admin.seed_training_data(self.training_outlet.name)

		tracked_count = frappe.db.count(
			"POS 2 Product",
			{"outlet": self.training_outlet.name, "track_stock": 1},
		)
		ledger_count = frappe.db.count(
			"POS 2 Stock Ledger",
			{"outlet": self.training_outlet.name, "voucher_no": f"TRN-SEED-{self.training_outlet.name}"},
		)
		self.assertEqual(ledger_count, tracked_count)
		self.assertGreater(ledger_count, 0)

		# Duplicate catalog preserves purchase conversion and BOM components.
		frappe.set_user("Administrator")
		ing = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Tepung Adonan",
				"purchase_uom": "karung",
				"purchase_conversion_factor": 25,
				"price": 0,
				"hpp": 10000,
				"show_in_pos": 0,
			}
		).insert()
		finished = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti Spesial BOM",
				"price": 18000,
				"hpp": 7500,
				"component_mode": "Batch",
				"components": [{"ingredient": ing.name, "qty": 0.25}],
			}
		).insert()
		self.assertEqual(finished.component_mode, "Batch")

		frappe.set_user(self.global_admin.name)
		admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_b.name)

		dst_ing = frappe.get_doc(
			"POS 2 Product", {"outlet": self.outlet_b.name, "product_name": "Tepung Adonan"}
		)
		self.assertEqual(dst_ing.purchase_uom, "karung")
		self.assertEqual(dst_ing.purchase_conversion_factor, 25.0)

		dst_fin = frappe.get_doc(
			"POS 2 Product", {"outlet": self.outlet_b.name, "product_name": "Roti Spesial BOM"}
		)
		self.assertEqual(dst_fin.component_mode, "Batch")
		self.assertEqual(dst_fin.price, 18000.0)
		self.assertEqual(len(dst_fin.components), 1)
		self.assertEqual(dst_fin.components[0].ingredient, dst_ing.name)
		self.assertEqual(dst_fin.components[0].qty, 0.25)
