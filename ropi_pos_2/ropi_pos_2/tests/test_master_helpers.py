import io
from pathlib import Path
from unittest.mock import patch

import frappe
import frappe.app
from frappe.sessions import clear_sessions
from frappe.tests import IntegrationTestCase
from frappe.utils.password import update_password
from PIL import Image
from pypdf import PdfWriter
from werkzeug.test import Client
from werkzeug.wrappers import Response

from ropi_pos_2.install import ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access

PNG_BYTES = (
	b"\x89PNG\r\n\x1a\n"
	b"\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
	b"\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0"
	b"\x00\x00\x00\x00IEND\xaeB`\x82"
)
def _make_jpeg_bytes() -> bytes:
	buf = io.BytesIO()
	Image.new("RGB", (1, 1), color=(255, 0, 0)).save(buf, format="JPEG")
	return buf.getvalue()


def _make_pdf_bytes() -> bytes:
	buf = io.BytesIO()
	writer = PdfWriter()
	writer.add_blank_page(width=72, height=72)
	writer.write(buf)
	return buf.getvalue()


JPG_BYTES = _make_jpeg_bytes()
WEBP_BYTES = b"RIFF\x18\x00\x00\x00WEBPVP8 \x0c\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00\x00"
PDF_BYTES = _make_pdf_bytes()


def make_product(outlet: str, name: str, **overrides):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Product",
			"outlet": outlet,
			"product_name": name,
			"price": 10000,
			**overrides,
		}
	).insert(ignore_permissions=True)


def make_category(outlet: str, name: str):
	return frappe.get_doc(
		{
			"doctype": "POS 2 Category",
			"outlet": outlet,
			"category_name": name,
		}
	).insert(ignore_permissions=True)


def activate_outlet_price_list(
	outlet: str,
	*,
	products: list | None = None,
	packages: list | None = None,
	price_list_name: str = "Harga Tes",
):
	active_name = frappe.db.get_value("POS 2 Outlet", outlet, "active_price_list")
	if active_name and frappe.db.exists("POS 2 Price List", active_name):
		pl = frappe.get_doc("POS 2 Price List", active_name)
	else:
		pl = frappe.get_doc(
			{
				"doctype": "POS 2 Price List",
				"outlet": outlet,
				"price_list_name": price_list_name,
				"is_active": 1,
				"items": [],
			}
		)
	existing = {
		(row.item_type, row.product or row.package): row for row in (pl.items or [])
	}
	for entry in products or []:
		prod_id, price = entry if isinstance(entry, tuple) else (entry.name, float(entry.price or 0))
		if ("Product", prod_id) in existing:
			existing[("Product", prod_id)].price = price
		else:
			pl.append("items", {"item_type": "Product", "product": prod_id, "price": price})
	for entry in packages or []:
		pkg_id, price = entry if isinstance(entry, tuple) else (entry.name, float(entry.base_price or 0))
		if ("Package", pkg_id) in existing:
			existing[("Package", pkg_id)].price = price
		else:
			pl.append("items", {"item_type": "Package", "package": pkg_id, "price": price})
	if pl.is_new():
		pl.insert(ignore_permissions=True)
	else:
		pl.save(ignore_permissions=True)
	frappe.db.set_value("POS 2 Outlet", outlet, "active_price_list", pl.name, update_modified=False)
	return pl


def _disk_path(file_url: str) -> Path:
	if file_url.startswith("/private/files/"):
		return Path(frappe.get_site_path("private", "files", file_url.removeprefix("/private/files/")))
	return Path(frappe.get_site_path("public", "files", file_url.removeprefix("/files/")))


