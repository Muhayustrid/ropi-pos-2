from datetime import date
from decimal import Decimal
import json
from types import SimpleNamespace

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, today

from ropi_pos_2 import hq_bridge, hq_sync_jobs, primitives
from ropi_pos_2.api import admin, catalog, purchasing
from ropi_pos_2.install import ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class _StubHttpResponse:
	def __init__(self, status_code: int, body: dict | None = None, text: str = ""):
		self.status_code = status_code
		self._body = body
		self.text = text if text else (json.dumps(body) if body is not None else "")

	def json(self):
		if self._body is None:
			raise ValueError("No JSON body")
		return self._body


class TestPrimitives(IntegrationTestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def test_decimal_coercion_bounds_rounding_money_and_margin(self):
		self.assertEqual(primitives.to_decimal("12500.50", "Harga"), Decimal("12500.50"))
		self.assertEqual(primitives.to_decimal(None, "Opsional"), primitives.ZERO)
		with self.assertRaises(frappe.ValidationError):
			primitives.to_decimal(None, "Wajib", allow_none=False)
		self.assertEqual(primitives.round_idr(Decimal("1250.5")), Decimal("1251"))
		self.assertEqual(primitives.round_idr(Decimal("1250.4")), Decimal("1250"))
		self.assertEqual(primitives.money(Decimal("10.005")), 10.01)
		self.assertEqual(primitives.margin_pct(Decimal("100"), Decimal("0")), 0.0)
		self.assertEqual(primitives.margin_pct(Decimal("2500"), Decimal("10000")), 25.0)
		self.assertEqual(primitives.margin_pct(Decimal("-1000"), Decimal("10000")), -10.0)

		for bad in (
			True,
			False,
			"abc",
			float("nan"),
			float("inf"),
			float("-inf"),
			primitives.MAX_ABS_DECIMAL + Decimal("1"),
		):
			with self.assertRaises(frappe.ValidationError):
				primitives.to_decimal(bad, "Nilai")

		with self.assertRaises(frappe.ValidationError):
			primitives.validate_db_bounds(primitives.MAX_DB_DECIMAL + Decimal("1"), "Total")

	def test_date_parsing_ranges_datetime_bounds_and_escape_like(self):
		self.assertIsNone(primitives.parse_optional_date(None, "Tanggal"))
		self.assertIsNone(primitives.parse_optional_date("  ", "Tanggal"))
		self.assertEqual(primitives.parse_required_date("2026-12-28", "Tanggal"), date(2026, 12, 28))

		for bad_date in ("0001-01-01", "28-12-2026", "2026-02-30", "not-a-date", 12345):
			with self.assertRaises(frappe.ValidationError):
				primitives.parse_iso_date(bad_date, "Tanggal")

		with self.assertRaises(frappe.ValidationError):
			primitives.parse_required_date("", "Tanggal")

		d_from, d_to = primitives.parse_optional_date_range("2026-12-01", "2026-12-28")
		self.assertEqual((d_from, d_to), (date(2026, 12, 1), date(2026, 12, 28)))

		with self.assertRaises(frappe.ValidationError):
			primitives.parse_optional_date_range("2026-12-28", "2026-12-01")
		with self.assertRaises(frappe.ValidationError):
			primitives.parse_required_date_range("2026-12-01", None)

		start_dt, end_dt = primitives.datetime_bounds(date(2026, 12, 1), date(2026, 12, 28))
		self.assertEqual(start_dt, "2026-12-01 00:00:00")
		self.assertEqual(end_dt, "2026-12-28 23:59:59.999999")

		# Year 9999 must not raise OverflowError when building inclusive end bound.
		max_start, max_end = primitives.datetime_bounds(date(9999, 12, 31), date(9999, 12, 31))
		self.assertEqual(max_start, "9999-12-31 00:00:00")
		self.assertEqual(max_end, "9999-12-31 23:59:59.999999")

		self.assertEqual(primitives.escape_like(r"100%_test\ok"), r"100\%\_test\\ok")

	def test_fetch_user_full_names_and_outlet_label_map_isolation(self):
		user = make_user("prim-user@example.com")
		names = primitives.fetch_user_full_names([user.name, "missing-user@example.com", None])
		self.assertIn(user.name, names)
		self.assertTrue(names[user.name])
		self.assertNotIn("missing-user@example.com", names)

		outlet_a = make_outlet("PRIM-A", "Outlet Prim A")
		outlet_b = make_outlet("PRIM-B", "Outlet Prim B")
		cat_a = frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": outlet_a.name, "category_name": "Roti Manis", "is_active": 1}
		).insert(ignore_permissions=True)
		cat_b = frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": outlet_b.name, "category_name": "Minuman", "is_active": 1}
		).insert(ignore_permissions=True)

		labels_a = primitives.fetch_outlet_label_map(
			"POS 2 Category", outlet_a.name, [cat_a.name, cat_b.name], "category_name"
		)
		self.assertEqual(labels_a, {cat_a.name: "Roti Manis"})


