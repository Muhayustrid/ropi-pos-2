import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import add_days, cint, flt, today

from ropi_pos_2.api import admin, auth, cashier, catalog, inventory, orders, purchasing, shifts
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import make_product
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


class TestInventoryModeSchema(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("IMODE-A", "Inventory Mode Outlet A")
		self.outlet_b = make_outlet("IMODE-B", "Inventory Mode Outlet B")
		self.global_admin = make_user("pos2-imode-gadmin@example.com")
		self.manager_a = make_user("pos2-imode-mgr@example.com")
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_outlet_enable_inventory_defaults_off_and_exposed_in_context(self):
		self.assertEqual(cint(self.outlet_a.enable_inventory), 0)

		frappe.set_user(self.manager_a.name)
		ctx = auth.get_context()
		self.assertIn("enable_inventory", ctx["active_outlet"])
		self.assertEqual(cint(ctx["active_outlet"]["enable_inventory"]), 0)

		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"enable_inventory": 1})

		frappe.set_user(self.global_admin.name)
		saved = admin.update_outlet(self.outlet_a.name, {"enable_inventory": 1})
		self.assertEqual(cint(saved["enable_inventory"]), 1)

		frappe.set_user(self.manager_a.name)
		ctx_after = auth.get_context()
		self.assertEqual(cint(ctx_after["active_outlet"]["enable_inventory"]), 1)

	def test_product_component_mode_defaults_auto_and_validates_enum(self):
		prod = make_product(self.outlet_a.name, "Roti Mode Default", price=12000, hpp=4000)
		self.assertEqual(prod.component_mode, "Auto")

		prod.component_mode = "Batch"
		prod.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("POS 2 Product", prod.name, "component_mode"), "Batch")

		prod.component_mode = "InvalidMode"
		with self.assertRaises(frappe.ValidationError):
			prod.save(ignore_permissions=True)

	def test_stock_entry_and_hpp_history_accept_production(self):
		prod_a = make_product(self.outlet_a.name, "Roti Prod A", price=12000, hpp=4000)
		prod_b = make_product(self.outlet_b.name, "Roti Prod B", price=12000, hpp=4000)

		entry = frappe.get_doc(
			{
				"doctype": "POS 2 Stock Entry",
				"outlet": self.outlet_a.name,
				"entry_type": "Production",
				"output_product": prod_a.name,
				"output_qty": 10,
				"total_amount": 40000,
				"items": [
					{
						"product": prod_a.name,
						"qty": 10,
						"system_qty": 0,
						"actual_qty": 10,
						"unit_cost": 4000,
						"total_cost": 40000,
					}
				],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(entry.entry_type, "Production")
		self.assertEqual(entry.output_product, prod_a.name)
		self.assertEqual(flt(entry.output_qty), 10.0)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Stock Entry",
					"outlet": self.outlet_a.name,
					"entry_type": "Production",
					"output_product": prod_b.name,
					"output_qty": 5,
					"total_amount": 0,
					"items": [],
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Stock Entry",
					"outlet": self.outlet_a.name,
					"entry_type": "Production",
					"output_product": prod_a.name,
					"output_qty": -1,
					"total_amount": 0,
					"items": [],
				}
			).insert(ignore_permissions=True)

		hpp_row = frappe.get_doc(
			{
				"doctype": "POS 2 HPP History",
				"outlet": self.outlet_a.name,
				"product": prod_a.name,
				"old_hpp": 4000,
				"new_hpp": 4200,
				"source": "Production",
				"reference_doctype": "POS 2 Stock Entry",
				"reference_name": entry.name,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(hpp_row.source, "Production")


class TestInventoryModeBehavior(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet = make_outlet("IMBEH-A", "Behavior Outlet", require_shift=0, allow_negative_stock=0)
		self.manager = make_user("pos2-imbeh-mgr@example.com")
		self.gadmin = make_user("pos2-imbeh-gadmin@example.com")
		make_user_access(self.manager.name, ROLE_MANAGER, [self.outlet.name])
		make_user_access(self.gadmin.name, ROLE_ADMIN, [], all_outlets=1)

		self.unit_pcs = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet.name, "unit_name": "Pcs"}
		).insert(ignore_permissions=True)
		self.pm_tunai = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet.name,
				"method_name": "Tunai",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		self.supplier = frappe.get_doc(
			{
				"doctype": "POS 2 Supplier",
				"outlet": self.outlet.name,
				"supplier_name": "Supplier Uji Mode",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def _set_price(self, product_name: str, price: float):
		frappe.set_user(self.manager.name)
		catalog.save_price_list(
			self.outlet.name,
			{
				"price_list_name": "Harga Uji",
				"is_active": 1,
				"activate": 1,
				"items": [{"item_type": "Product", "product": product_name, "price": price}],
			},
		)

	def test_simple_mode_blocks_purchase_receipt_and_stock_entry(self):
		prod = make_product(self.outlet.name, "Roti Simpel", unit=self.unit_pcs.name, track_stock=1, hpp=4000)
		frappe.set_user(self.manager.name)

		with self.assertRaisesRegex(frappe.ValidationError, "Fitur Inventory tidak aktif"):
			purchasing.create_purchase_receipt(
				self.outlet.name,
				{
					"supplier": self.supplier.name,
					"receipt_date": today(),
					"items": [{"product": prod.name, "qty": 5, "unit_cost": 4000}],
				},
			)

		with self.assertRaisesRegex(frappe.ValidationError, "Fitur Inventory tidak aktif"):
			inventory.create_stock_entry(
				self.outlet.name,
				{
					"entry_type": "Stock In",
					"reason": "Restok",
					"items": [{"product": prod.name, "qty": 5, "unit_cost": 4000}],
				},
			)

	def test_save_product_manual_stock_writes_adjustment_ledger_and_skips_noop(self):
		frappe.set_user(self.manager.name)
		created = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Manual",
				"unit": self.unit_pcs.name,
				"hpp": 4000,
				"track_stock": 1,
				"show_in_pos": 1,
				"manual_stock": 15,
			},
		)
		self.assertEqual(flt(created["current_stock"]), 15.0)
		entries = frappe.get_all("POS 2 Stock Entry", filters={"outlet": self.outlet.name})
		self.assertEqual(len(entries), 1)
		ledger = frappe.get_all(
			"POS 2 Stock Ledger",
			filters={"outlet": self.outlet.name, "product": created["name"]},
			fields=["qty_change", "balance_after"],
		)
		self.assertEqual(len(ledger), 1)
		self.assertEqual(flt(ledger[0].qty_change), 15.0)
		self.assertEqual(flt(ledger[0].balance_after), 15.0)

		# Saving unchanged manual_stock must NOT create a zero-delta Stock Entry.
		catalog.save_product(
			self.outlet.name,
			{
				"name": created["name"],
				"product_name": "Roti Manual",
				"manual_stock": 15,
			},
		)
		self.assertEqual(len(frappe.get_all("POS 2 Stock Entry", filters={"outlet": self.outlet.name})), 1)

		# Changing manual_stock downwards creates a -5 adjustment.
		updated = catalog.save_product(
			self.outlet.name,
			{
				"name": created["name"],
				"product_name": "Roti Manual",
				"manual_stock": 10,
			},
		)
		self.assertEqual(flt(updated["current_stock"]), 10.0)
		self.assertEqual(len(frappe.get_all("POS 2 Stock Entry", filters={"outlet": self.outlet.name})), 2)

		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet.name,
				{
					"name": created["name"],
					"product_name": "Roti Manual",
					"manual_stock": -1,
				},
			)

	def test_simple_mode_ignores_saved_components_at_cashier_and_preserves_them(self):
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "enable_inventory", 1)
		frappe.set_user(self.manager.name)
		dough = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Dough Coklat",
				"unit": self.unit_pcs.name,
				"hpp": 3000,
				"track_stock": 1,
				"show_in_pos": 0,
				"manual_stock": 10,
			},
		)
		menu = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Coklat",
				"unit": self.unit_pcs.name,
				"hpp": 4000,
				"track_stock": 1,
				"show_in_pos": 1,
				"component_mode": "Auto",
				"components": [{"ingredient": dough["name"], "qty": 1}],
			},
		)
		self._set_price(menu["name"], 12000)

		# Turn Inventory OFF -> manual stock on menu works, Cashier uses own stock & leaves dough untouched.
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "enable_inventory", 0)
		catalog.save_product(
			self.outlet.name,
			{"name": menu["name"], "product_name": "Roti Coklat", "manual_stock": 5},
		)
		pos_cat = cashier.get_catalog(self.outlet.name)
		pos_item = next(p for p in pos_cat["products"] if p["name"] == menu["name"])
		self.assertEqual(flt(pos_item["current_stock"]), 5.0)

		order = cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "req-simple-1",
				"items": [{"product": menu["name"], "qty": 2}],
				"payment_method": self.pm_tunai.name,
				"tender_amount": 24000,
			},
		)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", menu["name"], "current_stock")), 3.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 10.0)

		orders.void_order(self.outlet.name, order["order"]["name"], void_reason="Batal uji")
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", menu["name"], "current_stock")), 5.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 10.0)

		# Turn Inventory back ON -> saved Auto components resume automatically!
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "enable_inventory", 1)
		pos_cat_on = cashier.get_catalog(self.outlet.name)
		pos_item_on = next(p for p in pos_cat_on["products"] if p["name"] == menu["name"])
		self.assertEqual(flt(pos_item_on["current_stock"]), 10.0)

	def test_inventory_mode_batch_product_uses_own_stock_at_cashier_and_allows_stock_entry(self):
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "enable_inventory", 1)
		frappe.set_user(self.manager.name)
		dough = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Dough Batch",
				"unit": self.unit_pcs.name,
				"hpp": 3000,
				"track_stock": 1,
				"show_in_pos": 0,
				"manual_stock": 20,
			},
		)
		auto_menu = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Auto",
				"unit": self.unit_pcs.name,
				"hpp": 4000,
				"track_stock": 1,
				"show_in_pos": 1,
				"component_mode": "Auto",
				"components": [{"ingredient": dough["name"], "qty": 1}],
			},
		)
		batch_menu = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Batch",
				"unit": self.unit_pcs.name,
				"hpp": 4000,
				"track_stock": 1,
				"show_in_pos": 1,
				"component_mode": "Batch",
				"components": [{"ingredient": dough["name"], "qty": 1}],
			},
		)
		self._set_price(batch_menu["name"], 13000)

		# Manual stock edit on Auto menu while Inventory ON is rejected.
		with self.assertRaises(frappe.ValidationError):
			catalog.save_product(
				self.outlet.name,
				{"name": auto_menu["name"], "product_name": "Roti Auto", "manual_stock": 5},
			)

		# Direct Stock Entry is blocked on Auto menu, allowed on Batch menu.
		with self.assertRaises(frappe.ValidationError):
			inventory.create_stock_entry(
				self.outlet.name,
				{
					"entry_type": "Stock In",
					"reason": "Uji",
					"items": [{"product": auto_menu["name"], "qty": 5, "unit_cost": 4000}],
				},
			)
		inventory.create_stock_entry(
			self.outlet.name,
			{
				"entry_type": "Stock In",
				"reason": "Stok jadi",
				"items": [{"product": batch_menu["name"], "qty": 5, "unit_cost": 4000}],
			},
		)

		bal = inventory.get_stock_balance(self.outlet.name)
		batch_row = next(r for r in bal["items"] if r["name"] == batch_menu["name"])
		self.assertEqual(batch_row["component_mode"], "Batch")
		self.assertEqual(batch_row["has_components"], 0)
		self.assertEqual(flt(batch_row["current_stock"]), 5.0)

		# Cashier sells 2 Batch menus -> deducts finished stock 5->3, dough remains 20.
		order = cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "req-batch-1",
				"items": [{"product": batch_menu["name"], "qty": 2}],
				"payment_method": self.pm_tunai.name,
				"tender_amount": 26000,
			},
		)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", batch_menu["name"], "current_stock")), 3.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 20.0)

		orders.void_order(self.outlet.name, order["order"]["name"], void_reason="Batal batch")
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", batch_menu["name"], "current_stock")), 5.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 20.0)


