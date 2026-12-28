import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.api import admin, cashier, catalog
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access


def _make_product(outlet: str, name: str, price: float, *, show_in_pos: int = 1, hpp: float = 5000):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Product",
			"outlet": outlet,
			"product_name": name,
			"price": price,
			"hpp": hpp,
			"track_stock": 0,
			"show_in_pos": show_in_pos,
			"is_active": 1,
		}
	).insert(ignore_permissions=True)


def _make_package(outlet: str, name: str, base_price: float, fixed_product: str, opt_product: str, extra: float = 0):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Package",
			"outlet": outlet,
			"package_name": name,
			"base_price": base_price,
			"is_active": 1,
			"items": [{"product": fixed_product, "qty": 1}],
			"groups": [{"group_title": "Pilih Minuman", "min_select": 1, "max_select": 1, "sort_order": 1}],
			"options": [{"group_title": "Pilih Minuman", "product": opt_product, "extra_price": extra}],
		}
	).insert(ignore_permissions=True)


def _make_payment_method(outlet: str, name: str = "Tunai"):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Payment Method",
			"outlet": outlet,
			"method_name": name,
			"payment_category": "Tunai",
			"is_default": 1,
			"is_active": 1,
		}
	).insert(ignore_permissions=True)


class TestPriceListDocTypes(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")
		self.outlet_a = make_outlet("PL-A", "FRC Outlet A", is_active=1, require_shift=0)
		self.outlet_b = make_outlet("PL-B", "FRC Outlet B", is_active=1, require_shift=0)
		self.prod_a = _make_product(self.outlet_a.name, "Roti Butter A", 12000)
		self.prod_b = _make_product(self.outlet_b.name, "Roti Butter B", 14000)
		self.drink_a = _make_product(self.outlet_a.name, "Teh A", 8000)
		self.pkg_a = _make_package(self.outlet_a.name, "Paket Hemat A", 25000, self.prod_a.name, self.drink_a.name, 2000)

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		super().tearDown()

	def test_doctype_validation_uniqueness_negative_price_and_cross_outlet_rejection(self):
		pl1 = frappe.get_doc(
			{
				"doctype": "POS 2 Price List",
				"outlet": self.outlet_a.name,
				"price_list_name": "Harga Weekend",
				"is_active": 1,
				"items": [
					{"item_type": "Product", "product": self.prod_a.name, "price": 15000},
					{"item_type": "Package", "package": self.pkg_a.name, "price": 29000},
				],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(pl1.price_list_name, "Harga Weekend")

		# Case-insensitive duplicate name within same outlet must fail.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Price List",
					"outlet": self.outlet_a.name,
					"price_list_name": "harga weekend",
					"is_active": 1,
				}
			).insert(ignore_permissions=True)

		# Same name in different outlet is allowed (isolated per outlet).
		pl_b = frappe.get_doc(
			{
				"doctype": "POS 2 Price List",
				"outlet": self.outlet_b.name,
				"price_list_name": "Harga Weekend",
				"is_active": 1,
				"items": [{"item_type": "Product", "product": self.prod_b.name, "price": 16000}],
			}
		).insert(ignore_permissions=True)
		self.assertEqual(pl_b.outlet, self.outlet_b.name)

		# Negative price rejected.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Price List",
					"outlet": self.outlet_a.name,
					"price_list_name": "Negatif",
					"items": [{"item_type": "Product", "product": self.prod_a.name, "price": -500}],
				}
			).insert(ignore_permissions=True)

		# Duplicate target row inside same price list rejected.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Price List",
					"outlet": self.outlet_a.name,
					"price_list_name": "Duplikat Item",
					"items": [
						{"item_type": "Product", "product": self.prod_a.name, "price": 14000},
						{"item_type": "Product", "product": self.prod_a.name, "price": 15000},
					],
				}
			).insert(ignore_permissions=True)

		# Cross-outlet product injection rejected.
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Price List",
					"outlet": self.outlet_a.name,
					"price_list_name": "Cross Outlet",
					"items": [{"item_type": "Product", "product": self.prod_b.name, "price": 15000}],
				}
			).insert(ignore_permissions=True)

		# Outlet A cannot point active_price_list to Outlet B's price list.
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet_doc.active_price_list = pl_b.name
		with self.assertRaises(frappe.ValidationError):
			outlet_doc.save(ignore_permissions=True)

	def test_deactivating_or_deleting_active_price_list_clears_outlet_pointer(self):
		pl1 = frappe.get_doc(
			{
				"doctype": "POS 2 Price List",
				"outlet": self.outlet_a.name,
				"price_list_name": "Harga Event",
				"is_active": 1,
				"items": [{"item_type": "Product", "product": self.prod_a.name, "price": 17000}],
			}
		).insert(ignore_permissions=True)
		outlet_doc = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		outlet_doc.active_price_list = pl1.name
		outlet_doc.save(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "active_price_list"), pl1.name)

		# Deactivating clears outlet pointer.
		pl1.is_active = 0
		pl1.save(ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "active_price_list"))

		# Re-activate, attach again, then delete -> clears outlet pointer too.
		pl1.is_active = 1
		pl1.save(ignore_permissions=True)
		outlet_doc.reload()
		outlet_doc.active_price_list = pl1.name
		outlet_doc.save(ignore_permissions=True)
		pl1.delete(ignore_permissions=True)
		self.assertFalse(frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "active_price_list"))


