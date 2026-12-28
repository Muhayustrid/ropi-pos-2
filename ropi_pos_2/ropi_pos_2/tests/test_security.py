from types import SimpleNamespace
from unittest.mock import patch

import frappe
import frappe.app
from frappe.sessions import Session
from frappe.tests import IntegrationTestCase
from frappe.utils import today
from werkzeug.exceptions import HTTPException
from werkzeug.test import Client, EnvironBuilder
from werkzeug.wrappers import Response

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_order, make_shift

EXPECTED_SCOPED_DOCTYPES = (
	"POS 2 Outlet",
	"POS 2 Role Profile",
	"POS 2 User Access",
	"POS 2 APK Release",
	"POS 2 Unit",
	"POS 2 Category",
	"POS 2 Product",
	"POS 2 Package",
	"POS 2 Price List",
	"POS 2 Payment Method",
	"POS 2 Customer",
	"POS 2 Supplier",
	"POS 2 Expense Category",
	"POS 2 Promo",
	"POS 2 Coupon",
	"POS 2 Refund Code",
	"POS 2 Shift",
	"POS 2 Order",
	"POS 2 Queue Counter",
	"POS 2 Stock Ledger",
	"POS 2 HPP History",
	"POS 2 Stock Entry",
	"POS 2 Purchase Order",
	"POS 2 Purchase Receipt",
	"POS 2 Purchase Payment",
	"POS 2 Expense",
)


def make_user_access(
	user: str,
	role_level: str,
	outlets: list[str] | None = None,
	all_outlets: int = 0,
	is_active: int = 1,
):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 User Access",
			"user": user,
			"role_level": role_level,
			"all_outlets": all_outlets,
			"is_active": is_active,
			"outlets": [{"outlet": outlet} for outlet in (outlets or [])],
		}
	)
	return doc.insert(ignore_permissions=True)


