import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase


def _make_remote_outlet(**overrides):
	base = {
		"hq_bridge_mode": "Remote REST API",
		"hq_base_url": "https://hq.juri.example",
		"hq_api_key": "secret-key-999",
		"hq_customer_name": "FRC Malang",
		"hq_auto_submit_so": 0,
		"hq_item_groups": "Produk Jadi FRC, Bahan Baku FRC",
		"hq_price_list": "FRC Selling",
	}
	base.update(overrides)
	doc = SimpleNamespace(**base)
	doc.get_password = lambda field, raise_exception=False: (
		"secret-pwd-888" if field == "hq_api_secret" else None
	)
	return doc


def _fake_response(status_code: int, body: dict):
	resp = MagicMock()
	resp.status_code = status_code
	resp.json.return_value = body
	resp.text = json.dumps(body)
	return resp


class TestHQCatalogBridge(IntegrationTestCase):
	def test_remote_rest_list_hq_catalog_items_readonly_with_price_list_and_fallback(self):
		from ropi_pos_2 import hq_bridge

		outlet = _make_remote_outlet()
		calls = []

		def fake_request(method, url, **kwargs):
			calls.append((method, url, kwargs))
			if url.endswith("/api/resource/Item"):
				return _fake_response(
					200,
					{
						"data": [
							{
								"name": "ITEM-DOUGH",
								"item_code": "ITEM-DOUGH",
								"item_name": "Adonan Frozen 1kg",
								"item_group": "Bahan Baku FRC",
								"stock_uom": "Pack",
								"standard_rate": 40000,
							},
							{
								"name": "ITEM-CHOC",
								"item_code": "ITEM-CHOC",
								"item_name": "Roti Coklat",
								"item_group": "Produk Jadi FRC",
								"stock_uom": "Pcs",
								"standard_rate": 12000,
							},
						]
					},
				)
			if url.endswith("/api/resource/Item Price"):
				return _fake_response(
					200,
					{
						"data": [
							{
								"item_code": "ITEM-DOUGH",
								"price_list_rate": 45000,
								"valid_from": "2020-01-01",
								"valid_upto": "2099-12-31",
							},
							{
								"item_code": "ITEM-CHOC",
								"price_list_rate": 99999,
								"valid_from": "2020-01-01",
								"valid_upto": "2020-12-31",
							},
						]
					},
				)
			raise AssertionError(f"Unexpected URL: {url}")

		with patch("ropi_pos_2.hq_bridge.requests.request", side_effect=fake_request):
			items = hq_bridge.list_hq_catalog_items(outlet, search="roti", limit=25)

		self.assertEqual(len(calls), 2)
		for method, _url, kwargs in calls:
			self.assertEqual(method, "GET")
			self.assertFalse(kwargs["allow_redirects"])

		item_params = calls[0][2]["params"]
		item_filters = json.loads(item_params["filters"])
		self.assertIn(["disabled", "=", 0], item_filters)
		self.assertIn(["is_sales_item", "=", 1], item_filters)
		self.assertIn(["item_group", "in", ["Produk Jadi FRC", "Bahan Baku FRC"]], item_filters)
		or_filters = json.loads(item_params["or_filters"])
		self.assertEqual(
			or_filters,
			[["item_code", "like", "%roti%"], ["item_name", "like", "%roti%"]],
		)

		self.assertEqual(
			items,
			[
				{
					"hq_item_code": "ITEM-DOUGH",
					"item_name": "Adonan Frozen 1kg",
					"item_group": "Bahan Baku FRC",
					"stock_uom": "Pack",
					"base_stock_uom": "Pack",
					"conversion_factor": 1.0,
					"hq_rate": 45000.0,
				},
				{
					"hq_item_code": "ITEM-CHOC",
					"item_name": "Roti Coklat",
					"item_group": "Produk Jadi FRC",
					"stock_uom": "Pcs",
					"base_stock_uom": "Pcs",
					"conversion_factor": 1.0,
					"hq_rate": 12000.0,
				},
			],
		)

	def test_remote_rest_catalog_error_scrubs_secrets(self):
		from ropi_pos_2 import hq_bridge

		outlet = _make_remote_outlet()
		resp = _fake_response(
			500,
			{"exception": "Auth failed for token secret-key-999:secret-pwd-888"},
		)
		with patch("ropi_pos_2.hq_bridge.requests.request", return_value=resp):
			with self.assertRaises(hq_bridge.HQBridgeError) as ctx:
				hq_bridge.list_hq_catalog_items(outlet)

		self.assertNotIn("secret-key-999", str(ctx.exception))
		self.assertNotIn("secret-pwd-888", str(ctx.exception))

	def test_remote_rest_fetch_hq_items_by_codes(self):
		from ropi_pos_2 import hq_bridge

		outlet = _make_remote_outlet(hq_price_list="")

		def fake_request(method, url, **kwargs):
			self.assertEqual(method, "GET")
			self.assertTrue(url.endswith("/api/resource/Item"))
			filters = json.loads(kwargs["params"]["filters"])
			self.assertIn(["item_code", "in", ["ITEM-DOUGH", "UNKNOWN"]], filters)
			return _fake_response(
				200,
				{
					"data": [
						{
							"name": "ITEM-DOUGH",
							"item_code": "ITEM-DOUGH",
							"item_name": "Adonan Frozen 1kg",
							"item_group": "Bahan Baku FRC",
							"stock_uom": "Pack",
							"standard_rate": 42000,
						}
					]
				},
			)

		with patch("ropi_pos_2.hq_bridge.requests.request", side_effect=fake_request):
			found = hq_bridge.fetch_hq_items_by_codes(outlet, ["ITEM-DOUGH", "UNKNOWN"])

		self.assertEqual(list(found.keys()), ["item-dough"])
		self.assertEqual(found["item-dough"]["hq_item_code"], "ITEM-DOUGH")
		self.assertEqual(found["item-dough"]["hq_rate"], 42000.0)

	def test_samesite_catalog_queries_and_missing_item_guard(self):
		from ropi_pos_2 import hq_bridge

		outlet = _make_remote_outlet(hq_bridge_mode="Same-Site", hq_item_groups="", hq_price_list="FRC Selling")

		with patch("ropi_pos_2.hq_bridge.frappe.db.exists", return_value=False):
			with self.assertRaises(frappe.ValidationError):
				hq_bridge.list_hq_catalog_items(outlet)

		def fake_get_all(doctype, **kwargs):
			if doctype == "Item":
				return [
					frappe._dict(
						item_code="HQ-BOX",
						item_name="Box Isi 6",
						item_group="Kemasan",
						stock_uom="Pcs",
						standard_rate=1500,
					)
				]
			if doctype == "Item Price":
				return [
					frappe._dict(
						item_code="HQ-BOX",
						price_list_rate=1800,
						valid_from=None,
						valid_upto=None,
					)
				]
			raise AssertionError(f"Unexpected doctype: {doctype}")

		with (
			patch("ropi_pos_2.hq_bridge.frappe.db.exists", return_value=True),
			patch("ropi_pos_2.hq_bridge.frappe.get_all", side_effect=fake_get_all),
		):
			rows = hq_bridge.list_hq_catalog_items(outlet, search="box", limit=10)
			by_code = hq_bridge.fetch_hq_items_by_codes(outlet, ["HQ-BOX"])

		self.assertEqual(len(rows), 1)
		self.assertEqual(rows[0]["hq_item_code"], "HQ-BOX")
		self.assertEqual(rows[0]["hq_rate"], 1800.0)
		self.assertEqual(by_code["hq-box"]["item_name"], "Box Isi 6")

	def test_sales_uom_conversion_and_live_samesite_price_list(self):
		from ropi_pos_2 import hq_bridge

		# Unit-level check of UOM conversion (stock_uom -> sales_uom, exact match, cross-UOM, price_uom fallback).
		price_entries = hq_bridge._resolve_item_price_entries(
			[
				{"item_code": "DOUGH", "uom": "Pcs", "price_list_rate": 2766.666666667},
				{"item_code": "PLASTIK", "uom": "Pcs", "price_list_rate": 290},
				{"item_code": "PLASTIK", "uom": "kg", "price_list_rate": 53000},
				{"item_code": "GULA", "uom": "Sachet", "price_list_rate": 1000},
				{"item_code": "TEH", "uom": "Pack", "price_list_rate": 117351},
			],
			"2026-12-22",
		)
		cf_map = hq_bridge._build_uom_conversion_map(
			[
				{"parent": "DOUGH", "uom": "Pack", "conversion_factor": 12},
				{"parent": "PLASTIK", "uom": "kg", "conversion_factor": 300},
				{"parent": "GULA", "uom": "Pack", "conversion_factor": 900},
				{"parent": "GULA", "uom": "Sachet", "conversion_factor": 9},
				{"parent": "TEH", "uom": "Pack", "conversion_factor": 960},
			]
		)

		dough = hq_bridge._normalize_catalog_item(
			{"item_code": "DOUGH", "item_name": "Dough Keju", "stock_uom": "Pcs", "sales_uom": "Pack", "standard_rate": 0},
			price_entries,
			cf_map,
		)
		self.assertEqual(dough["stock_uom"], "Pack")
		self.assertEqual(dough["hq_rate"], 33200.0)

		plastik = hq_bridge._normalize_catalog_item(
			{"item_code": "PLASTIK", "item_name": "Plastik", "stock_uom": "Pcs", "sales_uom": "kg", "standard_rate": 0},
			price_entries,
			cf_map,
		)
		self.assertEqual(plastik["stock_uom"], "kg")
		self.assertEqual(plastik["hq_rate"], 53000.0)

		gula = hq_bridge._normalize_catalog_item(
			{"item_code": "GULA", "item_name": "Gula Cair", "stock_uom": "g", "sales_uom": "Pack", "standard_rate": 0},
			price_entries,
			cf_map,
		)
		self.assertEqual(gula["stock_uom"], "Pack")
		self.assertEqual(gula["hq_rate"], 100000.0)

		teh = hq_bridge._normalize_catalog_item(
			{"item_code": "TEH", "item_name": "Teh Tarik", "stock_uom": "g", "sales_uom": None, "standard_rate": 0},
			price_entries,
			cf_map,
		)
		self.assertEqual(teh["stock_uom"], "Pack")
		self.assertEqual(teh["hq_rate"], 117351.0)

		# Live ERPNext check when Harga Outlet exists on this site.
		if (
			frappe.db.exists("DocType", "Price List")
			and frappe.db.exists("DocType", "Item")
			and frappe.db.exists("Price List", "Harga Outlet")
			and frappe.db.exists("Item", "PJ260014")
		):
			outlet_auto = _make_remote_outlet(
				hq_bridge_mode="Same-Site",
				hq_item_groups="",
				hq_price_list="",
				hq_customer_name="",
			)
			self.assertIn(hq_bridge.resolve_hq_price_list(outlet_auto), ("Harga FRC", "Harga Outlet"))
			outlet = _make_remote_outlet(
				hq_bridge_mode="Same-Site",
				hq_item_groups="",
				hq_price_list="Harga Outlet",
				hq_customer_name="",
			)
			live_items = hq_bridge.list_hq_catalog_items(outlet, limit=500)
			by_code = {row["hq_item_code"]: row for row in live_items}
			self.assertIn("PJ260014", by_code)
			self.assertEqual(by_code["PJ260014"]["stock_uom"], "Pack")
			self.assertEqual(by_code["PJ260014"]["base_stock_uom"], "Pcs")
			self.assertEqual(by_code["PJ260014"]["conversion_factor"], 12.0)
			self.assertEqual(by_code["PJ260014"]["hq_rate"], 33200.0)
			if "BB260031" in by_code:
				self.assertEqual(by_code["BB260031"]["stock_uom"], "Pack")
				self.assertEqual(by_code["BB260031"]["base_stock_uom"], "g")
				self.assertEqual(by_code["BB260031"]["conversion_factor"], 500.0)
			self.assertTrue(all(row["hq_rate"] > 0 for row in live_items))

	def test_uom_conversion_lookup_runs_even_when_price_matches_sales_uom_and_so_uses_purchase_uom(self):
		from ropi_pos_2 import hq_bridge

		# Review Focus #1: Item Price already matches sales_uom ("Pack"), yet conversion_factor to stock_uom ("Pcs") must still be loaded.
		items = [{"item_code": "DOUGH", "item_name": "Dough", "stock_uom": "Pcs", "sales_uom": "Pack", "standard_rate": 0}]
		price_entries = hq_bridge._resolve_item_price_entries(
			[{"item_code": "DOUGH", "uom": "Pack", "price_list_rate": 36000}],
			"2026-12-23",
		)
		self.assertEqual(hq_bridge._items_needing_uom_conversion(items, price_entries), ["DOUGH"])

		normalized = hq_bridge._normalize_catalog_item(
			items[0],
			price_entries,
			{"dough": {"pack": 12.0}},
		)
		self.assertEqual(normalized["stock_uom"], "Pack")
		self.assertEqual(normalized["base_stock_uom"], "Pcs")
		self.assertEqual(normalized["conversion_factor"], 12.0)
		self.assertEqual(normalized["hq_rate"], 36000.0)

		# Review Focus #2: _resolve_po_items sends purchase_uom ("Pack") to ERPNext SO even when product.unit is "Pcs".
		outlet_doc = _make_remote_outlet(hq_customer_name="Aceh (FRC)")
		po_doc = frappe._dict(
			outlet="OUT-X",
			po_no="OUT-X-PO-001",
			is_hq_order=1,
			status="Ordered",
			items=[
				frappe._dict(
					product="PROD-DOUGH",
					hq_item_code="PJ260013",
					item_name_snapshot="Dough Ropi Coklat",
					qty=2,
					unit_cost=36000,
				)
			],
		)

		def fake_get_all(doctype, **kwargs):
			if doctype == "POS 2 Product":
				return [
					frappe._dict(
						name="PROD-DOUGH",
						product_name="Dough Ropi Coklat",
						hq_item_code="PJ260013",
						unit="UNIT-PCS",
						purchase_uom="Pack",
					)
				]
			if doctype == "POS 2 Unit":
				return [frappe._dict(name="UNIT-PCS", unit_name="Pcs")]
			raise AssertionError(f"Unexpected doctype: {doctype}")

		with patch("ropi_pos_2.hq_bridge.frappe.get_all", side_effect=fake_get_all):
			customer, so_items = hq_bridge._validate_po_for_sync(outlet_doc, po_doc)

		self.assertEqual(customer, "Aceh (FRC)")
		self.assertEqual(so_items[0]["uom"], "Pack")
		self.assertEqual(so_items[0]["qty"], 2.0)
		self.assertEqual(so_items[0]["rate"], 36000.0)
