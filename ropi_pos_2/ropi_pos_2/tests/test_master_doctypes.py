import frappe
from frappe.tests import IntegrationTestCase

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER


def make_outlet(code: str, name: str | None = None, *, seed_defaults: bool = False, **overrides):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Outlet",
			"outlet_code": code,
			"outlet_name": name or f"Outlet {code}",
			"is_active": 1,
			**overrides,
		}
	)
	doc.flags.skip_default_seed = not seed_defaults
	return doc.insert(ignore_permissions=True)


def make_user(email: str, roles: list[str] | None = None):
	if frappe.db.exists("User", email):
		return frappe.get_doc("User", email)
	doc = frappe.get_doc(
		{
			"doctype": "User",
			"email": email,
			"first_name": "POS2 Test",
			"send_welcome_email": 0,
			"user_type": "Website User",
			"roles": [{"role": role} for role in (roles or [])],
		}
	)
	return doc.insert(ignore_permissions=True)


class TestMasterDoctypes(IntegrationTestCase):
	def setUp(self):
		self.outlet_a = make_outlet("TST-A", "Test Outlet A")
		self.outlet_b = make_outlet("TST-B", "Test Outlet B")

	def tearDown(self):
		frappe.db.rollback()

	def test_validation_helpers(self):
		from ropi_pos_2.validation import (
			normalize_code,
			validate_pct,
			validate_same_outlet,
			validate_same_outlet_batch,
		)

		self.assertEqual(normalize_code("  jkt-01 "), "JKT-01")
		self.assertEqual(normalize_code(None), "")
		validate_pct(0, "Diskon")
		validate_pct(100, "Diskon")
		with self.assertRaises(frappe.ValidationError):
			validate_pct(-1, "Diskon")
		with self.assertRaises(frappe.ValidationError):
			validate_pct(101, "Diskon")
		with self.assertRaises(frappe.ValidationError):
			validate_same_outlet(self.outlet_a.name, "POS 2 Category", ["!=", "x"], "Kategori")
		with self.assertRaises(frappe.ValidationError):
			validate_same_outlet_batch(self.outlet_a.name, "POS 2 Product", [["!=", "x"]], "Produk")
		with self.assertRaises(frappe.ValidationError):
			validate_same_outlet_batch(self.outlet_a.name, "POS 2 Product", [123], "Produk")

	def test_outlet_code_uppercased_rounding_and_hq_bridge_validated(self):
		outlet = make_outlet("jkt-01", "Jakarta 01")
		self.assertEqual(outlet.outlet_code, "JKT-01")
		self.assertEqual(outlet.name, "JKT-01")

		with self.assertRaises(frappe.ValidationError):
			make_outlet("jkt-02", rounding_step="250")

		with self.assertRaises(frappe.ValidationError):
			make_outlet("jkt-03", tax_pct=120)

		with self.assertRaises(frappe.ValidationError):
			make_outlet("jkt-04", hq_bridge_mode="Remote REST API")

		with self.assertRaises(frappe.ValidationError):
			make_outlet(
				"jkt-05",
				hq_bridge_mode="Remote REST API",
				hq_base_url="https://hq.example.com",
			)

		with self.assertRaises(frappe.ValidationError):
			make_outlet("jkt-06", hq_bridge_mode="Same-Site")

		remote = make_outlet(
			"jkt-07",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq.example.com",
			hq_customer_name="Franchise JKT",
			hq_api_secret="super-secret",
		)
		self.assertEqual(remote.hq_bridge_mode, "Remote REST API")

		same_site = make_outlet(
			"jkt-08",
			hq_bridge_mode="Same-Site",
			hq_customer_name="Franchise JKT",
		)
		self.assertEqual(same_site.hq_bridge_mode, "Same-Site")

	def test_user_access_forbids_all_outlets_for_manager_and_syncs_roles(self):
		manager_user = make_user("pos2-mgr-test@example.com")
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 User Access",
					"user": manager_user.name,
					"role_level": ROLE_MANAGER,
					"all_outlets": 1,
				}
			).insert(ignore_permissions=True)

		cashier_user = make_user("pos2-csh-test@example.com", roles=["System Manager"])
		access = frappe.get_doc(
			{
				"doctype": "POS 2 User Access",
				"user": cashier_user.name,
				"role_level": ROLE_CASHIER,
				"all_outlets": 0,
				"outlets": [{"outlet": self.outlet_a.name}],
				"is_active": 1,
			}
		).insert(ignore_permissions=True)

		roles = {r.role for r in frappe.get_doc("User", cashier_user.name).roles}
		self.assertIn(ROLE_CASHIER, roles)
		self.assertIn("System Manager", roles)

		# Switch role level to Manager; old Cashier role is replaced.
		access.role_level = ROLE_MANAGER
		access.save(ignore_permissions=True)
		roles = {r.role for r in frappe.get_doc("User", cashier_user.name).roles}
		self.assertIn(ROLE_MANAGER, roles)
		self.assertNotIn(ROLE_CASHIER, roles)
		self.assertIn("System Manager", roles)

		# Deactivating revokes POS 2 roles without touching unrelated roles.
		access.is_active = 0
		access.save(ignore_permissions=True)
		roles = {r.role for r in frappe.get_doc("User", cashier_user.name).roles}
		self.assertNotIn(ROLE_MANAGER, roles)
		self.assertIn("System Manager", roles)

		# Reactivate then delete; delete also revokes POS 2 roles.
		access.is_active = 1
		access.role_level = ROLE_ADMIN
		access.all_outlets = 1
		access.save(ignore_permissions=True)
		self.assertIn(ROLE_ADMIN, {r.role for r in frappe.get_doc("User", cashier_user.name).roles})
		access.delete(ignore_permissions=True)
		roles = {r.role for r in frappe.get_doc("User", cashier_user.name).roles}
		self.assertNotIn(ROLE_ADMIN, roles)
		self.assertIn("System Manager", roles)

	def test_payment_method_categories_default_and_uniqueness(self):
		categories = ("Tunai", "Transfer", "E-Wallet", "QRIS", "Kartu")
		created = []
		for idx, category in enumerate(categories):
			pm = frappe.get_doc(
				{
					"doctype": "POS 2 Payment Method",
					"outlet": self.outlet_a.name,
					"method_name": f"Metode {category}",
					"payment_category": category,
					"is_default": 1 if idx in (0, 2) else 0,
				}
			).insert(ignore_permissions=True)
			created.append(pm)

		# Latest default wins so at most one method per outlet is default.
		defaults = frappe.get_all(
			"POS 2 Payment Method",
			filters={"outlet": self.outlet_a.name, "is_default": 1},
			pluck="name",
		)
		self.assertEqual(defaults, [created[2].name])

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Payment Method",
					"outlet": self.outlet_a.name,
					"method_name": "Metode Lainnya",
					"payment_category": "Lainnya",
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Payment Method",
					"outlet": self.outlet_a.name,
					"method_name": "Metode Tunai",
					"payment_category": "Tunai",
				}
			).insert(ignore_permissions=True)

		# Same name in another outlet succeeds.
		other = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_b.name,
				"method_name": "Metode Tunai",
				"payment_category": "Tunai",
			}
		).insert(ignore_permissions=True)
		self.assertEqual(other.outlet, self.outlet_b.name)

	def test_per_outlet_uniqueness_allows_same_name_across_outlets(self):
		specs = [
			("POS 2 Unit", {"unit_name": "pcs"}),
			("POS 2 Category", {"category_name": "Roti", "color": "#0070cc", "icon": "bakery_dining"}),
			("POS 2 Supplier", {"supplier_name": "HQ Roti", "is_hq_supplier": 1}),
			("POS 2 Expense Category", {"category_name": "Listrik"}),
			("POS 2 Product", {"product_name": "Roti Coklat", "sku": "RT-01", "price": 12000, "hpp": 6000}),
			(
				"POS 2 Coupon",
				{"coupon_code": "hemat10", "discount_type": "Percentage", "discount_value": 10},
			),
		]
		for doctype, fields in specs:
			doc_a = frappe.get_doc({"doctype": doctype, "outlet": self.outlet_a.name, **fields}).insert(
				ignore_permissions=True
			)
			doc_b = frappe.get_doc({"doctype": doctype, "outlet": self.outlet_b.name, **fields}).insert(
				ignore_permissions=True
			)
			self.assertNotEqual(doc_a.name, doc_b.name)
			if doctype == "POS 2 Coupon":
				self.assertEqual(doc_a.coupon_code, "HEMAT10")

			with self.assertRaises(frappe.ValidationError, msg=f"Duplicate allowed for {doctype}"):
				frappe.get_doc({"doctype": doctype, "outlet": self.outlet_a.name, **fields}).insert(
					ignore_permissions=True
				)

	def test_cross_outlet_links_rejected(self):
		unit_b = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_b.name, "unit_name": "box"}
		).insert(ignore_permissions=True)
		cat_b = frappe.get_doc(
			{"doctype": "POS 2 Category", "outlet": self.outlet_b.name, "category_name": "Minuman"}
		).insert(ignore_permissions=True)
		prod_b = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_b.name,
				"product_name": "Kopi B",
				"price": 15000,
			}
		).insert(ignore_permissions=True)
		prod_a = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti A",
				"price": 10000,
			}
		).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Product",
					"outlet": self.outlet_a.name,
					"product_name": "Bad Cat",
					"category": cat_b.name,
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Product",
					"outlet": self.outlet_a.name,
					"product_name": "Bad Unit",
					"unit": unit_b.name,
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Pkg Bad Cat",
					"category": cat_b.name,
					"base_price": 20000,
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Pkg Bad Item",
					"base_price": 20000,
					"items": [{"product": prod_b.name, "qty": 1}],
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Pkg Bad Option",
					"base_price": 20000,
					"items": [{"product": prod_a.name, "qty": 1}],
					"groups": [{"group_title": "Minuman", "min_select": 1, "max_select": 1}],
					"options": [{"group_title": "Minuman", "product": prod_b.name, "extra_price": 0}],
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Promo",
					"outlet": self.outlet_a.name,
					"promo_name": "Promo Bad Prod",
					"discount_type": "Percentage",
					"discount_value": 10,
					"scope": "Product",
					"target_product": prod_b.name,
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Promo",
					"outlet": self.outlet_a.name,
					"promo_name": "Promo Bad Cat",
					"discount_type": "Amount",
					"discount_value": 5000,
					"scope": "Category",
					"target_category": cat_b.name,
				}
			).insert(ignore_permissions=True)

	def test_package_group_option_validation(self):
		prod_a = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Teh A",
				"price": 8000,
			}
		).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Pkg Bad Group Ref",
					"base_price": 25000,
					"groups": [{"group_title": "Drink", "min_select": 1, "max_select": 1}],
					"options": [{"group_title": "Unknown", "product": prod_a.name, "extra_price": 0}],
				}
			).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Pkg Bad Range",
					"base_price": 25000,
					"groups": [{"group_title": "Drink", "min_select": 3, "max_select": 1}],
				}
			).insert(ignore_permissions=True)

	def test_unit_on_trash_blocked_when_used_by_product(self):
		unit = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_a.name, "unit_name": "loyang"}
		).insert(ignore_permissions=True)
		product = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Bolu",
				"unit": unit.name,
				"price": 50000,
			}
		).insert(ignore_permissions=True)

		with self.assertRaises(frappe.ValidationError):
			unit.delete(ignore_permissions=True)

		product.delete(ignore_permissions=True)
		unit.delete(ignore_permissions=True)
		self.assertFalse(frappe.db.exists("POS 2 Unit", unit.name))

	def test_settings_indexes_and_sensitive_field_metadata(self):
		settings = frappe.get_single("POS 2 Settings")
		self.assertEqual(settings.app_name, "ROPI POS 2")
		self.assertEqual(settings.min_supported_apk_version_code, 1)

		outlet_meta = frappe.get_meta("POS 2 Outlet")
		self.assertEqual(outlet_meta.get_field("hq_api_secret").fieldtype, "Password")

		product_meta = frappe.get_meta("POS 2 Product")
		self.assertEqual(product_meta.get_field("hpp").permlevel, 1)
		self.assertEqual(product_meta.get_field("current_stock").read_only, 1)

		prod_indexes = frappe.db.sql("SHOW INDEX FROM `tabPOS 2 Product`", as_dict=True)
		prod_index_cols = {}
		for row in prod_indexes:
			prod_index_cols.setdefault(row["Key_name"], []).append((row["Seq_in_index"], row["Column_name"]))
		self.assertTrue(
			any(
				[col for _, col in sorted(cols)] == ["outlet", "barcode"]
				for cols in prod_index_cols.values()
			),
			f"Missing (outlet, barcode) index on tabPOS 2 Product: {prod_index_cols}",
		)

		cust_indexes = frappe.db.sql("SHOW INDEX FROM `tabPOS 2 Customer`", as_dict=True)
		cust_index_cols = {}
		for row in cust_indexes:
			cust_index_cols.setdefault(row["Key_name"], []).append((row["Seq_in_index"], row["Column_name"]))
		self.assertTrue(
			any(
				[col for _, col in sorted(cols)] == ["outlet", "phone"]
				for cols in cust_index_cols.values()
			),
			f"Missing (outlet, phone) index on tabPOS 2 Customer: {cust_index_cols}",
		)

	def test_cashier_has_no_supplier_or_expense_category_perm(self):
		for doctype in ("POS 2 Supplier", "POS 2 Expense Category"):
			cashier_perms = [
				perm for perm in frappe.get_meta(doctype).permissions if perm.role == ROLE_CASHIER
			]
			self.assertEqual(
				cashier_perms,
				[],
				f"{ROLE_CASHIER} must not have permissions on {doctype}",
			)

	def test_outlet_field_is_immutable_on_existing_masters(self):
		category = frappe.get_doc(
			{
				"doctype": "POS 2 Category",
				"outlet": self.outlet_a.name,
				"category_name": "Pastry",
			}
		).insert(ignore_permissions=True)
		category.outlet = self.outlet_b.name
		with self.assertRaises(frappe.CannotChangeConstantError):
			category.save(ignore_permissions=True)

		product = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Croissant",
				"price": 18000,
			}
		).insert(ignore_permissions=True)
		product.outlet = self.outlet_b.name
		with self.assertRaises(frappe.CannotChangeConstantError):
			product.save(ignore_permissions=True)

	def test_outlet_permlevels_protect_training_and_hq_credentials(self):
		outlet_meta = frappe.get_meta("POS 2 Outlet")
		for fieldname in (
			"is_training",
			"hq_bridge_mode",
			"hq_base_url",
			"hq_customer_name",
			"hq_auto_submit_so",
		):
			self.assertEqual(
				outlet_meta.get_field(fieldname).permlevel,
				1,
				f"{fieldname} should be permlevel 1",
			)
		for fieldname in ("hq_api_key", "hq_api_secret"):
			self.assertEqual(
				outlet_meta.get_field(fieldname).permlevel,
				2,
				f"{fieldname} should be permlevel 2",
			)

		manager_elevated = [
			perm
			for perm in outlet_meta.permissions
			if perm.role == ROLE_MANAGER and perm.permlevel in (1, 2)
		]
		self.assertTrue(all(not perm.write for perm in manager_elevated))
		self.assertFalse(any(perm.permlevel == 2 for perm in manager_elevated))

	def test_db_unique_constraints_and_multiple_blank_skus(self):
		expected = [
			("POS 2 Unit", ["outlet", "unit_name"]),
			("POS 2 Category", ["outlet", "category_name"]),
			("POS 2 Payment Method", ["outlet", "method_name"]),
			("POS 2 Supplier", ["outlet", "supplier_name"]),
			("POS 2 Expense Category", ["outlet", "category_name"]),
			("POS 2 Coupon", ["outlet", "coupon_code"]),
			("POS 2 Product", ["outlet", "sku"]),
		]
		for doctype, expected_cols in expected:
			rows = frappe.db.sql(
				f"SHOW INDEX FROM `tab{doctype}` WHERE Non_unique = 0",
				as_dict=True,
			)
			indexes = {}
			for row in rows:
				indexes.setdefault(row["Key_name"], []).append(
					(row["Seq_in_index"], row["Column_name"])
				)
			self.assertTrue(
				any([col for _, col in sorted(cols)] == expected_cols for cols in indexes.values()),
				f"Missing unique index {expected_cols} on tab{doctype}: {indexes}",
			)

		# Multiple blank/whitespace SKUs normalize to NULL and coexist in the same outlet.
		p1 = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti Tanpa SKU 1",
				"sku": "",
				"price": 9000,
			}
		).insert(ignore_permissions=True)
		p2 = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti Tanpa SKU 2",
				"sku": "   ",
				"price": 9500,
			}
		).insert(ignore_permissions=True)
		self.assertIsNone(p1.sku)
		self.assertIsNone(p2.sku)

		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti SKU 1",
				"sku": "UNIQ-1",
				"price": 10000,
			}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Product",
					"outlet": self.outlet_a.name,
					"product_name": "Roti SKU 2",
					"sku": "UNIQ-1",
					"price": 11000,
				}
			).insert(ignore_permissions=True)