class TestPriceListApiAndCashier(IntegrationTestCase):
	def setUp(self):
		super().setUp()
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("PLA-API", "FRC API Outlet A", is_active=1, require_shift=0)
		self.outlet_b = make_outlet("PLB-API", "FRC API Outlet B", is_active=1, require_shift=0)
		self.training = make_outlet("PL-TRN", "Training PL", is_active=1, is_training=1, require_shift=0)

		self.manager_a = make_user("pl-mgr-a@example.com")
		self.manager_b = make_user("pl-mgr-b@example.com")
		self.cashier_a = make_user("pl-csh-a@example.com")
		self.admin = make_user("pl-adm@example.com")

		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.manager_b.name, ROLE_MANAGER, [self.outlet_b.name])
		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.admin.name, ROLE_ADMIN, [], all_outlets=1)

		self.prod_a1 = _make_product(self.outlet_a.name, "Roti Keju", 12000)
		self.prod_a2 = _make_product(self.outlet_a.name, "Roti Coklat", 10000)
		self.prod_a_free = _make_product(self.outlet_a.name, "Air Mineral", 5000)
		self.pkg_a = _make_package(
			self.outlet_a.name,
			"Combo Pagi",
			25000,
			self.prod_a1.name,
			self.prod_a_free.name,
			extra=2000,
		)
		self.pm_a = _make_payment_method(self.outlet_a.name, "Tunai")

		self.prod_b1 = _make_product(self.outlet_b.name, "Roti Keju B", 14000)
		self.pm_b = _make_payment_method(self.outlet_b.name, "Tunai")

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		super().tearDown()

	def test_price_list_crud_shortcut_switch_and_rbac(self):
		# Cashier cannot manage price lists.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.list_price_lists(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.save_price_list(self.outlet_a.name, {"price_list_name": "Forbidden"})
		with self.assertRaises(frappe.PermissionError):
			catalog.set_active_price_list(self.outlet_a.name, None)

		# Manager A creates a price list (including a 0-price override) and activates in one call.
		frappe.set_user(self.manager_a.name)
		saved = catalog.save_price_list(
			self.outlet_a.name,
			{
				"price_list_name": "Harga Pameran",
				"notes": "Khusus booth mall",
				"is_active": 1,
				"activate": 1,
				"items": [
					{"item_type": "Product", "product": self.prod_a1.name, "price": 15000},
					{"item_type": "Product", "product": self.prod_a_free.name, "price": 0},
					{"item_type": "Package", "package": self.pkg_a.name, "price": 28000},
					{"item_type": "Product", "product": self.prod_a2.name, "price": ""},
				],
			},
		)
		self.assertEqual(saved["price_list_name"], "Harga Pameran")
		self.assertEqual(len(saved["items"]), 3)
		self.assertTrue(saved["is_current"])
		self.assertEqual(saved["active_price_list"]["name"], saved["name"])

		listed = catalog.list_price_lists(self.outlet_a.name)
		self.assertEqual(listed["active_price_list"]["price_list_name"], "Harga Pameran")
		self.assertEqual(len(listed["items"]), 1)
		self.assertEqual(listed["items"][0]["item_count"], 3)
		self.assertEqual(listed["items"][0]["is_current"], 1)

		detail = catalog.get_price_list(self.outlet_a.name, saved["name"])
		self.assertEqual(len(detail["items"]), 3)
		free_row = next(r for r in detail["items"] if r["product"] == self.prod_a_free.name)
		self.assertEqual(float(free_row["price"]), 0.0)

		# Manager B cannot read, activate, or delete Outlet A's price list.
		frappe.set_user(self.manager_b.name)
		with self.assertRaises(frappe.PermissionError):
			catalog.get_price_list(self.outlet_a.name, saved["name"])
		with self.assertRaises(frappe.ValidationError):
			catalog.set_active_price_list(self.outlet_b.name, saved["name"])

		# Manager A can deactivate via save_price_list(activate=0) and reactivate, without affecting other PLs.
		frappe.set_user(self.manager_a.name)
		deact_res = catalog.save_price_list(
			self.outlet_a.name,
			{"name": saved["name"], "activate": 0},
		)
		self.assertIsNone(deact_res["active_price_list"])
		self.assertEqual(deact_res["is_current"], 0)

		act_res = catalog.set_active_price_list(self.outlet_a.name, saved["name"])
		self.assertEqual(act_res["active_price_list"]["name"], saved["name"])

		# Saving a different inactive-at-cashier price list with activate=0 preserves current active price list.
		other = catalog.save_price_list(
			self.outlet_a.name,
			{"price_list_name": "Harga Lain", "is_active": 1, "activate": 0, "items": []},
		)
		self.assertEqual(other["active_price_list"]["name"], saved["name"])
		catalog.delete_price_list(self.outlet_a.name, other["name"])

		reset_res = catalog.set_active_price_list(self.outlet_a.name, "")
		self.assertIsNone(reset_res["active_price_list"])

		act_res = catalog.set_active_price_list(self.outlet_a.name, saved["name"])
		self.assertEqual(act_res["active_price_list"]["name"], saved["name"])

		del_res = catalog.delete_price_list(self.outlet_a.name, saved["name"])
		self.assertEqual(del_res["action"], "deleted")
		self.assertIsNone(del_res["active_price_list"])

	def test_cashier_catalog_preview_and_submit_order_use_direct_price_and_optional_price_list_override(self):
		# Without an active price list, products with direct price > 0 are immediately sellable at Cashier.
		frappe.set_user(self.cashier_a.name)
		direct_cat = cashier.get_catalog(self.outlet_a.name)
		self.assertIsNone(direct_cat["active_price_list"])
		direct_prods = {p["name"]: p for p in direct_cat["products"]}
		self.assertIn(self.prod_a1.name, direct_prods)
		self.assertEqual(float(direct_prods[self.prod_a1.name]["price"]), 12000.0)
		self.assertEqual(direct_prods[self.prod_a1.name]["price_source"], "product")
		direct_preview = cashier.preview_checkout(
			self.outlet_a.name,
			{"items": [{"product": self.prod_a1.name, "qty": 1}], "payment_method": self.pm_a.name},
		)
		self.assertEqual(float(direct_preview["subtotal"]), 12000.0)

		# Before any price list exists, list_products / list_packages return direct price as active_price,
		# and list_price_lists returns reference_price_list=None.
		frappe.set_user(self.manager_a.name)
		self.assertIsNone(catalog.list_price_lists(self.outlet_a.name)["reference_price_list"])
		prods_before = {p["name"]: p for p in catalog.list_products(self.outlet_a.name)}
		pkgs_before = {p["name"]: p for p in catalog.list_packages(self.outlet_a.name)}
		self.assertEqual(prods_before[self.prod_a1.name]["active_price"], 12000.0)
		self.assertEqual(pkgs_before[self.pkg_a.name]["active_price"], 25000.0)

		# Creating a product and package without price / base_price (0) succeeds and stays unpriced at Cashier.
		no_price_prod = catalog.save_product(
			self.outlet_a.name,
			{"product_name": "Produk Tanpa Harga", "hpp": 3000, "show_in_pos": 1, "is_active": 1},
		)
		self.assertEqual(float(no_price_prod["price"]), 0.0)
		self.assertIsNone(no_price_prod["active_price"])
		no_price_pkg = catalog.save_package(
			self.outlet_a.name,
			{
				"package_name": "Paket Tanpa Harga",
				"is_active": 1,
				"items": [{"product": self.prod_a1.name, "qty": 1}],
			},
		)
		self.assertEqual(float(no_price_pkg["base_price"]), 0.0)

		# Manager A creates PL1 (overriding prod_a1, explicit Rp 0 for prod_a_free, pkg_a) and PL2, activating PL1.
		pl1 = catalog.save_price_list(
			self.outlet_a.name,
			{
				"price_list_name": "Harga Weekend",
				"is_active": 1,
				"activate": 1,
				"items": [
					{"item_type": "Product", "product": self.prod_a1.name, "price": 15000},
					{"item_type": "Product", "product": self.prod_a_free.name, "price": 0},
					{"item_type": "Package", "package": self.pkg_a.name, "price": 30000},
				],
			},
		)
		pl2 = catalog.save_price_list(
			self.outlet_a.name,
			{
				"price_list_name": "Harga Event",
				"is_active": 1,
				"items": [{"item_type": "Product", "product": self.prod_a1.name, "price": 18000}],
			},
		)

		# list_products & list_packages expose overridden active_price (0.0 preserved), fallback to direct price, None for 0.
		prods_active = {p["name"]: p for p in catalog.list_products(self.outlet_a.name)}
		pkgs_active = {p["name"]: p for p in catalog.list_packages(self.outlet_a.name)}
		self.assertEqual(prods_active[self.prod_a1.name]["active_price"], 15000.0)
		self.assertEqual(prods_active[self.prod_a_free.name]["active_price"], 0.0)
		self.assertEqual(prods_active[self.prod_a2.name]["active_price"], 10000.0)
		self.assertIsNone(prods_active[no_price_prod["name"]]["active_price"])
		self.assertEqual(pkgs_active[self.pkg_a.name]["active_price"], 30000.0)
		self.assertIsNone(pkgs_active[no_price_pkg["name"]]["active_price"])

		# list_price_lists exposes reference_price_list = active_price_list while active.
		listed_active = catalog.list_price_lists(self.outlet_a.name)
		self.assertEqual(
			listed_active["reference_price_list"],
			{"name": pl1["name"], "price_list_name": "Harga Weekend"},
		)

		# Cashier A sees overridden prices + direct-priced prod_a2; 0-priced unpriced items stay hidden.
		frappe.set_user(self.cashier_a.name)
		cat_pl1 = cashier.get_catalog(self.outlet_a.name)
		self.assertEqual(
			cat_pl1["active_price_list"],
			{"name": pl1["name"], "price_list_name": "Harga Weekend"},
		)
		prods_pl1 = {p["name"]: p for p in cat_pl1["products"]}
		pkgs_pl1 = {p["name"]: p for p in cat_pl1["packages"]}
		self.assertEqual(set(prods_pl1.keys()), {self.prod_a1.name, self.prod_a2.name, self.prod_a_free.name})
		self.assertEqual(set(pkgs_pl1.keys()), {self.pkg_a.name})
		self.assertEqual(float(prods_pl1[self.prod_a1.name]["price"]), 15000.0)
		self.assertEqual(float(prods_pl1[self.prod_a_free.name]["price"]), 0.0)
		self.assertEqual(float(prods_pl1[self.prod_a2.name]["price"]), 10000.0)
		self.assertEqual(float(pkgs_pl1[self.pkg_a.name]["base_price"]), 30000.0)

		# Checkout rejects unpriced (0-price) product & package.
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": [{"product": no_price_prod["name"], "qty": 1}], "payment_method": self.pm_a.name},
			)
		with self.assertRaises(frappe.ValidationError):
			cashier.preview_checkout(
				self.outlet_a.name,
				{"items": [{"package": no_price_pkg["name"], "qty": 1}], "payment_method": self.pm_a.name},
			)

		# Preview & submit_order succeed for priced items (15000 + 0 + (30000 + 2000) = 47000).
		checkout_payload = {
			"items": [
				{"product": self.prod_a1.name, "qty": 1},
				{"product": self.prod_a_free.name, "qty": 1},
				{
					"package": self.pkg_a.name,
					"qty": 1,
					"selected_options": [
						{"group_title": "Pilih Minuman", "product": self.prod_a_free.name}
					],
				},
			],
			"payment_method": self.pm_a.name,
			"tender_amount": 50000,
			"client_request_id": "req-pl-override-1",
		}
		preview = cashier.preview_checkout(self.outlet_a.name, checkout_payload)
		self.assertEqual(float(preview["subtotal"]), 47000.0)

		submitted = cashier.submit_order(self.outlet_a.name, checkout_payload)
		order = submitted["order"]
		self.assertEqual(float(order["grand_total"]), 47000.0)
		line_prices = {
			(row["product"] or row["package"]): float(row["unit_price"])
			for row in order["items"]
		}
		self.assertEqual(line_prices[self.prod_a1.name], 15000.0)
		self.assertEqual(line_prices[self.prod_a_free.name], 0.0)
		self.assertEqual(line_prices[self.pkg_a.name], 32000.0)

		# Outlet B uses its own direct product price independently of Outlet A's price list.
		frappe.set_user(self.manager_b.name)
		cat_b = cashier.get_catalog(self.outlet_b.name)
		self.assertIsNone(cat_b["active_price_list"])
		self.assertEqual([p["name"] for p in cat_b["products"]], [self.prod_b1.name])
		self.assertEqual(float(cat_b["products"][0]["price"]), 14000.0)

		# Switching to PL2 immediately updates prod_a1 to 18000 while other items fall back to direct prices.
		frappe.set_user(self.manager_a.name)
		catalog.set_active_price_list(self.outlet_a.name, pl2["name"])
		frappe.set_user(self.cashier_a.name)
		cat_pl2 = cashier.get_catalog(self.outlet_a.name)
		self.assertEqual(cat_pl2["active_price_list"]["price_list_name"], "Harga Event")
		pl2_map = {p["name"]: p for p in cat_pl2["products"]}
		self.assertEqual(float(pl2_map[self.prod_a1.name]["price"]), 18000.0)
		self.assertEqual(float(pl2_map[self.prod_a2.name]["price"]), 10000.0)
		self.assertEqual(float(pl2_map[self.prod_a_free.name]["price"]), 5000.0)

		# Clearing active price list makes reference_price_list fall back to most recently modified PL.
		frappe.set_user(self.manager_a.name)
		catalog.set_active_price_list(self.outlet_a.name, "")
		listed_none_active = catalog.list_price_lists(self.outlet_a.name)
		self.assertIsNone(listed_none_active["active_price_list"])
		self.assertIsNotNone(listed_none_active["reference_price_list"])
		self.assertIn(listed_none_active["reference_price_list"]["name"], {pl1["name"], pl2["name"]})

		# Stale DB pointer safely ignores missing price list and falls back to product direct price.
		frappe.set_user("Administrator")
		frappe.db.set_value("POS 2 Outlet", self.outlet_a.name, "active_price_list", "NON-EXISTENT-PL")
		frappe.set_user(self.cashier_a.name)
		cat_stale = cashier.get_catalog(self.outlet_a.name)
		self.assertIsNone(cat_stale["active_price_list"])
		stale_map = {p["name"]: p for p in cat_stale["products"]}
		self.assertEqual(float(stale_map[self.prod_a1.name]["price"]), 12000.0)

	def test_delete_product_and_package_cleans_orphan_price_list_items(self):
		frappe.set_user(self.manager_a.name)
		unused_prod = _make_product(self.outlet_a.name, "Item Sementara", 9000)
		unused_pkg = _make_package(
			self.outlet_a.name,
			"Paket Sementara",
			20000,
			self.prod_a1.name,
			self.prod_a_free.name,
		)
		pl = catalog.save_price_list(
			self.outlet_a.name,
			{
				"price_list_name": "PL Cleanup",
				"is_active": 1,
				"items": [
					{"item_type": "Product", "product": unused_prod.name, "price": 11000},
					{"item_type": "Package", "package": unused_pkg.name, "price": 22000},
				],
			},
		)

		res_prod = catalog.delete_product(self.outlet_a.name, unused_prod.name)
		res_pkg = catalog.delete_package(self.outlet_a.name, unused_pkg.name)
		self.assertEqual(res_prod["action"], "deleted")
		self.assertEqual(res_pkg["action"], "deleted")
		detail = catalog.get_price_list(self.outlet_a.name, pl["name"])
		self.assertEqual(detail["items"], [])

	def test_reset_training_outlet_clears_price_lists(self):
		frappe.set_user(self.admin.name)
		trn_prod = _make_product(self.training.name, "Roti Training", 10000)
		pl = catalog.save_price_list(
			self.training.name,
			{
				"price_list_name": "PL Training",
				"is_active": 1,
				"activate": 1,
				"items": [{"item_type": "Product", "product": trn_prod.name, "price": 12000}],
			},
		)
		self.assertEqual(
			frappe.db.get_value("POS 2 Outlet", self.training.name, "active_price_list"),
			pl["name"],
		)
		admin.reset_training_data(self.training.name, confirm_outlet_code=self.training.name, reset_catalog=1)
		self.assertFalse(frappe.db.get_value("POS 2 Outlet", self.training.name, "active_price_list"))
		self.assertEqual(frappe.db.count("POS 2 Price List", {"outlet": self.training.name}), 0)
