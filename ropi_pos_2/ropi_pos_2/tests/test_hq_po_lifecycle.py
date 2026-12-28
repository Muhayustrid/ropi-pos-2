import json
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ropi_pos_2.api import admin, purchasing
from ropi_pos_2.install import ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_frc_outlets import make_erpnext_customer
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import make_product
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def _mock_response(status_code: int, body: dict):
	resp = MagicMock()
	resp.status_code = status_code
	resp.json.return_value = body
	resp.text = json.dumps(body)
	return resp


class TestHQPurchaseOrderLifecycle(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def _setup_outlet_with_manager(self, code: str, name: str, **outlet_kwargs):
		outlet = make_outlet(code, name, **outlet_kwargs)
		manager = make_user(f"{code.lower()}-mgr@example.com")
		make_user_access(manager.name, ROLE_MANAGER, [outlet.name])
		return outlet, manager

	def test_list_hq_warehouses_samesite_remote_and_off(self):
		from ropi_pos_2 import hq_bridge

		outlet_off, mgr_off = self._setup_outlet_with_manager("HQWH-OFF", "Outlet WH Off")
		frappe.set_user(mgr_off.name)
		off_res = purchasing.list_hq_warehouses(outlet_off.name)
		self.assertFalse(off_res["available"])
		self.assertEqual(off_res["warehouses"], [])

		frappe.set_user("Administrator")
		outlet_ss, mgr_ss = self._setup_outlet_with_manager(
			"HQWH-SS",
			"Outlet WH SameSite",
			hq_bridge_mode="Same-Site",
			hq_customer_name="Cust WH SameSite",
		)
		frappe.set_user(mgr_ss.name)
		ss_res = purchasing.list_hq_warehouses(outlet_ss.name)
		self.assertTrue(ss_res["available"])
		names = {row["warehouse_name"] for row in ss_res["warehouses"]}
		self.assertIn("Gudang Jakarta", names)
		self.assertIn("Gudang Barang Jadi", names)
		self.assertEqual(len(ss_res["warehouses"]), 2)

		frappe.set_user("Administrator")
		outlet_rm, mgr_rm = self._setup_outlet_with_manager(
			"HQWH-RM",
			"Outlet WH Remote",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.juri.example",
			hq_api_key="key-1",
			hq_api_secret="sec-1",
			hq_customer_name="Cust WH Remote",
		)
		frappe.set_user(mgr_rm.name)
		remote_payload = {
			"data": [
				{"name": "Gudang Reject - JURI", "warehouse_name": "Gudang Reject"},
				{"name": "Gudang Jakarta - JURI", "warehouse_name": "Gudang Jakarta"},
				{"name": "Gudang Barang Jadi - JURI", "warehouse_name": "Gudang Barang Jadi"},
			]
		}
		with patch("ropi_pos_2.hq_bridge.requests.request", return_value=_mock_response(200, remote_payload)):
			rm_res = purchasing.list_hq_warehouses(outlet_rm.name)
		self.assertTrue(rm_res["available"])
		self.assertEqual(
			[row["name"] for row in rm_res["warehouses"]],
			["Gudang Barang Jadi - JURI", "Gudang Jakarta - JURI"],
		)

		# Fallback when a custom ERPNext instance does not use those two warehouse names.
		fallback_payload = {"data": [{"name": "Main WH - ACME", "warehouse_name": "Main WH"}]}
		with patch("ropi_pos_2.hq_bridge.requests.request", return_value=_mock_response(200, fallback_payload)):
			fb_rows = hq_bridge.list_hq_warehouses(frappe.get_doc("POS 2 Outlet", outlet_rm.name))
		self.assertEqual([row["name"] for row in fb_rows], ["Main WH - ACME"])

	def test_samesite_po_submit_autosyncs_submits_revises_and_cancels_live_erpnext_so(self):
		cust = make_erpnext_customer("Uji Lifecycle (FRC)")
		activated = admin.set_frc_outlet_access(cust.name, 1)
		outlet_name = activated["outlet"]["name"]
		self.assertEqual(activated["outlet"]["hq_auto_submit_so"], 1)

		manager = make_user("frc-lifecycle-mgr@example.com")
		make_user_access(manager.name, ROLE_MANAGER, [outlet_name])

		hq_item = frappe.get_all(
			"Item",
			filters={"disabled": 0, "is_sales_item": 1, "is_stock_item": 1},
			fields=["item_code", "item_name"],
			limit=1,
		)[0]

		sup_hq = purchasing.save_supplier(
			outlet_name,
			{"supplier_name": "JURI HQ", "is_hq_supplier": 1, "is_active": 1},
		)
		frappe.set_user(manager.name)

		# 1. Save Draft with Gudang Jakarta -> Submit -> auto-creates & auto-submits ERPNext SO.
		draft = purchasing.save_purchase_order(
			outlet_name,
			{
				"supplier": sup_hq["name"],
				"order_date": today(),
				"expected_date": add_days(today(), 2),
				"hq_warehouse": "Gudang Jakarta - JURI",
				"items": [{"hq_item_code": hq_item.item_code, "qty": 5, "unit_cost": 15000}],
			},
		)
		self.assertEqual(draft["hq_warehouse"], "Gudang Jakarta - JURI")

		ordered = purchasing.submit_purchase_order(outlet_name, draft["name"])
		self.assertEqual(ordered["status"], "Ordered")
		self.assertEqual(ordered["hq_sync_status"], "Synced")
		first_so_name = ordered["hq_sales_order"]
		self.assertTrue(first_so_name)

		frappe.set_user("Administrator")
		first_so = frappe.get_doc("Sales Order", first_so_name)
		self.assertEqual(first_so.docstatus, 1)
		self.assertEqual(first_so.owner, manager.name)
		self.assertEqual(first_so.modified_by, manager.name)
		self.assertEqual(first_so.items[0].owner, manager.name)
		self.assertEqual(first_so.customer, cust.name)
		self.assertEqual(first_so.set_warehouse, "Gudang Jakarta - JURI")
		self.assertEqual(first_so.items[0].warehouse, "Gudang Jakarta - JURI")
		self.assertEqual(float(first_so.items[0].qty), 5.0)

		# 2. Revise Ordered PO -> cancels old SO and creates + submits amended SO with Gudang Barang Jadi.
		frappe.set_user(manager.name)
		revised = purchasing.revise_purchase_order(
			outlet_name,
			{
				"name": ordered["name"],
				"supplier": sup_hq["name"],
				"order_date": today(),
				"expected_date": add_days(today(), 3),
				"hq_warehouse": "Gudang Barang Jadi - JURI",
				"notes": "Revisi qty & gudang",
				"items": [{"hq_item_code": hq_item.item_code, "qty": 8, "unit_cost": 15000}],
			},
		)
		self.assertEqual(revised["status"], "Ordered")
		self.assertEqual(revised["hq_sync_status"], "Synced")
		self.assertEqual(revised["hq_warehouse"], "Gudang Barang Jadi - JURI")
		self.assertEqual(float(revised["grand_total"]), 120000.0)
		second_so_name = revised["hq_sales_order"]
		self.assertNotEqual(second_so_name, first_so_name)

		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Sales Order", first_so_name, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Sales Order", first_so_name, "modified_by"), manager.name)
		second_so = frappe.get_doc("Sales Order", second_so_name)
		self.assertEqual(second_so.docstatus, 1)
		self.assertEqual(second_so.owner, manager.name)
		self.assertEqual(second_so.modified_by, manager.name)
		self.assertEqual(second_so.amended_from, first_so_name)
		self.assertEqual(second_so.set_warehouse, "Gudang Barang Jadi - JURI")
		self.assertEqual(second_so.items[0].warehouse, "Gudang Barang Jadi - JURI")
		self.assertEqual(float(second_so.items[0].qty), 8.0)

		# 3. Once per_delivered > 0 or per_billed > 0, BOTH revise and cancel are rejected.
		frappe.db.set_value("Sales Order", second_so_name, "per_delivered", 50)
		frappe.set_user(manager.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.revise_purchase_order(
				outlet_name,
				{
					"name": ordered["name"],
					"supplier": sup_hq["name"],
					"order_date": today(),
					"hq_warehouse": "Gudang Barang Jadi - JURI",
					"items": [{"hq_item_code": hq_item.item_code, "qty": 9, "unit_cost": 15000}],
				},
			)
		with self.assertRaises(frappe.ValidationError):
			purchasing.cancel_purchase_order(outlet_name, ordered["name"])

		frappe.set_user("Administrator")
		frappe.db.set_value("Sales Order", second_so_name, {"per_delivered": 0, "per_billed": 100})
		frappe.set_user(manager.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.cancel_purchase_order(outlet_name, ordered["name"])

		# Local PO remains Ordered and unmutated after blocked attempts.
		still_ordered = purchasing.get_purchase_order(outlet_name, ordered["name"])
		self.assertEqual(still_ordered["status"], "Ordered")
		self.assertEqual(float(still_ordered["items"][0]["qty"]), 8.0)

		# 4. With per_delivered = 0 and per_billed = 0, cancel_purchase_order cancels ERPNext SO too.
		frappe.set_user("Administrator")
		frappe.db.set_value("Sales Order", second_so_name, {"per_delivered": 0, "per_billed": 0})
		frappe.set_user(manager.name)
		cancelled = purchasing.cancel_purchase_order(outlet_name, ordered["name"])
		self.assertEqual(cancelled["status"], "Cancelled")
		self.assertEqual(cancelled["hq_so_status"], "Cancelled")

		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("Sales Order", second_so_name, "docstatus"), 2)
		self.assertEqual(frappe.db.get_value("Sales Order", second_so_name, "modified_by"), manager.name)

	def test_samesite_hq_po_locks_price_and_syncs_sales_uom_and_price_list_to_erpnext_so(self):
		if not (frappe.db.exists("Price List", "Harga Outlet") and frappe.db.exists("Item", "PJ260014")):
			self.skipTest("Live ERPNext Harga Outlet / PJ260014 fixture not present")

		cust = make_erpnext_customer("Uji Harga UOM (FRC)")
		frappe.db.set_value("Customer", cust.name, "default_price_list", "Harga Outlet")
		activated = admin.set_frc_outlet_access(cust.name, 1)
		outlet_name = activated["outlet"]["name"]
		self.assertEqual(activated["outlet"]["hq_price_list"], "Harga Outlet")

		manager = make_user("frc-uom-price-mgr@example.com")
		make_user_access(manager.name, ROLE_MANAGER, [outlet_name])

		sup_hq = purchasing.save_supplier(
			outlet_name,
			{"supplier_name": "JURI HQ UOM", "is_hq_supplier": 1, "is_active": 1},
		)
		frappe.set_user(manager.name)

		# Attempt to send a tampered unit_cost=1; server locks to ERPNext Harga Outlet rate (33200 / Pack).
		ordered = purchasing.save_purchase_order(
			outlet_name,
			{
				"supplier": sup_hq["name"],
				"order_date": today(),
				"expected_date": add_days(today(), 2),
				"hq_warehouse": "Gudang Jakarta - JURI",
				"submit": 1,
				"items": [{"hq_item_code": "PJ260014", "qty": 2, "unit_cost": 1}],
			},
		)
		self.assertEqual(ordered["status"], "Ordered")
		self.assertEqual(ordered["hq_sync_status"], "Synced")
		self.assertEqual(float(ordered["items"][0]["unit_cost"]), 33200.0)
		self.assertEqual(float(ordered["grand_total"]), 66400.0)

		frappe.set_user("Administrator")
		auto_prod = frappe.get_doc("POS 2 Product", ordered["items"][0]["product"])
		self.assertEqual((frappe.db.get_value("POS 2 Unit", auto_prod.unit, "unit_name") or "").lower(), "pcs")
		self.assertEqual(auto_prod.purchase_uom, "Pack")
		self.assertEqual(float(auto_prod.purchase_conversion_factor), 12.0)
		self.assertAlmostEqual(float(auto_prod.hpp), round(33200.0 / 12.0, 4), places=4)

		so = frappe.get_doc("Sales Order", ordered["hq_sales_order"])
		self.assertEqual(so.docstatus, 1)
		self.assertEqual(so.selling_price_list, "Harga Outlet")
		self.assertEqual(so.items[0].item_code, "PJ260014")
		self.assertEqual(so.items[0].uom, "Pack")
		self.assertEqual(float(so.items[0].conversion_factor), 12.0)
		self.assertEqual(float(so.items[0].rate), 33200.0)
		self.assertEqual(float(so.items[0].qty), 2.0)

	def test_remote_rest_revise_and_cancel_draft_submitted_and_guards(self):
		outlet, manager = self._setup_outlet_with_manager(
			"HQRM-LIFE",
			"Outlet Remote Life",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.juri.example",
			hq_api_key="rm-key",
			hq_api_secret="rm-sec",
			hq_customer_name="Remote FRC",
			hq_auto_submit_so=1,
		)
		prod = make_product(outlet.name, "Roti Coklat", hq_item_code="HQ-COKLAT")

		sup_hq = purchasing.save_supplier(
			outlet.name,
			{"supplier_name": "HQ Pusat", "is_hq_supplier": 1, "is_active": 1},
		)
		frappe.set_user(manager.name)

		# Save & submit with auto-sync (mocked Remote REST: find none -> create -> submit).
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(200, {"data": []}),
				_mock_response(
					200,
					{"data": {"name": "SO-RM-1", "docstatus": 0, "status": "Draft", "per_delivered": 0, "per_billed": 0}},
				),
				_mock_response(
					200,
					{"data": {"name": "SO-RM-1", "docstatus": 1, "status": "To Deliver and Bill", "per_delivered": 0, "per_billed": 0}},
				),
			]
			po = purchasing.save_purchase_order(
				outlet.name,
				{
					"supplier": sup_hq["name"],
					"order_date": today(),
					"expected_date": add_days(today(), 2),
					"hq_warehouse": "Gudang Jakarta - JURI",
					"submit": 1,
					"items": [{"product": prod.name, "qty": 4, "unit_cost": 10000}],
				},
			)
		self.assertEqual(po["status"], "Ordered")
		self.assertEqual(po["hq_sync_status"], "Synced")
		self.assertEqual(po["hq_sales_order"], "SO-RM-1")
		create_body = mock_req.call_args_list[1].kwargs["json"]
		self.assertEqual(create_body["set_warehouse"], "Gudang Jakarta - JURI")
		self.assertEqual(create_body["items"][0]["warehouse"], "Gudang Jakarta - JURI")

		# Revise Submitted Remote SO -> GET live SO -> PUT cancel -> POST amended -> PUT submit.
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(
					200,
					{
						"data": {
							"name": "SO-RM-1",
							"docstatus": 1,
							"status": "To Deliver and Bill",
							"customer": "Remote FRC",
							"po_no": po["po_no"],
							"per_delivered": 0,
							"per_billed": 0,
						}
					},
				),
				_mock_response(
					200,
					{"data": {"name": "SO-RM-1", "docstatus": 2, "status": "Cancelled"}},
				),
				_mock_response(
					200,
					{"data": {"name": "SO-RM-1-1", "docstatus": 0, "status": "Draft", "per_delivered": 0, "per_billed": 0}},
				),
				_mock_response(
					200,
					{"data": {"name": "SO-RM-1-1", "docstatus": 1, "status": "To Deliver and Bill", "per_delivered": 0, "per_billed": 0}},
				),
			]
			revised = purchasing.revise_purchase_order(
				outlet.name,
				{
					"name": po["name"],
					"supplier": sup_hq["name"],
					"order_date": today(),
					"hq_warehouse": "Gudang Barang Jadi - JURI",
					"items": [{"product": prod.name, "qty": 6, "unit_cost": 10000}],
				},
			)
		self.assertEqual(revised["hq_sales_order"], "SO-RM-1-1")
		self.assertEqual(mock_req.call_args_list[1].args[0], "PUT")
		self.assertEqual(mock_req.call_args_list[1].kwargs["json"], {"docstatus": 2})
		amend_body = mock_req.call_args_list[2].kwargs["json"]
		self.assertEqual(amend_body["amended_from"], "SO-RM-1")
		self.assertEqual(amend_body["set_warehouse"], "Gudang Barang Jadi - JURI")

		# Cancel Submitted Remote SO -> GET live SO -> PUT docstatus=2.
		with patch("ropi_pos_2.hq_bridge.requests.request") as mock_req:
			mock_req.side_effect = [
				_mock_response(
					200,
					{
						"data": {
							"name": "SO-RM-1-1",
							"docstatus": 1,
							"status": "To Deliver and Bill",
							"customer": "Remote FRC",
							"po_no": po["po_no"],
							"per_delivered": 0,
							"per_billed": 0,
						}
					},
				),
				_mock_response(
					200,
					{"data": {"name": "SO-RM-1-1", "docstatus": 2, "status": "Cancelled"}},
				),
			]
			cancelled = purchasing.cancel_purchase_order(outlet.name, po["name"])
		self.assertEqual(cancelled["status"], "Cancelled")
		self.assertEqual(cancelled["hq_so_status"], "Cancelled")

	def test_revise_local_non_hq_po_and_guards(self):
		outlet, manager = self._setup_outlet_with_manager(
			"LOCAL-REV", "Outlet Local Rev", enable_inventory=1
		)
		cashier = make_user("local-rev-cashier@example.com")
		make_user_access(cashier.name, ROLE_CASHIER, [outlet.name])
		prod = make_product(outlet.name, "Gula Pasir")

		sup1 = purchasing.save_supplier(outlet.name, {"supplier_name": "Sup 1", "is_active": 1})
		sup2 = purchasing.save_supplier(outlet.name, {"supplier_name": "Sup 2", "is_active": 1})
		frappe.set_user(manager.name)

		po = purchasing.save_purchase_order(
			outlet.name,
			{
				"supplier": sup1["name"],
				"order_date": today(),
				"submit": 1,
				"items": [{"product": prod.name, "qty": 3, "unit_cost": 10000}],
			},
		)

		# Cashier denied.
		frappe.set_user(cashier.name)
		with self.assertRaises(frappe.PermissionError):
			purchasing.revise_purchase_order(
				outlet.name,
				{"name": po["name"], "supplier": sup1["name"], "order_date": today(), "items": [{"product": prod.name, "qty": 4, "unit_cost": 10000}]},
			)

		# Changing supplier during revision is rejected.
		frappe.set_user(manager.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.revise_purchase_order(
				outlet.name,
				{"name": po["name"], "supplier": sup2["name"], "order_date": today(), "items": [{"product": prod.name, "qty": 4, "unit_cost": 10000}]},
			)

		# Valid local revision succeeds.
		revised = purchasing.revise_purchase_order(
			outlet.name,
			{
				"name": po["name"],
				"supplier": sup1["name"],
				"order_date": today(),
				"notes": "Tambah qty",
				"items": [{"product": prod.name, "qty": 5, "unit_cost": 11000}],
			},
		)
		self.assertEqual(float(revised["grand_total"]), 55000.0)
		self.assertEqual(revised["notes"], "Tambah qty")

		# After a receipt is posted, revision is rejected.
		purchasing.create_purchase_receipt(
			outlet.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"items": [{"po_item_ref": revised["items"][0]["name"], "qty": 2, "unit_cost": 11000}],
			},
		)
		with self.assertRaises(frappe.ValidationError):
			purchasing.revise_purchase_order(
				outlet.name,
				{
					"name": po["name"],
					"supplier": sup1["name"],
					"order_date": today(),
					"items": [{"product": prod.name, "qty": 6, "unit_cost": 11000}],
				},
			)

	def test_remote_rest_authoritative_hq_price_lock_and_fail_closed(self):
		outlet, manager = self._setup_outlet_with_manager(
			"HQRM-LOCK",
			"Outlet Remote Lock",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.juri.example",
			hq_api_key="rm-key",
			hq_api_secret="rm-sec",
			hq_customer_name="Remote FRC Lock",
			hq_price_list="Harga Outlet",
			hq_auto_submit_so=0,
		)
		prod = make_product(outlet.name, "Roti Lock", hq_item_code="HQ-LOCK")
		sup_hq = purchasing.save_supplier(
			outlet.name,
			{"supplier_name": "HQ Lock Sup", "is_hq_supplier": 1, "is_active": 1},
		)
		frappe.set_user(manager.name)

		# Draft PO locks tampered unit_cost=1 to remote HQ rate 33200.
		with patch(
			"ropi_pos_2.hq_bridge.fetch_hq_items_by_codes",
			return_value={"hq-lock": {"hq_item_code": "HQ-LOCK", "hq_rate": 33200.0}},
		):
			draft = purchasing.save_purchase_order(
				outlet.name,
				{
					"supplier": sup_hq["name"],
					"order_date": today(),
					"submit": 0,
					"items": [{"product": prod.name, "qty": 2, "unit_cost": 1}],
				},
			)
		self.assertEqual(float(draft["items"][0]["unit_cost"]), 33200.0)
		self.assertEqual(float(draft["grand_total"]), 66400.0)

		# Submit fails closed when remote HQ price lookup raises HQBridgeError.
		from ropi_pos_2.hq_bridge import HQBridgeError

		with patch(
			"ropi_pos_2.hq_bridge.fetch_hq_items_by_codes",
			side_effect=HQBridgeError("Server HQ down"),
		):
			with self.assertRaises(frappe.ValidationError):
				purchasing.save_purchase_order(
					outlet.name,
					{
						"supplier": sup_hq["name"],
						"order_date": today(),
						"submit": 1,
						"items": [{"product": prod.name, "qty": 2, "unit_cost": 1}],
					},
				)

	def test_receive_hq_so_webhook_secret_validation_and_pull(self):
		outlet, _manager = self._setup_outlet_with_manager(
			"HQWH-HOOK",
			"Outlet Webhook",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.juri.example",
			hq_api_key="rm-key",
			hq_api_secret="rm-sec",
			hq_customer_name="Remote Hook Cust",
			hq_auto_submit_so=0,
		)
		updated_outlet = admin.update_outlet(outlet.name, {"hq_webhook_secret": "wh-secret-999"})
		self.assertTrue(updated_outlet["has_hq_webhook_secret"])
		self.assertNotIn("hq_webhook_secret", updated_outlet)

		prod = make_product(outlet.name, "Roti Hook", hq_item_code="HQ-HOOK")
		sup_hq = purchasing.save_supplier(
			outlet.name,
			{"supplier_name": "HQ Hook Sup", "is_hq_supplier": 1, "is_active": 1},
		)
		po = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": f"{outlet.name}-PO-20261224-0001",
				"outlet": outlet.name,
				"supplier": sup_hq["name"],
				"order_date": today(),
				"status": "Ordered",
				"receipt_status": "Belum",
				"payment_status": "Belum Dibayar",
				"grand_total": 10000,
				"outstanding_amount": 10000,
				"is_hq_order": 1,
				"hq_sync_status": "Synced",
				"hq_sales_order": "SO-HOOK-001",
				"items": [
					{
						"product": prod.name,
						"item_name_snapshot": prod.product_name,
						"hq_item_code": "HQ-HOOK",
						"qty": 1,
						"unit_cost": 10000,
						"line_total": 10000,
					}
				],
			}
		).insert(ignore_permissions=True)

		frappe.set_user("Guest")
		with patch("frappe.get_request_header", return_value="wrong-secret"):
			with self.assertRaises(frappe.PermissionError):
				purchasing.receive_hq_so_webhook(outlet.name, "SO-HOOK-001")

		with (
			patch("frappe.get_request_header", return_value="wh-secret-999"),
			patch(
				"ropi_pos_2.api.purchasing.pull_purchase_order_hq_status",
				return_value={
					"hq_so_status": "To Deliver",
					"hq_delivery_status": "Belum Dikirim",
					"hq_invoice_status": "Sudah Ditagih",
					"hq_last_synced_at": frappe.utils.now_datetime(),
				},
			),
		):
			res = purchasing.receive_hq_so_webhook(outlet.name, "SO-HOOK-001")
		self.assertTrue(res["synced"])
		self.assertEqual(res["updated"], 1)
		frappe.set_user("Administrator")
		self.assertEqual(frappe.db.get_value("POS 2 Purchase Order", po.name, "hq_invoice_status"), "Sudah Ditagih")

	def test_sync_open_hq_purchase_orders_and_samesite_doc_hook(self):
		from ropi_pos_2 import hq_sync_jobs

		outlet, _manager = self._setup_outlet_with_manager(
			"HQJOB-SS",
			"Outlet Job SameSite",
			hq_bridge_mode="Same-Site",
			hq_customer_name="Cust Job SS",
			hq_auto_submit_so=0,
		)
		prod = make_product(outlet.name, "Roti Job", hq_item_code="HQ-JOB")
		sup_hq = purchasing.save_supplier(
			outlet.name,
			{"supplier_name": "HQ Job Sup", "is_hq_supplier": 1, "is_active": 1},
		)
		po = frappe.get_doc(
			{
				"doctype": "POS 2 Purchase Order",
				"po_no": f"{outlet.name}-PO-20261224-0001",
				"outlet": outlet.name,
				"supplier": sup_hq["name"],
				"order_date": today(),
				"status": "Ordered",
				"receipt_status": "Belum",
				"payment_status": "Belum Dibayar",
				"grand_total": 10000,
				"outstanding_amount": 10000,
				"is_hq_order": 1,
				"hq_sync_status": "Synced",
				"hq_sales_order": "SO-JOB-001",
				"items": [
					{
						"product": prod.name,
						"item_name_snapshot": prod.product_name,
						"hq_item_code": "HQ-JOB",
						"qty": 1,
						"unit_cost": 10000,
						"line_total": 10000,
					}
				],
			}
		).insert(ignore_permissions=True)

		with patch(
			"ropi_pos_2.hq_sync_jobs.pull_purchase_order_hq_status",
			return_value={
				"hq_so_status": "Completed",
				"hq_delivery_status": "Terkirim Penuh",
				"hq_invoice_status": "Sudah Ditagih",
				"hq_last_synced_at": frappe.utils.now_datetime(),
			},
		):
			summary = hq_sync_jobs.sync_open_hq_purchase_orders(limit=50)
		self.assertGreaterEqual(summary["updated"], 1)
		self.assertEqual(frappe.db.get_value("POS 2 Purchase Order", po.name, "hq_delivery_status"), "Terkirim Penuh")

		# Same-Site doc_event hook extracts Sales Order from Delivery Note / Sales Invoice child items.
		fake_si = frappe._dict(
			doctype="Sales Invoice",
			name="SINV-TEST-1",
			items=[frappe._dict(sales_order="SO-JOB-001")],
		)
		with patch(
			"ropi_pos_2.hq_sync_jobs.pull_purchase_order_hq_status",
			return_value={
				"hq_so_status": "To Deliver",
				"hq_delivery_status": "Dikirim Sebagian (50%)",
				"hq_invoice_status": "Sudah Ditagih",
				"hq_last_synced_at": frappe.utils.now_datetime(),
			},
		):
			hq_sync_jobs.on_erpnext_hq_doc_change(fake_si, "on_submit")
		self.assertEqual(
			frappe.db.get_value("POS 2 Purchase Order", po.name, "hq_delivery_status"),
			"Dikirim Sebagian (50%)",
		)

	def test_admin_test_hq_connection(self):
		outlet, manager = self._setup_outlet_with_manager(
			"HQTEST-RM",
			"Outlet Test Conn",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.juri.example",
			hq_api_key="test-key-xyz",
			hq_api_secret="super-secret-xyz",
			hq_customer_name="Remote Test Cust",
			hq_price_list="Harga Outlet",
		)

		frappe.set_user(manager.name)
		with self.assertRaises(frappe.PermissionError):
			admin.test_hq_connection(outlet.name)

		frappe.set_user("Administrator")
		with (
			patch("ropi_pos_2.hq_bridge.list_hq_warehouses", return_value=[{"name": "WH-1", "warehouse_name": "WH 1"}]),
			patch("ropi_pos_2.hq_bridge.list_hq_catalog_items", return_value=[{"hq_item_code": "IT-1", "hq_rate": 1000}]),
		):
			ok_res = admin.test_hq_connection(outlet.name)
		self.assertTrue(ok_res["ok"])
		self.assertEqual(ok_res["warehouse_count"], 1)
		self.assertEqual(ok_res["sample_item_count"], 1)
		self.assertEqual(ok_res["price_list"], "Harga Outlet")

		from ropi_pos_2.hq_bridge import HQBridgeError

		with patch(
			"ropi_pos_2.hq_bridge.list_hq_warehouses",
			side_effect=HQBridgeError("Auth failed token test-key-xyz:super-secret-xyz"),
		):
			err_res = admin.test_hq_connection(outlet.name)
		self.assertFalse(err_res["ok"])
		self.assertNotIn("super-secret-xyz", err_res["error"])
		self.assertNotIn("test-key-xyz", err_res["error"])

	def test_erpnext_hq_link_property_setters_and_price_list_link_validation(self):
		from ropi_pos_2.install import ensure_erpnext_hq_link_property_setters

		frappe.set_user("Administrator")
		ensure_erpnext_hq_link_property_setters()
		meta = frappe.get_meta("POS 2 Outlet", cached=False)
		pl_field = meta.get_field("hq_price_list")
		cust_field = meta.get_field("hq_customer_name")
		self.assertEqual(pl_field.fieldtype, "Link")
		self.assertEqual(pl_field.options, "Price List")
		self.assertEqual(cust_field.fieldtype, "Link")
		self.assertEqual(cust_field.options, "Customer")

		# Same-Site enforces local ERPNext Price List link existence.
		with self.assertRaises(frappe.LinkValidationError):
			self._setup_outlet_with_manager(
				"HQPL-BAD",
				"Outlet Bad PL",
				hq_bridge_mode="Same-Site",
				hq_customer_name="Cust Bad PL",
				hq_price_list="Price List Tidak Ada 99999",
			)

		# Valid local ERPNext Price List saves cleanly in Same-Site mode.
		valid_ss, _ = self._setup_outlet_with_manager(
			"HQPL-OK",
			"Outlet OK PL",
			hq_bridge_mode="Same-Site",
			hq_customer_name="Cust OK PL",
			hq_price_list="Harga Outlet",
		)
		self.assertEqual(valid_ss.hq_price_list, "Harga Outlet")

		# Remote REST API still allows remote Price List names absent from local ERPNext DB.
		valid_rm, _ = self._setup_outlet_with_manager(
			"HQPL-RM",
			"Outlet Remote PL",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.juri.example",
			hq_api_key="key-rm-pl",
			hq_api_secret="sec-rm-pl",
			hq_customer_name="Remote Cust PL",
			hq_price_list="Remote Only Price List XYZ",
		)
		self.assertEqual(valid_rm.hq_price_list, "Remote Only Price List XYZ")