class TestSecurityAndDeskGuard(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("SEC-A", "Security Outlet A")
		self.outlet_b = make_outlet("SEC-B", "Security Outlet B")

		self.cashier_a = make_user("pos2-sec-cashier-a@example.com")
		self.cashier_b = make_user("pos2-sec-cashier-b@example.com")
		self.cashier_ab = make_user("pos2-sec-cashier-ab@example.com")
		self.manager_a = make_user("pos2-sec-manager-a@example.com")
		self.scoped_admin_a = make_user("pos2-sec-sadmin-a@example.com")
		self.peer_scoped_admin_a = make_user("pos2-sec-sadmin-peer@example.com")
		self.global_admin = make_user("pos2-sec-gadmin@example.com")
		self.sys_mgr = make_user("pos2-sec-sysmgr@example.com", roles=["System Manager"])
		self.dual_role = make_user("pos2-sec-dual@example.com", roles=["Desk User"])
		self.website_user = make_user("pos2-sec-web@example.com")
		self.inactive_user = make_user("pos2-sec-inactive@example.com")
		self.role_only_user = make_user("pos2-sec-roleonly@example.com", roles=[ROLE_CASHIER])

		self.access_cashier_a = make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		self.access_cashier_b = make_user_access(self.cashier_b.name, ROLE_CASHIER, [self.outlet_b.name])
		self.access_cashier_ab = make_user_access(
			self.cashier_ab.name, ROLE_CASHIER, [self.outlet_a.name, self.outlet_b.name]
		)
		self.access_manager_a = make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		self.access_scoped_admin_a = make_user_access(
			self.scoped_admin_a.name, ROLE_ADMIN, [self.outlet_a.name], all_outlets=0
		)
		self.access_peer_scoped_admin_a = make_user_access(
			self.peer_scoped_admin_a.name, ROLE_ADMIN, [self.outlet_a.name], all_outlets=0
		)
		self.access_global_admin = make_user_access(
			self.global_admin.name, ROLE_ADMIN, [], all_outlets=1
		)
		# System Manager keeps global access even with a restrictive POS 2 User Access row.
		make_user_access(self.sys_mgr.name, ROLE_CASHIER, [self.outlet_a.name], is_active=1)
		make_user_access(self.dual_role.name, ROLE_CASHIER, [self.outlet_a.name], is_active=1)
		make_user_access(self.inactive_user.name, ROLE_CASHIER, [self.outlet_a.name], is_active=0)

		self.unit_a = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_a.name, "unit_name": "pcs"}
		).insert(ignore_permissions=True)
		self.unit_b = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_b.name, "unit_name": "pcs"}
		).insert(ignore_permissions=True)

		self.prod_a = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti A",
				"price": 10000,
			}
		).insert(ignore_permissions=True)
		self.prod_b = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_b.name,
				"product_name": "Roti B",
				"price": 12000,
			}
		).insert(ignore_permissions=True)

		self.supplier_a = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_a.name, "supplier_name": "Sup A"}
		).insert(ignore_permissions=True)
		self.supplier_b = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_b.name, "supplier_name": "Sup B"}
		).insert(ignore_permissions=True)

		self.exp_a = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_a.name,
				"category_name": "Listrik",
			}
		).insert(ignore_permissions=True)
		self.exp_b = frappe.get_doc(
			{
				"doctype": "POS 2 Expense Category",
				"outlet": self.outlet_b.name,
				"category_name": "Listrik",
			}
		).insert(ignore_permissions=True)

		self.shift_a = make_shift(self.outlet_a.name, self.cashier_a.name)
		self.shift_b = make_shift(self.outlet_b.name, self.cashier_b.name)
		self.order_a = make_order(self.outlet_a.name, self.cashier_a.name)
		self.order_b = make_order(self.outlet_b.name, self.cashier_b.name)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.flags.in_pos2_api = False
		frappe.local.flags.pop("redirect_location", None)
		frappe.db.rollback()
		frappe.clear_document_cache("POS 2 Settings", "POS 2 Settings")

	def test_cashier_scoped_to_assigned_outlet(self):
		from ropi_pos_2.security import (
			ROLE_ADMIN as SEC_ADMIN,
			ROLE_CASHIER as SEC_CASHIER,
			ROLE_MANAGER as SEC_MANAGER,
			get_allowed_outlets,
			get_permission_query_conditions,
			get_user_access,
			has_permission,
			require_global_admin,
			require_outlet_access,
		)

		self.assertEqual((SEC_ADMIN, SEC_MANAGER, SEC_CASHIER), (ROLE_ADMIN, ROLE_MANAGER, ROLE_CASHIER))

		access = get_user_access(self.cashier_a.name)
		self.assertIsNotNone(access)
		self.assertEqual(access["role_level"], ROLE_CASHIER)
		self.assertFalse(access["all_outlets"])
		self.assertFalse(access["is_global_admin"])
		self.assertEqual(access["outlets"], [self.outlet_a.name])

		self.assertEqual(get_allowed_outlets(self.cashier_a.name), [self.outlet_a.name])
		self.assertEqual(
			require_outlet_access(self.outlet_a.name, ROLE_CASHIER, user=self.cashier_a.name)["user"],
			self.cashier_a.name,
		)

		with self.assertRaises(frappe.PermissionError):
			require_outlet_access(self.outlet_b.name, ROLE_CASHIER, user=self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			require_outlet_access(self.outlet_a.name, ROLE_MANAGER, user=self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			require_global_admin(user=self.cashier_a.name)

		# Inactive, Guest, and role-only users without POS 2 User Access fail closed.
		for blocked_user in ("Guest", self.inactive_user.name, self.role_only_user.name):
			self.assertIsNone(get_user_access(blocked_user))
			self.assertEqual(get_allowed_outlets(blocked_user), [])
			self.assertEqual(get_permission_query_conditions(blocked_user, "POS 2 Product"), "1=0")
			self.assertIs(has_permission(self.prod_a, "read", blocked_user), False)
			with self.assertRaises(frappe.PermissionError):
				require_outlet_access(self.outlet_a.name, ROLE_CASHIER, user=blocked_user)

	def test_scoped_admin_blocked_from_global_actions(self):
		from ropi_pos_2.security import (
			get_allowed_outlets,
			get_permission_query_conditions,
			has_permission,
			require_global_admin,
			require_outlet_access,
		)

		self.assertEqual(get_allowed_outlets(self.scoped_admin_a.name), [self.outlet_a.name])
		require_outlet_access(self.outlet_a.name, ROLE_ADMIN, user=self.scoped_admin_a.name)

		with self.assertRaises(frappe.PermissionError):
			require_outlet_access(self.outlet_b.name, ROLE_ADMIN, user=self.scoped_admin_a.name)
		with self.assertRaises(frappe.PermissionError):
			require_global_admin(user=self.scoped_admin_a.name)

		apk_doc = frappe.get_doc(
			{
				"doctype": "POS 2 APK Release",
				"version_name": "9.0.0",
				"version_code": 900,
				"sha256": "0" * 64,
			}
		)
		self.assertEqual(get_permission_query_conditions(self.scoped_admin_a.name, "POS 2 APK Release"), "1=0")
		for ptype in ("read", "create", "write", "delete"):
			self.assertIs(has_permission(apk_doc, ptype, self.scoped_admin_a.name), False)

		self.assertIs(has_permission(self.outlet_a, "read", self.scoped_admin_a.name), True)
		self.assertIs(has_permission(self.outlet_a, "write", self.scoped_admin_a.name), True)
		self.assertIs(has_permission(self.outlet_a, "delete", self.scoped_admin_a.name), False)
		self.assertIs(has_permission(self.outlet_a, "create", self.scoped_admin_a.name), False)
		self.assertIs(has_permission(self.outlet_b, "read", self.scoped_admin_a.name), False)

	def test_global_admin_and_system_manager_have_full_access(self):
		from ropi_pos_2.security import (
			get_allowed_outlets,
			get_permission_query_conditions,
			has_permission,
			require_global_admin,
			require_outlet_access,
		)

		apk_doc = frappe.get_doc(
			{
				"doctype": "POS 2 APK Release",
				"version_name": "9.0.1",
				"version_code": 901,
				"sha256": "1" * 64,
			}
		)
		for admin_user in ("Administrator", self.sys_mgr.name, self.global_admin.name):
			self.assertIsNone(get_allowed_outlets(admin_user))
			self.assertTrue(require_global_admin(user=admin_user)["is_global_admin"])
			require_outlet_access(self.outlet_b.name, ROLE_ADMIN, user=admin_user)
			for doctype in EXPECTED_SCOPED_DOCTYPES:
				self.assertEqual(get_permission_query_conditions(admin_user, doctype), "")
			self.assertIs(has_permission(self.outlet_b, "create", admin_user), True)
			self.assertIs(has_permission(self.outlet_b, "delete", admin_user), True)
			self.assertIs(has_permission(apk_doc, "read", admin_user), True)
			self.assertIs(has_permission(apk_doc, "write", admin_user), True)
			self.assertIs(has_permission(self.supplier_b, "read", admin_user), True)

	def test_permission_query_conditions_and_has_permission_isolate_outlets(self):
		import ropi_pos_2.hooks as hooks
		from ropi_pos_2.security import get_permission_query_conditions, has_permission

		self.assertEqual(set(hooks.permission_query_conditions.keys()), set(EXPECTED_SCOPED_DOCTYPES))
		self.assertEqual(
			set(hooks.has_permission.keys()),
			set((*EXPECTED_SCOPED_DOCTYPES, "POS 2 Settings")),
		)
		self.assertNotIn("POS 2 Settings", hooks.permission_query_conditions)
		self.assertIn("POS 2 Settings", hooks.has_permission)
		self.assertIn("ropi_pos_2.desk_guard.block_desk_for_pos2_users", hooks.before_request)

		outlet_cond = get_permission_query_conditions(self.cashier_a.name, "POS 2 Outlet")
		self.assertIn("`tabPOS 2 Outlet`.name IN", outlet_cond)
		self.assertIn(self.outlet_a.name, outlet_cond)
		self.assertNotIn(self.outlet_b.name, outlet_cond)

		for doctype in ("POS 2 Product", "POS 2 Unit", "POS 2 Order", "POS 2 Shift"):
			cond = get_permission_query_conditions(self.cashier_a.name, doctype)
			self.assertIn(f"`tab{doctype}`.outlet IN", cond)
			self.assertIn(self.outlet_a.name, cond)

		# Cashier is denied Supplier and Expense Category entirely.
		for doctype, doc_a, doc_b in (
			("POS 2 Supplier", self.supplier_a, self.supplier_b),
			("POS 2 Expense Category", self.exp_a, self.exp_b),
		):
			self.assertEqual(get_permission_query_conditions(self.cashier_a.name, doctype), "1=0")
			self.assertIs(has_permission(doc_a, "read", self.cashier_a.name), False)
			self.assertIs(has_permission(doc_b, "read", self.cashier_a.name), False)
			self.assertIs(has_permission(doc_a, "read", self.manager_a.name), True)
			self.assertIs(has_permission(doc_b, "read", self.manager_a.name), False)

		# Cross-outlet checks return explicit bools.
		for doc_a, doc_b in (
			(self.prod_a, self.prod_b),
			(self.unit_a, self.unit_b),
			(self.order_a, self.order_b),
			(self.shift_a, self.shift_b),
		):
			self.assertIs(has_permission(doc_a, "read", self.cashier_a.name), True)
			self.assertIs(has_permission(doc_b, "read", self.cashier_a.name), False)
			self.assertIs(has_permission(doc_a, "read", self.manager_a.name), True)
			self.assertIs(has_permission(doc_b, "read", self.manager_a.name), False)

		# In-memory outlet spoofing on a persisted doc must still be denied.
		spoofed = frappe.get_doc("POS 2 Product", self.prod_b.name)
		spoofed.outlet = self.outlet_a.name
		self.assertIs(has_permission(spoofed, "write", self.manager_a.name), False)

		# frappe.get_list applies registered hooks end-to-end.
		frappe.set_user(self.cashier_a.name)
		self.assertEqual(
			frappe.get_list("POS 2 Outlet", filters={"name": ["in", [self.outlet_a.name, self.outlet_b.name]]}, pluck="name"),
			[self.outlet_a.name],
		)
		self.assertEqual(frappe.get_list("POS 2 Product", pluck="name"), [self.prod_a.name])
		self.assertEqual(frappe.get_list("POS 2 Unit", pluck="name"), [self.unit_a.name])

		frappe.set_user(self.manager_a.name)
		self.assertEqual(frappe.get_list("POS 2 Supplier", pluck="name"), [self.supplier_a.name])
		self.assertEqual(frappe.get_list("POS 2 Expense Category", pluck="name"), [self.exp_a.name])

		# Special characters in outlet identifiers are safely SQL-escaped.
		evil_outlet = "A' OR '1'='1"
		with patch(
			"ropi_pos_2.security.get_user_access",
			return_value={
				"user": self.cashier_a.name,
				"role_level": ROLE_CASHIER,
				"all_outlets": False,
				"outlets": [evil_outlet],
				"is_active": True,
				"is_global_admin": False,
				"is_system_manager": False,
			},
		):
			escaped_cond = get_permission_query_conditions(self.cashier_a.name, "POS 2 Product")
			self.assertIn(frappe.db.escape(evil_outlet), escaped_cond)

		# Queue counter also respects outlet isolation.
		qc_a = frappe.get_doc(
			{"doctype": "POS 2 Queue Counter", "outlet": self.outlet_a.name, "queue_date": today(), "last_number": 1}
		).insert(ignore_permissions=True)
		qc_b = frappe.get_doc(
			{"doctype": "POS 2 Queue Counter", "outlet": self.outlet_b.name, "queue_date": today(), "last_number": 2}
		).insert(ignore_permissions=True)
		self.assertIs(has_permission(qc_a, "read", self.cashier_a.name), True)
		self.assertIs(has_permission(qc_b, "read", self.cashier_a.name), False)

	def test_refund_code_doctype_is_manager_only_and_outlet_scoped(self):
		import ropi_pos_2.hooks as hooks
		from ropi_pos_2.security import (
			MANAGER_MIN_DOCTYPES,
			OUTLET_SCOPED_DOCTYPES,
			get_permission_query_conditions,
			has_permission,
		)

		self.assertIn("POS 2 Refund Code", OUTLET_SCOPED_DOCTYPES)
		self.assertIn("POS 2 Refund Code", MANAGER_MIN_DOCTYPES)
		self.assertIn("POS 2 Refund Code", hooks.permission_query_conditions)
		self.assertIn("POS 2 Refund Code", hooks.has_permission)
		self.assertEqual(get_permission_query_conditions(self.cashier_a.name, "POS 2 Refund Code"), "1=0")

		rc_a = frappe.get_doc(
			{"doctype": "POS 2 Refund Code", "outlet": self.outlet_a.name, "refund_code": "RFA001"}
		).insert(ignore_permissions=True)
		rc_b = frappe.get_doc(
			{"doctype": "POS 2 Refund Code", "outlet": self.outlet_b.name, "refund_code": "RFB001"}
		).insert(ignore_permissions=True)

		self.assertIs(has_permission(rc_a, "read", self.cashier_a.name), False)
		self.assertIs(has_permission(rc_b, "read", self.cashier_a.name), False)
		self.assertIs(has_permission(rc_a, "read", self.manager_a.name), True)
		self.assertIs(has_permission(rc_b, "read", self.manager_a.name), False)

	def test_cashier_direct_rest_write_blocked_on_order_and_shift(self):
		from ropi_pos_2.security import has_permission

		for doc_a, doc_b in ((self.order_a, self.order_b), (self.shift_a, self.shift_b)):
			self.assertIs(has_permission(doc_a, "read", self.cashier_a.name), True)
			for ptype in ("create", "write", "delete", "submit", "cancel"):
				self.assertIs(has_permission(doc_a, ptype, self.cashier_a.name), False)

			self.assertFalse(frappe.has_permission(doc_a.doctype, "create", doc=doc_a, user=self.cashier_a.name))
			self.assertFalse(frappe.has_permission(doc_a.doctype, "write", doc=doc_a, user=self.cashier_a.name))

			# Allowed only inside trusted server-side POS 2 API context (and still outlet-scoped).
			frappe.flags.in_pos2_api = True
			try:
				self.assertIs(has_permission(doc_a, "create", self.cashier_a.name), True)
				self.assertIs(has_permission(doc_a, "write", self.cashier_a.name), True)
				self.assertIs(has_permission(doc_b, "create", self.cashier_a.name), False)
			finally:
				frappe.flags.in_pos2_api = False

			# Managers keep normal outlet-scoped write access without the API flag.
			self.assertIs(has_permission(doc_a, "write", self.manager_a.name), True)
			self.assertIs(has_permission(doc_b, "write", self.manager_a.name), False)

	def test_user_access_privilege_escalation_blocked(self):
		from ropi_pos_2.security import get_permission_query_conditions, has_permission

		# Scoped SQL subset query must treat NULL outlet rows as out-of-scope.
		mgr_ua_cond = get_permission_query_conditions(self.manager_a.name, "POS 2 User Access")
		self.assertIn("(uao_out.outlet IS NULL OR uao_out.outlet NOT IN", mgr_ua_cond)

		# Manager can read self and list only self + cashiers strictly within managed outlets.
		self.assertIs(has_permission(self.access_manager_a, "read", self.manager_a.name), True)
		self.assertIs(has_permission(self.access_manager_a, "write", self.manager_a.name), False)
		self.assertIs(has_permission(self.access_cashier_a, "read", self.manager_a.name), True)
		self.assertIs(has_permission(self.access_cashier_a, "write", self.manager_a.name), True)
		self.assertIs(has_permission(self.access_cashier_b, "read", self.manager_a.name), False)
		self.assertIs(has_permission(self.access_cashier_ab, "read", self.manager_a.name), False)
		self.assertIs(has_permission(self.access_cashier_ab, "write", self.manager_a.name), False)
		self.assertIs(has_permission(self.access_scoped_admin_a, "read", self.manager_a.name), False)

		frappe.set_user(self.manager_a.name)
		visible = set(
			frappe.get_list(
				"POS 2 User Access",
				filters={
					"name": [
						"in",
						[
							self.access_manager_a.name,
							self.access_cashier_a.name,
							self.access_cashier_b.name,
							self.access_cashier_ab.name,
							self.access_scoped_admin_a.name,
							self.access_global_admin.name,
						],
					]
				},
				pluck="name",
			)
		)
		self.assertEqual(visible, {self.access_manager_a.name, self.access_cashier_a.name})

		# Manager may create a cashier strictly in Outlet A.
		frappe.set_user("Administrator")
		new_csh = make_user("pos2-sec-mgr-created@example.com")
		frappe.set_user(self.manager_a.name)
		created = frappe.get_doc(
			{
				"doctype": "POS 2 User Access",
				"user": new_csh.name,
				"role_level": ROLE_CASHIER,
				"outlets": [{"outlet": self.outlet_a.name}],
			}
		).insert()
		self.assertEqual(created.role_level, ROLE_CASHIER)

		# Manager cannot promote cashier to Manager/Admin or assign Outlet B even bypassing DocPerm.
		created.role_level = ROLE_MANAGER
		with self.assertRaises(frappe.PermissionError):
			created.save(ignore_permissions=True)

		created.reload()
		created.role_level = ROLE_ADMIN
		with self.assertRaises(frappe.PermissionError):
			created.save(ignore_permissions=True)

		created.reload()
		created.append("outlets", {"outlet": self.outlet_b.name})
		with self.assertRaises(frappe.PermissionError):
			created.save(ignore_permissions=True)

		# Manager cannot create a Manager record directly or edit a multi-outlet cashier.
		frappe.set_user("Administrator")
		other_user = make_user("pos2-sec-mgr-bad@example.com")
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc(
				{
					"doctype": "POS 2 User Access",
					"user": other_user.name,
					"role_level": ROLE_MANAGER,
					"outlets": [{"outlet": self.outlet_a.name}],
				}
			).insert(ignore_permissions=True)

		cross_doc = frappe.get_doc("POS 2 User Access", self.access_cashier_ab.name)
		cross_doc.is_active = 0
		with self.assertRaises(frappe.PermissionError):
			cross_doc.save(ignore_permissions=True)

		# Manager cannot edit their own record.
		self_doc = frappe.get_doc("POS 2 User Access", self.access_manager_a.name)
		self_doc.append("outlets", {"outlet": self.outlet_b.name})
		with self.assertRaises(frappe.PermissionError):
			self_doc.save(ignore_permissions=True)

		# Scoped Admin cannot grant all_outlets=1, edit/delete self, manage peer Admin,
		# promote to Admin, or touch Outlet B.
		frappe.set_user(self.scoped_admin_a.name)
		sadmin_self = frappe.get_doc("POS 2 User Access", self.access_scoped_admin_a.name)
		sadmin_self.all_outlets = 1
		self.assertIs(has_permission(sadmin_self, "write", self.scoped_admin_a.name), False)
		with self.assertRaises(frappe.PermissionError):
			sadmin_self.save(ignore_permissions=True)

		sadmin_self.reload()
		sadmin_self.is_active = 0
		self.assertIs(has_permission(sadmin_self, "write", self.scoped_admin_a.name), False)
		self.assertIs(has_permission(sadmin_self, "delete", self.scoped_admin_a.name), False)
		with self.assertRaises(frappe.PermissionError):
			sadmin_self.save(ignore_permissions=True)

		peer_admin = frappe.get_doc("POS 2 User Access", self.access_peer_scoped_admin_a.name)
		self.assertIs(has_permission(peer_admin, "read", self.scoped_admin_a.name), False)
		self.assertIs(has_permission(peer_admin, "write", self.scoped_admin_a.name), False)
		self.assertIs(has_permission(peer_admin, "delete", self.scoped_admin_a.name), False)
		peer_admin.is_active = 0
		with self.assertRaises(frappe.PermissionError):
			peer_admin.save(ignore_permissions=True)

		sadmin_visible = set(
			frappe.get_list(
				"POS 2 User Access",
				filters={
					"name": [
						"in",
						[
							self.access_scoped_admin_a.name,
							self.access_peer_scoped_admin_a.name,
							self.access_manager_a.name,
							self.access_cashier_a.name,
							self.access_cashier_b.name,
						],
					]
				},
				pluck="name",
			)
		)
		self.assertEqual(
			sadmin_visible,
			{self.access_scoped_admin_a.name, self.access_manager_a.name, self.access_cashier_a.name},
		)

		sadmin_cross = frappe.get_doc("POS 2 User Access", self.access_cashier_ab.name)
		sadmin_cross.is_active = 0
		self.assertIs(has_permission(sadmin_cross, "write", self.scoped_admin_a.name), False)
		with self.assertRaises(frappe.PermissionError):
			sadmin_cross.save(ignore_permissions=True)

		# Scoped Admin CAN manage Cashier and Manager strictly inside Outlet A.
		mgr_doc = frappe.get_doc("POS 2 User Access", self.access_manager_a.name)
		mgr_doc.is_active = 0
		mgr_doc.save()
		self.assertEqual(frappe.db.get_value("POS 2 User Access", mgr_doc.name, "is_active"), 0)

		# Scoped Admin CANNOT promote Manager to POS 2 Admin.
		mgr_doc.reload()
		mgr_doc.role_level = ROLE_ADMIN
		self.assertIs(has_permission(mgr_doc, "write", self.scoped_admin_a.name), False)
		with self.assertRaises(frappe.PermissionError):
			mgr_doc.save(ignore_permissions=True)

		# Restoring Outlet B addition must still fail.
		mgr_doc.reload()
		mgr_doc.append("outlets", {"outlet": self.outlet_b.name})
		with self.assertRaises(frappe.PermissionError):
			mgr_doc.save(ignore_permissions=True)

		# Reassigning POS 2 User Access.user is blocked via metadata, has_permission, and validate().
		self.assertEqual(frappe.get_meta("POS 2 User Access").get_field("user").set_only_once, 1)
		frappe.set_user(self.manager_a.name)
		spoof_read = frappe.get_doc("POS 2 User Access", self.access_cashier_b.name)
		spoof_read.user = self.manager_a.name
		self.assertIs(has_permission(spoof_read, "read", self.manager_a.name), False)

		hijack = frappe.get_doc("POS 2 User Access", self.access_cashier_a.name)
		hijack.user = self.website_user.name
		self.assertIs(has_permission(hijack, "write", self.manager_a.name), False)
		with self.assertRaises(frappe.CannotChangeConstantError):
			hijack.save(ignore_permissions=True)
		self.assertEqual(
			frappe.db.get_value("POS 2 User Access", self.access_cashier_a.name, "user"),
			self.cashier_a.name,
		)
		self.assertNotIn(ROLE_CASHIER, frappe.get_roles(self.website_user.name))

	def test_settings_requires_global_admin(self):
		from ropi_pos_2.security import has_permission

		settings = frappe.get_single("POS 2 Settings")
		for denied_user in ("Guest", self.cashier_a.name, self.manager_a.name, self.scoped_admin_a.name):
			for ptype in ("read", "write"):
				self.assertIs(has_permission(settings, ptype, denied_user), False)
				self.assertFalse(
					frappe.has_permission("POS 2 Settings", ptype, doc=settings, user=denied_user)
				)

		frappe.set_user(self.scoped_admin_a.name)
		scoped_settings = frappe.get_single("POS 2 Settings")
		scoped_settings.app_name = "Unauthorized Change"
		with self.assertRaises(frappe.PermissionError):
			scoped_settings.save()

		for admin_user in ("Administrator", self.sys_mgr.name, self.global_admin.name):
			self.assertIs(has_permission(settings, "read", admin_user), True)
			self.assertIs(has_permission(settings, "write", admin_user), True)
			frappe.set_user(admin_user)
			doc = frappe.get_single("POS 2 Settings")
			doc.app_name = f"ROPI {admin_user[:5]}"
			doc.save()
			self.assertEqual(
				frappe.db.get_single_value("POS 2 Settings", "app_name"),
				f"ROPI {admin_user[:5]}",
			)

	def test_outlet_training_and_active_require_global_admin(self):
		frappe.set_user(self.scoped_admin_a.name)
		outlet = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet.outlet_name = "Outlet A Renamed"
		outlet.save()
		self.assertEqual(
			frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "outlet_name"),
			"Outlet A Renamed",
		)

		frappe.set_user(self.scoped_admin_a.name)
		# is_active (permlevel 0) is rejected directly by validate().
		sadmin_active = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		sadmin_active.is_active = 0
		with self.assertRaises(frappe.PermissionError):
			sadmin_active.save()
		# is_training (permlevel 1) is stripped on save() for Admin Outlet and rejected if validate() runs directly.
		sadmin_training = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		sadmin_training.is_training = 1
		sadmin_training.save()
		self.assertEqual(
			frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "is_training"), 0
		)
		sadmin_training.is_training = 1
		with self.assertRaises(frappe.PermissionError):
			sadmin_training.validate()

		frappe.set_user(self.manager_a.name)
		# is_active (permlevel 0) is rejected directly by validate().
		mgr_active = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		mgr_active.is_active = 0
		with self.assertRaises(frappe.PermissionError):
			mgr_active.save()
		# is_training (permlevel 1) is stripped on save() and rejected if validate() runs directly.
		mgr_training = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		mgr_training.is_training = 1
		mgr_training.save()
		self.assertEqual(
			frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "is_training"), 0
		)
		mgr_training.is_training = 1
		with self.assertRaises(frappe.PermissionError):
			mgr_training.validate()

		for admin_user in (self.global_admin.name, self.sys_mgr.name):
			frappe.set_user(admin_user)
			doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
			doc.is_training = 1
			doc.is_active = 0
			doc.save()
			doc.is_training = 0
			doc.is_active = 1
			doc.save()

	def test_user_access_on_trash_blocks_non_global_actor(self):
		frappe.set_user(self.scoped_admin_a.name)
		for target_name in (
			self.access_peer_scoped_admin_a.name,
			self.access_global_admin.name,
			self.access_cashier_b.name,
		):
			doc = frappe.get_doc("POS 2 User Access", target_name)
			with self.assertRaises(frappe.PermissionError):
				doc.on_trash()
			with self.assertRaises(frappe.PermissionError):
				frappe.delete_doc("POS 2 User Access", target_name, ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		cross_doc = frappe.get_doc("POS 2 User Access", self.access_cashier_ab.name)
		with self.assertRaises(frappe.PermissionError):
			cross_doc.on_trash()

	def test_desk_guard_blocks_pos2_cashier_and_manager(self):
		from ropi_pos_2.desk_guard import block_desk_for_pos2_users, is_pos2_desk_blocked

		self.assertTrue(is_pos2_desk_blocked(self.cashier_a.name))
		self.assertTrue(is_pos2_desk_blocked(self.manager_a.name))
		# ADR-0002: Admin & Admin Outlet profiles allow Desk access (scoped to module Ropi POS 2).
		self.assertFalse(is_pos2_desk_blocked(self.scoped_admin_a.name))
		self.assertFalse(is_pos2_desk_blocked(self.global_admin.name))
		self.assertFalse(is_pos2_desk_blocked("Administrator"))
		self.assertFalse(is_pos2_desk_blocked(self.sys_mgr.name))
		self.assertFalse(is_pos2_desk_blocked("Guest"))
		self.assertFalse(is_pos2_desk_blocked(self.inactive_user.name))

		frappe.set_user(self.cashier_a.name)
		for path in ("/app", "/app/pos-2-product", "/desk", "/desk/home"):
			fake_req = SimpleNamespace(method="GET", path=path, headers={"Accept": "text/html"})
			with patch.object(frappe.local, "request", fake_req, create=True):
				with self.assertRaises(HTTPException) as ctx:
					block_desk_for_pos2_users()
			resp = ctx.exception.get_response(EnvironBuilder(path=path).get_environ())
			self.assertEqual(resp.status_code, 302)
			self.assertEqual(resp.headers.get("Location"), "/ropi-pos-2")

		# Non-GET, non-HTML, and non-Desk paths are allowed through.
		bypass_requests = [
			SimpleNamespace(method="POST", path="/app", headers={"Accept": "text/html"}),
			SimpleNamespace(method="GET", path="/app", headers={"Accept": "application/json"}),
			SimpleNamespace(method="GET", path="/ropi-pos-2", headers={"Accept": "text/html"}),
			SimpleNamespace(method="GET", path="/api/method/ping", headers={"Accept": "application/json"}),
			SimpleNamespace(method="GET", path="/apple", headers={"Accept": "text/html"}),
		]
		for fake_req in bypass_requests:
			with patch.object(frappe.local, "request", fake_req, create=True):
				block_desk_for_pos2_users()

		# Missing request object (CLI/tests) returns safely.
		with patch.object(frappe.local, "request", None, create=True):
			block_desk_for_pos2_users()

	def test_desk_guard_ignores_non_pos2_website_user(self):
		from ropi_pos_2.desk_guard import block_desk_for_pos2_users, is_pos2_desk_blocked

		self.assertFalse(is_pos2_desk_blocked(self.website_user.name))
		frappe.set_user(self.website_user.name)
		fake_req = SimpleNamespace(method="GET", path="/app", headers={"Accept": "text/html"})
		with patch.object(frappe.local, "request", fake_req, create=True):
			block_desk_for_pos2_users()

	def test_dual_role_preserves_redirect_to(self):
		from ropi_pos_2.desk_guard import resolve_login_redirect

		# Non-System Manager dual-role keeps non-Desk routes like /pos, while Desk paths
		# map directly to /ropi-pos-2 instead of bouncing on block_desk_for_pos2_users().
		self.assertEqual(
			resolve_login_redirect(self.dual_role.name, redirect_to="/pos"),
			"/pos",
		)
		self.assertEqual(
			resolve_login_redirect(self.dual_role.name, redirect_to="/app/pos-2-order"),
			"/ropi-pos-2",
		)
		self.assertEqual(
			resolve_login_redirect(self.dual_role.name, redirect_to="/desk/home"),
			"/ropi-pos-2",
		)
		self.assertEqual(
			resolve_login_redirect(self.sys_mgr.name, redirect_to="/app/pos-2-order"),
			"/app/pos-2-order",
		)
		self.assertEqual(
			resolve_login_redirect(self.sys_mgr.name, redirect_to="/app/user"),
			"/app/user",
		)
		self.assertEqual(
			resolve_login_redirect(self.cashier_a.name, redirect_to="/app/pos-2-order"),
			"/ropi-pos-2",
		)
		self.assertEqual(
			resolve_login_redirect(self.cashier_a.name, redirect_to="/ropi-pos-2/shifts", from_pos2_login=True),
			"/ropi-pos-2/shifts",
		)
		self.assertEqual(
			resolve_login_redirect(self.dual_role.name, redirect_to=None, from_pos2_login=True),
			"/ropi-pos-2",
		)

		# External / malformed URLs must be rejected (open-redirect protection).
		for bad_target in (
			"https://evil.example",
			"http://evil.example/app",
			"//evil.example",
			"/\\evil.example",
			"javascript:alert(1)",
			"/ok\r\nX-Injected: 1",
		):
			self.assertEqual(
				resolve_login_redirect(self.cashier_a.name, redirect_to=bad_target, from_pos2_login=True),
				"/ropi-pos-2",
			)
			self.assertEqual(
				resolve_login_redirect(self.dual_role.name, redirect_to=bad_target),
				"/ropi-pos-2",
			)
			self.assertEqual(
				resolve_login_redirect(self.sys_mgr.name, redirect_to=bad_target),
				"/app",
			)


class TestDeskGuardWSGI(IntegrationTestCase):
	"""Runs in its own class so committing temporary rows for a fresh WSGI DB connection
	does not persist TestSecurityAndDeskGuard fixtures."""

	def test_desk_guard_wsgi_returns_302_redirect_for_pos2_user_only(self):
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		outlet_code = "WSGI-A"
		pos2_email = "pos2-wsgi-cashier@example.com"
		web_email = "pos2-wsgi-web@example.com"
		sid_hashes: list[str] = []

		try:
			frappe.set_user("Administrator")
			outlet = make_outlet(outlet_code, "WSGI Outlet A")
			pos2_user = make_user(pos2_email)
			web_user = make_user(web_email)
			make_user_access(pos2_user.name, ROLE_CASHIER, [outlet.name])
			pos2_sess = Session(
				user=pos2_user.name, resume=False, full_name=pos2_user.first_name, user_type=pos2_user.user_type
			)
			web_sess = Session(
				user=web_user.name, resume=False, full_name=web_user.first_name, user_type=web_user.user_type
			)
			pos2_sid = pos2_sess.sid
			web_sid = web_sess.sid
			sid_hashes.extend([pos2_sess.sid_hash, web_sess.sid_hash])
			frappe.db.commit()

			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				pos2_client = Client(frappe.app.application, Response)
				pos2_client.set_cookie("sid", pos2_sid, domain="localhost")
				pos2_app_resp = pos2_client.get(
					"/app",
					headers={"Accept": "text/html", "X-Frappe-Site-Name": site},
				)
				self.assertEqual(frappe.session.user, pos2_email)
				pos2_desk_resp = pos2_client.get(
					"/desk",
					headers={"Accept": "text/html", "X-Frappe-Site-Name": site},
				)
				self.assertEqual(frappe.session.user, pos2_email)

				web_client = Client(frappe.app.application, Response)
				web_client.set_cookie("sid", web_sid, domain="localhost")
				web_resp = web_client.get(
					"/desk",
					headers={"Accept": "text/html", "X-Frappe-Site-Name": site},
				)
				self.assertEqual(frappe.session.user, web_email)

			self.assertEqual(pos2_app_resp.status_code, 302)
			self.assertEqual(pos2_app_resp.headers.get("Location"), "/ropi-pos-2")
			self.assertEqual(pos2_desk_resp.status_code, 302)
			self.assertEqual(pos2_desk_resp.headers.get("Location"), "/ropi-pos-2")
			self.assertNotEqual(web_resp.headers.get("Location"), "/ropi-pos-2")
		finally:
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user("Administrator")
			for sid_hash in sid_hashes:
				frappe.cache.hdel("session", sid_hash)
			for email in (pos2_email, web_email):
				frappe.db.delete("Sessions", {"user": email})
			if frappe.db.exists("POS 2 User Access", pos2_email):
				frappe.delete_doc("POS 2 User Access", pos2_email, ignore_permissions=True, force=True)
			for email in (pos2_email, web_email):
				if frappe.db.exists("User", email):
					frappe.delete_doc("User", email, ignore_permissions=True, force=True)
			if frappe.db.exists("POS 2 Outlet", outlet_code):
				frappe.delete_doc("POS 2 Outlet", outlet_code, ignore_permissions=True, force=True)
			frappe.db.commit()
