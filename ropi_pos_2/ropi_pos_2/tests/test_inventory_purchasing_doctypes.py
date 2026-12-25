from pathlib import Path
from unittest.mock import patch

import frappe
import frappe.app
from frappe.sessions import clear_sessions
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, cint, today
from frappe.utils.password import update_password
from werkzeug.test import Client
from werkzeug.wrappers import Response

from ropi_pos_2.api import admin, cashier, shifts
from ropi_pos_2.api.common import (
	clone_private_file_for_outlet,
	next_document_number,
	reattach_outlet_file,
	save_private_outlet_file,
	validate_outlet_media_url,
)
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.inventory_engine import apply_stock_movements
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import (
	PDF_BYTES,
	PNG_BYTES,
	_disk_path,
	activate_outlet_price_list,
	make_product,
)
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.security import get_permission_query_conditions, has_permission

GROUP_C_MAIN_DOCTYPES = (
	"POS 2 Stock Ledger",
	"POS 2 HPP History",
	"POS 2 Stock Entry",
	"POS 2 Purchase Order",
	"POS 2 Purchase Receipt",
	"POS 2 Purchase Payment",
	"POS 2 Expense",
)
GROUP_C_CHILD_DOCTYPES = (
	"POS 2 Stock Entry Item",
	"POS 2 Purchase Order Item",
	"POS 2 Purchase Receipt Item",
)
APPEND_ONLY_DOCTYPES = ("POS 2 Stock Ledger", "POS 2 HPP History")


def make_supplier(outlet: str, name: str, **overrides):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Supplier",
			"outlet": outlet,
			"supplier_name": name,
			"is_active": 1,
			**overrides,
		}
	).insert(ignore_permissions=True)


def make_expense_category(outlet: str, name: str):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Expense Category",
			"outlet": outlet,
			"category_name": name,
			"is_active": 1,
		}
	).insert(ignore_permissions=True)


def make_po(outlet: str, supplier: str, product: str, **overrides):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Purchase Order",
			"outlet": outlet,
			"supplier": supplier,
			"order_date": today(),
			"status": "Ordered",
			"grand_total": 50000,
			"outstanding_amount": 50000,
			"items": [{"product": product, "qty": 5, "unit_cost": 10000, "line_total": 50000}],
			**overrides,
		}
	).insert(ignore_permissions=True)


def make_receipt(outlet: str, supplier: str, product: str, **overrides):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Purchase Receipt",
			"outlet": outlet,
			"supplier": supplier,
			"receipt_date": today(),
			"status": "Posted",
			"grand_total": 50000,
			"outstanding_amount": 50000,
			"items": [{"product": product, "qty": 5, "unit_cost": 10000, "line_total": 50000}],
			**overrides,
		}
	).insert(ignore_permissions=True)


def _index_columns(doctype: str) -> list[list[str]]:
	rows = frappe.db.sql(f"SHOW INDEX FROM `tab{doctype}`", as_dict=True)
	grouped: dict[str, list[tuple[int, str]]] = {}
	for row in rows:
		grouped.setdefault(row["Key_name"], []).append((row["Seq_in_index"], row["Column_name"]))
	return [[col for _, col in sorted(cols)] for cols in grouped.values()]


