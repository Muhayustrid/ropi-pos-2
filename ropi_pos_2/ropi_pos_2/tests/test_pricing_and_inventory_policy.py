import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import flt, today

from ropi_pos_2.api import cashier, catalog, inventory, purchasing
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_OUTLET_ADMIN
from ropi_pos_2.patches.v1_1.backfill_product_direct_prices import execute as run_backfill_patch
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestPricingAndInventoryPolicy(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		# Fresh outlet with default flags (enable_inventory=0, enable_production_bom=0, enable_supplier_payables=0).
		self.outlet = make_outlet(
			"P2-POL",
			"Outlet Tahap 2",
			is_active=1,
			require_shift=0,
			allow_negative_stock=0,
			seed_defaults=True,
		)
		self.outlet_admin = make_user("pos2-p2-oadmin@example.com")
		self.cashier = make_user("pos2-p2-cashier@example.com")
		self.global_admin = make_user("pos2-p2-gadmin@example.com")
		make_user_access(self.outlet_admin.name, ROLE_OUTLET_ADMIN, [self.outlet.name])
		make_user_access(self.cashier.name, ROLE_CASHIER, [self.outlet.name])
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)

		self.pm_tunai = frappe.db.get_value(
			"POS 2 Payment Method",
			{"outlet": self.outlet.name, "method_name": "Tunai"},
			"name",
		)
		self.unit_pcs = frappe.db.get_value(
			"POS 2 Unit",
			{"outlet": self.outlet.name, "unit_name": "pcs"},
			"name",
		)
		self.supplier = frappe.get_doc(
			{
				"doctype": "POS 2 Supplier",
				"outlet": self.outlet.name,
				"supplier_name": "Pemasok Lokal P2",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_direct_product_price_and_optional_price_list_override(self):
		frappe.set_user(self.outlet_admin.name)
		roti = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Kopi Langsung",
				"unit": self.unit_pcs,
				"price": 14000,
				"hpp": 6000,
				"track_stock": 1,
				"manual_stock": 10,
				"show_in_pos": 1,
			},
		)
		unpriced = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Produk Belum Dihargai",
				"unit": self.unit_pcs,
				"price": 0,
				"hpp": 2000,
				"track_stock": 0,
				"show_in_pos": 1,
			},
		)
		self.assertEqual(roti["active_price"], 14000.0)
		self.assertEqual(roti["price_source"], "product")
		self.assertIsNone(unpriced["active_price"])
		self.assertEqual(unpriced["price_source"], "unpriced")

		# Cashier immediately sees roti without any Price List configured; unpriced product stays hidden.
		frappe.set_user(self.cashier.name)
		cat = cashier.get_catalog(self.outlet.name)
		self.assertIsNone(cat["active_price_list"])
		prod_map = {p["name"]: p for p in cat["products"]}
		self.assertIn(roti["name"], prod_map)
		self.assertNotIn(unpriced["name"], prod_map)
		self.assertEqual(flt(prod_map[roti["name"]]["price"]), 14000.0)
		self.assertEqual(prod_map[roti["name"]]["price_source"], "product")

		# Direct checkout succeeds immediately without Price List.
		order_res = cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "p2-direct-1",
				"items": [{"product": roti["name"], "qty": 2}],
				"payment_method": self.pm_tunai,
				"tender_amount": 30000,
			},
		)
		self.assertEqual(flt(order_res["order"]["grand_total"]), 28000.0)

		# Unpriced item is rejected on checkout.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet.name,
				{"items": [{"product": unpriced["name"], "qty": 1}], "payment_method": self.pm_tunai},
			)

		# Activating an optional Price List overrides matching items (incl. Rp 0) while non-overridden items keep product price.
		frappe.set_user(self.outlet_admin.name)
		other = catalog.save_product(
			self.outlet.name,
			{"product_name": "Roti Keju", "unit": self.unit_pcs, "price": 12000, "hpp": 5000},
		)
		catalog.save_price_list(
			self.outlet.name,
			{
				"price_list_name": "Promo Akhir Pekan",
				"is_active": 1,
				"activate": 1,
				"items": [
					{"item_type": "Product", "product": roti["name"], "price": 16000},
					{"item_type": "Product", "product": unpriced["name"], "price": 0},
				],
			},
		)

		frappe.set_user(self.cashier.name)
		cat_pl = cashier.get_catalog(self.outlet.name)
		pl_map = {p["name"]: p for p in cat_pl["products"]}
		self.assertEqual(flt(pl_map[roti["name"]]["price"]), 16000.0)
		self.assertEqual(pl_map[roti["name"]]["price_source"], "price_list")
		self.assertEqual(flt(pl_map[unpriced["name"]]["price"]), 0.0)
		self.assertEqual(pl_map[unpriced["name"]]["price_source"], "price_list")
		self.assertEqual(flt(pl_map[other["name"]]["price"]), 12000.0)
		self.assertEqual(pl_map[other["name"]]["price_source"], "product")

	def test_backfill_product_direct_prices_patch_is_idempotent(self):
		frappe.set_user("Administrator")
		zero_prod = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet.name,
				"product_name": "Produk Legacy Nol",
				"price": 0,
				"hpp": 4000,
			}
		).insert(ignore_permissions=True)
		existing_prod = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet.name,
				"product_name": "Produk Sudah Berharga",
				"price": 11000,
				"hpp": 4000,
			}
		).insert(ignore_permissions=True)
		pl = frappe.get_doc(
			{
				"doctype": "POS 2 Price List",
				"outlet": self.outlet.name,
				"price_list_name": "PL Legacy",
				"is_active": 1,
				"items": [
					{"item_type": "Product", "product": zero_prod.name, "price": 15000},
					{"item_type": "Product", "product": existing_prod.name, "price": 19000},
				],
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "active_price_list", pl.name)

		first = run_backfill_patch()
		self.assertGreaterEqual(first["products_updated"], 1)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", zero_prod.name, "price")), 15000.0)
		# Existing non-zero product price is never overwritten.
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", existing_prod.name, "price")), 11000.0)

		# Re-running is idempotent.
		second = run_backfill_patch()
		self.assertEqual(second["products_updated"], 0)

	def test_freekasir_inventory_mandiri_stock_in_out_opname_report_and_1step_po(self):
		frappe.set_user(self.outlet_admin.name)
		prod_a = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Coklat Mandiri",
				"sku": "RCM-01",
				"unit": self.unit_pcs,
				"price": 12000,
				"hpp": 5000,
				"track_stock": 1,
			},
		)
		prod_b = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Keju Habis",
				"sku": "RKH-02",
				"unit": self.unit_pcs,
				"price": 13000,
				"hpp": 6000,
				"track_stock": 1,
			},
		)

		# 1. Stock In with supplier works even when legacy enable_inventory = 0, updating weighted avg HPP.
		se_in = inventory.create_stock_entry(
			self.outlet.name,
			{
				"entry_type": "Stock In",
				"supplier": self.supplier.name,
				"reason": "Belanja pagi",
				"items": [{"product": prod_a["name"], "qty": 10, "unit_cost": 6000}],
			},
		)
		self.assertEqual(se_in["supplier"], self.supplier.name)
		self.assertEqual(se_in["supplier_name"], "Pemasok Lokal P2")
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "current_stock")), 10.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "hpp")), 6000.0)

		filtered_in = inventory.list_stock_entries(
			self.outlet.name, entry_type="Stock In", supplier=self.supplier.name
		)
		self.assertEqual(len(filtered_in), 1)
		self.assertEqual(filtered_in[0]["supplier_name"], "Pemasok Lokal P2")

		# 2. Stock Out with standard reason deducts stock and enforces negative stock guard.
		inventory.create_stock_entry(
			self.outlet.name,
			{
				"entry_type": "Stock Out",
				"reason": "Rusak",
				"notes": "Gosong 3 pcs",
				"items": [{"product": prod_a["name"], "qty": 3}],
			},
		)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "current_stock")), 7.0)
		with self.assertRaises(frappe.ValidationError):
			inventory.create_stock_entry(
				self.outlet.name,
				{
					"entry_type": "Stock Out",
					"reason": "Hilang",
					"items": [{"product": prod_a["name"], "qty": 50}],
				},
			)

		# 3. Stock Opname Draft -> Export CSV -> Import CSV -> Finalize posts diff atomically.
		started = inventory.start_stock_opname(self.outlet.name, notes="Opname sore")
		self.assertFalse(started["resumed"])
		opn_name = started["opname"]["name"]
		self.assertEqual(started["opname"]["status"], "Draft")
		self.assertEqual(started["opname"]["item_count"], 2)

		# Calling start again resumes the same Draft instead of creating a duplicate.
		resumed = inventory.start_stock_opname(self.outlet.name)
		self.assertTrue(resumed["resumed"])
		self.assertEqual(resumed["opname"]["name"], opn_name)

		exported = inventory.export_stock_opname_template(self.outlet.name, opn_name)
		self.assertIn("Stok Fisik", exported["csv_content"])
		self.assertIn("RCM-01", exported["csv_content"])

		# Edit CSV: prod_a physical count = 4 (system was 7 -> diff -3), prod_b = 0.
		csv_upload = f"ID Produk,SKU,Stok Fisik\n{prod_a['name']},RCM-01,4\n{prod_b['name']},RKH-02,0\n"
		imported = inventory.import_stock_opname_template(self.outlet.name, opn_name, csv_upload)
		self.assertEqual(imported["updated_count"], 2)
		self.assertEqual(imported["opname"]["discrepancy_count"], 1)
		# Draft must NOT mutate live stock before finalize.
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "current_stock")), 7.0)

		finalized = inventory.finalize_stock_opname(self.outlet.name, opn_name, notes="Hasil final")
		self.assertEqual(finalized["status"], "Posted")
		self.assertEqual(finalized["changed_count"], 1)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "current_stock")), 4.0)

		# Finalized opname cannot be deleted via draft endpoint.
		with self.assertRaises(frappe.ValidationError):
			inventory.delete_stock_opname_draft(self.outlet.name, opn_name)

		# 4. Stock Report aggregates KPIs, reasons, low-stock (prod_a=4 <= 5), and out-of-stock (prod_b=0).
		report = inventory.get_stock_report(self.outlet.name, days=7, low_stock_threshold=5)
		self.assertEqual(report["period_days"], 7)
		self.assertEqual(len(report["daily_movements"]), 7)
		self.assertEqual(flt(report["summary"]["total_stock_in"]), 10.0)
		self.assertEqual(flt(report["summary"]["total_stock_out"]), 6.0)
		self.assertEqual(flt(report["summary"]["total_current_stock"]), 4.0)
		self.assertEqual(report["summary"]["low_stock_count"], 1)
		self.assertEqual(report["summary"]["out_of_stock_count"], 1)
		self.assertEqual(report["stock_out_by_reason"][0]["reason"], "Rusak")
		self.assertEqual(flt(report["stock_out_by_reason"][0]["qty"]), 3.0)

		# 5. 1-step PO Konfirmasi Terima posts local Stock In & weighted avg HPP (0 touches to ERPNext).
		po = purchasing.save_purchase_order(
			self.outlet.name,
			{
				"supplier": self.supplier.name,
				"order_date": today(),
				"submit": 1,
				"items": [{"product": prod_a["name"], "qty": 10, "unit_cost": 8000}],
			},
		)
		rcpt = purchasing.create_purchase_receipt(
			self.outlet.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"notes": "Terima sebagian 6 pcs",
				"items": [{"po_item_ref": po["items"][0]["name"], "qty": 6}],
			},
		)
		self.assertEqual(rcpt["skip_stock_update"], 0)
		# Stock: 4 + 6 = 10; Weighted avg HPP: (4*6000 + 6*8000)/10 = 7200.
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "current_stock")), 10.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", prod_a["name"], "hpp")), 7200.0)

	def test_optional_production_bom_and_supplier_payables_endpoint_gates(self):
		frappe.set_user(self.outlet_admin.name)

		# Both optional modules fail closed by default.
		with self.assertRaises(frappe.ValidationError):
			inventory.list_production_entries(self.outlet.name)
		with self.assertRaises(frappe.ValidationError):
			inventory.create_production_entry(self.outlet.name, {"product": "X", "qty": 1})
		with self.assertRaises(frappe.ValidationError):
			purchasing.list_payables(self.outlet.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.list_purchase_payments(self.outlet.name)
		with self.assertRaises(frappe.ValidationError):
			purchasing.create_purchase_payment(
				self.outlet.name,
				{"amount": 1000, "payment_date": today(), "payment_method_name": "Tunai"},
			)

		# Enabling toggles opens the endpoints cleanly.
		frappe.db.set_value(
			"POS 2 Outlet",
			self.outlet.name,
			{"enable_production_bom": 1, "enable_supplier_payables": 1},
		)
		self.assertEqual(inventory.list_production_entries(self.outlet.name)["items"], [])
		self.assertEqual(purchasing.list_payables(self.outlet.name)["items"], [])
		self.assertEqual(purchasing.list_purchase_payments(self.outlet.name), [])