class TestHQBridgePortAndAdapters(IntegrationTestCase):
	def setUp(self):
		self.addCleanup(frappe.db.rollback)
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

	def tearDown(self):
		frappe.set_user(self.orig_user)

	def _build_memory_adapter(self, **overrides) -> hq_bridge.InMemoryHQAdapter:
		defaults = {
			"warehouses": [
				{"name": "Gudang Reject - JURI", "warehouse_name": "Gudang Reject", "is_group": 0, "disabled": 0},
				{"name": "Gudang Jakarta - JURI", "warehouse_name": "Gudang Jakarta", "is_group": 0, "disabled": 0},
				{"name": "Gudang Barang Jadi - JURI", "warehouse_name": "Gudang Barang Jadi", "is_group": 0, "disabled": 0},
			],
			"items": [
				{
					"item_code": "DOUGH-CHOC",
					"item_name": "Dough Ropi Coklat",
					"item_group": "Produk Jadi Pabrik",
					"stock_uom": "Pcs",
					"sales_uom": "Pack",
					"standard_rate": 0,
				},
				{
					"item_code": "BOX-6",
					"item_name": "Box Roti Isi 6",
					"item_group": "Kemasan",
					"stock_uom": "Pcs",
					"sales_uom": "",
					"standard_rate": 1500,
				},
				{
					"item_code": "DISABLED-ITEM",
					"item_name": "Item Nonaktif",
					"item_group": "Kemasan",
					"stock_uom": "Pcs",
					"disabled": 1,
				},
			],
			"item_prices": [
				{
					"item_code": "DOUGH-CHOC",
					"price_list": "Harga FRC",
					"selling": 1,
					"uom": "Pcs",
					"price_list_rate": 3000,
				},
				{
					"item_code": "BOX-6",
					"price_list": "Harga FRC",
					"selling": 1,
					"uom": "Pcs",
					"price_list_rate": 1800,
				},
			],
			"uom_conversions": [
				{"parent": "DOUGH-CHOC", "uom": "Pack", "conversion_factor": 12},
			],
			"frc_customers": [
				{
					"name": "CUST-MEM-FRC-1",
					"customer_name": "Outlet Simulasi (FRC)",
					"customer_group": "Outlet Franchise",
					"territory": "Indonesia",
					"mobile_no": "081200001111",
					"disabled": 0,
				},
				{
					"name": "CUST-MEM-REG-1",
					"customer_name": "Customer Reguler Non Franchise",
					"customer_group": "Retail",
					"territory": "Indonesia",
					"disabled": 0,
				},
			],
			"price_lists": ["Harga Outlet", "Harga FRC"],
			"auto_submit": True,
		}
		defaults.update(overrides)
		return hq_bridge.InMemoryHQAdapter(**defaults)

	def test_adapter_protocol_conformance_and_context_restoration(self):
		mem = hq_bridge.InMemoryHQAdapter()
		same_site = hq_bridge.SameSiteAdapter(auto_submit=True)
		remote = hq_bridge.RemoteHttpAdapter("https://hq.example", "k1", "s1", auto_submit=True)

		self.assertIsInstance(mem, hq_bridge.HQAdapter)
		self.assertIsInstance(same_site, hq_bridge.HQAdapter)
		self.assertIsInstance(remote, hq_bridge.HQAdapter)
		self.assertIsNone(hq_bridge.get_hq_adapter_override())

		with self.assertRaises(RuntimeError):
			with hq_bridge.use_hq_adapter(mem):
				self.assertIs(hq_bridge.get_hq_adapter_override(), mem)
				raise RuntimeError("boom")
		self.assertIsNone(hq_bridge.get_hq_adapter_override())

	def test_inmemory_adapter_full_frc_and_hq_po_lifecycle_without_http_mocks(self):
		adapter = self._build_memory_adapter()

		with hq_bridge.use_hq_adapter(adapter):
			# 1. Price list discovery & FRC onboarding work identically even on Frappe-only sites.
			pl_res = admin.list_hq_price_lists()
			self.assertTrue(pl_res["available"])
			self.assertEqual(pl_res["items"], ["Harga FRC", "Harga Outlet"])
			self.assertEqual(pl_res["default_price_list"], "Harga FRC")

			frc_list = admin.list_frc_customers()
			self.assertTrue(frc_list["available"])
			self.assertEqual([row["customer_id"] for row in frc_list["items"]], ["CUST-MEM-FRC-1"])

			activated = admin.set_frc_outlet_access("CUST-MEM-FRC-1", 1)
			self.assertEqual(activated["action"], "created")
			outlet_name = activated["outlet"]["name"]
			self.assertEqual(activated["outlet"]["hq_bridge_mode"], "Same-Site")
			self.assertEqual(activated["outlet"]["hq_price_list"], "Harga FRC")

			# 2. Connection diagnostic via admin.test_hq_connection -> hq_bridge.check_hq_connection.
			conn = admin.test_hq_connection(outlet_name)
			self.assertTrue(conn["ok"])
			self.assertEqual(conn["mode"], "Same-Site")
			self.assertEqual(conn["warehouse_count"], 2)
			self.assertEqual(conn["sample_item_count"], 2)
			self.assertEqual(conn["price_list"], "Harga FRC")

			manager = make_user("mem-hq-mgr@example.com")
			make_user_access(manager.name, ROLE_MANAGER, [outlet_name])
			sup_hq = purchasing.save_supplier(
				outlet_name,
				{"supplier_name": "JURI Pusat Mem", "is_hq_supplier": 1, "is_active": 1},
			)

			frappe.set_user(manager.name)

			# 3. Warehouses & catalog items honor preferred warehouses + UOM conversion (12 Pcs/Pack).
			wh_res = purchasing.list_hq_warehouses(outlet_name)
			self.assertTrue(wh_res["available"])
			self.assertEqual(
				[row["name"] for row in wh_res["warehouses"]],
				["Gudang Barang Jadi - JURI", "Gudang Jakarta - JURI"],
			)

			cat_res = catalog.list_hq_catalog_items(outlet_name, search="dough")
			self.assertEqual(len(cat_res["items"]), 1)
			dough_item = cat_res["items"][0]
			self.assertEqual(dough_item["hq_item_code"], "DOUGH-CHOC")
			self.assertEqual(dough_item["stock_uom"], "Pack")
			self.assertEqual(dough_item["base_stock_uom"], "Pcs")
			self.assertEqual(dough_item["conversion_factor"], 12.0)
			self.assertEqual(dough_item["hq_rate"], 36000.0)

			# 4. Submit PO locks tampered unit_cost=1 -> 36000 and auto-creates submitted SO-MEM-0001.
			ordered = purchasing.save_purchase_order(
				outlet_name,
				{
					"supplier": sup_hq["name"],
					"order_date": today(),
					"expected_date": add_days(today(), 2),
					"hq_warehouse": "Gudang Jakarta - JURI",
					"submit": 1,
					"items": [{"hq_item_code": "DOUGH-CHOC", "qty": 2, "unit_cost": 1}],
				},
			)
			self.assertEqual(ordered["status"], "Ordered")
			self.assertEqual(ordered["hq_sync_status"], "Synced")
			self.assertEqual(ordered["hq_sales_order"], "SO-MEM-0001")
			self.assertEqual(float(ordered["items"][0]["unit_cost"]), 36000.0)
			self.assertEqual(float(ordered["grand_total"]), 72000.0)

			so_1 = adapter.get_sales_order("SO-MEM-0001")
			self.assertEqual(so_1["docstatus"], 1)
			self.assertEqual(so_1["selling_price_list"], "Harga FRC")
			self.assertEqual(so_1["set_warehouse"], "Gudang Jakarta - JURI")
			self.assertEqual(so_1["items"][0]["uom"], "Pack")

			# 5. Idempotent re-sync does not duplicate Sales Orders.
			resync = purchasing.sync_po_to_hq(outlet_name, ordered["name"])
			self.assertTrue(resync["synced"])
			self.assertTrue(resync["already_existed"])
			self.assertEqual(len(adapter.sales_orders), 1)

			# 6. Revise Ordered PO cancels SO-MEM-0001 and creates submitted amended SO-MEM-0002.
			revised = purchasing.revise_purchase_order(
				outlet_name,
				{
					"name": ordered["name"],
					"supplier": sup_hq["name"],
					"order_date": today(),
					"expected_date": add_days(today(), 3),
					"hq_warehouse": "Gudang Barang Jadi - JURI",
					"items": [{"hq_item_code": "DOUGH-CHOC", "qty": 3, "unit_cost": 1}],
				},
			)
			self.assertEqual(revised["hq_sales_order"], "SO-MEM-0002")
			self.assertEqual(float(revised["grand_total"]), 108000.0)
			self.assertEqual(adapter.get_sales_order("SO-MEM-0001")["docstatus"], 2)
			self.assertEqual(adapter.get_sales_order("SO-MEM-0002")["amended_from"], "SO-MEM-0001")

			# 7. Scheduled status pull reflects HQ delivery/billing progress & blocks revise/cancel.
			adapter.update_so_progress("SO-MEM-0002", per_delivered=50, per_billed=100)
			frappe.set_user("Administrator")
			job_res = hq_sync_jobs.sync_open_hq_purchase_orders(limit=20)
			self.assertGreaterEqual(job_res["updated"], 1)
			self.assertEqual(job_res["failed"], 0)

			frappe.set_user(manager.name)
			pulled = purchasing.get_purchase_order(outlet_name, ordered["name"])
			self.assertEqual(pulled["hq_delivery_status"], "Dikirim Sebagian (50%)")
			self.assertEqual(pulled["hq_invoice_status"], "Sudah Ditagih")

			with self.assertRaises(frappe.ValidationError):
				purchasing.cancel_purchase_order(outlet_name, ordered["name"])

			# 8. Reset progress -> cancel cancels both local PO and SO-MEM-0002.
			adapter.update_so_progress("SO-MEM-0002", per_delivered=0, per_billed=0)
			cancelled = purchasing.cancel_purchase_order(outlet_name, ordered["name"])
			self.assertEqual(cancelled["status"], "Cancelled")
			self.assertEqual(cancelled["hq_so_status"], "Cancelled")
			self.assertEqual(adapter.get_sales_order("SO-MEM-0002")["docstatus"], 2)

	def test_inmemory_adapter_draft_revise_delete_and_submit_failure_recovery(self):
		outlet = make_outlet(
			"MEM-DFT",
			"Outlet Mem Draft",
			hq_bridge_mode="Same-Site",
			hq_customer_name="Cust Mem Draft",
			hq_price_list="Harga FRC",
			hq_auto_submit_so=0,
		)
		manager = make_user("mem-dft-mgr@example.com")
		make_user_access(manager.name, ROLE_MANAGER, [outlet.name])
		sup_hq = purchasing.save_supplier(
			outlet.name,
			{"supplier_name": "JURI Draft", "is_hq_supplier": 1, "is_active": 1},
		)

		adapter = self._build_memory_adapter(auto_submit=False)
		with hq_bridge.use_hq_adapter(adapter):
			frappe.set_user(manager.name)
			po = purchasing.save_purchase_order(
				outlet.name,
				{
					"supplier": sup_hq["name"],
					"order_date": today(),
					"submit": 1,
					"items": [{"hq_item_code": "BOX-6", "qty": 4, "unit_cost": 1800}],
				},
			)
			self.assertEqual(po["hq_so_status"], "Draft")
			so_name = po["hq_sales_order"]

			# Revise updates Draft SO in-place without creating an amended SO.
			revised = purchasing.revise_purchase_order(
				outlet.name,
				{
					"name": po["name"],
					"supplier": sup_hq["name"],
					"order_date": today(),
					"items": [{"hq_item_code": "BOX-6", "qty": 10, "unit_cost": 1800}],
				},
			)
			self.assertEqual(revised["hq_sales_order"], so_name)
			self.assertEqual(adapter.get_sales_order(so_name)["items"][0]["qty"], 10.0)

			# Cancel deletes Draft SO cleanly.
			cancelled = purchasing.cancel_purchase_order(outlet.name, po["name"])
			self.assertEqual(cancelled["hq_so_status"], "Dihapus (Draft)")
			self.assertIsNone(adapter.get_sales_order(so_name))

			# Submit failure preserves Draft SO on PO, then retry recovers cleanly.
			adapter.auto_submit = True
			adapter.fail_on_submit = True
			po2 = purchasing.save_purchase_order(
				outlet.name,
				{
					"supplier": sup_hq["name"],
					"order_date": today(),
					"submit": 1,
					"items": [{"hq_item_code": "BOX-6", "qty": 2, "unit_cost": 1800}],
				},
			)
			self.assertEqual(po2["hq_sync_status"], "Failed")
			self.assertTrue(po2["hq_sales_order"])
			self.assertEqual(po2["hq_so_status"], "Draft")

			adapter.fail_on_submit = False
			retried = purchasing.sync_po_to_hq(outlet.name, po2["name"])
			self.assertTrue(retried["synced"])
			self.assertTrue(retried["already_existed"])
			self.assertEqual(retried["po"]["hq_so_status"], "To Deliver and Bill")

			# Request failure surfaces cleanly in check_hq_connection.
			adapter.fail_on_request = "Simulated HQ downtime"
			frappe.set_user("Administrator")
			diag = admin.test_hq_connection(outlet.name)
			self.assertFalse(diag["ok"])
			self.assertIn("Simulated HQ downtime", diag["error"])

	def test_remote_http_adapter_with_injected_http_client_no_monkeypatch(self):
		recorded: list[tuple[str, str, dict]] = []
		state = {"fail_submit": True, "created_so": None}

		def fake_http(method, url, **kwargs):
			recorded.append((method, url, kwargs))
			if url.endswith("/api/resource/Warehouse"):
				return _StubHttpResponse(
					200,
					{"data": [{"name": "Gudang Jakarta - JURI", "warehouse_name": "Gudang Jakarta"}]},
				)
			if url.endswith("/api/resource/Item"):
				return _StubHttpResponse(
					200,
					{
						"data": [
							{
								"item_code": "BOX-6",
								"item_name": "Box Isi 6",
								"item_group": "Kemasan",
								"stock_uom": "Pcs",
								"standard_rate": 1800,
							}
						]
					},
				)
			if url.endswith("/api/resource/Item Price"):
				return _StubHttpResponse(
					200,
					{"data": [{"item_code": "BOX-6", "uom": "Pcs", "price_list_rate": 1800}]},
				)
			if method == "GET" and url.endswith("/api/resource/Sales Order"):
				return _StubHttpResponse(200, {"data": [state["created_so"]] if state["created_so"] else []})
			if method == "POST" and url.endswith("/api/resource/Sales Order"):
				body = kwargs["json"]
				state["created_so"] = {
					"name": "SO-REM-0001",
					"docstatus": 0,
					"status": "Draft",
					"customer": body["customer"],
					"po_no": body["po_no"],
					"per_delivered": 0,
					"per_billed": 0,
				}
				return _StubHttpResponse(200, {"data": dict(state["created_so"])})
			if method == "PUT" and url.endswith("/api/resource/Sales Order/SO-REM-0001"):
				if state["fail_submit"]:
					return _StubHttpResponse(
						500,
						{"exception": "Auth failure for token inj-key-999:inj-sec-888"},
					)
				state["created_so"]["docstatus"] = 1
				state["created_so"]["status"] = "To Deliver and Bill"
				return _StubHttpResponse(200, {"data": dict(state["created_so"])})
			if method == "GET" and url.endswith("/api/resource/Sales Order/SO-REM-0001"):
				return _StubHttpResponse(200, {"data": dict(state["created_so"])})
			raise AssertionError(f"Unexpected HTTP call: {method} {url}")

		adapter = hq_bridge.RemoteHttpAdapter(
			"https://hq.injected.example",
			"inj-key-999",
			"inj-sec-888",
			auto_submit=True,
			http_client=fake_http,
		)
		outlet_stub = SimpleNamespace(
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.injected.example",
			hq_api_key="inj-key-999",
			hq_customer_name="FRC Injected",
			hq_price_list="Harga FRC",
			hq_item_groups="",
			hq_auto_submit_so=1,
			get_password=lambda field, raise_exception=False: "inj-sec-888" if field == "hq_api_secret" else "",
		)

		with hq_bridge.use_hq_adapter(adapter):
			diag = hq_bridge.check_hq_connection(outlet_stub)
			self.assertTrue(diag["ok"])
			self.assertEqual(diag["warehouse_count"], 1)
			self.assertEqual(diag["sample_item_count"], 1)

			po_stub = SimpleNamespace(
				po_no="PO-INJ-0001",
				order_date=today(),
				expected_date=today(),
				hq_warehouse="Gudang Jakarta - JURI",
			)
			# First sync fails at submit -> scrubs credentials and preserves Draft SO name.
			with self.assertRaises(hq_bridge.HQBridgeError) as exc_ctx:
				adapter.sync(
					po_stub,
					"FRC Injected",
					[{"item_code": "BOX-6", "qty": 2, "rate": 1800}],
					selling_price_list="Harga FRC",
				)
			self.assertEqual(exc_ctx.exception.hq_sales_order, "SO-REM-0001")
			self.assertEqual(exc_ctx.exception.hq_so_status, "Draft")
			self.assertNotIn("inj-key-999", str(exc_ctx.exception))
			self.assertNotIn("inj-sec-888", str(exc_ctx.exception))

			# Retry submits existing Draft SO cleanly.
			state["fail_submit"] = False
			synced, already_existed = adapter.sync(
				po_stub,
				"FRC Injected",
				[{"item_code": "BOX-6", "qty": 2, "rate": 1800}],
				selling_price_list="Harga FRC",
			)
			self.assertTrue(already_existed)
			self.assertEqual(synced["name"], "SO-REM-0001")
			self.assertEqual(synced["docstatus"], 1)

		for _method, _url, kwargs in recorded:
			self.assertFalse(kwargs["allow_redirects"])
			self.assertEqual(kwargs["headers"]["Authorization"], "token inj-key-999:inj-sec-888")

		# Redirect responses must be rejected without following.
		redirect_adapter = hq_bridge.RemoteHttpAdapter(
			"https://hq.injected.example",
			"inj-key-999",
			"inj-sec-888",
			auto_submit=False,
			http_client=lambda *_a, **_kw: _StubHttpResponse(302, text="redirect"),
		)
		with self.assertRaises(hq_bridge.HQBridgeError) as redir_ctx:
			redirect_adapter.list_warehouses()
		self.assertIn("redirect", str(redir_ctx.exception).lower())