class TestInventoryPurchasingDoctypes(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")
		self.outlet_a = make_outlet(
			"INV-A", "Inventory Outlet A", require_shift=1, allow_negative_stock=0, enable_queue_number=1
		)
		self.outlet_b = make_outlet("INV-B", "Inventory Outlet B")
		self.training_outlet = make_outlet("INV-TRN", "Training Inventory", is_training=1)

		self.cashier_a = make_user("pos2-inv-cashier-a@example.com")
		self.manager_a = make_user("pos2-inv-manager-a@example.com")
		self.manager_b = make_user("pos2-inv-manager-b@example.com")
		self.scoped_admin_a = make_user("pos2-inv-sadmin-a@example.com")
		self.global_admin = make_user("pos2-inv-gadmin@example.com")
		self.sys_mgr = make_user("pos2-inv-sysmgr@example.com", roles=["System Manager"])

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.scoped_admin_a.name, ROLE_ADMIN, [self.outlet_a.name], all_outlets=0)
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		self.prod_a1 = make_product(self.outlet_a.name, "Roti A1", price=12000, hpp=5000, track_stock=1, current_stock=10)
		self.prod_a2 = make_product(self.outlet_a.name, "Kopi A2", price=18000, hpp=7000, track_stock=0, current_stock=0)
		self.prod_b1 = make_product(self.outlet_b.name, "Roti B1", price=15000, hpp=6000, track_stock=1, current_stock=10)
		activate_outlet_price_list(self.outlet_a.name, products=[self.prod_a1, self.prod_a2])
		self.sup_a = make_supplier(self.outlet_a.name, "Supplier A")
		self.sup_a2 = make_supplier(self.outlet_a.name, "Supplier A2")
		self.sup_b = make_supplier(self.outlet_b.name, "Supplier B")
		self.exp_cat_a = make_expense_category(self.outlet_a.name, "Listrik")
		self.exp_cat_b = make_expense_category(self.outlet_b.name, "Air")
		self.pm_a = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "Tunai",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		self._created_file_paths: list[Path] = []

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.flags.pop("in_pos2_training_reset", None)
		frappe.db.rollback()
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()

	def _track(self, file_url: str | None) -> None:
		if file_url:
			self._created_file_paths.append(_disk_path(file_url))

	def test_metadata_indexes_and_permissions(self):
		for doctype in (*GROUP_C_MAIN_DOCTYPES, *GROUP_C_CHILD_DOCTYPES):
			self.assertTrue(frappe.db.exists("DocType", doctype), f"Missing DocType {doctype}")

		for doctype in GROUP_C_MAIN_DOCTYPES:
			meta = frappe.get_meta(doctype)
			self.assertEqual(meta.get_field("outlet").set_only_once, 1, doctype)
			self.assertEqual([p for p in meta.permissions if p.role == ROLE_CASHIER], [], doctype)

		for doctype in APPEND_ONLY_DOCTYPES:
			meta = frappe.get_meta(doctype)
			for role in (ROLE_MANAGER, ROLE_ADMIN):
				perms = [p for p in meta.permissions if p.role == role]
				self.assertTrue(perms, f"Missing {role} perm on {doctype}")
				self.assertTrue(all(p.read and not p.create and not p.write and not p.delete for p in perms))

		po_meta = frappe.get_meta("POS 2 Purchase Order")
		self.assertEqual(po_meta.get_field("hq_sales_order").fieldtype, "Data")

		expected_indexes = {
			"POS 2 Stock Ledger": [
				["outlet", "product", "posting_datetime"],
				["outlet", "voucher_type", "voucher_no"],
			],
			"POS 2 HPP History": [["outlet", "product", "changed_at"]],
			"POS 2 Stock Entry": [["outlet", "posting_datetime"]],
			"POS 2 Purchase Order": [
				["outlet", "order_date"],
				["outlet", "supplier"],
				["outlet", "status"],
			],
			"POS 2 Purchase Receipt": [
				["outlet", "receipt_date"],
				["outlet", "purchase_order"],
			],
			"POS 2 Purchase Payment": [
				["outlet", "payment_date"],
				["outlet", "purchase_order"],
				["outlet", "purchase_receipt"],
			],
			"POS 2 Expense": [["outlet", "expense_date"]],
		}
		for doctype, col_lists in expected_indexes.items():
			actual = _index_columns(doctype)
			for expected_cols in col_lists:
				self.assertIn(expected_cols, actual, f"Missing index {expected_cols} on {doctype}: {actual}")

	def test_two_layer_security_and_append_only_permissions(self):
		ledger_a = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Ledger",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"posting_datetime": "2026-12-21 10:00:00",
				"voucher_type": "POS 2 Stock Entry",
				"voucher_no": "SE-TEST-1",
				"qty_change": 2,
				"balance_after": 12,
			}
		).insert(ignore_permissions=True)
		hpp_a = frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"old_hpp": 5000,
				"new_hpp": 5500,
				"source": "Manual",
			}
		).insert(ignore_permissions=True)
		po_a = make_po(self.outlet_a.name, self.sup_a.name, self.prod_a1.name)
		po_b = make_po(self.outlet_b.name, self.sup_b.name, self.prod_b1.name)

		for doctype in GROUP_C_MAIN_DOCTYPES:
			self.assertEqual(get_permission_query_conditions(self.cashier_a.name, doctype), "1=0")
			candidate = frappe.new_doc(doctype)
			candidate.outlet = self.outlet_a.name
			for ptype in ("read", "create", "write", "delete"):
				self.assertFalse(has_permission(candidate, ptype, self.cashier_a.name), f"{doctype} {ptype}")
			cond_mgr = get_permission_query_conditions(self.manager_a.name, doctype)
			self.assertIn(f"`tab{doctype}`.outlet IN", cond_mgr)
			self.assertIn(self.outlet_a.name, cond_mgr)
			self.assertNotIn(self.outlet_b.name, cond_mgr)

		self.assertTrue(has_permission(po_a, "read", self.manager_a.name))
		self.assertTrue(has_permission(po_a, "write", self.manager_a.name))
		self.assertFalse(has_permission(po_b, "read", self.manager_a.name))

		# Ledgers remain read-only for Manager, scoped Admin, and global POS 2 Admin.
		for doc in (ledger_a, hpp_a):
			for user in (self.manager_a.name, self.scoped_admin_a.name, self.global_admin.name):
				self.assertTrue(has_permission(doc, "read", user))
				for ptype in ("create", "write", "delete"):
					self.assertFalse(has_permission(doc, ptype, user), f"{user} {doc.doctype} {ptype}")
			self.assertTrue(has_permission(doc, "write", self.sys_mgr.name))
			self.assertTrue(has_permission(doc, "delete", self.sys_mgr.name))

	def test_controller_validations_and_append_only_guards(self):
		# Append-only Stock Ledger & HPP History (plus non-negative cost/HPP checks).
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Stock Ledger",
					"outlet": self.outlet_a.name,
					"product": self.prod_a1.name,
					"posting_datetime": "2026-12-21 10:00:00",
					"voucher_type": "POS 2 Stock Entry",
					"voucher_no": "SE-NEG-COST",
					"qty_change": 1,
					"unit_cost": -1,
				}
			).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Stock Ledger",
					"outlet": self.outlet_a.name,
					"product": self.prod_a1.name,
					"posting_datetime": "2026-12-21 10:00:00",
					"voucher_type": "POS 2 Stock Entry",
					"voucher_no": "SE-NEG-HPP",
					"qty_change": 1,
					"hpp_after": -1,
				}
			).insert(ignore_permissions=True)
		for bad_hpp in ({"old_hpp": -1, "new_hpp": 100}, {"old_hpp": 100, "new_hpp": -1}):
			with self.assertRaises(frappe.ValidationError):
				frappe.get_doc(
					{
						"doctype": "POS 2 HPP History",
						"outlet": self.outlet_a.name,
						"product": self.prod_a1.name,
						"source": "Manual",
						**bad_hpp,
					}
				).insert(ignore_permissions=True)

		ledger = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Ledger",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"posting_datetime": "2026-12-21 10:00:00",
				"voucher_type": "POS 2 Stock Entry",
				"voucher_no": "SE-1",
				"qty_change": 1,
			}
		).insert(ignore_permissions=True)
		ledger.notes = "edit"
		with self.assertRaises(frappe.ValidationError):
			ledger.save(ignore_permissions=True)

		hpp = frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": self.prod_a1.name,
				"old_hpp": 5000,
				"new_hpp": 6000,
				"source": "Stock In",
			}
		).insert(ignore_permissions=True)
		hpp.notes = "edit"
		with self.assertRaises(frappe.ValidationError):
			hpp.save(ignore_permissions=True)

		frappe.set_user(self.sys_mgr.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("POS 2 Stock Ledger", ledger.name, ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("POS 2 HPP History", hpp.name, ignore_permissions=True)
		frappe.flags.in_pos2_training_reset = True
		try:
			frappe.delete_doc("POS 2 Stock Ledger", ledger.name, ignore_permissions=True)
			frappe.delete_doc("POS 2 HPP History", hpp.name, ignore_permissions=True)
		finally:
			frappe.flags.pop("in_pos2_training_reset", None)
		frappe.set_user("Administrator")

		# Cross-outlet and invalid date/amount checks.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Stock Entry",
					"outlet": self.outlet_a.name,
					"entry_type": "Stock In",
					"items": [{"product": self.prod_b1.name, "qty": 1, "unit_cost": 1000}],
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			make_po(self.outlet_a.name, self.sup_b.name, self.prod_a1.name)
		with self.assertRaises(frappe.ValidationError):
			make_po(
				self.outlet_a.name,
				self.sup_a.name,
				self.prod_a1.name,
				items=[{"product": self.prod_a1.name, "qty": 0, "unit_cost": 10000, "line_total": 0}],
			)
		with self.assertRaises(frappe.ValidationError):
			make_po(
				self.outlet_a.name,
				self.sup_a.name,
				self.prod_a1.name,
				order_date=today(),
				expected_date=add_days(today(), -1),
			)

		po_a = make_po(self.outlet_a.name, self.sup_a.name, self.prod_a1.name)
		with self.assertRaises(frappe.ValidationError):
			make_receipt(self.outlet_a.name, self.sup_a2.name, self.prod_a1.name, purchase_order=po_a.name)
		with self.assertRaises(frappe.ValidationError):
			make_receipt(
				self.outlet_a.name,
				self.sup_a.name,
				self.prod_a1.name,
				items=[{"product": self.prod_a1.name, "qty": 0, "unit_cost": 1000}],
			)
		rec_a = make_receipt(self.outlet_a.name, self.sup_a.name, self.prod_a1.name, purchase_order=po_a.name)
		rec_standalone = make_receipt(self.outlet_a.name, self.sup_a.name, self.prod_a1.name)

		# Payment validation matrix.
		for bad in (
			{"amount": 0, "purchase_order": po_a.name},
			{"amount": -100, "purchase_order": po_a.name},
			{"amount": 1000},
			{"amount": 1000, "supplier": self.sup_a2.name, "purchase_order": po_a.name},
			{"amount": 1000, "supplier": self.sup_a2.name, "purchase_receipt": rec_a.name},
			{"amount": 1000, "purchase_order": po_a.name, "purchase_receipt": rec_standalone.name},
		):
			with self.assertRaises(frappe.ValidationError, msg=f"Should reject {bad}"):
				frappe.get_doc(
					{
						"doctype": "POS 2 Purchase Payment",
						"outlet": self.outlet_a.name,
						"supplier": self.sup_a.name,
						"payment_date": today(),
						"payment_method_name": "Transfer",
						**bad,
					}
				).insert(ignore_permissions=True)

		pay_ok = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po_a.name,
				"purchase_receipt": rec_a.name,
				"payment_date": today(),
				"amount": 20000,
				"payment_method_name": "Transfer",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(pay_ok.amount, 20000)

		# Expense validation.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Expense",
					"outlet": self.outlet_a.name,
					"expense_date": today(),
					"category": self.exp_cat_b.name,
					"description": "Cross outlet",
					"amount": 10000,
					"payment_method_name": "Tunai",
				}
			).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Expense",
					"outlet": self.outlet_a.name,
					"expense_date": today(),
					"category": self.exp_cat_a.name,
					"description": "Zero amount",
					"amount": 0,
					"payment_method_name": "Tunai",
				}
			).insert(ignore_permissions=True)

	def test_proof_media_target_hardening_and_reattach(self):
		# Reject missing target and non-manager-only targets.
		for target_dt, target_name in (
			(None, None),
			("POS 2 Outlet", self.outlet_a.name),
			("POS 2 Product", self.prod_a1.name),
		):
			with self.assertRaises(frappe.PermissionError, msg=f"Should reject {target_dt}"):
				save_private_outlet_file(
					self.outlet_a.name,
					"bad.pdf",
					PDF_BYTES,
					purpose="proof",
					attached_to_doctype=target_dt,
					attached_to_name=target_name,
				)

		# Cross-outlet supplier rejected.
		with self.assertRaises(frappe.PermissionError):
			save_private_outlet_file(
				self.outlet_a.name,
				"cross.pdf",
				PDF_BYTES,
				purpose="proof",
				attached_to_doctype="POS 2 Supplier",
				attached_to_name=self.sup_b.name,
			)

		# Outlet-attached file rejected by validate_outlet_media_url(purpose="proof").
		outlet_img = save_private_outlet_file(self.outlet_a.name, "logo.png", PNG_BYTES, purpose="image")
		self._track(outlet_img["file_url"])
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_a.name, outlet_img["file_url"], purpose="proof")

		proof = save_private_outlet_file(
			self.outlet_a.name,
			"bukti.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=self.sup_a.name,
		)
		self._track(proof["file_url"])
		self.assertEqual(frappe.db.get_value("File", proof["name"], "is_private"), 1)
		self.assertEqual(frappe.db.get_value("File", proof["name"], "owner"), "Administrator")
		self.assertEqual(
			validate_outlet_media_url(self.outlet_a.name, proof["file_url"], purpose="proof"),
			proof["file_url"],
		)

		with self.assertRaises(frappe.PermissionError):
			reattach_outlet_file(
				self.outlet_a.name, proof["file_url"], "POS 2 Product", self.prod_a1.name, purpose="proof"
			)
		# Catalog image helpers must reject manager-only doctypes and proof PNGs.
		proof_png = save_private_outlet_file(
			self.outlet_a.name,
			"proof.png",
			PNG_BYTES + b"mgr-proof",
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=self.sup_a.name,
		)
		self._track(proof_png["file_url"])
		with self.assertRaises(frappe.PermissionError):
			save_private_outlet_file(
				self.outlet_a.name,
				"img.png",
				PNG_BYTES,
				purpose="image",
				attached_to_doctype="POS 2 Supplier",
				attached_to_name=self.sup_a.name,
			)
		with self.assertRaises(frappe.PermissionError):
			reattach_outlet_file(
				self.outlet_a.name, outlet_img["file_url"], "POS 2 Supplier", self.sup_a.name, purpose="image"
			)
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_a.name, proof_png["file_url"], purpose="image")
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_b.name, proof_png["file_url"], purpose="proof")
		with self.assertRaises(frappe.PermissionError):
			clone_private_file_for_outlet(
				proof_png["file_url"],
				self.outlet_b.name,
				"POS 2 Supplier",
				self.sup_b.name,
				source_outlet=self.outlet_a.name,
			)
		with self.assertRaises(frappe.ValidationError):
			clone_private_file_for_outlet(
				proof_png["file_url"],
				self.outlet_b.name,
				"POS 2 Product",
				self.prod_b1.name,
				source_outlet=self.outlet_a.name,
			)
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_b.name, proof["file_url"], purpose="proof")
		with self.assertRaises(frappe.PermissionError):
			frappe.get_doc("File", proof["name"]).check_permission("read")
		frappe.set_user("Administrator")

		po_a = make_po(self.outlet_a.name, self.sup_a.name, self.prod_a1.name)
		pay_a = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po_a.name,
				"payment_date": today(),
				"amount": 15000,
				"payment_method_name": "Transfer",
				"proof_file": proof["file_url"],
			}
		).insert(ignore_permissions=True)
		pay_a2 = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"outlet": self.outlet_a.name,
				"supplier": self.sup_a.name,
				"purchase_order": po_a.name,
				"payment_date": today(),
				"amount": 5000,
				"payment_method_name": "Transfer",
			}
		).insert(ignore_permissions=True)
		reattach_outlet_file(
			self.outlet_a.name, proof["file_url"], "POS 2 Purchase Payment", pay_a.name, purpose="proof"
		)
		self.assertEqual(frappe.db.get_value("File", proof["name"], "attached_to_doctype"), "POS 2 Purchase Payment")
		self.assertEqual(frappe.db.get_value("File", proof["name"], "attached_to_name"), pay_a.name)
		# Reattaching to the same target is idempotent; reusing on a different payment is rejected.
		reattach_outlet_file(
			self.outlet_a.name, proof["file_url"], "POS 2 Purchase Payment", pay_a.name, purpose="proof"
		)
		with self.assertRaises(frappe.PermissionError):
			reattach_outlet_file(
				self.outlet_a.name, proof["file_url"], "POS 2 Purchase Payment", pay_a2.name, purpose="proof"
			)

	def test_inventory_engine_weighted_hpp_ledger_and_guards(self):
		# Weighted average: (10 * 5000 + 5 * 8000) / 15 = 6000.
		res1 = apply_stock_movements(
			self.outlet_a.name,
			[{"product": self.prod_a1.name, "qty_change": 5, "unit_cost": 8000}],
			voucher_type="POS 2 Purchase Receipt",
			voucher_no="PR-1",
			update_hpp=True,
			hpp_source="Purchase Receipt",
		)
		self.assertEqual(res1[0]["balance_after"], 15.0)
		self.assertEqual(res1[0]["hpp_after"], 6000.0)
		self.assertIsNotNone(res1[0]["ledger_name"])
		self.assertIsNotNone(res1[0]["hpp_history_name"])

		# Incoming at same HPP writes Stock Ledger but NO HPP History.
		res2 = apply_stock_movements(
			self.outlet_a.name,
			[{"product": self.prod_a1.name, "qty_change": 5, "unit_cost": 6000}],
			voucher_type="POS 2 Purchase Receipt",
			voucher_no="PR-2",
			update_hpp=True,
			hpp_source="Purchase Receipt",
		)
		self.assertEqual(res2[0]["balance_after"], 20.0)
		self.assertIsNotNone(res2[0]["ledger_name"])
		self.assertIsNone(res2[0]["hpp_history_name"])

		# Non-positive old_stock replaces HPP directly; ROUND_HALF_UP checked on subsequent movement.
		zero_prod = make_product(self.outlet_a.name, "Roti Kosong", price=10000, hpp=4000, track_stock=1, current_stock=-2)
		res_neg = apply_stock_movements(
			self.outlet_a.name,
			[
				{"product": zero_prod.name, "qty_change": 3, "unit_cost": 1000},
				{"product": zero_prod.name, "qty_change": 2, "unit_cost": 1001},
			],
			voucher_type="POS 2 Stock Entry",
			voucher_no="SE-RND",
			update_hpp=True,
			hpp_source="Stock In",
		)
		self.assertEqual(res_neg[0]["balance_after"], 1.0)
		self.assertEqual(res_neg[0]["hpp_after"], 1000.0)
		# (1 * 1000 + 2 * 1001) / 3 = 1000.666... -> 1001.
		self.assertEqual(res_neg[1]["balance_after"], 3.0)
		self.assertEqual(res_neg[1]["hpp_after"], 1001.0)

		# allow_negative=False rejects deficit with product name and quantities.
		with self.assertRaises(frappe.ValidationError) as ctx:
			apply_stock_movements(
				self.outlet_a.name,
				[{"product": zero_prod.name, "qty_change": -5}],
				voucher_type="POS 2 Stock Entry",
				voucher_no="SE-NEG",
				allow_negative=False,
			)
		self.assertIn("Roti Kosong", str(ctx.exception))

		# Untracked product intrinsically skips stock/ledger while still updating HPP.
		res_untracked = apply_stock_movements(
			self.outlet_a.name,
			[{"product": self.prod_a2.name, "qty_change": 4, "unit_cost": 9500}],
			voucher_type="POS 2 Purchase Receipt",
			voucher_no="PR-U1",
			update_hpp=True,
			hpp_source="Purchase Receipt",
		)
		self.assertIsNone(res_untracked[0]["ledger_name"])
		self.assertIsNotNone(res_untracked[0]["hpp_history_name"])
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a2.name, "current_stock"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a2.name, "hpp"), 9500)

		# unit_cost=0 updates HPP downward; qty_change=0 skips ledger and HPP history.
		zero_cost_prod = make_product(
			self.outlet_a.name, "Roti Bonus", price=10000, hpp=4000, track_stock=1, current_stock=2
		)
		res_zero = apply_stock_movements(
			self.outlet_a.name,
			[
				{"product": zero_cost_prod.name, "qty_change": 2, "unit_cost": 0},
				{"product": zero_cost_prod.name, "qty_change": 0, "unit_cost": 9999},
			],
			voucher_type="POS 2 Stock Entry",
			voucher_no="SE-ZERO",
			update_hpp=True,
			hpp_source="Stock In",
		)
		self.assertEqual(res_zero[0]["balance_after"], 4.0)
		self.assertEqual(res_zero[0]["hpp_after"], 2000.0)
		self.assertIsNone(res_zero[1]["ledger_name"])
		self.assertIsNone(res_zero[1]["hpp_history_name"])
		self.assertEqual(frappe.db.get_value("POS 2 Product", zero_cost_prod.name, "hpp"), 2000)

		# Savepoint rollback: failure on movement #2 leaves movement #1 completely unwound.
		before_stock = frappe.db.get_value("POS 2 Product", self.prod_a1.name, "current_stock")
		before_hpp = frappe.db.get_value("POS 2 Product", self.prod_a1.name, "hpp")
		before_ledger_cnt = frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name})
		before_hpp_cnt = frappe.db.count("POS 2 HPP History", {"outlet": self.outlet_a.name})
		with self.assertRaises(frappe.ValidationError):
			apply_stock_movements(
				self.outlet_a.name,
				[
					{"product": self.prod_a1.name, "qty_change": 5, "unit_cost": 12000},
					{"product": zero_cost_prod.name, "qty_change": -99},
				],
				voucher_type="POS 2 Stock Entry",
				voucher_no="SE-ROLLBACK",
				allow_negative=False,
				update_hpp=True,
				hpp_source="Stock In",
			)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a1.name, "current_stock"), before_stock)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a1.name, "hpp"), before_hpp)
		self.assertEqual(frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name}), before_ledger_cnt)
		self.assertEqual(frappe.db.count("POS 2 HPP History", {"outlet": self.outlet_a.name}), before_hpp_cnt)

		# Reject bool, negative cost, NaN/Inf, extreme values, bad movements/notes, and cross-outlet product.
		for bad_mov in (
			[{"product": self.prod_a1.name, "qty_change": True}],
			[{"product": self.prod_a1.name, "qty_change": 1, "unit_cost": -100}],
			[{"product": self.prod_a1.name, "qty_change": float("nan")}],
			[{"product": self.prod_a1.name, "qty_change": float("inf")}],
			[{"product": self.prod_a1.name, "qty_change": "1e19"}],
			"not-a-list",
		):
			with self.assertRaises(frappe.ValidationError):
				apply_stock_movements(
					self.outlet_a.name, bad_mov, voucher_type="POS 2 Stock Entry", voucher_no="SE-BAD"
				)
		with self.assertRaises(frappe.ValidationError):
			apply_stock_movements(
				self.outlet_a.name, [], voucher_type="POS 2 Stock Entry", voucher_no="SE-BAD", notes=123
			)
		with self.assertRaises(frappe.PermissionError):
			apply_stock_movements(
				self.outlet_a.name,
				[{"product": self.prod_b1.name, "qty_change": 1}],
				voucher_type="POS 2 Stock Entry",
				voucher_no="SE-CROSS",
			)

	def test_cashier_submit_order_writes_stock_ledger_and_rolls_back(self):
		frappe.set_user(self.cashier_a.name)
		shifts.open_shift(self.outlet_a.name, opening_cash=100000, shift_label="Pagi")

		payload = {
			"client_request_id": "LEDGER-REQ-1",
			"items": [
				{"product": self.prod_a1.name, "qty": 2},
				{"product": self.prod_a2.name, "qty": 1},
			],
			"payment_method": self.pm_a.name,
			"tender_amount": 50000,
		}
		res = cashier.submit_order(self.outlet_a.name, payload)
		self.assertFalse(res["idempotent_replay"])
		order_name = res["order"]["name"]
		for forbidden in ("hpp", "unit_hpp_snapshot", "total_hpp", "gross_profit"):
			self.assertNotIn(forbidden, res["order"])
			for item in res["order"]["items"]:
				self.assertNotIn(forbidden, item)

		rows = frappe.get_all(
			"POS 2 Stock Ledger",
			filters={"voucher_type": "POS 2 Order", "voucher_no": order_name},
			fields=["product", "qty_change", "balance_after", "unit_cost", "hpp_after", "created_by"],
		)
		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0].product, self.prod_a1.name)
		self.assertEqual(rows[0].qty_change, -2)
		self.assertEqual(rows[0].balance_after, 8)
		self.assertEqual(rows[0].unit_cost, 5000)
		self.assertEqual(rows[0].hpp_after, 5000)
		self.assertEqual(rows[0].created_by, self.cashier_a.name)

		# Idempotent replay creates zero additional ledger rows.
		replay = cashier.submit_order(self.outlet_a.name, payload)
		self.assertTrue(replay["idempotent_replay"])
		self.assertEqual(
			frappe.db.count("POS 2 Stock Ledger", {"voucher_type": "POS 2 Order", "voucher_no": order_name}),
			1,
		)

		# Forced DuplicateEntryError after deduction rolls back both stock and ledger.
		before_stock = frappe.db.get_value("POS 2 Product", self.prod_a1.name, "current_stock")
		before_count = frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name})
		with patch.object(cashier, "_insert_order_doc", side_effect=frappe.DuplicateEntryError("boom")):
			with self.assertRaises(frappe.DuplicateEntryError):
				cashier.submit_order(
					self.outlet_a.name,
					{
						"client_request_id": "LEDGER-REQ-FAIL",
						"items": [{"product": self.prod_a1.name, "qty": 3}],
						"payment_method": self.pm_a.name,
						"tender_amount": 50000,
					},
				)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a1.name, "current_stock"), before_stock)
		self.assertEqual(frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name}), before_count)

		# Failure inside _insert_stock_ledger_rows rolls back order and stock deduction too.
		before_orders = frappe.db.count("POS 2 Order", {"outlet": self.outlet_a.name})
		with patch.object(cashier, "_insert_stock_ledger_rows", side_effect=RuntimeError("ledger boom")):
			with self.assertRaises(RuntimeError):
				cashier.submit_order(
					self.outlet_a.name,
					{
						"client_request_id": "LEDGER-REQ-LFAIL",
						"items": [{"product": self.prod_a1.name, "qty": 2}],
						"payment_method": self.pm_a.name,
						"tender_amount": 50000,
					},
				)
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a1.name, "current_stock"), before_stock)
		self.assertEqual(frappe.db.count("POS 2 Order", {"outlet": self.outlet_a.name}), before_orders)
		self.assertEqual(frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet_a.name}), before_count)

	def test_next_document_number_and_allowlist(self):
		real_sql = frappe.db.sql
		executed_sql: list[str] = []

		def spy_sql(query, *args, **kwargs):
			if isinstance(query, str):
				executed_sql.append(query)
			return real_sql(query, *args, **kwargs)

		with patch.object(frappe.db, "sql", side_effect=spy_sql):
			no1 = next_document_number(
				"POS 2 Purchase Order", "po_no", self.outlet_a.name.lower(), "PO", "2026-12-21"
			)
		self.assertEqual(no1, f"{self.outlet_a.name}-PO-20261221-0001")
		seq_queries = [q for q in executed_sql if "tabPOS 2 Purchase Order" in q]
		self.assertTrue(seq_queries and all("FOR UPDATE" in q for q in seq_queries), seq_queries)
		make_po(self.outlet_a.name, self.sup_a.name, self.prod_a1.name, po_no=no1)

		# Sequence rollover past 4 digits and ignoring non-ASCII digits.
		make_po(
			self.outlet_a.name,
			self.sup_a.name,
			self.prod_a1.name,
			po_no=f"{self.outlet_a.name}-PO-20261221-10000",
		)
		make_po(
			self.outlet_a.name,
			self.sup_a.name,
			self.prod_a1.name,
			po_no=f"{self.outlet_a.name}-PO-20261221-\u0669\u0669\u0669\u0669\u0669\u0669",
		)
		no_roll = next_document_number("POS 2 Purchase Order", "po_no", self.outlet_a.name, "PO", "2026-12-21")
		self.assertEqual(no_roll, f"{self.outlet_a.name}-PO-20261221-10001")

		other_day = next_document_number("POS 2 Purchase Order", "po_no", self.outlet_a.name, "PO", "2026-12-22")
		self.assertEqual(other_day, f"{self.outlet_a.name}-PO-20261222-0001")

		# Wildcard characters '_' and '%' in outlet codes are escaped literally.
		wc_outlet = make_outlet("INV_X", "Wildcard Underscore")
		sib_outlet = make_outlet("INVAX", "Wildcard Sibling")
		wc_sup = make_supplier(wc_outlet.name, "WC Sup")
		wc_prod = make_product(wc_outlet.name, "WC Prod")
		sib_sup = make_supplier(sib_outlet.name, "Sib Sup")
		sib_prod = make_product(sib_outlet.name, "Sib Prod")
		make_po(sib_outlet.name, sib_sup.name, sib_prod.name, po_no=f"{sib_outlet.name}-PO-20261221-0009")
		self.assertEqual(
			next_document_number("POS 2 Purchase Order", "po_no", wc_outlet.name, "PO", "2026-12-21"),
			f"{wc_outlet.name}-PO-20261221-0001",
		)
		make_po(wc_outlet.name, wc_sup.name, wc_prod.name, po_no=f"{wc_outlet.name}-PO-20261221-0003")
		self.assertEqual(
			next_document_number("POS 2 Purchase Order", "po_no", wc_outlet.name, "PO", "2026-12-21"),
			f"{wc_outlet.name}-PO-20261221-0004",
		)
		pct_outlet = make_outlet("INV%Y", "Wildcard Percent")
		pct_sup = make_supplier(pct_outlet.name, "Pct Sup")
		pct_prod = make_product(pct_outlet.name, "Pct Prod")
		make_po(pct_outlet.name, pct_sup.name, pct_prod.name, po_no=f"{pct_outlet.name}-PO-20261221-0007")
		self.assertEqual(
			next_document_number("POS 2 Purchase Order", "po_no", pct_outlet.name, "PO", "2026-12-21"),
			f"{pct_outlet.name}-PO-20261221-0008",
		)

		for bad_dt, bad_fn, bad_prefix in (
			("POS 2 Product", "product_name", "PRD"),
			("POS 2 Purchase Order", "entry_no", "PO"),
			("POS 2 Purchase Order", "po_no", "PO%"),
			(123, "po_no", "PO"),
			("POS 2 Purchase Order", ["po_no"], "PO"),
		):
			with self.assertRaises(frappe.ValidationError):
				next_document_number(bad_dt, bad_fn, self.outlet_a.name, bad_prefix, "2026-12-21")

	def test_reset_training_data_deletes_group_c_and_proof_files(self):
		frappe.set_user(self.global_admin.name)
		admin.seed_training_data(self.training_outlet.name)
		trn_prod = frappe.db.get_value("POS 2 Product", {"outlet": self.training_outlet.name}, "name")
		trn_sup = frappe.db.get_value("POS 2 Supplier", {"outlet": self.training_outlet.name}, "name")
		trn_exp_cat = frappe.db.get_value("POS 2 Expense Category", {"outlet": self.training_outlet.name}, "name")

		po = make_po(self.training_outlet.name, trn_sup, trn_prod)
		rec = make_receipt(self.training_outlet.name, trn_sup, trn_prod, purchase_order=po.name)
		pay = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Payment",
				"outlet": self.training_outlet.name,
				"supplier": trn_sup,
				"purchase_order": po.name,
				"purchase_receipt": rec.name,
				"payment_date": today(),
				"amount": 10000,
				"payment_method_name": "Tunai",
			}
		).insert(ignore_permissions=True)
		exp = frappe.get_doc(
			{
				"doctype": "POS 2 Expense",
				"outlet": self.training_outlet.name,
				"expense_date": today(),
				"category": trn_exp_cat,
				"description": "Biaya latihan",
				"amount": 5000,
				"payment_method_name": "Tunai",
			}
		).insert(ignore_permissions=True)
		apply_stock_movements(
			self.training_outlet.name,
			[{"product": trn_prod, "qty_change": 3, "unit_cost": 9999}],
			voucher_type="POS 2 Purchase Receipt",
			voucher_no=rec.name,
			update_hpp=True,
			hpp_source="Purchase Receipt",
		)
		frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"outlet": self.training_outlet.name,
				"entry_type": "Stock In",
				"items": [{"product": trn_prod, "qty": 1, "unit_cost": 5000}],
			}
		).insert(ignore_permissions=True)

		pay_file = save_private_outlet_file(
			self.training_outlet.name,
			"pay.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Purchase Payment",
			attached_to_name=pay.name,
		)
		exp_file = save_private_outlet_file(
			self.training_outlet.name,
			"exp.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Expense",
			attached_to_name=exp.name,
		)
		sup_file = save_private_outlet_file(
			self.training_outlet.name,
			"sup.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=trn_sup,
		)
		for f in (pay_file, exp_file, sup_file):
			self._track(f["file_url"])

		res_tx = admin.reset_training_data(
			self.training_outlet.name, self.training_outlet.name, reset_catalog=0
		)
		self.assertNotIn("in_pos2_training_reset", frappe.flags)
		self.assertEqual(res_tx["files_deleted"], 2)
		for doctype in GROUP_C_MAIN_DOCTYPES:
			self.assertEqual(frappe.db.count(doctype, {"outlet": self.training_outlet.name}), 0, doctype)
		self.assertFalse(frappe.db.exists("File", pay_file["name"]))
		self.assertFalse(frappe.db.exists("File", exp_file["name"]))
		self.assertTrue(frappe.db.exists("File", sup_file["name"]))

		# Verify pre-existing flag value is restored cleanly on reset_catalog=1.
		frappe.flags.in_pos2_training_reset = "sentinel"
		res_cat = admin.reset_training_data(
			self.training_outlet.name, self.training_outlet.name, reset_catalog=1
		)
		self.assertEqual(frappe.flags.get("in_pos2_training_reset"), "sentinel")
		frappe.flags.pop("in_pos2_training_reset", None)
		self.assertEqual(res_cat["files_deleted"], 1)
		self.assertFalse(frappe.db.exists("File", sup_file["name"]))
		self.assertGreater(cint(frappe.db.count("POS 2 Supplier", {"outlet": self.training_outlet.name})), 0)


