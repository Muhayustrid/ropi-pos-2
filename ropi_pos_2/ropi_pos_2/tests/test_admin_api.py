import inspect
import io
import json
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import cint, now, today

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import PNG_BYTES, _disk_path
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.ropi_pos_2.tests.test_transaction_doctypes import make_order, make_shift

HQ_KEYS = frozenset(
	{
		"hq_bridge_mode",
		"hq_base_url",
		"hq_customer_name",
		"hq_auto_submit_so",
		"hq_item_groups",
		"hq_price_list",
		"has_hq_api_key",
		"has_hq_api_secret",
		"hq_api_key",
		"hq_api_secret",
	}
)
BUNDLED_CATEGORY_ICONS = frozenset({"bakery_dining", "restaurant", "shopping_bag", "card_giftcard"})
BUNDLED_PAYMENT_ICONS = frozenset({"payments", "qr_code_2", "account_balance"})


class TestAdminApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet(
			"ADM-A",
			"Admin Outlet A",
			hq_bridge_mode="Remote REST API",
			hq_base_url="https://hq-a.example.com",
			hq_customer_name="Franchise A",
			hq_api_key="key-secret-a",
			hq_api_secret="pwd-secret-a",
			hq_auto_submit_so=1,
		)
		self.outlet_b = make_outlet("ADM-B", "Admin Outlet B")
		self.outlet_c = make_outlet("ADM-C", "Admin Outlet C")
		self.training_outlet = make_outlet("ADM-TRN", "Outlet Latihan", is_training=1)

		self.cashier_a = make_user("pos2-adm-cashier-a@example.com")
		self.cashier_ab = make_user("pos2-adm-cashier-ab@example.com")
		self.manager_a = make_user("pos2-adm-manager-a@example.com")
		self.scoped_admin_ab = make_user("pos2-adm-sadmin-ab@example.com")
		self.global_admin = make_user("pos2-adm-gadmin@example.com")
		self.sys_mgr = make_user("pos2-adm-sysmgr@example.com", roles=["System Manager"])
		self.dual_role_a = make_user("pos2-adm-dual-a@example.com", roles=["Desk User"])
		self.pure_web_a = make_user("pos2-adm-web-a@example.com")
		self.external_user = make_user("pos2-adm-external@example.com")

		make_user_access(self.cashier_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.cashier_ab.name, ROLE_CASHIER, [self.outlet_a.name, self.outlet_b.name])
		make_user_access(self.manager_a.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(
			self.scoped_admin_ab.name,
			ROLE_ADMIN,
			[self.outlet_a.name, self.outlet_b.name],
			all_outlets=0,
		)
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.dual_role_a.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.pure_web_a.name, ROLE_CASHIER, [self.outlet_a.name])

		self._created_file_paths: list[Path] = []

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.local.form_dict.pop("password", None)
		frappe.local.form_dict.pop("new_password", None)
		frappe.db.rollback()
		frappe.clear_document_cache("POS 2 Settings", "POS 2 Settings")
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()

	def _track(self, file_url: str | None) -> None:
		if file_url:
			self._created_file_paths.append(_disk_path(file_url))

	def _insert_session_row(self, user: str, sid: str) -> None:
		# Insert directly instead of Session(...) so the test transaction is never committed.
		frappe.db.sql(
			"INSERT INTO `tabSessions` (`user`, `sid`, `sessiondata`, `ipaddress`, `lastupdate`, `status`)"
			" VALUES (%s, %s, %s, %s, %s, %s)",
			(user, sid, "{}", "127.0.0.1", now(), "Active"),
		)

	def _upload_outlet_image(self, outlet: str, name: str = "sample.png", data: bytes = PNG_BYTES) -> str:
		from ropi_pos_2.api.common import save_private_outlet_file

		saved = save_private_outlet_file(outlet, name, data, purpose="image")
		self._track(saved["file_url"])
		return saved["file_url"]

	def test_whitelist_hardening_all_endpoints(self):
		from ropi_pos_2.api import admin

		expected = {
			admin.list_outlets: ({"GET", "POST", "QUERY"}, list),
			admin.get_outlet: ({"GET", "POST", "QUERY"}, dict),
			admin.create_outlet: ({"POST"}, dict),
			admin.update_outlet: ({"POST"}, dict),
			admin.archive_outlet: ({"POST"}, dict),
			admin.list_frc_customers: ({"GET", "POST", "QUERY"}, dict),
			admin.set_frc_outlet_access: ({"POST"}, dict),
			admin.duplicate_outlet_catalog: ({"POST"}, dict),
			admin.seed_training_data: ({"POST"}, dict),
			admin.reset_training_data: ({"POST"}, dict),
			admin.list_users: ({"GET", "POST", "QUERY"}, list),
			admin.create_user: ({"POST"}, dict),
			admin.update_user: ({"POST"}, dict),
			admin.reset_user_password: ({"POST"}, dict),
			admin.get_site_settings: ({"GET", "POST", "QUERY"}, dict),
			admin.update_site_settings: ({"POST"}, dict),
			admin.upload_site_logo: ({"POST"}, dict),
		}
		self.assertEqual(len(expected), 17)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertIs(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_outlets_role_projection_hq_masking_and_lifecycle(self):
		from ropi_pos_2.api import admin

		# Cashier cannot call admin outlet endpoints.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.list_outlets()
		with self.assertRaises(frappe.PermissionError):
			admin.get_outlet(self.outlet_a.name)

		# Manager cannot access any Admin outlet endpoints.
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.list_outlets()
		with self.assertRaises(frappe.PermissionError):
			admin.get_outlet(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"outlet_name": "Blocked"})
		with self.assertRaises(frappe.PermissionError):
			admin.create_outlet({"outlet_code": "ADM-X", "outlet_name": "X"})
		with self.assertRaises(frappe.PermissionError):
			admin.archive_outlet(self.outlet_a.name, 0)

		# Scoped Admin sees assigned outlets with masked HQ booleans (never plaintext secrets),
		# can update operational fields, and rejects malformed inputs/foreign logos.
		frappe.set_user(self.scoped_admin_ab.name)
		logo_a = self._upload_outlet_image(self.outlet_a.name, "logo-a.png")
		logo_b = self._upload_outlet_image(self.outlet_b.name, "logo-b.png")
		self.assertEqual(admin.get_outlet(self.outlet_a.name.lower())["name"], self.outlet_a.name)
		updated_sadmin = admin.update_outlet(
			self.outlet_a.name.lower(),
			json.dumps(
				{
					"outlet_name": "Outlet A Updated",
					"tax_pct": "10.5",
					"enable_tax": True,
					"rounding_step": 100,
					"logo": logo_a,
				}
			),
		)
		self.assertEqual(updated_sadmin["outlet_name"], "Outlet A Updated")
		self.assertEqual(updated_sadmin["tax_pct"], 10.5)
		self.assertEqual(updated_sadmin["enable_tax"], 1)
		self.assertEqual(updated_sadmin["rounding_step"], "100")
		self.assertEqual(updated_sadmin["logo"], logo_a)

		with self.assertRaises(frappe.ValidationError):
			admin.update_outlet(self.outlet_a.name, {"tax_pct": "10abc"})
		with self.assertRaises(frappe.ValidationError):
			admin.update_outlet(self.outlet_a.name, {"enable_tax": "maybe"})
		for bad_step in (100.5, [], {}, True, None, "abc", "100.5"):
			with self.assertRaises(frappe.ValidationError, msg=f"rounding_step={bad_step!r}"):
				admin.update_outlet(self.outlet_a.name, {"rounding_step": bad_step})
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"logo": logo_b})

		sadmin_list = admin.list_outlets()
		# Ordered by outlet_name asc: "Admin Outlet B" precedes "Outlet A Updated".
		self.assertEqual([r["name"] for r in sadmin_list], [self.outlet_b.name, self.outlet_a.name])
		row_a = next(r for r in sadmin_list if r["name"] == self.outlet_a.name)
		self.assertEqual(row_a["hq_bridge_mode"], "Remote REST API")
		self.assertTrue(row_a["has_hq_api_key"])
		self.assertTrue(row_a["has_hq_api_secret"])
		self.assertNotIn("hq_api_key", row_a)
		self.assertNotIn("hq_api_secret", row_a)

		# Outlet Admin cannot modify HQ settings, is_training, is_active, create, archive, or access outlet C.
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"hq_base_url": "https://hq-new.example.com"})
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"hq_api_key": "key-v2"})
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"clear_hq_credentials": 1})
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"is_training": 1})
		with self.assertRaises(frappe.PermissionError):
			admin.update_outlet(self.outlet_a.name, {"is_active": 0})
		with self.assertRaises(frappe.PermissionError):
			admin.create_outlet({"outlet_code": "ADM-NEW", "outlet_name": "New"})
		with self.assertRaises(frappe.PermissionError):
			admin.archive_outlet(self.outlet_a.name, 0)
		with self.assertRaises(frappe.PermissionError):
			admin.get_outlet(self.outlet_c.name)

		# Global Admin has full HQ credential rotation, outlet lifecycle control, and cross-outlet logo guard.
		frappe.set_user(self.global_admin.name)

		# Blank api key/secret preserves existing credentials.
		rotated = admin.update_outlet(
			self.outlet_a.name,
			{
				"hq_base_url": "https://hq-new.example.com",
				"hq_item_groups": " Produk Jadi FRC, Bahan Baku FRC ",
				"hq_price_list": " Standard Selling ",
				"hq_api_key": "   ",
				"hq_api_secret": "",
			},
		)
		self.assertEqual(rotated["hq_base_url"], "https://hq-new.example.com")
		self.assertEqual(rotated["hq_item_groups"], "Produk Jadi FRC, Bahan Baku FRC")
		self.assertEqual(rotated["hq_price_list"], "Standard Selling")
		self.assertTrue(rotated["has_hq_api_key"])
		self.assertTrue(rotated["has_hq_api_secret"])
		self.assertEqual(
			frappe.db.get_value("POS 2 Outlet", self.outlet_a.name, "hq_api_key"),
			"key-secret-a",
		)
		doc_a = frappe.get_doc("POS 2 Outlet", self.outlet_a.name)
		self.assertEqual(doc_a.get_password("hq_api_secret"), "pwd-secret-a")

		# Non-empty api key/secret rotates credentials cleanly.
		rotated2 = admin.update_outlet(
			self.outlet_a.name,
			{"hq_api_key": "key-v2", "hq_api_secret": "pwd-v2"},
		)
		self.assertTrue(rotated2["has_hq_api_key"])
		self.assertTrue(rotated2["has_hq_api_secret"])
		self.assertNotIn("hq_api_key", rotated2)
		self.assertNotIn("hq_api_secret", rotated2)
		doc_a.reload()
		self.assertEqual(doc_a.hq_api_key, "key-v2")
		self.assertEqual(doc_a.get_password("hq_api_secret"), "pwd-v2")

		# Clearing HQ credentials removes both key and encrypted password.
		cleared = admin.update_outlet(self.outlet_a.name, {"clear_hq_credentials": 1})
		self.assertFalse(cleared["has_hq_api_key"])
		self.assertFalse(cleared["has_hq_api_secret"])
		doc_a.reload()
		self.assertFalse(doc_a.hq_api_key)
		self.assertFalse(doc_a.get_password("hq_api_secret", raise_exception=False))

		with self.assertRaises(frappe.PermissionError):
			admin.create_outlet({"outlet_code": "adm-bad", "outlet_name": "Bad Logo", "logo": logo_b})

		created = admin.create_outlet(
			{
				"outlet_code": " adm-new ",
				"outlet_name": "Outlet Baru",
				"is_training": 1,
				"enable_queue_number": True,
				"hq_bridge_mode": "Same-Site",
				"hq_customer_name": "Franchise Baru",
			}
		)
		self.assertEqual(created["name"], "ADM-NEW")
		self.assertEqual(created["outlet_code"], "ADM-NEW")
		self.assertEqual(created["is_training"], 1)
		self.assertEqual(created["enable_queue_number"], 1)
		self.assertFalse(created["has_hq_api_key"])
		self.assertFalse(created["has_hq_api_secret"])

		archived = admin.archive_outlet("adm-new", 0)
		self.assertEqual(archived["is_active"], 0)
		active_only = [r["name"] for r in admin.list_outlets(include_inactive=0)]
		with_inactive = [r["name"] for r in admin.list_outlets(include_inactive=1)]
		self.assertNotIn("ADM-NEW", active_only)
		self.assertIn("ADM-NEW", with_inactive)

		# Global Admin can flip is_training and reactivate via archive_outlet.
		reactivated = admin.archive_outlet("ADM-NEW", 1)
		self.assertEqual(reactivated["is_active"], 1)
		toggled = admin.update_outlet("ADM-NEW", {"is_training": 0})
		self.assertEqual(toggled["is_training"], 0)

	def test_duplicate_outlet_catalog_scope_remapping_cloning_and_idempotency(self):
		from ropi_pos_2.api import admin

		frappe.set_user("Administrator")
		unit_a = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_a.name, "unit_name": "pcs", "sort_order": 1}
		).insert(ignore_permissions=True)
		cat_a = frappe.get_doc(
			{
				"doctype": "POS 2 Category",
				"outlet": self.outlet_a.name,
				"category_name": "Roti",
				"color": "#0070cc",
				"icon": "bakery_dining",
				"sort_order": 10,
			}
		).insert(ignore_permissions=True)
		prod_img = self._upload_outlet_image(self.outlet_a.name, "prod-a.png")
		prod_a1 = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti Kopi",
				"sku": "RK-01",
				"category": cat_a.name,
				"unit": unit_a.name,
				"price": 15000,
				"hpp": 7000,
				"track_stock": 1,
				"current_stock": 42,
				"image": prod_img,
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value("POS 2 Product", prod_a1.name, "current_stock", 42)
		frappe.db.set_value(
			"File",
			{"file_url": prod_img, "is_private": 1},
			{"attached_to_doctype": "POS 2 Product", "attached_to_name": prod_a1.name},
		)
		prod_a2 = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Kopi Susu",
				"sku": "KS-01",
				"category": cat_a.name,
				"unit": unit_a.name,
				"price": 18000,
				"hpp": 8000,
				"show_in_pos": 0,
			}
		).insert(ignore_permissions=True)
		pkg_img = self._upload_outlet_image(self.outlet_a.name, "pkg-a.png")
		pkg_a = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Pagi",
				"category": cat_a.name,
				"base_price": 30000,
				"image": pkg_img,
				"items": [{"product": prod_a1.name, "qty": 1}],
				"groups": [{"group_title": "Pilih Minum", "min_select": 1, "max_select": 1}],
				"options": [{"group_title": "Pilih Minum", "product": prod_a2.name, "extra_price": 2000}],
			}
		).insert(ignore_permissions=True)
		frappe.db.set_value(
			"File",
			{"file_url": pkg_img, "is_private": 1},
			{"attached_to_doctype": "POS 2 Package", "attached_to_name": pkg_a.name},
		)

		# Target B already has an active default payment method.
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_b.name,
				"method_name": "Existing Cash",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		# Source has a default payment method plus a second method.
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "Tunai",
				"payment_category": "Tunai",
				"is_default": 1,
				"icon": "payments",
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "QRIS",
				"payment_category": "QRIS",
				"is_default": 0,
				"icon": "qr_code_2",
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{"doctype": "POS 2 Expense Category", "outlet": self.outlet_a.name, "category_name": "Listrik"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_a.name, "supplier_name": "Pemasok Utama"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": self.outlet_a.name,
				"promo_name": "Diskon Roti",
				"discount_type": "Percentage",
				"discount_value": 10,
				"scope": "Product",
				"target_product": prod_a1.name,
			}
		).insert(ignore_permissions=True)
		# Also add records that MUST NOT be copied.
		frappe.get_doc(
			{"doctype": "POS 2 Customer", "outlet": self.outlet_a.name, "customer_name": "Budi"}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Coupon",
				"outlet": self.outlet_a.name,
				"coupon_code": "HEMAT5",
				"discount_type": "Amount",
				"discount_value": 5000,
			}
		).insert(ignore_permissions=True)
		make_shift(self.outlet_a.name, self.cashier_a.name)
		make_order(self.outlet_a.name, self.cashier_a.name)

		# Manager cannot duplicate; scoped Admin cannot copy to/from foreign outlet C.
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_b.name)

		frappe.set_user(self.scoped_admin_ab.name)
		with self.assertRaises(frappe.PermissionError):
			admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_c.name)
		with self.assertRaises(frappe.PermissionError):
			admin.duplicate_outlet_catalog(self.outlet_c.name, self.outlet_a.name)
		with self.assertRaises(frappe.ValidationError):
			admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_a.name)
		with self.assertRaises(frappe.ValidationError):
			admin.duplicate_outlet_catalog(self.outlet_a.name.lower(), self.outlet_a.name)

		# Mid-duplication failure rolls back DB records and deletes cloned private files.
		private_dir = Path(frappe.get_site_path("private", "files"))
		files_before = set(private_dir.iterdir())
		with patch("ropi_pos_2.api.admin._copy_packages", side_effect=RuntimeError("boom")):
			with self.assertRaises(RuntimeError):
				admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_b.name)
		self.assertEqual(frappe.db.count("POS 2 Unit", {"outlet": self.outlet_b.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Category", {"outlet": self.outlet_b.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Product", {"outlet": self.outlet_b.name}), 0)
		self.assertEqual(set(private_dir.iterdir()), files_before)

		# Execute duplication between own outlets A -> B including suppliers and promos.
		result = admin.duplicate_outlet_catalog(
			self.outlet_a.name,
			self.outlet_b.name,
			include_suppliers=1,
			include_promos=1,
		)
		self.assertEqual(result["copied"]["units"], 1)
		self.assertEqual(result["copied"]["categories"], 1)
		self.assertEqual(result["copied"]["products"], 2)
		self.assertEqual(result["copied"]["packages"], 1)
		self.assertEqual(result["copied"]["payment_methods"], 2)
		self.assertEqual(result["copied"]["expense_categories"], 1)
		self.assertEqual(result["copied"]["suppliers"], 1)
		self.assertEqual(result["copied"]["promos"], 1)
		self.assertEqual(result["files_cloned"], 2)

		# Verify current_stock forced to 0 and private image cloned to independent file URL.
		dst_prod1 = frappe.get_doc(
			"POS 2 Product",
			{"outlet": self.outlet_b.name, "product_name": "Roti Kopi"},
		)
		self._track(dst_prod1.image)
		self.assertEqual(dst_prod1.current_stock, 0)
		self.assertNotEqual(dst_prod1.image, prod_img)
		self.assertEqual(_disk_path(dst_prod1.image).read_bytes(), PNG_BYTES)

		dst_prod2 = frappe.get_doc(
			"POS 2 Product",
			{"outlet": self.outlet_b.name, "product_name": "Kopi Susu"},
		)
		self.assertEqual(cint(dst_prod1.show_in_pos), 1)
		self.assertEqual(cint(dst_prod2.show_in_pos), 0)
		dst_cat = frappe.get_doc(
			"POS 2 Category",
			{"outlet": self.outlet_b.name, "category_name": "Roti"},
		)
		dst_pkg = frappe.get_doc(
			"POS 2 Package",
			{"outlet": self.outlet_b.name, "package_name": "Paket Pagi"},
		)
		self._track(dst_pkg.image)
		self.assertEqual(dst_pkg.category, dst_cat.name)
		self.assertEqual(dst_pkg.items[0].product, dst_prod1.name)
		self.assertEqual(dst_pkg.options[0].product, dst_prod2.name)
		self.assertNotEqual(dst_pkg.image, pkg_img)
		self.assertEqual(_disk_path(dst_pkg.image).read_bytes(), PNG_BYTES)

		# Existing default payment method in target B stays the sole active default.
		defaults_b = frappe.get_all(
			"POS 2 Payment Method",
			filters={"outlet": self.outlet_b.name, "is_active": 1, "is_default": 1},
			pluck="method_name",
		)
		self.assertEqual(defaults_b, ["Existing Cash"])

		# Promo target remapped to target B product.
		dst_promo = frappe.get_doc("POS 2 Promo", {"outlet": self.outlet_b.name, "promo_name": "Diskon Roti"})
		self.assertEqual(dst_promo.target_product, dst_prod1.name)

		# Never copied transactions, customers, or coupons.
		self.assertEqual(frappe.db.count("POS 2 Customer", {"outlet": self.outlet_b.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Coupon", {"outlet": self.outlet_b.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Shift", {"outlet": self.outlet_b.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Order", {"outlet": self.outlet_b.name}), 0)

		# Idempotent re-run skips all existing rows and clones zero files.
		rerun = admin.duplicate_outlet_catalog(
			self.outlet_a.name,
			self.outlet_b.name,
			include_suppliers=1,
			include_promos=1,
		)
		self.assertEqual(rerun["files_cloned"], 0)
		self.assertEqual(sum(rerun["copied"].values()), 0)
		self.assertEqual(rerun["skipped"]["products"], 2)
		self.assertEqual(rerun["skipped"]["packages"], 1)

		# SKU collision skips even with different product name.
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_b.name,
				"product_name": "Produk Beda Nama",
				"sku": "RK-SKU-COLLIDE",
				"price": 10000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Produk Sumber Collide",
				"sku": "RK-SKU-COLLIDE",
				"price": 10000,
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.scoped_admin_ab.name)
		collide_res = admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_b.name)
		self.assertEqual(collide_res["copied"]["products"], 0)
		self.assertEqual(collide_res["skipped"]["products"], 3)

		# Mixed-case SKU and payment method collisions skip existing rows cleanly.
		frappe.set_user("Administrator")
		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_b.name,
				"product_name": "Produk Lowercase SKU",
				"sku": "abc-1",
				"price": 10000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Produk Uppercase SKU",
				"sku": "ABC-1",
				"price": 10000,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_b.name,
				"method_name": "gopay",
				"payment_category": "E-Wallet",
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "GOPAY",
				"payment_category": "E-Wallet",
			}
		).insert(ignore_permissions=True)
		frappe.set_user(self.scoped_admin_ab.name)
		case_res = admin.duplicate_outlet_catalog(self.outlet_a.name, self.outlet_b.name)
		self.assertEqual(case_res["copied"]["products"], 0)
		self.assertEqual(case_res["skipped"]["products"], 4)
		self.assertEqual(case_res["copied"]["payment_methods"], 0)
		self.assertEqual(case_res["skipped"]["payment_methods"], 3)

	def test_training_seed_and_reset_guards_and_cleanup(self):
		from ropi_pos_2.api import admin

		# Non-global actors cannot seed/reset even on a training outlet.
		for denied_user in (self.manager_a.name, self.scoped_admin_ab.name):
			frappe.set_user(denied_user)
			with self.assertRaises(frappe.PermissionError):
				admin.seed_training_data(self.training_outlet.name)
			with self.assertRaises(frappe.PermissionError):
				admin.reset_training_data(self.training_outlet.name, self.training_outlet.name)

		# Production outlet returns PermissionError (HTTP 403) even for Global Admin.
		frappe.set_user(self.global_admin.name)
		with self.assertRaises(frappe.PermissionError):
			admin.seed_training_data(self.outlet_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.reset_training_data(self.outlet_a.name, self.outlet_a.name)

		# Seed training outlet idempotently.
		seeded = admin.seed_training_data(self.training_outlet.name)
		self.assertEqual(seeded["created"]["units"], 4)
		self.assertEqual(seeded["created"]["categories"], 4)
		self.assertEqual(seeded["created"]["products"], 12)
		self.assertEqual(seeded["created"]["packages"], 2)
		self.assertEqual(seeded["created"]["payment_methods"], 3)
		self.assertEqual(seeded["created"]["suppliers"], 1)
		self.assertEqual(seeded["created"]["expense_categories"], 2)
		self.assertEqual(seeded["created"]["promos"], 1)
		self.assertEqual(seeded["created"]["coupons"], 1)

		cat_icons = set(
			frappe.get_all(
				"POS 2 Category", filters={"outlet": self.training_outlet.name}, pluck="icon"
			)
		)
		self.assertTrue(cat_icons.issubset(BUNDLED_CATEGORY_ICONS))
		pm_icons = set(
			frappe.get_all(
				"POS 2 Payment Method", filters={"outlet": self.training_outlet.name}, pluck="icon"
			)
		)
		self.assertTrue(pm_icons.issubset(BUNDLED_PAYMENT_ICONS))

		tracked_products = frappe.get_all(
			"POS 2 Product",
			filters={"outlet": self.training_outlet.name, "track_stock": 1},
			fields=["name", "current_stock"],
		)
		self.assertTrue(tracked_products)
		for row in tracked_products:
			self.assertEqual(row.current_stock, 50)

		seeded_again = admin.seed_training_data(self.training_outlet.name)
		self.assertEqual(sum(seeded_again["created"].values()), 0)
		self.assertEqual(seeded_again["skipped"]["products"], 12)

		# Wrong confirmation code is rejected.
		with self.assertRaises(frappe.ValidationError):
			admin.reset_training_data(self.training_outlet.name, "SALAH")

		# Create transactions including return order referencing parent order, shift, queue counter,
		# coupon usage, customer, and private files attached to outlet/product.
		frappe.set_user("Administrator")
		shift = make_shift(self.training_outlet.name, self.cashier_a.name)
		parent_order = make_order(self.training_outlet.name, self.cashier_a.name, shift=shift.name)
		make_order(
			self.training_outlet.name,
			self.cashier_a.name,
			shift=shift.name,
			status="Returned",
			is_return=1,
			return_against=parent_order.name,
			return_reason="Uji retur latihan",
		)
		frappe.get_doc(
			{
				"doctype": "POS 2 Queue Counter",
				"outlet": self.training_outlet.name,
				"queue_date": today(),
				"last_number": 9,
			}
		).insert(ignore_permissions=True)
		frappe.get_doc(
			{
				"doctype": "POS 2 Customer",
				"outlet": self.training_outlet.name,
				"customer_name": "Pelanggan Latihan",
			}
		).insert(ignore_permissions=True)
		coupon_name = frappe.db.get_value(
			"POS 2 Coupon", {"outlet": self.training_outlet.name, "coupon_code": "LATIHAN10"}, "name"
		)
		frappe.db.set_value("POS 2 Coupon", coupon_name, "used_count", 7)

		# Attach private files to product and outlet to verify cleanup on reset_catalog=1.
		sample_prod = tracked_products[0]["name"]
		from ropi_pos_2.api.common import save_private_outlet_file

		prod_file = save_private_outlet_file(
			self.training_outlet.name,
			"trn-prod.png",
			PNG_BYTES,
			purpose="image",
			attached_to_doctype="POS 2 Product",
			attached_to_name=sample_prod,
		)
		outlet_file = save_private_outlet_file(
			self.training_outlet.name,
			"trn-logo.png",
			PNG_BYTES,
			purpose="image",
		)
		self._track(prod_file["file_url"])
		self._track(outlet_file["file_url"])
		frappe.db.set_value("POS 2 Product", sample_prod, "image", prod_file["file_url"])
		frappe.db.set_value("POS 2 Outlet", self.training_outlet.name, "logo", outlet_file["file_url"])

		# First reset with reset_catalog=0 keeps catalog, resets transactions/counters/stock/used_count.
		# Lowercase outlet code and confirmation code must both canonicalize cleanly.
		frappe.set_user(self.global_admin.name)
		res_tx = admin.reset_training_data(
			self.training_outlet.name.lower(),
			self.training_outlet.name.lower(),
			reset_catalog=0,
		)
		self.assertEqual(res_tx["outlet"], self.training_outlet.name)
		self.assertFalse(res_tx["catalog_reset"])
		self.assertEqual(frappe.db.count("POS 2 Order", {"outlet": self.training_outlet.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Shift", {"outlet": self.training_outlet.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Queue Counter", {"outlet": self.training_outlet.name}), 0)
		self.assertEqual(cint(frappe.db.get_value("POS 2 Coupon", coupon_name, "used_count")), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Product", sample_prod, "current_stock"), 0)
		self.assertEqual(frappe.db.count("POS 2 Product", {"outlet": self.training_outlet.name}), 12)
		self.assertTrue(_disk_path(prod_file["file_url"]).exists())

		# Second reset with reset_catalog=1 deletes catalog, customers, and private Files, then reseeds.
		res_full = admin.reset_training_data(
			self.training_outlet.name,
			self.training_outlet.name,
			reset_catalog=1,
		)
		self.assertTrue(res_full["catalog_reset"])
		self.assertEqual(res_full["files_deleted"], 2)
		self.assertFalse(frappe.db.exists("File", prod_file["name"]))
		self.assertFalse(frappe.db.exists("File", outlet_file["name"]))
		# Frappe File.on_trash schedules disk removal on after_commit rather than unlinking mid-tx.
		queued_deletes = {
			cb.__self__.name
			for cb in frappe.db.after_commit._functions
			if getattr(cb, "__name__", None) == "_delete_file_on_disk"
		}
		self.assertTrue({prod_file["name"], outlet_file["name"]}.issubset(queued_deletes))
		self.assertFalse(frappe.db.get_value("POS 2 Outlet", self.training_outlet.name, "logo"))
		self.assertEqual(frappe.db.count("POS 2 Customer", {"outlet": self.training_outlet.name}), 0)
		self.assertEqual(frappe.db.count("POS 2 Product", {"outlet": self.training_outlet.name}), 12)
		self.assertEqual(frappe.db.count("POS 2 Package", {"outlet": self.training_outlet.name}), 2)
		self.assertEqual(frappe.db.count("POS 2 Payment Method", {"outlet": self.training_outlet.name}), 3)

	def test_users_crud_scope_email_collision_scrub_and_coexistence(self):
		from ropi_pos_2.api import admin

		# Cashier denied listing/creating users.
		frappe.set_user(self.cashier_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.list_users()
		with self.assertRaises(frappe.PermissionError):
			admin.create_user("x@example.com", "X", "password123", ROLE_CASHIER, [self.outlet_a.name])

		# Manager is also denied all Admin user endpoints.
		frappe.set_user(self.manager_a.name)
		with self.assertRaises(frappe.PermissionError):
			admin.list_users()
		with self.assertRaises(frappe.PermissionError):
			admin.create_user("mgr-blocked@example.com", "X", "StrongPass123!", ROLE_CASHIER, [self.outlet_a.name])
		with self.assertRaises(frappe.PermissionError):
			admin.update_user(self.cashier_a.name, full_name="Blocked")
		with self.assertRaises(frappe.PermissionError):
			admin.reset_user_password(self.cashier_a.name, "NewStrongPass123!")

		# Scoped Admin sees users inside managed outlets A/B (not global_admin).
		frappe.set_user(self.scoped_admin_ab.name)
		visible = {row["user"] for row in admin.list_users()}
		self.assertIn(self.scoped_admin_ab.name, visible)
		self.assertIn(self.manager_a.name, visible)
		self.assertIn(self.cashier_a.name, visible)
		self.assertIn(self.dual_role_a.name, visible)
		self.assertIn(self.pure_web_a.name, visible)
		self.assertIn(self.cashier_ab.name, visible)
		self.assertNotIn(self.global_admin.name, visible)

		with self.assertRaises(frappe.PermissionError):
			admin.list_users(outlet=self.training_outlet.name)

		# Scoped Admin creates Cashier with lowercase outlet code; password scrubbed from form_dict.
		frappe.local.form_dict["password"] = "StrongPass123!"
		created = admin.create_user(
			"  Kasir.Baru@Example.com ",
			"Kasir Baru",
			"StrongPass123!",
			ROLE_CASHIER,
			json.dumps([self.outlet_a.name.lower()]),
		)
		self.assertNotIn("password", frappe.local.form_dict)
		self.assertEqual(created["user"], "kasir.baru@example.com")
		self.assertEqual(created["role_level"], ROLE_CASHIER)
		self.assertEqual(created["outlets"], [self.outlet_a.name])
		self.assertEqual(frappe.db.get_value("User", created["user"], "user_type"), "Website User")

		# Password scrubbed even when validation fails (short or whitespace-only).
		for bad_password in ("short", "        "):
			frappe.local.form_dict["password"] = bad_password
			with self.assertRaises(frappe.ValidationError):
				admin.create_user(
					"fail@example.com",
					"Fail",
					bad_password,
					ROLE_CASHIER,
					[self.outlet_a.name],
				)
			self.assertNotIn("password", frappe.local.form_dict)

		# Scoped Admin blocked from creating Admin or assigning unmanaged outlet.
		for role, outlets in (
			(ROLE_ADMIN, [self.outlet_a.name]),
			(ROLE_CASHIER, [self.training_outlet.name]),
		):
			with self.assertRaises(frappe.PermissionError):
				admin.create_user(
					f"bad-{role.lower().replace(' ', '')}@example.com",
					"Bad Role",
					"StrongPass123!",
					role,
					outlets,
				)

		# Global email collision guard for non-global actor.
		with self.assertRaises(frappe.PermissionError) as ctx:
			admin.create_user(
				self.external_user.name,
				"Hijack",
				"StrongPass123!",
				ROLE_CASHIER,
				[self.outlet_a.name],
			)
		self.assertIn("Email sudah terdaftar", str(ctx.exception))

		# Scoped Admin cannot edit/reset self, Administrator, System Manager, or Global Admin.
		for blocked_user in (
			self.scoped_admin_ab.name,
			"Administrator",
			self.sys_mgr.name,
			self.global_admin.name,
		):
			with self.assertRaises(frappe.PermissionError):
				admin.update_user(blocked_user, full_name="Blocked")
			frappe.local.form_dict["new_password"] = "NewStrongPass123!"
			with self.assertRaises(frappe.PermissionError):
				admin.reset_user_password(blocked_user, "NewStrongPass123!")
			self.assertNotIn("new_password", frappe.local.form_dict)

		# Coexistence-safe deactivation: dual-role user keeps User.enabled = 1; pure Website User becomes 0.
		# Suppress delete_session's commit(chain=True) so IntegrationTestCase rolls back cleanly.
		with patch.object(frappe.db, "commit"):
			dual_sid = "test-dual-sid-hash-001"
			self._insert_session_row(self.dual_role_a.name, dual_sid)
			deact_dual = admin.update_user(self.dual_role_a.name, is_active=0)
			self.assertFalse(deact_dual["is_active"])
			self.assertTrue(deact_dual["enabled"])
			self.assertEqual(cint(frappe.db.get_value("User", self.dual_role_a.name, "enabled")), 1)
			self.assertFalse(frappe.db.exists("Sessions", {"sid": dual_sid}))

			deact_pure = admin.update_user(self.pure_web_a.name, is_active=0)
			self.assertFalse(deact_pure["is_active"])
			self.assertFalse(deact_pure["enabled"])
			self.assertEqual(cint(frappe.db.get_value("User", self.pure_web_a.name, "enabled")), 0)

			react_pure = admin.update_user(self.pure_web_a.name, is_active=1, full_name="Pure Reactivated")
			self.assertTrue(react_pure["is_active"])
			self.assertTrue(react_pure["enabled"])
			self.assertEqual(react_pure["full_name"], "Pure Reactivated")

			# Password reset rejects whitespace-only passwords and scrubs form_dict.
			frappe.local.form_dict["new_password"] = "        "
			with self.assertRaises(frappe.ValidationError):
				admin.reset_user_password(created["user"], "        ")
			self.assertNotIn("new_password", frappe.local.form_dict)

			# Invalid full_name must fail before mutating POS 2 User Access.
			with self.assertRaises(frappe.ValidationError):
				admin.update_user(created["user"], full_name="   ", is_active=0)
			self.assertEqual(
				cint(frappe.db.get_value("POS 2 User Access", created["user"], "is_active")),
				1,
			)

			# Password reset clears sessions and scrubs new_password from form_dict.
			cashier_sid = "test-cashier-sid-hash-001"
			self._insert_session_row(created["user"], cashier_sid)
			frappe.local.form_dict["new_password"] = "ResetPass999!"
			res_pw = admin.reset_user_password(created["user"], "ResetPass999!")
			self.assertTrue(res_pw["ok"])
			self.assertNotIn("new_password", frappe.local.form_dict)
			self.assertFalse(frappe.db.exists("Sessions", {"sid": cashier_sid}))

		# Global Admin collision checks on existing external/POS2 users.
		frappe.set_user(self.global_admin.name)
		with self.assertRaises(frappe.ValidationError):
			admin.create_user(
				self.external_user.name,
				"External",
				"StrongPass123!",
				ROLE_CASHIER,
				[self.outlet_a.name],
			)
		with self.assertRaises(frappe.DuplicateEntryError):
			admin.create_user(
				self.cashier_a.name,
				"Dup",
				"StrongPass123!",
				ROLE_CASHIER,
				[self.outlet_a.name],
			)

		# Non-System Manager Global Admin cannot deactivate self.
		with self.assertRaises(frappe.PermissionError):
			admin.update_user(self.global_admin.name, is_active=0)
		self.assertEqual(
			cint(frappe.db.get_value("POS 2 User Access", self.global_admin.name, "is_active")),
			1,
		)

		# Non-System Manager Global Admin cannot update or reset Administrator or System Manager.
		frappe.set_user("Administrator")
		make_user_access(self.sys_mgr.name, ROLE_CASHIER, [self.outlet_a.name], is_active=1)
		frappe.set_user(self.global_admin.name)
		listed_by_global = {row["user"]: row for row in admin.list_users()}
		self.assertTrue(listed_by_global[self.sys_mgr.name]["is_system_manager"])
		self.assertFalse(listed_by_global[self.cashier_a.name]["is_system_manager"])
		for protected_user in (
			"Administrator",
			"administrator",
			self.sys_mgr.name,
			self.sys_mgr.name.upper(),
		):
			with self.assertRaises(frappe.PermissionError, msg=f"update_user({protected_user})"):
				admin.update_user(protected_user, is_active=0)
			frappe.local.form_dict["new_password"] = "TakeoverPass123!"
			with self.assertRaises(frappe.PermissionError, msg=f"reset_user_password({protected_user})"):
				admin.reset_user_password(protected_user, "TakeoverPass123!")
			self.assertNotIn("new_password", frappe.local.form_dict)

	def test_site_settings_and_upload_site_logo_global_admin_only(self):
		from ropi_pos_2.api import admin

		for denied_user in (self.cashier_a.name, self.manager_a.name, self.scoped_admin_ab.name):
			frappe.set_user(denied_user)
			with self.assertRaises(frappe.PermissionError):
				admin.get_site_settings()
			with self.assertRaises(frappe.PermissionError):
				admin.update_site_settings({"app_name": "Nope"})
			with self.assertRaises(frappe.PermissionError):
				admin.upload_site_logo()

		frappe.set_user(self.global_admin.name)
		current = admin.get_site_settings()
		self.assertIn("app_name", current)
		self.assertIn("min_supported_apk_version_code", current)

		updated = admin.update_site_settings(
			json.dumps(
				{
					"app_name": "ROPI Bakery POS",
					"app_logo": "/files/logo.png",
					"default_receipt_footer": "Terima kasih!",
					"min_supported_apk_version_code": "5",
				}
			)
		)
		self.assertEqual(updated["app_name"], "ROPI Bakery POS")
		self.assertEqual(updated["app_logo"], "/files/logo.png")
		self.assertEqual(updated["default_receipt_footer"], "Terima kasih!")
		self.assertEqual(updated["min_supported_apk_version_code"], 5)

		for valid_logo in ("", "/assets/ropi_pos_2/logo.png", "https://cdn.example.com/logo.png"):
			res = admin.update_site_settings({"app_logo": valid_logo})
			self.assertEqual(res["app_logo"], valid_logo)

		for bad_payload in (
			{"app_name": "   "},
			{"app_logo": "javascript:alert(1)"},
			{"app_logo": "data:image/png;base64,abc"},
			{"app_logo": "/private/files/secret.png"},
			{"app_logo": "//evil.example/logo.png"},
			{"min_supported_apk_version_code": 0},
			{"min_supported_apk_version_code": -1},
			{"min_supported_apk_version_code": "abc"},
			{"min_supported_apk_version_code": True},
		):
			with self.assertRaises(frappe.ValidationError, msg=f"Should reject {bad_payload!r}"):
				admin.update_site_settings(bad_payload)

		# Upload public site logo via request.files["file"].
		fake_upload = MagicMock()
		fake_upload.filename = "brand.png"
		fake_upload.read = io.BytesIO(PNG_BYTES).read
		fake_req = MagicMock()
		fake_req.files = {"file": fake_upload}

		with patch.object(frappe, "request", fake_req):
			saved = admin.upload_site_logo()
		self._track(saved["file_url"])
		self.assertTrue(saved["file_url"].startswith("/files/"))
		self.assertEqual(cint(frappe.db.get_value("File", saved["name"], "is_private")), 0)
		self.assertEqual(
			frappe.db.get_single_value("POS 2 Settings", "app_logo"),
			saved["file_url"],
		)
		self.assertEqual(_disk_path(saved["file_url"]).read_bytes(), PNG_BYTES)