class TestBatchProductionAPI(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet = make_outlet(
			"IMPRD-A",
			"Production Outlet",
			enable_inventory=1,
			require_shift=0,
			allow_negative_stock=0,
		)
		self.manager = make_user("pos2-imprd-mgr@example.com")
		make_user_access(self.manager.name, ROLE_MANAGER, [self.outlet.name])

		self.unit_pcs = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet.name, "unit_name": "Pcs"}
		).insert(ignore_permissions=True)
		self.unit_gram = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet.name, "unit_name": "gram"}
		).insert(ignore_permissions=True)
		self.pm_tunai = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet.name,
				"method_name": "Tunai",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_create_production_deducts_ingredients_adds_output_and_updates_hpp(self):
		frappe.set_user(self.manager.name)
		dough = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Dough Ropi",
				"unit": self.unit_pcs.name,
				"hpp": 2667,
				"track_stock": 1,
				"show_in_pos": 0,
				"manual_stock": 24,
			},
		)
		krim = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Krim Kopi",
				"unit": self.unit_gram.name,
				"hpp": 39,
				"track_stock": 1,
				"show_in_pos": 0,
				"manual_stock": 1340,
			},
		)
		menu = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Ropi Batch",
				"unit": self.unit_pcs.name,
				"hpp": 0,
				"track_stock": 1,
				"show_in_pos": 1,
				"component_mode": "Batch",
				"components": [
					{"ingredient": dough["name"], "qty": 1},
					{"ingredient": krim["name"], "qty": 25},
				],
			},
		)
		catalog.save_price_list(
			self.outlet.name,
			{
				"price_list_name": "Harga Produksi",
				"is_active": 1,
				"activate": 1,
				"items": [{"item_type": "Product", "product": menu["name"], "price": 13000}],
			},
		)

		prod_run = inventory.create_production_entry(
			self.outlet.name,
			{"product": menu["name"], "qty": 10, "notes": "Batch pagi"},
		)
		self.assertTrue(prod_run["entry_no"].startswith(f"{self.outlet.name}-PRD-"))
		self.assertEqual(flt(prod_run["output_qty"]), 10.0)
		self.assertEqual(flt(prod_run["total_amount"]), 36420.0)
		self.assertEqual(flt(prod_run["unit_cost"]), 3642.0)
		self.assertEqual(len(prod_run["ingredients"]), 2)

		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 14.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", krim["name"], "current_stock")), 1090.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", menu["name"], "current_stock")), 10.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", menu["name"], "hpp")), 3642.0)

		hpp_rows = frappe.get_all(
			"POS 2 HPP History",
			filters={"outlet": self.outlet.name, "product": menu["name"], "source": "Production"},
		)
		self.assertEqual(len(hpp_rows), 1)

		listed = inventory.list_production_entries(self.outlet.name)
		self.assertEqual(len(listed["items"]), 1)
		self.assertEqual(listed["items"][0]["entry_no"], prod_run["entry_no"])

		# Cashier sale of 3 deducts ONLY finished Roti stock (10->7), ingredients remain 14 & 1090.
		cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "req-prd-sale-1",
				"items": [{"product": menu["name"], "qty": 3}],
				"payment_method": self.pm_tunai.name,
				"tender_amount": 39000,
			},
		)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", menu["name"], "current_stock")), 7.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 14.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", krim["name"], "current_stock")), 1090.0)

	def test_create_production_guards_shortage_mode_date_and_zero_cost(self):
		frappe.set_user(self.manager.name)
		dough = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Dough Zero",
				"unit": self.unit_pcs.name,
				"hpp": 0,
				"track_stock": 1,
				"show_in_pos": 0,
				"manual_stock": 3,
			},
		)
		auto_menu = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Menu Auto",
				"unit": self.unit_pcs.name,
				"hpp": 0,
				"track_stock": 1,
				"show_in_pos": 1,
				"component_mode": "Auto",
				"components": [{"ingredient": dough["name"], "qty": 1}],
			},
		)
		batch_menu = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Menu Batch Guard",
				"unit": self.unit_pcs.name,
				"hpp": 0,
				"track_stock": 1,
				"show_in_pos": 1,
				"component_mode": "Batch",
				"components": [{"ingredient": dough["name"], "qty": 1}],
			},
		)

		# Auto-mode menu rejected.
		with self.assertRaises(frappe.ValidationError):
			inventory.create_production_entry(self.outlet.name, {"product": auto_menu["name"], "qty": 1})

		# Non-positive qty rejected.
		with self.assertRaises(frappe.ValidationError):
			inventory.create_production_entry(self.outlet.name, {"product": batch_menu["name"], "qty": 0})

		# Future posting date rejected.
		tomorrow_dt = f"{add_days(today(), 1)} 09:00:00"
		with self.assertRaises(frappe.ValidationError):
			inventory.create_production_entry(
				self.outlet.name,
				{"product": batch_menu["name"], "qty": 1, "posting_datetime": tomorrow_dt},
			)

		# Shortage rejected without partial deduction when allow_negative_stock=0.
		with self.assertRaises(frappe.ValidationError):
			inventory.create_production_entry(self.outlet.name, {"product": batch_menu["name"], "qty": 5})
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 3.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", batch_menu["name"], "current_stock")), 0.0)

		# Zero-cost ingredients succeed cleanly with unit_cost == 0.
		zero_run = inventory.create_production_entry(
			self.outlet.name, {"product": batch_menu["name"], "qty": 2}
		)
		self.assertEqual(flt(zero_run["unit_cost"]), 0.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), 1.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", batch_menu["name"], "current_stock")), 2.0)

		# Blocked when enable_inventory == 0.
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "enable_inventory", 0)
		with self.assertRaisesRegex(frappe.ValidationError, "Fitur Inventory tidak aktif"):
			inventory.create_production_entry(self.outlet.name, {"product": batch_menu["name"], "qty": 1})

		# Allowed to go negative when allow_negative_stock == 1 and enable_inventory == 1.
		frappe.db.set_value(
			"POS 2 Outlet", self.outlet.name, {"enable_inventory": 1, "allow_negative_stock": 1}
		)
		neg_run = inventory.create_production_entry(
			self.outlet.name, {"product": batch_menu["name"], "qty": 5}
		)
		self.assertEqual(flt(neg_run["output_qty"]), 5.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", dough["name"], "current_stock")), -4.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", batch_menu["name"], "current_stock")), 7.0)