class TestProofMediaWSGI(IntegrationTestCase):
	"""Separate class so WSGI requests never collide with uncommitted DB locks from setUp()."""

	def setUp(self):
		self.orig_user = frappe.session.user

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def _login_client(self, site: str, email: str, password: str) -> Client:
		client = Client(frappe.app.application, Response)
		resp = client.post(
			"/api/method/ropi_pos_2.api.auth.login",
			data={"usr": email, "pwd": password},
			headers={"X-Frappe-Site-Name": site, "Accept": "application/json"},
		)
		self.assertEqual(resp.status_code, 200, resp.get_data(as_text=True))
		return client

	def test_proof_file_isolation_blocks_cashier_and_other_outlet(self):
		site = frappe.local.site
		sites_path = frappe.local.sites_path
		outlet_a_code = "PROOF-WSGI-A"
		outlet_b_code = "PROOF-WSGI-B"
		cashier_a_email = "pos2-proof-cashier-a@example.com"
		mgr_a_email = "pos2-proof-mgr-a@example.com"
		mgr_b_email = "pos2-proof-mgr-b@example.com"
		password = "Pos2-Proof-Password-123!"
		file_name = None
		file_url = None
		sup_a_name = None
		prod_a_name = None
		po_a_name = None
		pay_a_name = None

		try:
			frappe.set_user("Administrator")
			outlet_a = make_outlet(outlet_a_code, "Proof WSGI Outlet A")
			outlet_b = make_outlet(outlet_b_code, "Proof WSGI Outlet B")
			cashier_a = make_user(cashier_a_email)
			mgr_a = make_user(mgr_a_email)
			mgr_b = make_user(mgr_b_email)
			for u in (cashier_a, mgr_a, mgr_b):
				update_password(u.name, password)
			make_user_access(cashier_a.name, ROLE_CASHIER, [outlet_a.name])
			make_user_access(mgr_a.name, ROLE_MANAGER, [outlet_a.name])
			make_user_access(mgr_b.name, ROLE_MANAGER, [outlet_b.name])

			sup_a = make_supplier(outlet_a.name, "Proof Supplier A")
			sup_a_name = sup_a.name
			prod_a = make_product(outlet_a.name, "Proof Product A")
			prod_a_name = prod_a.name
			po_a = make_po(outlet_a.name, sup_a.name, prod_a.name)
			po_a_name = po_a.name

			frappe.set_user(mgr_a.name)
			payload_bytes = PDF_BYTES + b"proof-wsgi-isolation"
			saved = save_private_outlet_file(
				outlet_a.name,
				"proof.pdf",
				payload_bytes,
				purpose="proof",
				attached_to_doctype="POS 2 Supplier",
				attached_to_name=sup_a.name,
			)
			file_name = saved["name"]
			file_url = saved["file_url"]
			self.assertEqual(frappe.db.get_value("File", file_name, "owner"), "Administrator")
			frappe.db.commit()

			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				client_mgr_a = self._login_client(site, mgr_a_email, password)
				client_cashier_a = self._login_client(site, cashier_a_email, password)
				client_mgr_b = self._login_client(site, mgr_b_email, password)
				guest_client = Client(frappe.app.application, Response)

				self.assertEqual(
					client_mgr_a.get(file_url, headers={"X-Frappe-Site-Name": site}).status_code, 200
				)
				self.assertEqual(
					client_cashier_a.get(file_url, headers={"X-Frappe-Site-Name": site}).status_code, 403
				)
				self.assertEqual(
					client_mgr_b.get(file_url, headers={"X-Frappe-Site-Name": site}).status_code, 403
				)
				self.assertEqual(
					guest_client.get(file_url, headers={"X-Frappe-Site-Name": site}).status_code, 403
				)

				# Reattach to Purchase Payment and re-verify HTTP isolation.
				frappe.init(site, sites_path=sites_path, force=True)
				frappe.connect()
				frappe.set_user("Administrator")
				pay_a = frappe.get_doc(
					{
						"doctype": "POS 2 Purchase Payment",
						"outlet": outlet_a.name,
						"supplier": sup_a.name,
						"purchase_order": po_a.name,
						"payment_date": today(),
						"amount": 10000,
						"payment_method_name": "Transfer",
						"proof_file": file_url,
					}
				).insert(ignore_permissions=True)
				pay_a_name = pay_a.name
				reattach_outlet_file(
					outlet_a.name, file_url, "POS 2 Purchase Payment", pay_a.name, purpose="proof"
				)
				frappe.db.commit()

				resp_mgr_a = client_mgr_a.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(resp_mgr_a.status_code, 200)
				self.assertEqual(resp_mgr_a.get_data(), payload_bytes)
				self.assertEqual(
					client_cashier_a.get(file_url, headers={"X-Frappe-Site-Name": site}).status_code, 403
				)
				self.assertEqual(
					client_mgr_b.get(file_url, headers={"X-Frappe-Site-Name": site}).status_code, 403
				)
		finally:
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user("Administrator")
			for email in (cashier_a_email, mgr_a_email, mgr_b_email):
				clear_sessions(user=email, force=True)
				frappe.db.delete("Activity Log", {"user": email})
				if frappe.db.exists("POS 2 User Access", email):
					frappe.delete_doc("POS 2 User Access", email, ignore_permissions=True, force=True)
				if frappe.db.exists("User", email):
					frappe.delete_doc("User", email, ignore_permissions=True, force=True)
			if file_name and frappe.db.exists("File", file_name):
				frappe.delete_doc("File", file_name, ignore_permissions=True, force=True)
			if file_url:
				disk = _disk_path(file_url)
				if disk.exists():
					disk.unlink()
			if pay_a_name and frappe.db.exists("POS 2 Purchase Payment", pay_a_name):
				frappe.delete_doc("POS 2 Purchase Payment", pay_a_name, ignore_permissions=True, force=True)
			if po_a_name and frappe.db.exists("POS 2 Purchase Order", po_a_name):
				frappe.delete_doc("POS 2 Purchase Order", po_a_name, ignore_permissions=True, force=True)
			if prod_a_name and frappe.db.exists("POS 2 Product", prod_a_name):
				frappe.delete_doc("POS 2 Product", prod_a_name, ignore_permissions=True, force=True)
			if sup_a_name and frappe.db.exists("POS 2 Supplier", sup_a_name):
				frappe.delete_doc("POS 2 Supplier", sup_a_name, ignore_permissions=True, force=True)
			for code in (outlet_a_code, outlet_b_code):
				if frappe.db.exists("POS 2 Outlet", code):
					frappe.delete_doc("POS 2 Outlet", code, ignore_permissions=True, force=True)
			frappe.db.commit()
			frappe.set_user(self.orig_user)
