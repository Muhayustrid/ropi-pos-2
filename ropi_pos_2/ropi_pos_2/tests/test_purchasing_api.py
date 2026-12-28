import inspect
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
from urllib.parse import quote

import frappe
import requests
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, cint, today

from ropi_pos_2 import hq_bridge
from ropi_pos_2.api import purchasing
from ropi_pos_2.api.common import save_private_outlet_file
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import PDF_BYTES, make_product
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def _make_supplier(outlet: str, name: str, *, is_hq_supplier: int = 0):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Supplier",
			"outlet": outlet,
			"supplier_name": name,
			"is_hq_supplier": is_hq_supplier,
		}
	).insert(ignore_permissions=True)


def _disk_path(file_url: str) -> Path:
	if file_url.startswith("/private/files/"):
		return Path(frappe.get_site_path("private", "files", file_url.removeprefix("/private/files/")))
	return Path(frappe.get_site_path("public", "files", file_url.removeprefix("/files/")))


def _mock_response(status_code: int, payload=None, text: str = ""):
	resp = MagicMock()
	resp.status_code = status_code
	resp.text = text or (json.dumps(payload) if payload is not None else "")
	if payload is None:
		resp.json.side_effect = ValueError("No JSON")
	else:
		resp.json.return_value = payload
	return resp


class TestPurchasingApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")
		self._created_file_paths: list[Path] = []

		self.outlet_a = make_outlet(
			"PURA-A", "Purchasing Outlet A", enable_inventory=1, enable_supplier_payables=1
		)
		self.outlet_b = make_outlet(
			"PURA-B", "Purchasing Outlet B", enable_inventory=1, enable_supplier_payables=1
		)

		self.cashier_a = make_user("pos2-pura-cashier-a@example.com")
		self.manager_a = make_user("pos2-pura-manager-a@example.com")
		self.manager_b = make_user("pos2-pura-manager-b@example.com")
		self.global_admin = make_user("pos2-pura-gadmin@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		for user_doc, display_name in (
			(self.cashier_a, "Kasir Belanja A"),
			(self.manager_a, "Manajer Belanja A"),
			(self.manager_b, "Manajer Belanja B"),
		):
			frappe.db.set_value(
				"User",
				user_doc.name,
				{"first_name": display_name, "full_name": display_name},
			)

		self.sup_a = _make_supplier(self.outlet_a.name, "Supplier Lokal A", is_hq_supplier=0)
		self.sup_hq_a = _make_supplier(self.outlet_a.name, "Pusat Roti Ropi HQ", is_hq_supplier=1)
		self.sup_b = _make_supplier(self.outlet_b.name, "Supplier Lokal B", is_hq_supplier=0)

		self.prod_a1 = make_product(
			self.outlet_a.name,
			"Tepung Terigu",
			sku="TT-01",
			price=15000,
			hpp=10000,
			track_stock=1,
			current_stock=10,
			hq_item_code="HQ-TEPUNG",
		)
		self.prod_a2 = make_product(
			self.outlet_a.name,
			"Mentega Premium",
			sku="MP-02",
			price=30000,
			hpp=20000,
			track_stock=1,
			current_stock=0,
			hq_item_code="",
		)
		self.prod_a_untracked = make_product(
			self.outlet_a.name,
			"Ongkir Supplier",
			sku="OS-03",
			price=5000,
			hpp=4000,
			track_stock=0,
			current_stock=0,
		)
		self.prod_b1 = make_product(
			self.outlet_b.name,
			"Gula Outlet B",
			sku="GB-01",
			price=14000,
			hpp=9000,
			track_stock=1,
			current_stock=5,
		)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()

	def _track(self, file_url: str | None) -> None:
		if file_url:
			self._created_file_paths.append(_disk_path(file_url))

	def _create_ordered_po(self, supplier=None, items=None, order_date=None, expected_date=None):
		po = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"supplier": (supplier or self.sup_a).name,
				"order_date": order_date or today(),
				"expected_date": expected_date or add_days(today(), 2),
				"items": items
				or [
					{"product": self.prod_a1.name, "qty": 10, "unit_cost": 12000},
				],
			},
		)
		return purchasing.submit_purchase_order(self.outlet_a.name, po["name"])

	def test_whitelist_hardening_all_endpoints(self):
		expected = {
			purchasing.list_suppliers: ({"GET", "POST", "QUERY"}, list),
			purchasing.save_supplier: ({"POST"}, dict),
			purchasing.delete_supplier: ({"POST"}, dict),
			purchasing.list_purchase_orders: ({"GET", "POST", "QUERY"}, list),
			purchasing.get_purchase_order: ({"GET", "POST", "QUERY"}, dict),
			purchasing.save_purchase_order: ({"POST"}, dict),
			purchasing.submit_purchase_order: ({"POST"}, dict),
			purchasing.cancel_purchase_order: ({"POST"}, dict),
			purchasing.delete_purchase_order: ({"POST"}, dict),
			purchasing.list_purchase_receipts: ({"GET", "POST", "QUERY"}, list),
			purchasing.get_purchase_receipt: ({"GET", "POST", "QUERY"}, dict),
			purchasing.create_purchase_receipt: ({"POST"}, dict),
			purchasing.list_purchase_payments: ({"GET", "POST", "QUERY"}, list),
			purchasing.create_purchase_payment: ({"POST"}, dict),
			purchasing.list_payables: ({"GET", "POST", "QUERY"}, dict),
			purchasing.sync_po_to_hq: ({"POST"}, dict),
			purchasing.pull_hq_po_status: ({"POST"}, dict),
		}
		self.assertEqual(len(expected), 17)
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
		po_a = self._create_ordered_po()
		rcpt_a = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po_a["name"],
				"items": [{"product": self.prod_a1.name, "qty": 4}],
			},
		)

		frappe.set_user(self.cashier_a.name)
		for call in (
			lambda: purchasing.list_purchase_orders(self.outlet_a.name),
			lambda: purchasing.get_purchase_order(self.outlet_a.name, po_a["name"]),
			lambda: purchasing.save_purchase_order(
				self.outlet_a.name,
				{"supplier": self.sup_a.name, "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: purchasing.submit_purchase_order(self.outlet_a.name, po_a["name"]),
			lambda: purchasing.cancel_purchase_order(self.outlet_a.name, po_a["name"]),
			lambda: purchasing.delete_purchase_order(self.outlet_a.name, po_a["name"]),
			lambda: purchasing.list_purchase_receipts(self.outlet_a.name),
			lambda: purchasing.get_purchase_receipt(self.outlet_a.name, rcpt_a["name"]),
			lambda: purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{"supplier": self.sup_a.name, "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: purchasing.list_purchase_payments(self.outlet_a.name),
			lambda: purchasing.create_purchase_payment(
				self.outlet_a.name,
				{"purchase_order": po_a["name"], "amount": 1000, "payment_method_name": "Tunai"},
			),
			lambda: purchasing.list_payables(self.outlet_a.name),
			lambda: purchasing.sync_po_to_hq(self.outlet_a.name, po_a["name"]),
			lambda: purchasing.pull_hq_po_status(self.outlet_a.name, po_a["name"]),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

		frappe.set_user(self.manager_b.name)
		for call in (
			lambda: purchasing.list_purchase_orders(self.outlet_a.name),
			lambda: purchasing.get_purchase_order(self.outlet_a.name, po_a["name"]),
			lambda: purchasing.get_purchase_order(self.outlet_b.name, po_a["name"]),
			lambda: purchasing.save_purchase_order(
				self.outlet_b.name,
				{"supplier": self.sup_a.name, "items": [{"product": self.prod_b1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: purchasing.save_purchase_order(
				self.outlet_b.name,
				{"supplier": self.sup_b.name, "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: purchasing.submit_purchase_order(self.outlet_b.name, po_a["name"]),
			lambda: purchasing.cancel_purchase_order(self.outlet_b.name, po_a["name"]),
			lambda: purchasing.delete_purchase_order(self.outlet_b.name, po_a["name"]),
			lambda: purchasing.list_purchase_receipts(self.outlet_a.name),
			lambda: purchasing.get_purchase_receipt(self.outlet_b.name, rcpt_a["name"]),
			lambda: purchasing.create_purchase_receipt(
				self.outlet_b.name,
				{"purchase_order": po_a["name"], "items": [{"product": self.prod_a1.name, "qty": 1}]},
			),
			lambda: purchasing.create_purchase_receipt(
				self.outlet_b.name,
				{"supplier": self.sup_a.name, "items": [{"product": self.prod_b1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: purchasing.create_purchase_receipt(
				self.outlet_b.name,
				{"supplier": self.sup_b.name, "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
			),
			lambda: purchasing.list_purchase_payments(self.outlet_a.name),
			lambda: purchasing.create_purchase_payment(
				self.outlet_b.name,
				{"purchase_order": po_a["name"], "amount": 1000, "payment_method_name": "Tunai"},
			),
			lambda: purchasing.create_purchase_payment(
				self.outlet_b.name,
				{"purchase_receipt": rcpt_a["name"], "amount": 1000, "payment_method_name": "Tunai"},
			),
			lambda: purchasing.list_payables(self.outlet_a.name),
			lambda: purchasing.list_payables(self.outlet_b.name, supplier=self.sup_a.name),
			lambda: purchasing.sync_po_to_hq(self.outlet_b.name, po_a["name"]),
			lambda: purchasing.pull_hq_po_status(self.outlet_b.name, po_a["name"]),
			lambda: purchasing.list_purchase_orders("NO-SUCH-OUTLET"),
		):
			with self.assertRaises(frappe.PermissionError):
				call()

		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.DoesNotExistError):
			purchasing.get_purchase_order(self.outlet_a.name, "nonexistent-po")
		with self.assertRaises(frappe.DoesNotExistError):
			purchasing.get_purchase_receipt(self.outlet_a.name, "nonexistent-rcpt")

	def test_short_po_number_format_and_tag_collision_safety(self):
		short_date = today().replace("-", "")[2:]
		self.assertEqual(purchasing.derive_outlet_short_tag("CUST-260161", "Aceh (FRC)"), "ACH")
		self.assertEqual(purchasing.derive_outlet_short_tag("OUT-DLG", "Outlet Delanggu"), "DLG")
		self.assertEqual(purchasing.derive_outlet_short_tag("TRN-01", "Outlet Training ROPI"), "TRN")
		self.assertEqual(purchasing.derive_outlet_short_tag("CUST-260204", "Jambi (FRC)"), "JMB")

		frappe.set_user("Administrator")
		solo1 = make_outlet("CUST-990001", "Solo 1 (FRC)")
		solo2 = make_outlet("CUST-990002", "Solo 2 (FRC)")
		mgr = make_user("pos2-shortpo-mgr@example.com")
		make_user_access(mgr.name, ROLE_MANAGER, [solo1.name, solo2.name])
		sup1 = _make_supplier(solo1.name, "Sup Solo 1")
		sup2 = _make_supplier(solo2.name, "Sup Solo 2")
		prod1 = make_product(solo1.name, "Roti Solo 1")
		prod2 = make_product(solo2.name, "Roti Solo 2")

		frappe.set_user(mgr.name)
		po1 = purchasing.save_purchase_order(
			solo1.name,
			{
				"supplier": sup1.name,
				"order_date": today(),
				"items": [{"product": prod1.name, "qty": 1, "unit_cost": 10000}],
			},
		)
		po2 = purchasing.save_purchase_order(
			solo2.name,
			{
				"supplier": sup2.name,
				"order_date": today(),
				"items": [{"product": prod2.name, "qty": 1, "unit_cost": 10000}],
			},
		)
		self.assertEqual(po1["po_no"], f"PO-SLO-{short_date}-01")
		self.assertEqual(po2["po_no"], f"PO-SLO-{short_date}-02")

	def test_purchase_order_lifecycle_draft_edit_submit_cancel(self):
		frappe.set_user(self.manager_a.name)
		short_date = today().replace("-", "")[2:]

		draft = purchasing.save_purchase_order(
			"  pura-a  ",
			json.dumps(
				{
					"supplier": self.sup_a.name,
					"order_date": today(),
					"expected_date": add_days(today(), 3),
					"notes": "Order awal",
					"items": [
						{"product": self.prod_a1.name, "qty": 5, "unit_cost": 10000.5},
						{"product": self.prod_a2.name, "qty": 2, "unit_cost": 20000},
					],
				}
			),
		)
		self.assertEqual(draft["po_no"], f"PO-PRA-{short_date}-01")
		self.assertEqual(draft["status"], "Draft")
		self.assertEqual(draft["receipt_status"], "Belum")
		self.assertEqual(draft["payment_status"], "Belum Dibayar")
		self.assertEqual(draft["is_hq_order"], 0)
		self.assertEqual(draft["hq_sync_status"], "None")
		# 5 * 10000.5 = 50002.5 -> 50003 (ROUND_HALF_UP), + 40000 = 90003
		self.assertEqual(draft["grand_total"], 90003.0)
		self.assertEqual(draft["outstanding_amount"], 90003.0)
		self.assertEqual(draft["items"][0]["item_name_snapshot"], "Tepung Terigu")
		self.assertEqual(draft["items"][0]["hq_item_code"], "HQ-TEPUNG")

		# Edit Draft PO to switch to HQ supplier and revise items.
		edited = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"name": draft["name"],
				"supplier": self.sup_hq_a.name,
				"order_date": today(),
				"notes": "Revisi ke HQ",
				"items": [
					{"product": self.prod_a1.name, "qty": 10, "unit_cost": 11000},
				],
			},
		)
		self.assertEqual(edited["po_no"], draft["po_no"])
		self.assertEqual(edited["is_hq_order"], 1)
		self.assertEqual(edited["hq_sync_status"], "Pending")
		self.assertEqual(edited["grand_total"], 110000.0)
		self.assertEqual(edited["supplier_name"], "Pusat Roti Ropi HQ")

		# Submit transitions Draft -> Ordered; editing or double-submit is rejected.
		ordered = purchasing.submit_purchase_order(self.outlet_a.name, edited["name"])
		self.assertEqual(ordered["status"], "Ordered")
		self.assertEqual(ordered["outstanding_amount"], 110000.0)

		with self.assertRaises(frappe.ValidationError):
			purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"name": ordered["name"],
					"supplier": self.sup_hq_a.name,
					"items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}],
				},
			)
		with self.assertRaises(frappe.ValidationError):
			purchasing.submit_purchase_order(self.outlet_a.name, ordered["name"])

		# Listing filters by hq_only, status, supplier, and date range.
		self.assertEqual(
			[row["name"] for row in purchasing.list_purchase_orders(self.outlet_a.name, hq_only=1)],
			[ordered["name"]],
		)
		self.assertEqual(
			[row["name"] for row in purchasing.list_purchase_orders(self.outlet_a.name, status="Ordered")],
			[ordered["name"]],
		)
		with self.assertRaises(frappe.ValidationError):
			purchasing.list_purchase_orders(self.outlet_a.name, limit=True)
		with self.assertRaises(frappe.ValidationError):
			purchasing.list_purchase_orders(self.outlet_a.name, date_from="0001-01-01")

		# Delete Draft PO permanently removes header and child items; Ordered/Cancelled POs cannot be deleted.
		deletable_draft = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"supplier": self.sup_a.name,
				"order_date": today(),
				"items": [{"product": self.prod_a1.name, "qty": 2, "unit_cost": 5000}],
			},
		)
		deleted = purchasing.delete_purchase_order(self.outlet_a.name, deletable_draft["name"])
		self.assertEqual(deleted["deleted"], True)
		self.assertEqual(deleted["name"], deletable_draft["name"])
		self.assertFalse(frappe.db.exists("POS 2 Purchase Order", deletable_draft["name"]))
		self.assertEqual(
			frappe.db.count("POS 2 Purchase Order Item", {"parent": deletable_draft["name"]}),
			0,
		)
		with self.assertRaises(frappe.ValidationError):
			purchasing.delete_purchase_order(self.outlet_a.name, ordered["name"])

		# Cancel Ordered PO with zero receipts and zero payments.
		cancelled = purchasing.cancel_purchase_order(self.outlet_a.name, ordered["name"])
		self.assertEqual(cancelled["status"], "Cancelled")
		self.assertEqual(cancelled["outstanding_amount"], 0.0)
		with self.assertRaises(frappe.ValidationError):
			purchasing.cancel_purchase_order(self.outlet_a.name, ordered["name"])
		with self.assertRaises(frappe.ValidationError):
			purchasing.delete_purchase_order(self.outlet_a.name, ordered["name"])

		# expected_date earlier than order_date is rejected.
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"supplier": self.sup_a.name,
					"order_date": today(),
					"expected_date": add_days(today(), -1),
					"items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}],
				},
			)

		# Future order_date is rejected (while future expected_date remains valid).
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"supplier": self.sup_a.name,
					"order_date": add_days(today(), 1),
					"items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}],
				},
			)
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{
					"supplier": self.sup_a.name,
					"receipt_date": add_days(today(), 1),
					"items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}],
				},
			)
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_payment(
				self.outlet_a.name,
				{
					"supplier": self.sup_a.name,
					"purchase_order": ordered["name"],
					"payment_date": add_days(today(), 1),
					"amount": 1000,
					"payment_method_name": "Tunai",
				},
			)

		# Save and submit atomically in one step (both on create and on editing an existing Draft).
		direct_ordered = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"supplier": self.sup_a.name,
				"order_date": today(),
				"submit": 1,
				"items": [{"product": self.prod_a1.name, "qty": 3, "unit_cost": 10000}],
			},
		)
		self.assertEqual(direct_ordered["status"], "Ordered")
		self.assertEqual(direct_ordered["grand_total"], 30000.0)
		self.assertEqual(direct_ordered["outstanding_amount"], 30000.0)

		draft_then_order = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"supplier": self.sup_a.name,
				"order_date": today(),
				"items": [{"product": self.prod_a1.name, "qty": 2, "unit_cost": 10000}],
			},
		)
		self.assertEqual(draft_then_order["status"], "Draft")
		edited_and_ordered = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"name": draft_then_order["name"],
				"supplier": self.sup_a.name,
				"order_date": today(),
				"submit": 1,
				"items": [{"product": self.prod_a1.name, "qty": 4, "unit_cost": 10000}],
			},
		)
		self.assertEqual(edited_and_ordered["po_no"], draft_then_order["po_no"])
		self.assertEqual(edited_and_ordered["status"], "Ordered")
		self.assertEqual(edited_and_ordered["grand_total"], 40000.0)
		self.assertEqual(edited_and_ordered["outstanding_amount"], 40000.0)

		# Switching a Draft PO from HQ supplier to non-HQ supplier clears hq_last_synced_at.
		hq_draft = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"supplier": self.sup_hq_a.name,
				"items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}],
			},
		)
		frappe.db.set_value("POS 2 Purchase Order", hq_draft["name"], "hq_last_synced_at", "2026-12-21 10:00:00")
		switched = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"name": hq_draft["name"],
				"supplier": self.sup_a.name,
				"items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}],
			},
		)
		self.assertIsNone(switched["hq_last_synced_at"])
		self.assertEqual(switched["hq_sync_status"], "None")

	def test_purchase_receipt_from_po_partial_full_over_receipt_hpp_and_ledger(self):
		frappe.set_user(self.manager_a.name)
		date_token = today().replace("-", "")

		# PO has two rows of the same product to verify ambiguous-without-po_item_ref guard.
		po = self._create_ordered_po(
			items=[
				{"product": self.prod_a1.name, "qty": 6, "unit_cost": 12000},
				{"product": self.prod_a1.name, "qty": 4, "unit_cost": 14000},
			]
		)
		row_1, row_2 = po["items"][0], po["items"][1]

		# Draft PO cannot be received.
		draft_po = purchasing.save_purchase_order(
			self.outlet_a.name,
			{"supplier": self.sup_a.name, "items": [{"product": self.prod_a1.name, "qty": 1, "unit_cost": 1000}]},
		)
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{"purchase_order": draft_po["name"], "items": [{"product": self.prod_a1.name, "qty": 1}]},
			)

		# Ambiguous product without po_item_ref is rejected.
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{"purchase_order": po["name"], "items": [{"product": self.prod_a1.name, "qty": 2}]},
			)

		# Partial receipt on row_1 (omit unit_cost -> defaults to PO unit_cost 12000).
		# Weighted HPP: (10 * 10000 + 6 * 12000) / 16 = 172000 / 16 = 10750
		rcpt_1 = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"items": [{"po_item_ref": row_1["name"], "qty": 6}],
			},
		)
		self.assertEqual(rcpt_1["receipt_no"], f"{self.outlet_a.name}-PR-{date_token}-0001")
		self.assertEqual(rcpt_1["supplier"], self.sup_a.name)
		self.assertEqual(rcpt_1["grand_total"], 72000.0)
		self.assertEqual(rcpt_1["outstanding_amount"], 72000.0)
		self.assertEqual(rcpt_1["payment_status"], "Belum Dibayar")

		self.prod_a1.reload()
		self.assertEqual(self.prod_a1.current_stock, 16.0)
		self.assertEqual(self.prod_a1.hpp, 10750.0)

		po_mid = purchasing.get_purchase_order(self.outlet_a.name, po["name"])
		self.assertEqual(po_mid["receipt_status"], "Sebagian")
		self.assertEqual(po_mid["status"], "Ordered")
		self.assertEqual(po_mid["items"][0]["received_qty"], 6.0)
		self.assertEqual(po_mid["items"][1]["received_qty"], 0.0)
		self.assertEqual(len(po_mid["receipts"]), 1)

		# Cancel PO is blocked once a Posted receipt exists.
		with self.assertRaises(frappe.ValidationError):
			purchasing.cancel_purchase_order(self.outlet_a.name, po["name"])

		# Over-receipt on row_1 and row_2 is rejected cleanly.
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{"purchase_order": po["name"], "items": [{"po_item_ref": row_1["name"], "qty": 1}]},
			)
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{"purchase_order": po["name"], "items": [{"po_item_ref": row_2["name"], "qty": 5}]},
			)

		# Remaining receipt completes PO.
		# Weighted HPP: (16 * 10750 + 4 * 14000) / 20 = 228000 / 20 = 11400
		rcpt_2 = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po["name"],
				"items": [{"po_item_ref": row_2["name"], "qty": 4, "unit_cost": 14000}],
			},
		)
		self.assertEqual(rcpt_2["receipt_no"], f"{self.outlet_a.name}-PR-{date_token}-0002")
		self.prod_a1.reload()
		self.assertEqual(self.prod_a1.current_stock, 20.0)
		self.assertEqual(self.prod_a1.hpp, 11400.0)

		po_done = purchasing.get_purchase_order(self.outlet_a.name, po["name"])
		self.assertEqual(po_done["receipt_status"], "Penuh")
		self.assertEqual(po_done["status"], "Completed")

		ledger_rows = frappe.get_all(
			"POS 2 Stock Ledger",
			filters={"voucher_type": "POS 2 Purchase Receipt", "voucher_no": rcpt_1["name"]},
			fields=["qty_change", "balance_after", "unit_cost", "hpp_after"],
		)
		self.assertEqual(len(ledger_rows), 1)
		self.assertEqual(ledger_rows[0]["qty_change"], 6.0)
		self.assertEqual(ledger_rows[0]["balance_after"], 16.0)
		self.assertEqual(ledger_rows[0]["unit_cost"], 12000.0)
		self.assertEqual(ledger_rows[0]["hpp_after"], 10750.0)

		hpp_rows = frappe.get_all(
			"POS 2 HPP History",
			filters={"reference_doctype": "POS 2 Purchase Receipt", "reference_name": rcpt_2["name"]},
			fields=["old_hpp", "new_hpp", "source"],
		)
		self.assertEqual(len(hpp_rows), 1)
		self.assertEqual(hpp_rows[0]["old_hpp"], 10750.0)
		self.assertEqual(hpp_rows[0]["new_hpp"], 11400.0)
		self.assertEqual(hpp_rows[0]["source"], "Purchase Receipt")

	def test_purchase_receipt_standalone_and_extreme_bounds(self):
		frappe.set_user(self.manager_a.name)

		# Standalone receipt updates stock, weighted HPP (from 0 -> replaces), and handles untracked items.
		standalone = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"supplier": self.sup_a.name,
				"receipt_date": today(),
				"notes": "Belanja langsung",
				"items": [
					{"product": self.prod_a2.name, "qty": 5, "unit_cost": 22000},
					{"product": self.prod_a_untracked.name, "qty": 1, "unit_cost": 15000},
				],
			},
		)
		self.assertIsNone(standalone["purchase_order"])
		self.assertEqual(standalone["grand_total"], 125000.0)
		self.prod_a2.reload()
		self.prod_a_untracked.reload()
		self.assertEqual(self.prod_a2.current_stock, 5.0)
		self.assertEqual(self.prod_a2.hpp, 22000.0)
		self.assertEqual(self.prod_a_untracked.current_stock, 0.0)
		self.assertEqual(self.prod_a_untracked.hpp, 15000.0)

		# Extreme bounds and bool rejections across PO and Receipt.
		for bad_item in (
			{"product": self.prod_a1.name, "qty": True, "unit_cost": 100},
			{"product": self.prod_a1.name, "qty": 1, "unit_cost": True},
			{"product": self.prod_a1.name, "qty": 0, "unit_cost": 100},
			{"product": self.prod_a1.name, "qty": "1e-10", "unit_cost": 100},
			{"product": self.prod_a1.name, "qty": "1e12", "unit_cost": 1},
			{"product": self.prod_a1.name, "qty": 1, "unit_cost": "1e12"},
			{"product": self.prod_a1.name, "qty": 1000000, "unit_cost": 1000000},
			{"product": self.prod_a1.name, "qty": 1, "unit_cost": -5},
		):
			with self.assertRaises(frappe.ValidationError, msg=f"PO bad_item={bad_item!r}"):
				purchasing.save_purchase_order(
					self.outlet_a.name,
					{"supplier": self.sup_a.name, "items": [bad_item]},
				)
			with self.assertRaises(frappe.ValidationError, msg=f"Receipt bad_item={bad_item!r}"):
				purchasing.create_purchase_receipt(
					self.outlet_a.name,
					{"supplier": self.sup_a.name, "items": [bad_item]},
				)

	def test_purchase_payment_partial_full_overpayment_po_receipt_sync_and_proof(self):
		frappe.set_user(self.manager_a.name)
		po = self._create_ordered_po(items=[{"product": self.prod_a1.name, "qty": 10, "unit_cost": 10000}])
		rcpt = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po["name"],
				"items": [{"product": self.prod_a1.name, "qty": 6}],
			},
		)
		# Upload proof file attached to supplier holder (manager-only media doctype).
		proof = save_private_outlet_file(
			self.outlet_a.name,
			"bukti-transfer.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=self.sup_a.name,
		)
		self._track(proof["file_url"])

		# Partial payment on PO-linked receipt updates BOTH receipt and parent PO, and reattaches proof.
		pay_1 = purchasing.create_purchase_payment(
			self.outlet_a.name,
			{
				"purchase_receipt": rcpt["name"],
				"payment_date": today(),
				"amount": 25000,
				"payment_method_name": "Transfer BCA",
				"reference_no": "TRF-001",
				"proof_file": proof["file_url"],
			},
		)
		self.assertEqual(pay_1["purchase_order"], po["name"])
		self.assertEqual(pay_1["purchase_receipt"], rcpt["name"])
		self.assertEqual(pay_1["supplier"], self.sup_a.name)
		self.assertEqual(pay_1["proof_file"], proof["file_url"])

		proof_doc = frappe.get_all(
			"File",
			filters={"file_url": proof["file_url"], "is_private": 1},
			fields=["attached_to_doctype", "attached_to_name"],
		)[0]
		self.assertEqual(proof_doc.attached_to_doctype, "POS 2 Purchase Payment")
		self.assertEqual(proof_doc.attached_to_name, pay_1["name"])

		rcpt_after_1 = purchasing.get_purchase_receipt(self.outlet_a.name, rcpt["name"])
		po_after_1 = purchasing.get_purchase_order(self.outlet_a.name, po["name"])
		self.assertEqual(rcpt_after_1["paid_amount"], 25000.0)
		self.assertEqual(rcpt_after_1["outstanding_amount"], 35000.0)
		self.assertEqual(rcpt_after_1["payment_status"], "Sebagian")
		self.assertEqual(po_after_1["paid_amount"], 25000.0)
		self.assertEqual(po_after_1["outstanding_amount"], 75000.0)
		self.assertEqual(po_after_1["payment_status"], "Sebagian")

		# Cross-payment proof reuse is rejected.
		with self.assertRaises(frappe.PermissionError):
			purchasing.create_purchase_payment(
				self.outlet_a.name,
				{
					"purchase_receipt": rcpt["name"],
					"amount": 10000,
					"payment_method_name": "Tunai",
					"proof_file": proof["file_url"],
				},
			)

		# Overpayment against receipt is rejected (outstanding 35000 < 36000).
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_payment(
				self.outlet_a.name,
				{
					"purchase_receipt": rcpt["name"],
					"amount": 36000,
					"payment_method_name": "Tunai",
				},
			)

		# Finish receipt payment; receipt becomes Lunas, PO stays Sebagian (60000 / 100000).
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{
				"purchase_receipt": rcpt["name"],
				"amount": 35000,
				"payment_method_name": "Tunai",
			},
		)
		rcpt_after_2 = purchasing.get_purchase_receipt(self.outlet_a.name, rcpt["name"])
		po_after_2 = purchasing.get_purchase_order(self.outlet_a.name, po["name"])
		self.assertEqual(rcpt_after_2["payment_status"], "Lunas")
		self.assertEqual(rcpt_after_2["outstanding_amount"], 0.0)
		self.assertEqual(po_after_2["paid_amount"], 60000.0)
		self.assertEqual(po_after_2["outstanding_amount"], 40000.0)
		self.assertEqual(po_after_2["payment_status"], "Sebagian")

		# Cancel PO without receipt is also blocked once paid_amount > 0.
		po_pay_only = self._create_ordered_po(items=[{"product": self.prod_a1.name, "qty": 2, "unit_cost": 10000}])
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{"purchase_order": po_pay_only["name"], "amount": 5000, "payment_method_name": "Tunai"},
		)
		with self.assertRaises(frappe.ValidationError):
			purchasing.cancel_purchase_order(self.outlet_a.name, po_pay_only["name"])

		# Overpayment against PO direct payment is rejected.
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_payment(
				self.outlet_a.name,
				{"purchase_order": po_pay_only["name"], "amount": 16000, "payment_method_name": "Tunai"},
			)

		# PO-linked receipt payment is capped by BOTH receipt and parent PO outstanding amounts.
		po_cap = self._create_ordered_po(items=[{"product": self.prod_a1.name, "qty": 10, "unit_cost": 10000}])
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{"purchase_order": po_cap["name"], "amount": 40000, "payment_method_name": "Tunai"},
		)
		rcpt_cap = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{"purchase_order": po_cap["name"], "items": [{"product": self.prod_a1.name, "qty": 10}]},
		)
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_payment(
				self.outlet_a.name,
				{"purchase_receipt": rcpt_cap["name"], "amount": 70000, "payment_method_name": "Tunai"},
			)
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{"purchase_receipt": rcpt_cap["name"], "amount": 60000, "payment_method_name": "Tunai"},
		)
		self.assertEqual(purchasing.get_purchase_order(self.outlet_a.name, po_cap["name"])["payment_status"], "Lunas")
		self.assertEqual(purchasing.get_purchase_receipt(self.outlet_a.name, rcpt_cap["name"])["payment_status"], "Sebagian")

		# Bool / zero / missing target rejected.
		for bad_pay in (
			{"purchase_order": po_pay_only["name"], "amount": True, "payment_method_name": "Tunai"},
			{"purchase_order": po_pay_only["name"], "amount": 0, "payment_method_name": "Tunai"},
			{"supplier": self.sup_a.name, "amount": 1000, "payment_method_name": "Tunai"},
		):
			with self.assertRaises(frappe.ValidationError):
				purchasing.create_purchase_payment(self.outlet_a.name, bad_pay)

		self.assertEqual(
			len(purchasing.list_purchase_payments(self.outlet_a.name, purchase_order=po["name"])),
			2,
		)
		self.assertEqual(
			len(
				purchasing.list_purchase_payments(
					self.outlet_a.name,
					supplier=self.sup_a.name,
					purchase_receipt=rcpt["name"],
					date_from=today(),
					date_to=today(),
					limit=1,
				)
			),
			1,
		)
		self.assertEqual(
			len(
				purchasing.list_purchase_receipts(
					self.outlet_a.name,
					supplier=self.sup_a.name,
					purchase_order=po["name"],
					payment_status="Lunas",
					date_from=today(),
					date_to=today(),
					limit=5,
				)
			),
			1,
		)
		po_detail = purchasing.get_purchase_order(self.outlet_a.name, po["name"])
		self.assertEqual(po_detail["receipts"][0]["paid_amount"], 60000.0)
		self.assertEqual(po_detail["receipts"][0]["outstanding_amount"], 0.0)
		self.assertEqual(po_detail["payments"][0]["amount"], 35000.0)

	def test_list_payables_no_double_counting(self):
		frappe.set_user(self.manager_a.name)

		# 1. Draft PO (excluded from payables).
		purchasing.save_purchase_order(
			self.outlet_a.name,
			{"supplier": self.sup_a.name, "items": [{"product": self.prod_a1.name, "qty": 10, "unit_cost": 5000}]},
		)
		# 2. Ordered PO (100k) with linked Receipt (60k) -> only PO counted!
		po = self._create_ordered_po(items=[{"product": self.prod_a1.name, "qty": 10, "unit_cost": 10000}])
		rcpt_linked = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{"purchase_order": po["name"], "items": [{"product": self.prod_a1.name, "qty": 6}]},
		)
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{"purchase_receipt": rcpt_linked["name"], "amount": 20000, "payment_method_name": "Tunai"},
		)
		# 3. Standalone Receipt (50k, paid 50k -> Lunas).
		rcpt_paid = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{"supplier": self.sup_a.name, "items": [{"product": self.prod_a2.name, "qty": 2, "unit_cost": 25000}]},
		)
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{"purchase_receipt": rcpt_paid["name"], "amount": 50000, "payment_method_name": "Tunai"},
		)
		# 4. Standalone Receipt (40k, unpaid).
		rcpt_open = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{"supplier": self.sup_hq_a.name, "items": [{"product": self.prod_a2.name, "qty": 2, "unit_cost": 20000}]},
		)

		unpaid_res = purchasing.list_payables(self.outlet_a.name)
		self.assertEqual(
			{(r["doctype"], r["name"]) for r in unpaid_res["items"]},
			{
				("POS 2 Purchase Order", po["name"]),
				("POS 2 Purchase Receipt", rcpt_open["name"]),
			},
		)
		# Summary covers ALL non-draft/non-cancelled payables (PO 100k + paid 50k + open 40k = 190k).
		self.assertEqual(
			unpaid_res["summary"],
			{
				"total_billed": 190000.0,
				"total_paid": 70000.0,
				"total_outstanding": 120000.0,
				"unpaid_count": 2,
			},
		)

		all_res = purchasing.list_payables(self.outlet_a.name, include_paid=1)
		self.assertEqual(len(all_res["items"]), 3)
		self.assertNotIn(rcpt_linked["name"], {r["name"] for r in all_res["items"]})

		hq_only_res = purchasing.list_payables(self.outlet_a.name, supplier=self.sup_hq_a.name)
		self.assertEqual([r["name"] for r in hq_only_res["items"]], [rcpt_open["name"]])
		self.assertEqual(hq_only_res["summary"]["total_outstanding"], 40000.0)

	def test_hq_bridge_remote_rest_create_retry_failure_pull_and_scrubbing(self):
		frappe.set_user("Administrator")
		api_key = "hq-key-secret-abc"
		api_secret = "hq-token-xyz-999"
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet_doc.hq_bridge_mode = "Remote REST API"
		outlet_doc.hq_base_url = "https://hq.rotiropi.example"
		outlet_doc.hq_api_key = api_key
		outlet_doc.hq_api_secret = api_secret
		outlet_doc.hq_customer_name = "Outlet Purchasing A"
		outlet_doc.hq_auto_submit_so = 1
		outlet_doc.save(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		# Missing hq_item_code on prod_a2 raises ValidationError naming the product.
		po_missing = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a2.name, "qty": 2, "unit_cost": 20000}],
		)
		with self.assertRaises(frappe.ValidationError) as ctx:
			purchasing.sync_po_to_hq(self.outlet_a.name, po_missing["name"])
		self.assertIn("Mentega Premium", str(ctx.exception))

		# Filling hq_item_code on product later backfills the PO item row during sync.
		frappe.db.set_value("POS 2 Product", self.prod_a2.name, "hq_item_code", "HQ-MENTEGA")
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(200, {"data": []}),
				_mock_response(
					200,
					{"data": {"name": "SAL-ORD-2026-BF", "docstatus": 1, "status": "To Deliver", "per_delivered": 0, "per_billed": 0}},
				),
			]
			backfill_res = purchasing.sync_po_to_hq(self.outlet_a.name, po_missing["name"])
		self.assertTrue(backfill_res["synced"])
		self.assertEqual(backfill_res["po"]["items"][0]["hq_item_code"], "HQ-MENTEGA")

		# Valid HQ PO with prod_a1 (has hq_item_code='HQ-TEPUNG').
		po = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a1.name, "qty": 5, "unit_cost": 12000}],
		)

		# 1. Create SO + auto-submit via PUT docstatus=1.
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(200, {"data": []}),
				_mock_response(
					200,
					{
						"data": {
							"name": "SAL-ORD-2026-0001",
							"docstatus": 0,
							"status": "Draft",
							"per_delivered": 0,
							"per_billed": 0,
						}
					},
				),
				_mock_response(
					200,
					{
						"data": {
							"name": "SAL-ORD-2026-0001",
							"docstatus": 1,
							"status": "To Deliver and Bill",
							"per_delivered": 0,
							"per_billed": 0,
						}
					},
				),
			]
			sync_res = purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])

		self.assertTrue(sync_res["synced"])
		self.assertFalse(sync_res["already_existed"])
		self.assertEqual(sync_res["po"]["hq_sync_status"], "Synced")
		self.assertEqual(sync_res["po"]["hq_sales_order"], "SAL-ORD-2026-0001")
		self.assertEqual(sync_res["po"]["hq_delivery_status"], "Belum Dikirim")
		self.assertEqual(sync_res["po"]["hq_invoice_status"], "Belum Ditagih")
		self.assertEqual(mock_req.call_args_list[0].args[0], "GET")
		self.assertEqual(mock_req.call_args_list[1].args[0], "POST")
		self.assertEqual(mock_req.call_args_list[2].args[0], "PUT")
		self.assertEqual(mock_req.call_args_list[2].kwargs["json"], {"docstatus": 1})
		self.assertFalse(mock_req.call_args_list[1].kwargs["allow_redirects"])

		# 2. Idempotent retry finds existing SO without POSTing again.
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.return_value = _mock_response(
				200,
				{
					"data": [
						{
							"name": "SAL-ORD-2026-0001",
							"docstatus": 1,
							"status": "To Bill",
							"per_delivered": 50,
							"per_billed": 100,
						}
					]
				},
			)
			retry_res = purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])
		self.assertTrue(retry_res["synced"])
		self.assertTrue(retry_res["already_existed"])
		self.assertEqual(mock_req.call_count, 1)
		self.assertEqual(retry_res["po"]["hq_delivery_status"], "Dikirim Sebagian (50%)")
		self.assertEqual(retry_res["po"]["hq_invoice_status"], "Sudah Ditagih")

		# 3. Pull HQ status updates Indonesian labels.
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.return_value = _mock_response(
				200,
				{
					"data": {
						"name": "SAL-ORD-2026-0001",
						"customer": "Outlet Purchasing A",
						"po_no": po["po_no"],
						"status": "Completed",
						"per_delivered": 100,
						"per_billed": 33.3,
					}
				},
			)
			pull_res = purchasing.pull_hq_po_status(self.outlet_a.name, po["name"])
		self.assertTrue(pull_res["synced"])
		self.assertEqual(pull_res["po"]["hq_so_status"], "Completed")
		self.assertEqual(pull_res["po"]["hq_delivery_status"], "Terkirim Penuh")
		self.assertEqual(pull_res["po"]["hq_invoice_status"], "Ditagih Sebagian (33.3%)")

		# 3b. Pull HQ status rejects mismatched/missing customer or po_no and persists hq_sync_error.
		po_doc_local = frappe.get_doc("POS 2 Purchase Order", po["name"])
		prev_synced_at = pull_res["po"]["hq_last_synced_at"]
		for bad_so_data in (
			{"name": "SAL-ORD-2026-0001", "customer": "Outlet Lain", "po_no": po["po_no"], "status": "Cancelled", "per_delivered": 0, "per_billed": 0},
			{"name": "SAL-ORD-2026-0001", "customer": "Outlet Purchasing A", "po_no": "PO-LAIN-999", "status": "Cancelled", "per_delivered": 0, "per_billed": 0},
			{"name": "SAL-ORD-2026-0001", "status": "Cancelled", "per_delivered": 0, "per_billed": 0},
		):
			with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
				mock_req.return_value = _mock_response(200, {"data": bad_so_data})
				with self.assertRaises(hq_bridge.HQBridgeError):
					hq_bridge.pull_purchase_order_hq_status(outlet_doc, po_doc_local)
				mismatch_res = purchasing.pull_hq_po_status(self.outlet_a.name, po["name"])
			self.assertFalse(mismatch_res["synced"])
			self.assertTrue(mismatch_res["po"]["hq_sync_error"])
			self.assertEqual(mismatch_res["po"]["hq_so_status"], "Completed")
			self.assertEqual(mismatch_res["po"]["hq_delivery_status"], "Terkirim Penuh")
			self.assertEqual(mismatch_res["po"]["hq_invoice_status"], "Ditagih Sebagian (33.3%)")
			self.assertEqual(mismatch_res["po"]["hq_last_synced_at"], prev_synced_at)

		# 4. Remote HTTP 500 and timeout preserve PO Ordered, set Failed, and scrub secrets.
		po_fail = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a1.name, "qty": 3, "unit_cost": 12000}],
		)
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.return_value = _mock_response(
				500,
				text=f"Error token {api_key}:{api_secret} leaked {api_key} and {api_secret}",
			)
			fail_res = purchasing.sync_po_to_hq(self.outlet_a.name, po_fail["name"])
		self.assertFalse(fail_res["synced"])
		self.assertEqual(fail_res["po"]["status"], "Ordered")
		self.assertEqual(fail_res["po"]["hq_sync_status"], "Failed")
		self.assertNotIn(api_key, fail_res["error"])
		self.assertNotIn(api_secret, fail_res["error"])
		self.assertNotIn(api_key, fail_res["po"]["hq_sync_error"])
		self.assertNotIn(api_secret, fail_res["po"]["hq_sync_error"])

		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = requests.Timeout(f"timeout using {api_secret}")
			timeout_res = purchasing.sync_po_to_hq(self.outlet_a.name, po_fail["name"])
		self.assertFalse(timeout_res["synced"])
		self.assertNotIn(api_secret, timeout_res["error"])
		self.assertLessEqual(len(hq_bridge.scrub_hq_error("x" * 900)), 500)

		# URL-encoded secret and Authorization header are scrubbed cleanly.
		special_secret = "sec+ret/with=chars"
		scrubbed = hq_bridge.scrub_hq_error(
			f"Authorization: Basic abcdef12345 bad={quote(special_secret, safe='')} raw={special_secret}",
			secrets=(special_secret,),
		)
		self.assertNotIn("abcdef12345", scrubbed)
		self.assertNotIn(special_secret, scrubbed)
		self.assertNotIn(quote(special_secret, safe=""), scrubbed)

		# 5. Create succeeds but submit fails -> preserves hq_sales_order & Draft status; retry submits Draft.
		po_retry = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a1.name, "qty": 2, "unit_cost": 12000}],
		)
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(200, {"data": []}),
				_mock_response(
					200,
					{"data": {"name": "SAL-ORD-DRAFT-1", "docstatus": 0, "status": "Draft", "per_delivered": 0, "per_billed": 0}},
				),
				_mock_response(500, text="submit exploded"),
			]
			sub_fail = purchasing.sync_po_to_hq(self.outlet_a.name, po_retry["name"])
		self.assertFalse(sub_fail["synced"])
		self.assertEqual(sub_fail["po"]["hq_sync_status"], "Failed")
		self.assertEqual(sub_fail["po"]["hq_sales_order"], "SAL-ORD-DRAFT-1")
		self.assertEqual(sub_fail["po"]["hq_so_status"], "Draft")
		self.assertIsNone(sub_fail["po"]["hq_last_synced_at"])

		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(
					200,
					{"data": [{"name": "SAL-ORD-DRAFT-1", "docstatus": 0, "status": "Draft", "per_delivered": 0, "per_billed": 0}]},
				),
				_mock_response(
					200,
					{"data": {"name": "SAL-ORD-DRAFT-1", "docstatus": 1, "status": "To Deliver and Bill", "per_delivered": 0, "per_billed": 0}},
				),
			]
			sub_retry = purchasing.sync_po_to_hq(self.outlet_a.name, po_retry["name"])
		self.assertTrue(sub_retry["synced"])
		self.assertTrue(sub_retry["already_existed"])
		self.assertEqual(mock_req.call_args_list[1].args[0], "PUT")
		self.assertEqual(mock_req.call_args_list[1].kwargs["json"], {"docstatus": 1})
		self.assertEqual(sub_retry["po"]["hq_sales_order"], "SAL-ORD-DRAFT-1")
		self.assertEqual(sub_retry["po"]["hq_so_status"], "To Deliver and Bill")

		# 6. Non-dict 2xx JSON responses fail cleanly as Failed sync.
		for bad_json in ([], "ok"):
			with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
				mock_req.return_value = _mock_response(200, bad_json)
				bad_res = purchasing.sync_po_to_hq(self.outlet_a.name, po_fail["name"])
			self.assertFalse(bad_res["synced"])
			self.assertEqual(bad_res["po"]["hq_sync_status"], "Failed")

		# 7. Blank po_no is rejected before contacting HQ.
		frappe.db.set_value("POS 2 Purchase Order", po_fail["name"], "po_no", "")
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			with self.assertRaises(frappe.ValidationError):
				purchasing.sync_po_to_hq(self.outlet_a.name, po_fail["name"])
			mock_req.assert_not_called()

		# 8. Sync/pull update only HQ columns: paid_amount and last successful hq_last_synced_at stay intact on failure.
		purchasing.create_purchase_payment(
			self.outlet_a.name,
			{"purchase_order": po["name"], "amount": 15000, "payment_method_name": "Tunai"},
		)
		last_synced = purchasing.get_purchase_order(self.outlet_a.name, po["name"])["hq_last_synced_at"]
		self.assertIsNotNone(last_synced)
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.return_value = _mock_response(503, text="hq down")
			pull_fail = purchasing.pull_hq_po_status(self.outlet_a.name, po["name"])
		self.assertFalse(pull_fail["synced"])
		self.assertEqual(pull_fail["po"]["paid_amount"], 15000.0)
		self.assertEqual(pull_fail["po"]["hq_last_synced_at"], last_synced)

		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.return_value = _mock_response(503, text="hq down")
			sync_fail_again = purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])
		self.assertFalse(sync_fail_again["synced"])
		self.assertEqual(sync_fail_again["po"]["paid_amount"], 15000.0)
		self.assertEqual(sync_fail_again["po"]["hq_sales_order"], "SAL-ORD-2026-0001")
		self.assertEqual(sync_fail_again["po"]["hq_last_synced_at"], last_synced)

	def test_hq_bridge_remote_url_ssrf_and_redirect_guards(self):
		frappe.set_user("Administrator")
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet_doc.hq_bridge_mode = "Remote REST API"
		outlet_doc.hq_base_url = "https://hq.rotiropi.example"
		outlet_doc.hq_api_key = "k-ssrf"
		outlet_doc.hq_api_secret = "s-ssrf"
		outlet_doc.hq_customer_name = "Outlet A"
		outlet_doc.save(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		po = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a1.name, "qty": 1, "unit_cost": 12000}],
		)

		with patch.dict(frappe.conf, {"developer_mode": 0}, clear=False):
			for bad_url in (
				"http://hq.example.com",
				"https://user:pass@hq.example.com",
				"https://hq.example.com?foo=bar",
				"https://hq.example.com#frag",
				"ftp://hq.example.com",
				"https://",
				"https://169.254.169.254",
				"https://[fe80::1]",
				"https://0.0.0.0",
				"https://[::]",
				"https://224.0.0.1",
			):
				frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "hq_base_url", bad_url)
				with self.assertRaises(frappe.ValidationError, msg=f"bad_url={bad_url}"):
					purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])

			# RFC1918 HTTPS host is permitted (LAN/VPN ERPNext HQ).
			frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "hq_base_url", "https://10.0.0.5")
			with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
				mock_req.side_effect = [
					_mock_response(200, {"data": []}),
					_mock_response(200, {"data": {"name": "SO-LAN-1", "docstatus": 1, "status": "To Deliver", "per_delivered": 0, "per_billed": 0}}),
				]
				lan_res = purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])
			self.assertTrue(lan_res["synced"])

			# Path-traversal / invalid hq_sales_order values are rejected cleanly.
			for bad_so in ("..", ".", "SO/1", "SO\\1", "SO\x001"):
				frappe.db.set_value("POS 2 Purchase Order", po["name"], "hq_sales_order", bad_so)
				with self.assertRaises(frappe.ValidationError, msg=f"bad_so={bad_so!r}"):
					purchasing.pull_hq_po_status(self.outlet_a.name, po["name"])

			# Localhost HTTP is permitted even outside developer_mode.
			frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "hq_base_url", "http://127.0.0.1:8000")
			with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
				mock_req.return_value = _mock_response(302, text="redirect")
				redirect_res = purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])
			self.assertFalse(redirect_res["synced"])
			self.assertEqual(redirect_res["po"]["hq_sync_status"], "Failed")
			self.assertIn("redirect", redirect_res["error"].lower())

	def test_hq_bridge_samesite_missing_erpnext_and_mocked_doc(self):
		frappe.set_user("Administrator")
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet_doc.hq_bridge_mode = "Same-Site"
		outlet_doc.hq_customer_name = "Outlet Same Site"
		outlet_doc.hq_auto_submit_so = 1
		outlet_doc.save(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)
		po = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a1.name, "qty": 2, "unit_cost": 12000}],
		)

		# Missing Sales Order DocType (Frappe-only environment) -> clear ValidationError.
		real_exists = frappe.db.exists

		def missing_so_exists(doctype, *args, **kwargs):
			if doctype == "DocType" and args and args[0] == "Sales Order":
				return False
			return real_exists(doctype, *args, **kwargs)

		with patch.object(frappe.db, "exists", side_effect=missing_so_exists):
			with self.assertRaises(frappe.ValidationError) as ctx:
				purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])
		self.assertIn("ERPNext", str(ctx.exception))

		# Mocked Same-Site ERPNext Sales Order creation, auto-submit, and status pull.
		fake_so = MagicMock()
		fake_so.name = "SO-LOCAL-0001"
		fake_so.status = "To Deliver and Bill"
		fake_so.per_delivered = 0
		fake_so.per_billed = 0
		fake_so.insert.return_value = fake_so

		real_get_all = frappe.get_all
		real_get_doc = frappe.get_doc
		real_get_value = frappe.db.get_value

		def fake_exists(doctype, *args, **kwargs):
			if doctype == "DocType" and args and args[0] == "Sales Order":
				return "Sales Order"
			return real_exists(doctype, *args, **kwargs)

		def fake_get_all(doctype, *args, **kwargs):
			if doctype == "Sales Order":
				return []
			return real_get_all(doctype, *args, **kwargs)

		def fake_get_doc(arg, *args, **kwargs):
			if isinstance(arg, dict) and arg.get("doctype") == "Sales Order":
				return fake_so
			return real_get_doc(arg, *args, **kwargs)

		seen_so_fields = []

		def fake_get_value(doctype, *args, **kwargs):
			if doctype == "Sales Order":
				if len(args) >= 2:
					seen_so_fields.append(args[1])
				return frappe._dict(
					customer="Outlet Same Site",
					po_no=po["po_no"],
					status="Completed",
					per_delivered=100,
					per_billed=100,
				)
			return real_get_value(doctype, *args, **kwargs)

		with (
			patch.object(frappe.db, "exists", side_effect=fake_exists),
			patch.object(frappe, "get_all", side_effect=fake_get_all),
			patch.object(frappe, "get_doc", side_effect=fake_get_doc),
			patch.object(frappe.db, "get_value", side_effect=fake_get_value),
		):
			sync_res = purchasing.sync_po_to_hq(self.outlet_a.name, po["name"])
			self.assertTrue(sync_res["synced"])
			self.assertFalse(sync_res["already_existed"])
			self.assertEqual(sync_res["po"]["hq_sales_order"], "SO-LOCAL-0001")
			fake_so.insert.assert_called_once_with(ignore_permissions=True)
			fake_so.submit.assert_called_once()

			pull_res = purchasing.pull_hq_po_status(self.outlet_a.name, po["name"])
			self.assertTrue(pull_res["synced"])
			self.assertEqual(pull_res["po"]["hq_delivery_status"], "Terkirim Penuh")
			self.assertEqual(pull_res["po"]["hq_invoice_status"], "Sudah Ditagih")
			self.assertTrue(seen_so_fields)
			self.assertIn("customer", seen_so_fields[-1])
			self.assertIn("po_no", seen_so_fields[-1])

		# Same-Site status pull rejects mismatched customer or po_no and persists hq_sync_error.
		po_local_doc = frappe.get_doc("POS 2 Purchase Order", po["name"])
		for bad_row in (
			frappe._dict(customer="Customer Lain", po_no=po["po_no"], status="Cancelled", per_delivered=0, per_billed=0),
			frappe._dict(customer="Outlet Same Site", po_no="PO-WRONG-1", status="Cancelled", per_delivered=0, per_billed=0),
		):
			def fake_bad_so_get_value(doctype, *args, _row=bad_row, **kwargs):
				if doctype == "Sales Order":
					return _row
				return real_get_value(doctype, *args, **kwargs)

			with (
				patch.object(frappe.db, "exists", side_effect=fake_exists),
				patch.object(frappe.db, "get_value", side_effect=fake_bad_so_get_value),
			):
				with self.assertRaises(hq_bridge.HQBridgeError):
					hq_bridge.pull_purchase_order_hq_status(outlet_doc, po_local_doc)
				bad_pull = purchasing.pull_hq_po_status(self.outlet_a.name, po["name"])
			self.assertFalse(bad_pull["synced"])
			self.assertTrue(bad_pull["po"]["hq_sync_error"])
			self.assertEqual(bad_pull["po"]["hq_so_status"], "Completed")

		# Same-Site submit failure rolls back savepoint so no orphaned Draft SO remains.
		po_fail = self._create_ordered_po(
			supplier=self.sup_hq_a,
			items=[{"product": self.prod_a1.name, "qty": 1, "unit_cost": 12000}],
		)
		failing_so = MagicMock()
		failing_so.name = "SO-LOCAL-FAIL"
		failing_so.insert.return_value = failing_so
		failing_so.submit.side_effect = RuntimeError("submit failed")
		with (
			patch.object(frappe.db, "exists", side_effect=fake_exists),
			patch.object(frappe, "get_all", side_effect=fake_get_all),
			patch.object(frappe, "get_doc", side_effect=lambda arg, *a, **kw: failing_so if isinstance(arg, dict) and arg.get("doctype") == "Sales Order" else real_get_doc(arg, *a, **kw)),
			patch.object(frappe.db, "savepoint", wraps=frappe.db.savepoint) as sp_spy,
			patch.object(frappe.db, "rollback", wraps=frappe.db.rollback) as rb_spy,
		):
			fail_res = purchasing.sync_po_to_hq(self.outlet_a.name, po_fail["name"])
		self.assertFalse(fail_res["synced"])
		self.assertEqual(fail_res["po"]["hq_sync_status"], "Failed")
		self.assertEqual(fail_res["po"]["hq_sales_order"], "")
		sp_spy.assert_any_call("pos2_samesite_so")
		rb_spy.assert_any_call(save_point="pos2_samesite_so")

		# Same-Site idempotent retry on an existing Draft SO auto-submits it inside a savepoint.
		draft_so_doc = MagicMock()
		draft_so_doc.name = "SO-LOCAL-DRAFT"
		draft_so_doc.docstatus = 1
		draft_so_doc.status = "To Deliver and Bill"
		draft_so_doc.per_delivered = 0
		draft_so_doc.per_billed = 0
		with (
			patch.object(frappe.db, "exists", side_effect=fake_exists),
			patch.object(
				frappe,
				"get_all",
				side_effect=lambda dt, *a, **kw: [frappe._dict(name="SO-LOCAL-DRAFT", docstatus=0, status="Draft", per_delivered=0, per_billed=0)]
				if dt == "Sales Order"
				else real_get_all(dt, *a, **kw),
			),
			patch.object(
				frappe,
				"get_doc",
				side_effect=lambda arg, *a, **kw: draft_so_doc if arg == "Sales Order" and a and a[0] == "SO-LOCAL-DRAFT" else real_get_doc(arg, *a, **kw),
			),
		):
			draft_retry = purchasing.sync_po_to_hq(self.outlet_a.name, po_fail["name"])
		self.assertTrue(draft_retry["synced"])
		self.assertTrue(draft_retry["already_existed"])
		self.assertEqual(draft_retry["po"]["hq_sales_order"], "SO-LOCAL-DRAFT")
		self.assertEqual(draft_retry["po"]["hq_so_status"], "To Deliver and Bill")
		draft_so_doc.submit.assert_called_once()

	def test_for_update_locking_queries_against_stale_reads(self):
		frappe.set_user(self.manager_a.name)
		po = purchasing.save_purchase_order(
			self.outlet_a.name,
			{
				"supplier": self.sup_a.name,
				"items": [{"product": self.prod_a1.name, "qty": 5, "unit_cost": 10000}],
			},
		)
		proof = save_private_outlet_file(
			self.outlet_a.name,
			"lock-proof.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=self.sup_a.name,
		)
		self._track(proof["file_url"])

		sql_queries: list[str] = []
		real_sql = frappe.db.sql

		def spy_sql(query, *args, **kwargs):
			sql_queries.append(query)
			return real_sql(query, *args, **kwargs)

		with patch.object(frappe.db, "sql", side_effect=spy_sql):
			purchasing.submit_purchase_order(self.outlet_a.name, po["name"])
			rcpt = purchasing.create_purchase_receipt(
				self.outlet_a.name,
				{"purchase_order": po["name"], "items": [{"product": self.prod_a1.name, "qty": 2}]},
			)
			purchasing.create_purchase_payment(
				self.outlet_a.name,
				{
					"purchase_receipt": rcpt["name"],
					"amount": 10000,
					"payment_method_name": "Tunai",
					"proof_file": proof["file_url"],
				},
			)
			po_cancel = self._create_ordered_po()
			cancel_start = len(sql_queries)
			purchasing.cancel_purchase_order(self.outlet_a.name, po_cancel["name"])
			cancel_queries = sql_queries[cancel_start:]

		outlet_lock_idx = next(
			(i for i, q in enumerate(cancel_queries) if "`tabPOS 2 Outlet`" in q and "FOR UPDATE" in q),
			-1,
		)
		po_lock_idx = next(
			(i for i, q in enumerate(cancel_queries) if "`tabPOS 2 Purchase Order`" in q and "FOR UPDATE" in q),
			-1,
		)
		self.assertGreaterEqual(outlet_lock_idx, 0, f"Missing Outlet lock in {cancel_queries}")
		self.assertGreater(po_lock_idx, outlet_lock_idx, f"Outlet must lock before PO in {cancel_queries}")

		self.assertTrue(
			any("`tabPOS 2 Purchase Order`" in q and "`status`" in q and "`paid_amount`" in q and "FOR UPDATE" in q for q in sql_queries)
		)
		self.assertTrue(
			any("`tabPOS 2 Purchase Order Item`" in q and "`received_qty`" in q and "FOR UPDATE" in q for q in sql_queries)
		)
		self.assertTrue(
			any("`tabPOS 2 Purchase Receipt`" in q and "status = 'Posted'" in q and "FOR UPDATE" in q for q in sql_queries)
		)
		self.assertTrue(
			any("`tabPOS 2 Purchase Payment`" in q and "purchase_order = %s" in q and "FOR UPDATE" in q for q in sql_queries)
		)
		self.assertTrue(
			any("`tabFile`" in q and "file_url = %s" in q and "FOR UPDATE" in q for q in sql_queries)
		)

	def test_hq_po_autolinks_new_and_existing_hq_items_with_guards_and_rollback(self):
		from ropi_pos_2.api import purchasing

		frappe.set_user("Administrator")
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{
				"hq_bridge_mode": "Remote REST API",
				"hq_base_url": "https://hq.juri.example",
				"hq_customer_name": "FRC A",
			},
		)
		# Local product without hq_item_code sharing the same name as an HQ item.
		local_same_name = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Adonan Frozen",
				"price": 25000,
				"hpp": 15000,
				"track_stock": 1,
				"show_in_pos": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		# Archived product already linked to HQ-ARCHIVED.
		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Item Lama Arsip",
				"price": 10000,
				"hpp": 5000,
				"hq_item_code": "HQ-ARCHIVED",
				"is_active": 0,
			}
		).insert(ignore_permissions=True)

		frappe.set_user(self.manager_a.name)

		# 1) Local supplier rejects hq_item_code-only rows.
		with self.assertRaises(frappe.ValidationError):
			purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"supplier": self.sup_a.name,
					"order_date": today(),
					"items": [{"hq_item_code": "HQ-NEW-DOUGH", "qty": 2, "unit_cost": 40000}],
				},
			)

		# 2) Archived duplicate hq_item_code is rejected clearly.
		with self.assertRaises(frappe.ValidationError) as ctx_arch:
			purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"supplier": self.sup_hq_a.name,
					"order_date": today(),
					"items": [{"hq_item_code": "hq-archived", "qty": 1, "unit_cost": 5000}],
				},
			)
		self.assertIn("arsip", str(ctx_arch.exception).lower())

		# 3) Unknown HQ item code raises ValidationError and rolls back any auto-created product.
		before_count = frappe.db.count("POS 2 Product", {"outlet": self.outlet_a.name})
		with patch(
			"ropi_pos_2.api.purchasing.hq_bridge.fetch_hq_items_by_codes",
			return_value={
				"hq-new-dough": {
					"hq_item_code": "HQ-NEW-DOUGH",
					"item_name": "Adonan Frozen",
					"item_group": "Bahan Baku FRC",
					"stock_uom": "Pack",
					"hq_rate": 40000.0,
				}
			},
		):
			with self.assertRaises(frappe.ValidationError):
				purchasing.save_purchase_order(
					self.outlet_a.name,
					{
						"supplier": self.sup_hq_a.name,
						"order_date": today(),
						"items": [
							{"hq_item_code": "HQ-NEW-DOUGH", "qty": 2, "unit_cost": 40000},
							{"hq_item_code": "HQ-UNKNOWN", "qty": 1, "unit_cost": 1000},
						],
					},
				)
		self.assertEqual(frappe.db.count("POS 2 Product", {"outlet": self.outlet_a.name}), before_count)

		# 4) Valid HQ PO: mixes existing HQ product (prod_a1, hq_item_code='HQ-TEPUNG') and new HQ item colliding on name.
		orig_price = frappe.db.get_value("POS 2 Product", self.prod_a1.name, "price")
		with patch(
			"ropi_pos_2.api.purchasing.hq_bridge.fetch_hq_items_by_codes",
			return_value={
				"hq-new-dough": {
					"hq_item_code": "HQ-NEW-DOUGH",
					"item_name": "Adonan Frozen",
					"item_group": "Bahan Baku FRC",
					"stock_uom": "Pack Baru",
					"hq_rate": 40000.0,
				}
			},
		):
			po = purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"supplier": self.sup_hq_a.name,
					"order_date": today(),
					"submit": 1,
					"items": [
						{"hq_item_code": "hq-tepung", "qty": 3, "unit_cost": 11000},
						{"hq_item_code": "HQ-NEW-DOUGH", "qty": 2, "unit_cost": 41000},
					],
				},
			)

		self.assertEqual(po["status"], "Ordered")
		self.assertEqual(len(po["items"]), 2)
		self.assertEqual(po["items"][0]["product"], self.prod_a1.name)
		self.assertEqual(po["items"][0]["hq_item_code"], "HQ-TEPUNG")
		# Existing product selling price and show_in_pos untouched.
		self.assertEqual(frappe.db.get_value("POS 2 Product", self.prod_a1.name, "price"), orig_price)

		auto_prod_name = po["items"][1]["product"]
		self.assertNotEqual(auto_prod_name, local_same_name.name)
		auto_prod = frappe.get_doc("POS 2 Product", auto_prod_name)
		self.assertEqual(auto_prod.product_name, "Adonan Frozen (HQ-NEW-DOUGH)")
		self.assertEqual(auto_prod.hq_item_code, "HQ-NEW-DOUGH")
		self.assertEqual(cint(auto_prod.show_in_pos), 0)
		self.assertEqual(cint(auto_prod.track_stock), 1)
		self.assertEqual(auto_prod.price, 0)
		self.assertEqual(auto_prod.hpp, 41000)
		self.assertEqual(frappe.db.get_value("POS 2 Unit", auto_prod.unit, "unit_name"), "Pack Baru")

		# Receiving the HQ PO updates stock & weighted HPP on the auto-created local product.
		purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"items": [
					{"po_item_ref": po["items"][1]["name"], "qty": 2, "unit_cost": 41000},
				],
			},
		)
		self.assertEqual(frappe.db.get_value("POS 2 Product", auto_prod_name, "current_stock"), 2)

	def test_purchase_uom_conversion_on_hq_autocreate_and_receipts(self):
		frappe.set_user("Administrator")
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet_a.name,
			{
				"hq_bridge_mode": "Remote REST API",
				"hq_base_url": "https://hq.juri.example",
				"hq_customer_name": "FRC A",
			},
		)
		unit_g = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_a.name, "unit_name": "g", "is_active": 1}
		).insert(ignore_permissions=True)
		coffee = make_product(
			self.outlet_a.name,
			"Coffee Latte (500 g)",
			unit=unit_g.name,
			price=0,
			hpp=0,
			track_stock=1,
			show_in_pos=0,
		)
		frappe.db.set_value(
			"POS 2 Product",
			coffee.name,
			{"purchase_uom": "Pack", "purchase_conversion_factor": 500.0},
		)

		frappe.set_user(self.manager_a.name)
		with patch(
			"ropi_pos_2.api.purchasing.hq_bridge.fetch_hq_items_by_codes",
			return_value={
				"pj260013": {
					"hq_item_code": "PJ260013",
					"item_name": "Dough Ropi Coklat",
					"item_group": "Produk Jadi Pabrik",
					"stock_uom": "Pack",
					"base_stock_uom": "Pcs",
					"conversion_factor": 12.0,
					"hq_rate": 36000.0,
				}
			},
		):
			po = purchasing.save_purchase_order(
				self.outlet_a.name,
				{
					"supplier": self.sup_hq_a.name,
					"order_date": today(),
					"submit": 1,
					"items": [{"hq_item_code": "PJ260013", "qty": 3, "unit_cost": 36000}],
				},
			)

		po_item = po["items"][0]
		dough = frappe.get_doc("POS 2 Product", po_item["product"])
		self.assertEqual(frappe.db.get_value("POS 2 Unit", dough.unit, "unit_name"), "Pcs")
		self.assertEqual(dough.purchase_uom, "Pack")
		self.assertEqual(dough.purchase_conversion_factor, 12.0)
		self.assertEqual(dough.hpp, 3000.0)
		self.assertEqual(cint(dough.show_in_pos), 0)
		self.assertEqual(po_item["purchase_uom"], "Pack")
		self.assertEqual(po_item["unit_name"], "Pcs")
		self.assertEqual(po_item["conversion_factor"], 12.0)

		# Partial PO receipt: 2 Pack @ 36,000 -> +24 Pcs @ 3,000/Pcs, AP = 72,000
		rcpt_1 = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"items": [{"po_item_ref": po_item["name"], "qty": 2, "unit_cost": 36000}],
			},
		)
		self.assertEqual(rcpt_1["grand_total"], 72000.0)
		self.assertEqual(rcpt_1["items"][0]["qty"], 2.0)
		self.assertEqual(rcpt_1["items"][0]["purchase_uom"], "Pack")
		self.assertEqual(rcpt_1["items"][0]["conversion_factor"], 12.0)
		self.assertEqual(rcpt_1["items"][0]["stock_qty"], 24.0)
		self.assertEqual(rcpt_1["items"][0]["unit_name"], "Pcs")
		self.assertEqual(frappe.db.get_value("POS 2 Product", dough.name, "current_stock"), 24.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", dough.name, "hpp"), 3000.0)
		self.assertEqual(frappe.db.get_value("POS 2 Purchase Order Item", po_item["name"], "received_qty"), 2.0)

		# Remaining 1 Pack @ 35,000 (non-divisible by 12, Review Focus #3) -> +12 Pcs, total 36 Pcs
		rcpt_2 = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"items": [{"po_item_ref": po_item["name"], "qty": 1, "unit_cost": 35000}],
			},
		)
		self.assertEqual(rcpt_2["items"][0]["stock_qty"], 12.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", dough.name, "current_stock"), 36.0)
		# Weighted avg: (24 * 3000 + 35000) / 36 = 107000 / 36 = 2972.22 -> rounded IDR 2972
		self.assertAlmostEqual(
			frappe.db.get_value("POS 2 Product", dough.name, "hpp"),
			2972.0,
			delta=1.0,
		)

		# Standalone receipt: 1 Pack Coffee Latte @ 75,000 -> +500 g @ 150/g
		rcpt_coffee = purchasing.create_purchase_receipt(
			self.outlet_a.name,
			{
				"supplier": self.sup_a.name,
				"receipt_date": today(),
				"items": [{"product": coffee.name, "qty": 1, "unit_cost": 75000}],
			},
		)
		self.assertEqual(rcpt_coffee["grand_total"], 75000.0)
		self.assertEqual(rcpt_coffee["items"][0]["purchase_uom"], "Pack")
		self.assertEqual(rcpt_coffee["items"][0]["conversion_factor"], 500.0)
		self.assertEqual(rcpt_coffee["items"][0]["stock_qty"], 500.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", coffee.name, "current_stock"), 500.0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", coffee.name, "hpp"), 150.0)
