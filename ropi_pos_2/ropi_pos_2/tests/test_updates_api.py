import hashlib
import inspect
import io
import json
import os
import tempfile
from pathlib import Path
from unittest.mock import MagicMock, patch

import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import cint

from ropi_pos_2.api import updates
from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user
from ropi_pos_2.ropi_pos_2.tests.test_master_helpers import _disk_path
from ropi_pos_2.ropi_pos_2.tests.test_security import make_user_access
from ropi_pos_2.tests.test_apk_metadata import build_synthetic_apk

VALID_ZIP_BYTES = b"PK\x03\x04\x14\x00\x00\x00\x00\x00fake-ropi-pos-2-apk-payload"
ALT_ZIP_BYTES = b"PK\x03\x04\x14\x00\x00\x00\x00\x00second-ropi-pos-2-apk-payload"


def _mock_request_file(filename: str, content: bytes):
	upload = MagicMock()
	upload.filename = filename
	upload.read = io.BytesIO(content).read
	req = MagicMock()
	req.files = {"file": upload}
	return req


def _write_ota_fixture(
	ota_dir: str,
	*,
	bundle_bytes: bytes = VALID_ZIP_BYTES,
	manifest_overrides: dict | None = None,
	write_bundle: bool = True,
	write_manifest: bool = True,
) -> dict:
	sha = hashlib.sha256(bundle_bytes).hexdigest()
	manifest = {
		"bundle_id": sha[:16],
		"content_hash": sha,
		"version_name": "2.0.1-ota",
		"min_apk_version_code": 1,
		"size_bytes": len(bundle_bytes),
		"sha256": sha,
	}
	if manifest_overrides:
		manifest.update(manifest_overrides)
	if write_bundle:
		Path(ota_dir, "bundle.zip").write_bytes(bundle_bytes)
	if write_manifest:
		Path(ota_dir, "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
	return manifest


class TestUpdatesApi(IntegrationTestCase):
	def setUp(self):
		self.orig_user = frappe.session.user
		frappe.set_user("Administrator")

		self.outlet_a = make_outlet("UPD-A", "Updates Outlet A")
		self.cashier = make_user("pos2-upd-cashier@example.com")
		self.manager = make_user("pos2-upd-manager@example.com")
		self.scoped_admin = make_user("pos2-upd-sadmin@example.com")
		self.global_admin = make_user("pos2-upd-gadmin@example.com")
		self.sys_mgr = make_user("pos2-upd-sysmgr@example.com", roles=["System Manager"])
		self.disabled_cashier = make_user("pos2-upd-disabled@example.com")
		self.disabled_global_admin = make_user("pos2-upd-disabled-gadmin@example.com")
		self.inactive_access_user = make_user("pos2-upd-inactive@example.com")
		self.external_user = make_user("pos2-upd-external@example.com")

		make_user_access(self.cashier.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.manager.name, ROLE_MANAGER, [self.outlet_a.name])
		make_user_access(self.scoped_admin.name, ROLE_ADMIN, [self.outlet_a.name], all_outlets=0)
		make_user_access(self.global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.disabled_cashier.name, ROLE_CASHIER, [self.outlet_a.name])
		make_user_access(self.disabled_global_admin.name, ROLE_ADMIN, [], all_outlets=1)
		make_user_access(self.inactive_access_user.name, ROLE_CASHIER, [self.outlet_a.name], is_active=0)
		frappe.db.set_value("User", self.disabled_cashier.name, "enabled", 0, update_modified=False)
		frappe.db.set_value("User", self.disabled_global_admin.name, "enabled", 0, update_modified=False)

		self._created_file_paths: list[Path] = []
		self._orig_response_headers = getattr(frappe.local, "response_headers", None)
		frappe.local.response_headers = {}

	def tearDown(self):
		frappe.set_user(self.orig_user)
		frappe.local.response_headers = self._orig_response_headers
		frappe.local.response.pop("message", None)
		frappe.local.response.pop("filename", None)
		frappe.local.response.pop("filecontent", None)
		frappe.local.response.pop("type", None)
		frappe.local.response.pop("content_type", None)
		frappe.local.response.pop("display_content_as", None)
		frappe.db.rollback()
		frappe.clear_document_cache("POS 2 Settings", "POS 2 Settings")
		for path in self._created_file_paths:
			if path.exists() or path.is_symlink():
				path.unlink()

	def _track(self, file_url: str | None) -> Path | None:
		if not file_url:
			return None
		disk_path = _disk_path(file_url)
		self._created_file_paths.append(disk_path)
		return disk_path

	def _upload(
		self,
		version_name: str,
		version_code: int,
		content: bytes = VALID_ZIP_BYTES,
		filename: str = "ropi-pos-2.apk",
		**kwargs,
	) -> dict:
		with patch.object(frappe, "request", _mock_request_file(filename, content)):
			result = updates.upload_apk_release(version_name=version_name, version_code=version_code, **kwargs)
		self._track(result.get("apk_file"))
		return result

	def test_whitelist_hardening_all_endpoints(self):
		expected = {
			updates.check_ota_update: ({"GET", "QUERY"}, dict | None),
			updates.download_ota_bundle: ({"GET", "QUERY"}, None),
			updates.check_apk_update: ({"GET", "QUERY"}, dict),
			updates.download_apk: ({"GET", "QUERY"}, None),
			updates.list_apk_releases: ({"GET", "POST", "QUERY"}, list),
			updates.inspect_apk_file: ({"POST"}, dict),
			updates.upload_apk_release: ({"POST"}, dict),
			updates.publish_apk_release: ({"POST"}, dict),
			updates.delete_apk_release: ({"POST"}, dict),
		}
		self.assertEqual(len(expected), 9)
		for fn, (methods, return_type) in expected.items():
			self.assertIn(fn, frappe.whitelisted)
			self.assertNotIn(fn, frappe.guest_methods)
			self.assertEqual(set(frappe.allowed_http_methods_for_whitelisted_func[fn]), methods)
			sig = inspect.signature(fn)
			self.assertEqual(sig.return_annotation, return_type)
			for param in sig.parameters.values():
				self.assertIsNot(param.annotation, inspect.Parameter.empty)

	def test_permissions_and_disabled_user_gates(self):
		# Guest denied on every endpoint.
		frappe.set_user("Guest")
		for call in (
			updates.check_ota_update,
			lambda: updates.download_ota_bundle("a" * 16),
			updates.check_apk_update,
			lambda: updates.download_apk(1),
		):
			with self.assertRaises(frappe.AuthenticationError):
				call()
		for call in (
			updates.list_apk_releases,
			lambda: updates.upload_apk_release("1.0.0", 1),
			lambda: updates.publish_apk_release("missing"),
			lambda: updates.delete_apk_release("missing"),
		):
			with self.assertRaises(frappe.AuthenticationError):
				call()

		# Disabled user, inactive POS 2 access, and external user denied on read endpoints.
		for denied in (self.disabled_cashier.name, self.inactive_access_user.name, self.external_user.name):
			frappe.set_user(denied)
			with self.assertRaises(frappe.PermissionError, msg=f"check_ota_update({denied})"):
				updates.check_ota_update()
			with self.assertRaises(frappe.PermissionError, msg=f"download_ota_bundle({denied})"):
				updates.download_ota_bundle("a" * 16)
			with self.assertRaises(frappe.PermissionError, msg=f"check_apk_update({denied})"):
				updates.check_apk_update()
			with self.assertRaises(frappe.PermissionError, msg=f"download_apk({denied})"):
				updates.download_apk(1)

		# Cashier, Manager, non-global Admin, and disabled Global Admin denied on admin APK management endpoints.
		for non_global in (
			self.cashier.name,
			self.manager.name,
			self.scoped_admin.name,
			self.disabled_global_admin.name,
		):
			frappe.set_user(non_global)
			with self.assertRaises(frappe.PermissionError, msg=f"list_apk_releases({non_global})"):
				updates.list_apk_releases()
			with self.assertRaises(frappe.PermissionError, msg=f"upload_apk_release({non_global})"):
				self._upload("1.0.0", 10)
			with self.assertRaises(frappe.PermissionError, msg=f"publish_apk_release({non_global})"):
				updates.publish_apk_release("missing")
			with self.assertRaises(frappe.PermissionError, msg=f"delete_apk_release({non_global})"):
				updates.delete_apk_release("missing")

		# Active Cashier, Manager, Scoped Admin, Global Admin, and System Manager can call check endpoints.
		with tempfile.TemporaryDirectory() as ota_dir, patch.object(updates, "_ota_dir", return_value=ota_dir):
			for allowed in (
				self.cashier.name,
				self.manager.name,
				self.scoped_admin.name,
				self.global_admin.name,
				self.sys_mgr.name,
			):
				frappe.set_user(allowed)
				self.assertIsNone(updates.check_ota_update())
				self.assertEqual(frappe.local.response_headers.get("Cache-Control"), "no-store")
				self.assertIn("force_update", updates.check_apk_update())

	def test_ota_check_and_download_validation(self):
		frappe.set_user(self.cashier.name)
		with tempfile.TemporaryDirectory() as ota_dir, patch.object(updates, "_ota_dir", return_value=ota_dir):
			# Missing manifest returns explicit None envelope.
			frappe.local.response["message"] = "stale"
			self.assertIsNone(updates.check_ota_update())
			self.assertIn("message", frappe.local.response)
			self.assertIsNone(frappe.local.response["message"])
			self.assertEqual(frappe.local.response_headers.get("Cache-Control"), "no-store")

			# Invalid manifest cases return None.
			for bad_overrides in (
				{"bundle_id": "BAD"},
				{"content_hash": "short"},
				{"sha256": "Z" * 64},
				{"version_name": "   "},
				{"version_name": "v" * 65},
				{"min_apk_version_code": 0},
				{"min_apk_version_code": True},
				{"size_bytes": len(VALID_ZIP_BYTES) + 1},
				{"size_bytes": 0},
			):
				_write_ota_fixture(ota_dir, manifest_overrides=bad_overrides)
				self.assertIsNone(updates.check_ota_update(), msg=f"Should reject {bad_overrides!r}")

			# Bundle exceeding MAX_OTA_ZIP_BYTES is rejected.
			_write_ota_fixture(ota_dir)
			with patch.object(updates, "MAX_OTA_ZIP_BYTES", len(VALID_ZIP_BYTES) - 1):
				self.assertIsNone(updates.check_ota_update())

			# Valid manifest returns metadata and downloads exact bytes.
			manifest = _write_ota_fixture(ota_dir)
			res = updates.check_ota_update()
			self.assertEqual(res, manifest)

			updates.download_ota_bundle(manifest["bundle_id"])
			self.assertEqual(frappe.local.response_headers.get("Cache-Control"), "no-store")
			self.assertEqual(frappe.local.response.filename, f"ropi-pos-2-ota-{manifest['bundle_id']}.zip")
			self.assertEqual(frappe.local.response.filecontent, VALID_ZIP_BYTES)
			self.assertEqual(frappe.local.response.type, "download")
			self.assertEqual(frappe.local.response.content_type, "application/zip")
			self.assertEqual(frappe.local.response.display_content_as, "attachment")

			# Invalid or superseded bundle_id rejected.
			with self.assertRaises(frappe.ValidationError):
				updates.download_ota_bundle("not-hex")
			with self.assertRaises(frappe.ValidationError):
				updates.download_ota_bundle("0" * 16)

			# Tampered bundle bytes with same size fail sha256 integrity check.
			tampered = bytearray(VALID_ZIP_BYTES)
			tampered[-1] ^= 0xFF
			Path(ota_dir, "bundle.zip").write_bytes(bytes(tampered))
			with self.assertRaises(frappe.ValidationError):
				updates.download_ota_bundle(manifest["bundle_id"])

			# Tampered size on disk fails verified manifest check.
			Path(ota_dir, "bundle.zip").write_bytes(VALID_ZIP_BYTES + b"!")
			with self.assertRaises(frappe.ValidationError):
				updates.download_ota_bundle(manifest["bundle_id"])

	def test_upload_apk_release_validation_and_rollback_cleanup(self):
		frappe.set_user(self.global_admin.name)

		# Reject missing file, non-.apk, path traversal filename, empty, non-ZIP magic, oversize.
		with patch.object(frappe, "request", MagicMock(files={})):
			with self.assertRaises(frappe.ValidationError):
				updates.upload_apk_release("1.0.0", 1)

		for bad_name, bad_bytes in (
			("app.zip", VALID_ZIP_BYTES),
			("../app.apk", VALID_ZIP_BYTES),
			("dir/app.apk", VALID_ZIP_BYTES),
			("empty.apk", b""),
			("fake.apk", b"not-a-zip-archive"),
		):
			with self.assertRaises(frappe.ValidationError, msg=f"Should reject {bad_name!r}"):
				self._upload("1.0.0", 1, content=bad_bytes, filename=bad_name)

		with patch.object(updates, "MAX_APK_BYTES", len(VALID_ZIP_BYTES) - 1):
			with self.assertRaises(frappe.ValidationError):
				self._upload("1.0.0", 1, content=VALID_ZIP_BYTES)

		# Reject invalid metadata values.
		for bad_code in (True, False, 0, -5, "abc", "1" * 5000):
			with self.assertRaises(frappe.ValidationError, msg=f"version_code={bad_code!r}"):
				self._upload("1.0.0", bad_code)
		with self.assertRaises(frappe.FrappeTypeError):
			self._upload("1.0.0", 1.5)
		with self.assertRaises(frappe.ValidationError):
			self._upload("   ", 1)
		with self.assertRaises(frappe.ValidationError):
			self._upload("v" * 65, 1)
		with self.assertRaises(frappe.ValidationError):
			self._upload("1.0.0", 1, min_ota_compatible=-1)
		with self.assertRaises(frappe.ValidationError):
			self._upload("1.0.0", 1, min_ota_compatible=2_147_483_648)
		with self.assertRaises(frappe.ValidationError):
			self._upload("1.0.0", 1, release_notes="x" * 2001)

		# Valid draft upload bypasses Frappe's default max_file_size (25 MiB) via skip_file_size_check,
		# stores private File owned by Administrator, accepts release_notes=None, and computes size/sha256.
		with patch("frappe.core.api.file.get_max_file_size", return_value=10):
			draft = self._upload(
				"2.0.0",
				10,
				content=VALID_ZIP_BYTES,
				min_ota_compatible="2",
				release_notes=None,
			)
		self.assertEqual(draft["version_code"], 10)
		self.assertEqual(draft["size_bytes"], len(VALID_ZIP_BYTES))
		self.assertEqual(draft["sha256"], hashlib.sha256(VALID_ZIP_BYTES).hexdigest())
		self.assertEqual(draft["min_ota_compatible"], 2)
		self.assertEqual(draft["is_published"], 0)
		self.assertIsNone(draft["published_at"])
		self.assertTrue(draft["apk_file"].startswith("/private/files/"))
		file_row = frappe.db.get_value(
			"File",
			{"file_url": draft["apk_file"]},
			["is_private", "owner", "attached_to_doctype", "attached_to_name"],
			as_dict=True,
		)
		self.assertEqual(cint(file_row.is_private), 1)
		self.assertEqual(file_row.owner, "Administrator")
		self.assertEqual(file_row.attached_to_doctype, "POS 2 APK Release")
		self.assertEqual(file_row.attached_to_name, draft["name"])
		self.assertEqual(_disk_path(draft["apk_file"]).read_bytes(), VALID_ZIP_BYTES)

		# Duplicate version_code rejected.
		with self.assertRaises(frappe.ValidationError):
			self._upload("2.0.0-dup", 10, content=ALT_ZIP_BYTES)

		# Publish=1 immediately publishes the release.
		pub = self._upload("2.0.1", 11, content=VALID_ZIP_BYTES, publish=1)
		self.assertEqual(pub["is_published"], 1)
		self.assertIsNotNone(pub["published_at"])
		# Content-hash dedup must be bypassed so both releases own distinct files.
		self.assertNotEqual(pub["apk_file"], draft["apk_file"])

		# Rollback cleans up the physical disk file written before the failure.
		private_dir = Path(frappe.get_site_path("private", "files"))
		before_files = set(os.listdir(private_dir)) if private_dir.exists() else set()
		orig_save = frappe.model.document.Document.save

		def fail_apk_save(doc_self, *args, **kwargs):
			if doc_self.doctype == "POS 2 APK Release" and doc_self.version_code == 99:
				raise RuntimeError("boom during release save")
			return orig_save(doc_self, *args, **kwargs)

		with patch.object(frappe.model.document.Document, "save", fail_apk_save):
			with self.assertRaises(RuntimeError):
				self._upload("9.9.9", 99, content=ALT_ZIP_BYTES)
		after_files = set(os.listdir(private_dir)) if private_dir.exists() else set()
		self.assertEqual(after_files, before_files)
		self.assertFalse(frappe.db.exists("POS 2 APK Release", {"version_code": 99}))

	def test_publish_immutability_check_download_and_delete(self):
		frappe.set_user(self.global_admin.name)

		# Empty state: release is None, force_update honors min_supported_apk_version_code.
		frappe.db.set_single_value("POS 2 Settings", "min_supported_apk_version_code", 5)
		empty = updates.check_apk_update(current_version_code=3)
		self.assertEqual(empty["min_supported_apk_version_code"], 5)
		self.assertTrue(empty["force_update"])
		self.assertIsNone(empty["release"])
		self.assertFalse(updates.check_apk_update(current_version_code=5)["force_update"])
		self.assertFalse(updates.check_apk_update()["force_update"])

		for bad_current in (True, 0, -1, "abc", "1" * 5000):
			with self.assertRaises(frappe.ValidationError):
				updates.check_apk_update(current_version_code=bad_current)

		r1 = self._upload("1.0.0", 20, content=VALID_ZIP_BYTES, release_notes="Initial")
		r2 = self._upload("1.1.0", 21, content=ALT_ZIP_BYTES, release_notes="Latest")

		listed = updates.list_apk_releases()
		self.assertEqual([row["version_code"] for row in listed], [21, 20])

		# Publish r1 and confirm immutability including size_bytes.
		pub1 = updates.publish_apk_release(r1["name"])
		self.assertEqual(pub1["is_published"], 1)
		self.assertIsNotNone(pub1["published_at"])
		with self.assertRaises(frappe.ValidationError):
			updates.publish_apk_release(r1["name"])

		r1_doc = frappe.get_doc("POS 2 APK Release", r1["name"])
		for fieldname, value in (
			("size_bytes", 9999),
			("sha256", "b" * 64),
			("apk_file", "/private/files/tampered.apk"),
			("version_code", 25),
			("is_published", 0),
		):
			r1_doc.reload()
			setattr(r1_doc, fieldname, value)
			with self.assertRaises(frappe.ValidationError, msg=f"Allowed mutating {fieldname}"):
				r1_doc.save(ignore_permissions=True)

		# Cannot delete published release.
		with self.assertRaises(frappe.ValidationError):
			updates.delete_apk_release(r1["name"])

		# Cashier can download latest published r1 (code 20).
		frappe.set_user(self.cashier.name)
		checked = updates.check_apk_update(current_version_code=10)
		self.assertEqual(checked["release"]["version_code"], 20)
		self.assertNotIn("apk_file", checked["release"])
		updates.download_apk(20)
		self.assertEqual(frappe.local.response_headers.get("Cache-Control"), "no-store")
		self.assertEqual(frappe.local.response.filename, "ropi-pos-2-20.apk")
		self.assertEqual(frappe.local.response.filecontent, VALID_ZIP_BYTES)
		self.assertEqual(frappe.local.response.content_type, "application/vnd.android.package-archive")
		self.assertEqual(frappe.local.response.type, "download")
		self.assertEqual(frappe.local.response.display_content_as, "attachment")

		# Draft r2 (code 21) cannot be downloaded yet.
		with self.assertRaises(frappe.ValidationError):
			updates.download_apk(21)

		# Publish r2 -> r1 becomes superseded and refused on download.
		frappe.set_user(self.global_admin.name)
		updates.publish_apk_release(r2["name"])
		frappe.set_user(self.cashier.name)
		self.assertEqual(updates.check_apk_update()["release"]["version_code"], 21)
		with self.assertRaises(frappe.ValidationError):
			updates.download_apk(20)
		updates.download_apk(21)
		self.assertEqual(frappe.local.response.filecontent, ALT_ZIP_BYTES)

		# Tampered disk bytes refused.
		r2_path = _disk_path(r2["apk_file"])
		corrupted = bytearray(ALT_ZIP_BYTES)
		corrupted[-1] ^= 0xAA
		r2_path.write_bytes(bytes(corrupted))
		with self.assertRaises(frappe.ValidationError):
			updates.download_apk(21)
		r2_path.write_bytes(ALT_ZIP_BYTES)

		# Traversal URL, symlink, or foreign attachment refused.
		frappe.set_user("Administrator")
		file_name = frappe.db.get_value("File", {"file_url": r2["apk_file"]}, "name")
		frappe.db.set_value("File", file_name, "attached_to_name", r1["name"], update_modified=False)
		frappe.set_user(self.cashier.name)
		with self.assertRaises(frappe.ValidationError):
			updates.download_apk(21)
		frappe.set_user("Administrator")
		frappe.db.set_value("File", file_name, "attached_to_name", r2["name"], update_modified=False)
		frappe.db.set_value(
			"POS 2 APK Release",
			r2["name"],
			"apk_file",
			"/private/files/../site_config.json",
			update_modified=False,
		)
		frappe.set_user(self.cashier.name)
		with self.assertRaises(frappe.ValidationError):
			updates.download_apk(21)
		frappe.set_user("Administrator")
		with tempfile.NamedTemporaryFile(delete=False) as ext_target:
			ext_target.write(ALT_ZIP_BYTES)
			ext_target_path = Path(ext_target.name)
		link_url = "/private/files/symlink-test.apk"
		link_path = self._track(link_url)
		try:
			link_path.symlink_to(ext_target_path)
			self.assertIsNone(updates._private_disk_path(link_url))
			frappe.db.set_value("File", file_name, "file_url", link_url, update_modified=False)
			frappe.db.set_value("POS 2 APK Release", r2["name"], "apk_file", link_url, update_modified=False)
			frappe.set_user(self.cashier.name)
			with self.assertRaises(frappe.ValidationError):
				updates.download_apk(21)
		finally:
			if ext_target_path.exists():
				ext_target_path.unlink()

		# DocType publish validation: negative size_bytes, empty/public apk_file, bad sha256, out-of-range size.
		frappe.set_user("Administrator")
		for bad_fields in (
			{"size_bytes": -1, "is_published": 0},
			{"apk_file": "", "sha256": "a" * 64, "size_bytes": 100, "is_published": 1},
			{"apk_file": "/files/x.apk", "sha256": "a" * 64, "size_bytes": 100, "is_published": 1},
			{"apk_file": "/private/files/x.apk", "sha256": "not-sha", "size_bytes": 100, "is_published": 1},
			{"apk_file": "/private/files/x.apk", "sha256": "a" * 64, "size_bytes": 0, "is_published": 1},
			{
				"apk_file": "/private/files/x.apk",
				"sha256": "a" * 64,
				"size_bytes": updates.MAX_APK_BYTES + 1,
				"is_published": 1,
			},
		):
			with self.assertRaises(frappe.ValidationError, msg=f"DocType allowed {bad_fields!r}"):
				frappe.get_doc(
					{
						"doctype": "POS 2 APK Release",
						"version_name": "9.0.0",
						"version_code": 900,
						**bad_fields,
					}
				).insert(ignore_permissions=True)

		# Delete draft release sharing content_hash with r1 removes r3's disk file while keeping r1's.
		frappe.set_user(self.global_admin.name)
		r1_path = _disk_path(r1["apk_file"])
		r3 = self._upload("1.2.0", 22, content=VALID_ZIP_BYTES)
		r3_path = _disk_path(r3["apk_file"])
		r3_file_name = frappe.db.get_value("File", {"file_url": r3["apk_file"]}, "name")
		self.assertTrue(r1_path.is_file())
		self.assertTrue(r3_path.is_file())
		self.assertNotEqual(r1_path, r3_path)

		before_cb_count = len(frappe.db.after_commit._functions)
		del_res = updates.delete_apk_release(r3["name"])
		self.assertEqual(del_res, {"ok": True, "deleted": r3["name"]})
		self.assertFalse(frappe.db.exists("POS 2 APK Release", r3["name"]))
		self.assertFalse(frappe.db.exists("File", r3_file_name))

		new_callbacks = list(frappe.db.after_commit._functions)[before_cb_count:]
		queued_deletes = {
			cb.__self__.name
			for cb in new_callbacks
			if getattr(cb, "__name__", None) == "_delete_file_on_disk"
		}
		self.assertIn(r3_file_name, queued_deletes)
		unlink_callbacks = [
			cb for cb in new_callbacks if getattr(cb, "__name__", None) == "_unlink_unreferenced_apk"
		]
		self.assertEqual(len(unlink_callbacks), 1)
		# Execute both Frappe's disk hook and our post-commit unlink callback to simulate commit.
		for cb in new_callbacks:
			if getattr(cb, "__name__", None) in ("_delete_file_on_disk", "_unlink_unreferenced_apk"):
				cb()
		self.assertFalse(r3_path.exists())
		self.assertTrue(r1_path.is_file())

	def test_auto_parse_apk_manifest_via_api_and_desk_doctype(self):
		frappe.set_user(self.global_admin.name)
		real_apk = build_synthetic_apk(version_name="1.1.1", version_code=301)
		wrong_apk = build_synthetic_apk(
			package_name="id.other.app",
			version_name="9.9.9",
			version_code=302,
		)

		# 1. inspect_apk_file parses real APK multipart upload and rejects wrong package.
		with patch.object(frappe, "request", _mock_request_file("ropi-1.1.1.apk", real_apk)):
			inspected = updates.inspect_apk_file()
		self.assertTrue(inspected["manifest_detected"])
		self.assertEqual(inspected["package_name"], "id.ropi.pos2")
		self.assertEqual(inspected["version_name"], "1.1.1")
		self.assertEqual(inspected["version_code"], 301)
		self.assertEqual(inspected["size_bytes"], len(real_apk))
		self.assertEqual(inspected["sha256"], hashlib.sha256(real_apk).hexdigest())
		self.assertFalse(inspected["already_exists"])

		with patch.object(frappe, "request", _mock_request_file("wrong.apk", wrong_apk)):
			with self.assertRaises(frappe.ValidationError):
				updates.inspect_apk_file()

		# 2. upload_apk_release auto-fills version_name & version_code when omitted.
		with patch.object(frappe, "request", _mock_request_file("ropi-1.1.1.apk", real_apk)):
			uploaded = updates.upload_apk_release(release_notes="Auto detected", publish=1)
		self._track(uploaded.get("apk_file"))
		self.assertEqual(uploaded["version_name"], "1.1.1")
		self.assertEqual(uploaded["version_code"], 301)
		self.assertEqual(uploaded["is_published"], 1)

		# Mismatched explicit version_code vs manifest is rejected.
		real_apk_2 = build_synthetic_apk(version_name="1.1.2", version_code=302)
		with patch.object(frappe, "request", _mock_request_file("ropi-1.1.2.apk", real_apk_2)):
			with self.assertRaises(frappe.ValidationError):
				updates.upload_apk_release(version_name="1.1.2", version_code=999)

		# 3. Desk workflow: attach private File first, create POS 2 APK Release with ONLY apk_file + is_published.
		frappe.set_user("Administrator")
		file_doc = frappe.get_doc(
			{
				"doctype": "File",
				"file_name": "desk-ropi-1.1.2.apk",
				"is_private": 1,
				"content": real_apk_2,
			}
		)
		file_doc.save_file(content=real_apk_2, ignore_existing_file_check=True)
		file_doc.insert(ignore_permissions=True)
		self._track(file_doc.file_url)

		inspected_url = updates.inspect_apk_file(file_url=file_doc.file_url)
		self.assertEqual(inspected_url["version_name"], "1.1.2")
		self.assertEqual(inspected_url["version_code"], 302)

		desk_doc = frappe.get_doc(
			{
				"doctype": "POS 2 APK Release",
				"apk_file": file_doc.file_url,
				"release_notes": "Uploaded via Desk",
				"is_published": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(desk_doc.version_name, "1.1.2")
		self.assertEqual(desk_doc.version_code, 302)
		self.assertEqual(desk_doc.size_bytes, len(real_apk_2))
		self.assertEqual(desk_doc.sha256, hashlib.sha256(real_apk_2).hexdigest())

		# Linked File passes cashier download_apk check cleanly.
		frappe.set_user(self.cashier.name)
		updates.download_apk(302)
		self.assertEqual(frappe.local.response.filecontent, real_apk_2)