class TestSimpleModeDailyStock(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet = make_outlet("DSTOCK-A", "Daily Stock Outlet", require_shift=0, allow_negative_stock=0)
		self.cashier_user = make_user("pos2-dstock-cashier@example.com")
		self.manager_user = make_user("pos2-dstock-mgr@example.com")
		make_user_access(self.cashier_user.name, ROLE_CASHIER, [self.outlet.name])
		make_user_access(self.manager_user.name, ROLE_MANAGER, [self.outlet.name])

		self.unit_pcs = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet.name, "unit_name": "Pcs"}
		).insert(ignore_permissions=True)
		self.cat_roti = frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": self.outlet.name, "category_name": "Roti"}
		).insert(ignore_permissions=True)
		self.cat_minuman = frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": self.outlet.name, "category_name": "Minuman"}
		).insert(ignore_permissions=True)
		self.pm_tunai = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet.name,
				"method_name": "Tunai",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def test_cashier_adds_and_sets_daily_stock_and_sales_deduct_tracked_only(self):
		frappe.set_user(self.manager_user.name)
		roti = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Roti Coklat",
				"category": self.cat_roti.name,
				"unit": self.unit_pcs.name,
				"hpp": 4000,
				"track_stock": 1,
				"show_in_pos": 1,
			},
		)
		es_kopi = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Es Kopi Susu",
				"category": self.cat_minuman.name,
				"unit": self.unit_pcs.name,
				"hpp": 5000,
				"track_stock": 0,
				"show_in_pos": 1,
			},
		)
		raw_item = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Tepung Rahasia",
				"unit": self.unit_pcs.name,
				"hpp": 12000,
				"track_stock": 1,
				"show_in_pos": 0,
			},
		)
		catalog.save_price_list(
			self.outlet.name,
			{
				"price_list_name": "Harga Outlet",
				"is_active": 1,
				"activate": 1,
				"items": [
					{"item_type": "Product", "product": roti["name"], "price": 12000},
					{"item_type": "Product", "product": es_kopi["name"], "price": 18000},
				],
			},
		)

		# Cashier lists daily stock: sees menu items only, no HPP leaked, cannot toggle tracking.
		frappe.set_user(self.cashier_user.name)
		listed = inventory.get_daily_stock_list(self.outlet.name)
		self.assertFalse(listed["can_toggle_tracking"])
		names = [row["name"] for row in listed["items"]]
		self.assertIn(roti["name"], names)
		self.assertIn(es_kopi["name"], names)
		self.assertNotIn(raw_item["name"], names)
		for row in listed["items"]:
			self.assertNotIn("hpp", row)

		# Cashier adds +20 Roti Coklat (Stock In) in one atomic call.
		added = inventory.save_daily_stock(
			self.outlet.name,
			{
				"mode": "add",
				"notes": "Keluar oven pagi",
				"items": [{"product": roti["name"], "qty": 20}],
			},
		)
		self.assertEqual(added["updated_count"], 1)
		self.assertEqual(added["entry"]["entry_type"], "Stock In")
		self.assertEqual(added["entry"]["created_by"], self.cashier_user.name)
		self.assertNotIn("total_amount", added["entry"])
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", roti["name"], "current_stock")), 20.0)

		# Cashier cannot stock-update made-to-order untracked drink.
		with self.assertRaisesRegex(frappe.ValidationError, "tidak melacak stok"):
			inventory.save_daily_stock(
				self.outlet.name,
				{"mode": "add", "items": [{"product": es_kopi["name"], "qty": 5}]},
			)

		# Cashier sells 3 Roti Coklat + 2 Es Kopi Susu -> Roti drops 20->17, Es Kopi stays untracked & succeeds.
		cashier.submit_order(
			self.outlet.name,
			{
				"client_request_id": "req-dstock-sale-1",
				"items": [
					{"product": roti["name"], "qty": 3},
					{"product": es_kopi["name"], "qty": 2},
				],
				"payment_method": self.pm_tunai.name,
				"tender_amount": 80000,
			},
		)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", roti["name"], "current_stock")), 17.0)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", es_kopi["name"], "current_stock")), 0.0)

		# Cashier cannot use "set" mode (arbitrary stock override is disallowed in Stok Harian).
		with self.assertRaisesRegex(frappe.ValidationError, "penambahan stok masuk"):
			inventory.save_daily_stock(
				self.outlet.name,
				{"mode": "set", "notes": "Coba set paksa", "items": [{"product": roti["name"], "qty": 15}]},
			)

		# Cashier adds a second batch (+10) so history has 2 audited Stock In records.
		inventory.save_daily_stock(
			self.outlet.name,
			{
				"mode": "add",
				"notes": "Batch siang",
				"items": [{"product": roti["name"], "qty": 10}],
			},
		)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", roti["name"], "current_stock")), 27.0)

		# Cashier reads full stock input history with itemized products & user attribution, zero cost leakage.
		history = inventory.get_daily_stock_history(self.outlet.name)
		self.assertEqual(len(history["items"]), 2)
		latest = history["items"][0]
		self.assertEqual(latest["notes"], "Batch siang")
		self.assertEqual(latest["created_by"], self.cashier_user.name)
		self.assertEqual(flt(latest["total_qty"]), 10.0)
		self.assertNotIn("total_amount", latest)
		self.assertEqual(len(latest["items"]), 1)
		self.assertEqual(latest["items"][0]["product_name"], "Roti Coklat")
		self.assertEqual(latest["items"][0]["unit_name"], "Pcs")
		self.assertEqual(flt(latest["items"][0]["qty"]), 10.0)
		self.assertEqual(flt(latest["items"][0]["stock_before"]), 17.0)
		self.assertEqual(flt(latest["items"][0]["stock_after"]), 27.0)
		self.assertNotIn("unit_cost", latest["items"][0])
		self.assertNotIn("hpp", latest["items"][0])

		# Search filters history by notes or product name.
		filtered = inventory.get_daily_stock_history(self.outlet.name, search="oven pagi")
		self.assertEqual(len(filtered["items"]), 1)
		self.assertEqual(filtered["items"][0]["notes"], "Keluar oven pagi")

	def test_daily_stock_guards_inventory_mode_and_tracking_toggle_rbac(self):
		frappe.set_user(self.manager_user.name)
		minuman = catalog.save_product(
			self.outlet.name,
			{
				"product_name": "Teh Tarik",
				"category": self.cat_minuman.name,
				"unit": self.unit_pcs.name,
				"hpp": 3000,
				"track_stock": 0,
				"show_in_pos": 1,
			},
		)

		# Cashier cannot toggle track_stock.
		frappe.set_user(self.cashier_user.name)
		with self.assertRaises(frappe.PermissionError):
			inventory.toggle_product_track_stock(self.outlet.name, minuman["name"], 1)

		# Manager can toggle track_stock ON and OFF cleanly.
		frappe.set_user(self.manager_user.name)
		toggled_on = inventory.toggle_product_track_stock(self.outlet.name, minuman["name"], 1)
		self.assertEqual(toggled_on["track_stock"], 1)
		toggled_off = inventory.toggle_product_track_stock(self.outlet.name, minuman["name"], 0)
		self.assertEqual(toggled_off["track_stock"], 0)

		# When enable_inventory == 1, save_daily_stock is blocked.
		frappe.db.set_value("POS 2 Outlet", self.outlet.name, "enable_inventory", 1)
		inventory.toggle_product_track_stock(self.outlet.name, minuman["name"], 1)
		with self.assertRaisesRegex(frappe.ValidationError, "mode Inventory tidak aktif"):
			inventory.save_daily_stock(
				self.outlet.name,
				{"mode": "add", "items": [{"product": minuman["name"], "qty": 5}]},
			)