class TestMasterHelpers(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")
		self.outlet_a = make_outlet("HLP-A", "Helper Outlet A")
		self.outlet_b = make_outlet("HLP-B", "Helper Outlet B")
		self._created_file_paths: list[Path] = []

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.db.rollback()
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()

	def _track(self, file_url: str | None) -> None:
		if file_url:
			self._created_file_paths.append(_disk_path(file_url))

	def test_input_coercion_helpers(self):
		from ropi_pos_2.api.common import (
			optional_str,
			parse_dict_arg,
			parse_list_arg,
			require_str,
		)

		self.assertEqual(require_str("  Roti  ", "Nama"), "Roti")
		for bad in (None, "", "   ", 123, ["a"], {"a": 1}):
			with self.assertRaises(frappe.ValidationError):
				require_str(bad, "Nama")

		self.assertIsNone(optional_str(None, "Catatan"))
		self.assertIsNone(optional_str("   ", "Catatan"))
		self.assertEqual(optional_str("  Enak  ", "Catatan"), "Enak")
		for bad in (123, ["a"], {"a": 1}):
			with self.assertRaises(frappe.ValidationError):
				optional_str(bad, "Catatan")

		self.assertEqual(parse_dict_arg({"a": 1}, "Payload"), {"a": 1})
		self.assertEqual(parse_dict_arg('{"a": 1}', "Payload"), {"a": 1})
		for bad in (None, "", "[1, 2]", "{bad", 42, [1, 2]):
			with self.assertRaises(frappe.ValidationError):
				parse_dict_arg(bad, "Payload")

		self.assertEqual(parse_list_arg([1, 2], "Items"), [1, 2])
		self.assertEqual(parse_list_arg("[1, 2]", "Items"), [1, 2])
		for bad in (None, "", '{"a": 1}', "[bad", 42, {"a": 1}):
			with self.assertRaises(frappe.ValidationError):
				parse_list_arg(bad, "Items")

	def test_upload_magic_byte_and_size_validation(self):
		from ropi_pos_2.api.common import (
			MAX_UPLOAD_BYTES,
			save_private_outlet_file,
			save_public_site_logo,
		)

		saved_png = save_private_outlet_file(self.outlet_a.name, "pic.png", PNG_BYTES)
		self._track(saved_png["file_url"])
		self.assertTrue(saved_png["file_url"].startswith("/private/files/"))
		self.assertTrue(saved_png["file_name"].endswith(".png"))
		self.assertTrue(_disk_path(saved_png["file_url"]).exists())

		saved_jpg = save_private_outlet_file(self.outlet_a.name, "pic.JPEG", JPG_BYTES)
		self._track(saved_jpg["file_url"])
		self.assertTrue(saved_jpg["file_name"].endswith(".jpg"))

		saved_webp = save_private_outlet_file(self.outlet_a.name, "pic.webp", WEBP_BYTES)
		self._track(saved_webp["file_url"])
		self.assertTrue(saved_webp["file_name"].endswith(".webp"))

		with self.assertRaises(frappe.ValidationError):
			save_private_outlet_file(self.outlet_a.name, "doc.pdf", PDF_BYTES, purpose="image")

		supplier_a = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_a.name, "supplier_name": "Supplier Media"}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			save_private_outlet_file(self.outlet_a.name, "proof.pdf", PDF_BYTES, purpose="proof")
		saved_pdf = save_private_outlet_file(
			self.outlet_a.name,
			"proof.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=supplier_a.name,
		)
		self._track(saved_pdf["file_url"])
		self.assertTrue(saved_pdf["file_name"].endswith(".pdf"))

		# Disallowed extensions and spoofed magic bytes.
		for filename, data in (
			("evil.svg", b"<svg></svg>"),
			("evil.html", b"<html></html>"),
			("evil.js", b"alert(1)"),
			("fake.png", b"<html>not a png</html>"),
			("fake.jpg", PNG_BYTES),
			("fake.webp", b"RIFF\x18\x00\x00\x00AVI "),
			("empty.png", b""),
			("noext", PNG_BYTES),
		):
			with self.assertRaises(frappe.ValidationError, msg=f"Should reject {filename}"):
				save_private_outlet_file(self.outlet_a.name, filename, data)

		# Over MAX_UPLOAD_BYTES.
		oversized = PNG_BYTES + b"\x00" * (MAX_UPLOAD_BYTES + 1 - len(PNG_BYTES))
		with self.assertRaises(frappe.ValidationError):
			save_private_outlet_file(self.outlet_a.name, "big.png", oversized)

		# Site logo rejects PDF and stores public image on POS 2 Settings.
		with self.assertRaises(frappe.ValidationError):
			save_public_site_logo("logo.pdf", PDF_BYTES)

		logo = save_public_site_logo("brand.png", PNG_BYTES)
		self._track(logo["file_url"])
		self.assertTrue(logo["file_url"].startswith("/files/"))
		logo_doc = frappe.get_doc("File", logo["name"])
		self.assertEqual(logo_doc.is_private, 0)
		self.assertEqual(logo_doc.attached_to_doctype, "POS 2 Settings")
		self.assertEqual(logo_doc.attached_to_name, "POS 2 Settings")

	def test_enforce_pos2_private_file_hook(self):
		product = make_product(self.outlet_a.name, "Roti Hook")
		pkg = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_a.name,
				"package_name": "Paket Hook",
				"base_price": 20000,
			}
		).insert(ignore_permissions=True)

		# Distinct bytes per file so public/private dedup does not mask hook behavior.
		for idx, (doctype, name) in enumerate(
			(
				("POS 2 Outlet", self.outlet_a.name),
				("POS 2 Product", product.name),
				("POS 2 Package", pkg.name),
			)
		):
			content = PNG_BYTES + f"hook-{idx}".encode()
			file_doc = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": f"public-attempt-{idx}.png",
					"is_private": 0,
					"attached_to_doctype": doctype,
					"attached_to_name": name,
					"content": content,
				}
			).insert(ignore_permissions=True)
			self._track(file_doc.file_url)
			self.assertEqual(file_doc.is_private, 1, f"{doctype} file must be forced private")
			self.assertEqual(file_doc.owner, "Administrator")
			self.assertTrue(
				file_doc.file_url.startswith("/private/files/"),
				f"{doctype} file_url must be private: {file_doc.file_url}",
			)
			public_candidate = Path(
				frappe.get_site_path("public", "files", file_doc.file_url.removeprefix("/private/files/"))
			)
			self.assertFalse(public_candidate.exists())

		# Direct upload by a non-Administrator still resets owner to Administrator and allows benign '..'.
		uploader = make_user("pos2-hook-uploader@example.com")
		frappe.set_user(uploader.name)
		benign_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "photo..v2.png",
				"is_private": 0,
				"attached_to_doctype": "POS 2 Product",
				"attached_to_name": product.name,
				"content": PNG_BYTES + b"benign-double-dot",
			}
		).insert(ignore_permissions=True)
		self._track(benign_doc.file_url)
		self.assertEqual(benign_doc.is_private, 1)
		self.assertEqual(benign_doc.owner, "Administrator")
		self.assertTrue(benign_doc.file_url.startswith("/private/files/"))
		self.assertIn("photo..v2", benign_doc.file_url)
		frappe.set_user("Administrator")

		# POS 2 Settings logo remains public for /login.
		shared_bytes = PNG_BYTES + b"settings-logo"
		settings_file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "settings-public-logo.png",
				"is_private": 0,
				"attached_to_doctype": "POS 2 Settings",
				"attached_to_name": "POS 2 Settings",
				"content": shared_bytes,
			}
		).insert(ignore_permissions=True)
		self._track(settings_file.file_url)
		self.assertEqual(settings_file.is_private, 0)
		self.assertTrue(settings_file.file_url.startswith("/files/"))

		# shared_public branch: identical bytes attached to POS 2 Product must keep public logo intact.
		shared_product_file = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "product-dup-logo.png",
				"is_private": 0,
				"attached_to_doctype": "POS 2 Product",
				"attached_to_name": product.name,
				"content": shared_bytes,
			}
		).insert(ignore_permissions=True)
		self._track(shared_product_file.file_url)
		self.assertEqual(shared_product_file.is_private, 1)
		self.assertEqual(shared_product_file.owner, "Administrator")
		self.assertTrue(shared_product_file.file_url.startswith("/private/files/"))
		self.assertEqual(_disk_path(shared_product_file.file_url).read_bytes(), shared_bytes)
		self.assertTrue(_disk_path(settings_file.file_url).exists())
		self.assertEqual(_disk_path(settings_file.file_url).read_bytes(), shared_bytes)

		# private_path.exists() branch: failed save_file leaves public_path intact; success preserves existing private file.
		from ropi_pos_2.api.common import enforce_pos2_private_file

		collision_name = "pos2-hook-collision.png"
		public_col_path = Path(frappe.get_site_path("public", "files", collision_name))
		private_col_path = Path(frappe.get_site_path("private", "files", collision_name))
		self._created_file_paths.extend([public_col_path, private_col_path])
		public_col_bytes = PNG_BYTES + b"public-collision-src"
		private_col_bytes = PNG_BYTES + b"existing-private-sentinel"
		public_col_path.write_bytes(public_col_bytes)
		private_col_path.write_bytes(private_col_bytes)

		col_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": collision_name,
				"file_url": f"/files/{collision_name}",
				"is_private": 0,
				"attached_to_doctype": "POS 2 Product",
				"attached_to_name": product.name,
			}
		)
		with patch.object(col_doc, "save_file", side_effect=RuntimeError("save failed")):
			with self.assertRaises(RuntimeError):
				enforce_pos2_private_file(col_doc)
		self.assertTrue(public_col_path.exists())
		self.assertEqual(public_col_path.read_bytes(), public_col_bytes)

		enforce_pos2_private_file(col_doc)
		self._track(col_doc.file_url)
		self.assertEqual(col_doc.is_private, 1)
		self.assertEqual(col_doc.owner, "Administrator")
		self.assertTrue(col_doc.file_url.startswith("/private/files/"))
		self.assertNotEqual(col_doc.file_url, f"/private/files/{collision_name}")
		self.assertFalse(public_col_path.exists())
		self.assertEqual(private_col_path.read_bytes(), private_col_bytes)
		self.assertEqual(_disk_path(col_doc.file_url).read_bytes(), public_col_bytes)

		# Path traversal and symlink checks reject unsafe public file URLs.
		for bad_url in ("/files/sub/escape.png", "/files/bad\\slash.png", "/files/nul\x00.png"):
			bad_doc = frappe.get_doc(
				{
					"doctype": "File",
					"file_name": "escape.png",
					"file_url": bad_url,
					"is_private": 0,
					"attached_to_doctype": "POS 2 Product",
					"attached_to_name": product.name,
				}
			)
			with self.assertRaises(frappe.ValidationError, msg=f"Should reject {bad_url!r}"):
				enforce_pos2_private_file(bad_doc)

		symlink_name = "pos2-hook-symlink.png"
		symlink_path = Path(frappe.get_site_path("public", "files", symlink_name))
		self._created_file_paths.append(symlink_path)
		symlink_path.symlink_to(private_col_path)
		sym_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": symlink_name,
				"file_url": f"/files/{symlink_name}",
				"is_private": 0,
				"attached_to_doctype": "POS 2 Product",
				"attached_to_name": product.name,
			}
		)
		with self.assertRaises(frappe.ValidationError):
			enforce_pos2_private_file(sym_doc)

	def test_validate_outlet_media_url_and_reattach(self):
		from ropi_pos_2.api.common import (
			reattach_outlet_file,
			save_private_outlet_file,
			save_public_site_logo,
			validate_outlet_media_url,
		)

		prod_a = make_product(self.outlet_a.name, "Roti Media A")
		prod_b = make_product(self.outlet_b.name, "Roti Media B")

		self.assertIsNone(validate_outlet_media_url(self.outlet_a.name, None))
		self.assertIsNone(validate_outlet_media_url(self.outlet_a.name, "   "))

		logo = save_public_site_logo("pub.png", PNG_BYTES + b"pub-check")
		self._track(logo["file_url"])
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_a.name, logo["file_url"])

		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_a.name, "/private/files/does-not-exist.png")

		saved_a = save_private_outlet_file(self.outlet_a.name, "a.png", PNG_BYTES + b"media-a")
		self._track(saved_a["file_url"])
		self.assertEqual(
			validate_outlet_media_url(self.outlet_a.name, saved_a["file_url"]),
			saved_a["file_url"],
		)
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_b.name, saved_a["file_url"])

		# Cross-outlet reattach rejected.
		with self.assertRaises(frappe.PermissionError):
			reattach_outlet_file(self.outlet_a.name, saved_a["file_url"], "POS 2 Product", prod_b.name)

		reattach_outlet_file(self.outlet_a.name, saved_a["file_url"], "POS 2 Product", prod_a.name)
		file_doc = frappe.get_doc("File", saved_a["name"])
		self.assertEqual(file_doc.attached_to_doctype, "POS 2 Product")
		self.assertEqual(file_doc.attached_to_name, prod_a.name)
		# Still valid for outlet A after reattach, still blocked for outlet B.
		self.assertEqual(
			validate_outlet_media_url(self.outlet_a.name, saved_a["file_url"]),
			saved_a["file_url"],
		)
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_b.name, saved_a["file_url"])

		# PDFs are rejected for image fields but accepted when purpose="proof" on manager-only doctypes.
		supplier_a = frappe.get_doc(
			{"doctype": "POS 2 Supplier", "outlet": self.outlet_a.name, "supplier_name": "Supplier Proof"}
		).insert(ignore_permissions=True)
		saved_pdf = save_private_outlet_file(
			self.outlet_a.name,
			"proof.pdf",
			PDF_BYTES,
			purpose="proof",
			attached_to_doctype="POS 2 Supplier",
			attached_to_name=supplier_a.name,
		)
		self._track(saved_pdf["file_url"])
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_a.name, saved_pdf["file_url"])
		self.assertEqual(
			validate_outlet_media_url(self.outlet_a.name, saved_pdf["file_url"], purpose="proof"),
			saved_pdf["file_url"],
		)
		with self.assertRaises(frappe.ValidationError):
			validate_outlet_media_url(self.outlet_a.name, saved_a["file_url"], purpose="unknown")

		txt_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "note-media-check.txt",
				"is_private": 1,
				"attached_to_doctype": "POS 2 Outlet",
				"attached_to_name": self.outlet_a.name,
				"content": b"plain-text",
			}
		).insert(ignore_permissions=True)
		self._track(txt_doc.file_url)
		with self.assertRaises(frappe.ValidationError):
			validate_outlet_media_url(self.outlet_a.name, txt_doc.file_url)
		with self.assertRaises(frappe.PermissionError):
			validate_outlet_media_url(self.outlet_a.name, txt_doc.file_url, purpose="proof")

		supplier_txt_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "note-proof-check.txt",
				"is_private": 1,
				"attached_to_doctype": "POS 2 Supplier",
				"attached_to_name": supplier_a.name,
				"content": b"plain-text-proof",
			}
		).insert(ignore_permissions=True)
		self._track(supplier_txt_doc.file_url)
		with self.assertRaises(frappe.ValidationError):
			validate_outlet_media_url(self.outlet_a.name, supplier_txt_doc.file_url, purpose="proof")

	def test_clone_private_file_for_outlet_creates_independent_file(self):
		from ropi_pos_2.api.common import clone_private_file_for_outlet, save_private_outlet_file

		prod_a = make_product(self.outlet_a.name, "Source A")
		prod_b = make_product(self.outlet_b.name, "Clone B")

		self.assertIsNone(
			clone_private_file_for_outlet(None, self.outlet_b.name, "POS 2 Product", prod_b.name)
		)
		self.assertIsNone(
			clone_private_file_for_outlet("  ", self.outlet_b.name, "POS 2 Product", prod_b.name)
		)

		src_bytes = PNG_BYTES + b"clone-bytes"
		src = save_private_outlet_file(
			self.outlet_a.name,
			"src.png",
			src_bytes,
			attached_to_doctype="POS 2 Product",
			attached_to_name=prod_a.name,
		)
		self._track(src["file_url"])

		cloned_url = clone_private_file_for_outlet(
			src["file_url"],
			self.outlet_b.name,
			"POS 2 Product",
			prod_b.name,
			source_outlet=self.outlet_a.name,
		)
		self._track(cloned_url)

		self.assertIsNotNone(cloned_url)
		self.assertNotEqual(cloned_url, src["file_url"])
		self.assertTrue(cloned_url.startswith("/private/files/"))
		self.assertEqual(_disk_path(cloned_url).read_bytes(), src_bytes)

		cloned_row = frappe.db.get_value(
			"File",
			{"file_url": cloned_url, "is_private": 1},
			["name", "owner", "attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertIsNotNone(cloned_row)
		self.assertNotEqual(cloned_row.name, src["name"])
		self.assertEqual(cloned_row.owner, "Administrator")
		self.assertEqual(cloned_row.attached_to_doctype, "POS 2 Product")
		self.assertEqual(cloned_row.attached_to_name, prod_b.name)

		# Binary payloads (JPEG, WebP, and cp1252-decodable high bytes) clone without corruption.
		cp1252_high_bytes = bytes(b for b in range(0x80, 0x100) if b not in {0x81, 0x8D, 0x8F, 0x90, 0x9D})
		for label, fname, payload in (
			("cp1252", "cp1252.png", PNG_BYTES + cp1252_high_bytes),
			("jpeg", "photo.jpg", JPG_BYTES),
			("webp", "photo.webp", WEBP_BYTES + cp1252_high_bytes),
		):
			bin_src = save_private_outlet_file(
				self.outlet_a.name,
				fname,
				payload,
				attached_to_doctype="POS 2 Product",
				attached_to_name=prod_a.name,
			)
			self._track(bin_src["file_url"])
			stored_src_bytes = _disk_path(bin_src["file_url"]).read_bytes()
			bin_clone_url = clone_private_file_for_outlet(
				bin_src["file_url"],
				self.outlet_b.name,
				"POS 2 Product",
				prod_b.name,
				source_outlet=self.outlet_a.name,
			)
			self._track(bin_clone_url)
			self.assertEqual(
				_disk_path(bin_clone_url).read_bytes(),
				stored_src_bytes,
				f"Binary clone mismatch for {label}",
			)
			if label != "jpeg":
				self.assertEqual(_disk_path(bin_clone_url).read_bytes(), payload)

		# Foreign source_outlet rejected.
		with self.assertRaises(frappe.PermissionError):
			clone_private_file_for_outlet(
				src["file_url"],
				self.outlet_b.name,
				"POS 2 Product",
				prod_b.name,
				source_outlet=self.outlet_b.name,
			)

		# Unauthorized caller rejected when source_outlet is omitted.
		mgr_b = make_user("pos2-clone-mgr-b@example.com")
		make_user_access(mgr_b.name, ROLE_MANAGER, [self.outlet_b.name])
		frappe.set_user(mgr_b.name)
		with self.assertRaises(frappe.PermissionError):
			clone_private_file_for_outlet(
				src["file_url"],
				self.outlet_b.name,
				"POS 2 Product",
				prod_b.name,
			)
		frappe.set_user("Administrator")

	def test_delete_or_archive_behavior(self):
		from ropi_pos_2.api.common import delete_or_archive

		unit_free = frappe.get_doc(
			{"doctype": "POS 2 Unit", "outlet": self.outlet_a.name, "unit_name": "free-unit"}
		).insert(ignore_permissions=True)
		res_del = delete_or_archive(
			"POS 2 Unit",
			unit_free.name,
			[
				("POS 2 NonExistent Future Table", {"unit": unit_free.name}),
				("POS 2 Product", {"unit": unit_free.name}),
			],
		)
		self.assertEqual(res_del, {"action": "deleted", "name": unit_free.name})
		self.assertFalse(frappe.db.exists("POS 2 Unit", unit_free.name))

		pm = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "Tunai Archive",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		# Reference via an existing matching row in the same outlet (simulating a referencing table).
		prod = make_product(self.outlet_a.name, "Ref Product")
		res_arch = delete_or_archive(
			"POS 2 Payment Method",
			pm.name,
			[
				("POS 2 Future Order Payment", {"payment_method": pm.name}),
				("POS 2 Product", {"name": prod.name}),
			],
			extra_archive_fields={"is_default": 0},
		)
		self.assertEqual(res_arch, {"action": "archived", "name": pm.name})
		reloaded = frappe.get_doc("POS 2 Payment Method", pm.name)
		self.assertEqual(reloaded.is_active, 0)
		self.assertEqual(reloaded.is_default, 0)

	def test_controller_hardenings(self):
		from ropi_pos_2.ropi_pos_2.doctype.pos_2_package import pos_2_package

		cat_a = make_category(self.outlet_a.name, "Roti Manis")
		prod_a1 = make_product(self.outlet_a.name, "Roti A1")
		prod_a2 = make_product(self.outlet_a.name, "Roti A2")
		prod_b = make_product(self.outlet_b.name, "Roti B")

		# Promo clears unused target fields based on scope.
		promo = frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": self.outlet_a.name,
				"promo_name": "Promo Scope Clean",
				"discount_type": "Percentage",
				"discount_value": 10,
				"scope": "Order",
				"target_category": cat_a.name,
				"target_product": prod_a1.name,
			}
		).insert(ignore_permissions=True)
		self.assertIsNone(promo.target_category)
		self.assertIsNone(promo.target_product)

		promo.scope = "Category"
		promo.target_category = cat_a.name
		promo.target_product = prod_a1.name
		promo.save(ignore_permissions=True)
		self.assertEqual(promo.target_category, cat_a.name)
		self.assertIsNone(promo.target_product)

		promo.scope = "Product"
		promo.target_product = prod_a1.name
		promo.save(ignore_permissions=True)
		self.assertEqual(promo.target_product, prod_a1.name)
		self.assertIsNone(promo.target_category)

		# Package uses validate_same_outlet_batch for items and options.
		with patch.object(
			pos_2_package,
			"validate_same_outlet_batch",
			wraps=pos_2_package.validate_same_outlet_batch,
		) as batch_spy:
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Paket Batch Valid",
					"base_price": 25000,
					"items": [
						{"product": prod_a1.name, "qty": 1},
						{"product": prod_a2.name, "qty": 2},
					],
					"groups": [{"group_title": "Bonus", "min_select": 0, "max_select": 1}],
					"options": [
						{"group_title": "Bonus", "product": prod_a1.name, "extra_price": 0},
						{"group_title": "Bonus", "product": prod_a2.name, "extra_price": 2000},
					],
				}
			).insert(ignore_permissions=True)
		self.assertEqual(batch_spy.call_count, 2)

		with self.assertRaises(frappe.ValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Package",
					"outlet": self.outlet_a.name,
					"package_name": "Paket Batch Cross",
					"base_price": 25000,
					"items": [
						{"product": prod_a1.name, "qty": 1},
						{"product": prod_b.name, "qty": 1},
					],
				}
			).insert(ignore_permissions=True)

		# Payment Method clears is_default when inactive and clears sibling defaults via qb.
		pm1 = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "Tunai 1",
				"payment_category": "Tunai",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		pm2 = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "QRIS 1",
				"payment_category": "QRIS",
				"is_default": 1,
				"is_active": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", pm1.name, "is_default"), 0)
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", pm2.name, "is_default"), 1)

		pm_inactive = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "Kartu Off",
				"payment_category": "Kartu",
				"is_default": 1,
				"is_active": 0,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(pm_inactive.is_default, 0)
		self.assertEqual(frappe.db.get_value("POS 2 Payment Method", pm2.name, "is_default"), 1)