class TestSimpleModePoReceiptProof(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet = make_outlet("IMRCPT-A", "Simple PO Receipt Outlet", is_training=1)
		self.gadmin = make_user("pos2-imrcpt-gadmin@example.com")
		self.manager = make_user("pos2-imrcpt-mgr@example.com")
		make_user_access(self.gadmin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.manager.name, ROLE_MANAGER, [self.outlet.name])

		self.unit_ctn = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet.name, "unit_name": "Ctn"}
		).insert(ignore_permissions=True)
		self.supplier = frappe.get_doc(
			{
				"doctype": "POS 2 Supplier",
				"outlet": self.outlet.name,
				"supplier_name": "Supplier Bukti Terima",
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		self.prod = make_product(
			self.outlet.name,
			"Tepung Bukti",
			unit=self.unit_ctn.name,
			track_stock=1,
			hpp=50000,
			show_in_pos=0,
		)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()

	def _upload_dummy_proof(self) -> str:
		from ropi_pos_2.api.common import save_private_outlet_file

		saved = save_private_outlet_file(
			self.outlet.name,
			"surat-jalan.png",
			b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde",
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=self.supplier.name,
		)
		return saved["file_url"]

	def test_simple_mode_po_receipt_proof_partial_shortage_and_close(self):
		frappe.set_user(self.manager.name)

		# 1. Standalone receipt (no PO) stays blocked in Simple Mode.
		with self.assertRaisesRegex(frappe.ValidationError, "Fitur Inventory tidak aktif"):
			purchasing.create_purchase_receipt(
				self.outlet.name,
				{
					"supplier": self.supplier.name,
					"receipt_date": today(),
					"items": [{"product": self.prod.name, "qty": 2, "unit_cost": 50000}],
				},
			)

		# Create Ordered PO for qty 10.
		po = purchasing.save_purchase_order(
			self.outlet.name,
			{
				"supplier": self.supplier.name,
				"order_date": today(),
				"submit": 1,
				"items": [{"product": self.prod.name, "qty": 10, "unit_cost": 50000}],
			},
		)
		po_item_ref = po["items"][0]["name"]

		# 2. Partial receipt (8 of 10) without notes must be rejected.
		with self.assertRaisesRegex(frappe.ValidationError, "Catatan"):
			purchasing.create_purchase_receipt(
				self.outlet.name,
				{
					"purchase_order": po["name"],
					"receipt_date": today(),
					"items": [{"po_item_ref": po_item_ref, "qty": 8}],
				},
			)

		# 3. Partial receipt with notes + proof photo succeeds with zero stock/HPP mutation.
		proof_url = self._upload_dummy_proof()
		rcpt = purchasing.create_purchase_receipt(
			self.outlet.name,
			{
				"purchase_order": po["name"],
				"receipt_date": today(),
				"notes": "Kurang 2 karton, 1 rusak",
				"proof_file": proof_url,
				"items": [{"po_item_ref": po_item_ref, "qty": 8}],
			},
		)
		self.assertEqual(cint(rcpt["skip_stock_update"]), 1)
		self.assertEqual(rcpt["proof_file"], proof_url)
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", self.prod.name, "current_stock")), 0.0)
		self.assertEqual(frappe.db.count("POS 2 Stock Ledger", {"outlet": self.outlet.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 HPP History", {"outlet": self.outlet.name}), 0)

		po_after_partial = purchasing.get_purchase_order(self.outlet.name, po["name"])
		self.assertEqual(po_after_partial["status"], "Ordered")
		self.assertEqual(po_after_partial["receipt_status"], "Sebagian")
		self.assertEqual(len(po_after_partial["receipts"]), 1)
		self.assertEqual(po_after_partial["receipts"][0]["proof_file"], proof_url)
		self.assertEqual(po_after_partial["receipts"][0]["notes"], "Kurang 2 karton, 1 rusak")
		self.assertEqual(cint(po_after_partial["receipts"][0]["skip_stock_update"]), 1)

		# 4. Close PO with shortage records audit fields and transitions to Completed.
		closed = purchasing.close_po_with_shortage(
			self.outlet.name, po["name"], "2 karton dikompensasi nota kredit HQ"
		)
		self.assertEqual(closed["status"], "Completed")
		self.assertEqual(cint(closed["shortage_closed"]), 1)
		self.assertEqual(closed["shortage_close_reason"], "2 karton dikompensasi nota kredit HQ")
		self.assertEqual(closed["shortage_closed_by"], self.manager.name)
		self.assertTrue(closed["shortage_closed_at"])

		# 5. Full PO receipt in Simple Mode requires no notes and auto-completes without mutating stock.
		po2 = purchasing.save_purchase_order(
			self.outlet.name,
			{
				"supplier": self.supplier.name,
				"order_date": today(),
				"submit": 1,
				"items": [{"product": self.prod.name, "qty": 5, "unit_cost": 50000}],
			},
		)
		rcpt2 = purchasing.create_purchase_receipt(
			self.outlet.name,
			{
				"purchase_order": po2["name"],
				"receipt_date": today(),
				"items": [{"po_item_ref": po2["items"][0]["name"], "qty": 5}],
			},
		)
		self.assertEqual(cint(rcpt2["skip_stock_update"]), 1)
		po2_after = purchasing.get_purchase_order(self.outlet.name, po2["name"])
		self.assertEqual(po2_after["status"], "Completed")
		self.assertEqual(po2_after["receipt_status"], "Penuh")
		self.assertEqual(flt(frappe.db.get_value("POS 2 Product", self.prod.name, "current_stock")), 0.0)

		# 6. Training reset removes the private receipt proof file cleanly.
		file_name = frappe.db.get_value(
			"File",
			{"file_url": proof_url, "attached_to_doctype": "POS 2 Purchase Receipt", "attached_to_name": rcpt["name"]},
			"name",
		)
		self.assertTrue(file_name)
		frappe.set_user(self.gadmin.name)
		reset_res = admin.reset_training_data(self.outlet.name, self.outlet.name, reset_catalog=0)
		self.assertGreaterEqual(reset_res["files_deleted"], 1)
		self.assertFalse(frappe.db.exists("File", file_name))