class TestPrivateMediaWSGI(IntegrationTestCase):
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

	def test_private_file_isolation_and_owner_bypass_blocked(self):
		from ropi_pos_2.api.common import save_private_outlet_file

		site = frappe.local.site
		sites_path = frappe.local.sites_path
		outlet_a_code = "MEDIA-WSGI-A"
		outlet_b_code = "MEDIA-WSGI-B"
		mgr_a_email = "pos2-media-mgr-a@example.com"
		mgr_b_email = "pos2-media-mgr-b@example.com"
		password = "Pos2-Media-Password-123!"
		file_name = None
		file_url = None
		prod_a_name = None

		try:
			frappe.set_user("Administrator")
			outlet_a = make_outlet(outlet_a_code, "Media WSGI Outlet A")
			outlet_b = make_outlet(outlet_b_code, "Media WSGI Outlet B")
			mgr_a = make_user(mgr_a_email)
			mgr_b = make_user(mgr_b_email)
			update_password(mgr_a.name, password)
			update_password(mgr_b.name, password)
			make_user_access(mgr_a.name, ROLE_MANAGER, [outlet_a.name])
			make_user_access(mgr_b.name, ROLE_MANAGER, [outlet_b.name])
			prod_a = make_product(outlet_a.name, "Private WSGI Product")
			prod_a_name = prod_a.name

			# Upload as Manager A so owner reset to Administrator is verified end-to-end.
			frappe.set_user(mgr_a.name)
			payload_bytes = PNG_BYTES + b"wsgi-isolation"
			saved = save_private_outlet_file(
				outlet_a.name,
				"secret.png",
				payload_bytes,
				attached_to_doctype="POS 2 Product",
				attached_to_name=prod_a.name,
			)
			file_name = saved["name"]
			file_url = saved["file_url"]
			self.assertEqual(frappe.db.get_value("File", file_name, "owner"), "Administrator")
			frappe.db.commit()

			with (
				patch.object(frappe.app, "_site", site),
				patch.object(frappe.app, "_sites_path", sites_path),
			):
				client_a = self._login_client(site, mgr_a_email, password)
				client_b = self._login_client(site, mgr_b_email, password)
				guest_client = Client(frappe.app.application, Response)

				resp_a = client_a.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(resp_a.status_code, 200)
				self.assertEqual(resp_a.get_data(), payload_bytes)

				resp_b = client_b.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(resp_b.status_code, 403)

				resp_guest = guest_client.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(resp_guest.status_code, 403)

				# Revoke Manager A's access; owner="Administrator" must block persistent read access.
				frappe.init(site, sites_path=sites_path, force=True)
				frappe.connect()
				frappe.set_user("Administrator")
				access_a = frappe.get_doc("POS 2 User Access", mgr_a_email)
				access_a.is_active = 0
				access_a.save(ignore_permissions=True)
				frappe.db.commit()

				resp_revoked = client_a.get(file_url, headers={"X-Frappe-Site-Name": site})
				self.assertEqual(resp_revoked.status_code, 403)
		finally:
			frappe.init(site, sites_path=sites_path, force=True)
			frappe.connect()
			frappe.set_user("Administrator")
			for email in (mgr_a_email, mgr_b_email):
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
			if prod_a_name and frappe.db.exists("POS 2 Product", prod_a_name):
				frappe.delete_doc("POS 2 Product", prod_a_name, ignore_permissions=True, force=True)
			for code in (outlet_a_code, outlet_b_code):
				if frappe.db.exists("POS 2 Outlet", code):
					frappe.delete_doc("POS 2 Outlet", code, ignore_permissions=True, force=True)
			frappe.db.commit()
			frappe.set_user(self.orig_user)
