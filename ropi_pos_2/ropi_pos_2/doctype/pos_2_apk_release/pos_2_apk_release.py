import re
from pathlib import Path

import frappe
from frappe.model.document import Document
from frappe.utils import cint, now_datetime

from ropi_pos_2.apk_metadata import inspect_apk_bytes

MAX_APK_BYTES = 32 * 1024 * 1024
MAX_VERSION_CODE = 2_147_483_647
MAX_VERSION_NAME_LENGTH = 64
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")
_ZIP_MAGIC = b"PK\x03\x04"

IMMUTABLE_PUBLISHED_FIELDS = (
	("apk_file", "APK File"),
	("sha256", "SHA256"),
	("size_bytes", "Ukuran APK"),
	("version_code", "Version Code"),
	("is_published", "Status publikasi"),
)


class POS2APKRelease(Document):
	def validate(self):
		self.apk_file = (self.apk_file or "").strip()
		self.is_published = 1 if cint(self.is_published) else 0

		self._validate_published_immutability()
		self._auto_fill_from_attached_apk()

		self.version_name = (self.version_name or "").strip()
		if not self.version_name:
			frappe.throw(
				"Version Name wajib tersedia (lampirkan file .apk yang valid).",
				frappe.ValidationError,
			)
		if len(self.version_name) > MAX_VERSION_NAME_LENGTH:
			frappe.throw(
				f"Nama versi maksimal {MAX_VERSION_NAME_LENGTH} karakter.",
				frappe.ValidationError,
			)
		self.sha256 = (self.sha256 or "").strip().lower()
		self.version_code = cint(self.version_code)
		if self.version_code <= 0 or self.version_code > MAX_VERSION_CODE:
			frappe.throw(
				f"Version code harus di antara 1 dan {MAX_VERSION_CODE}.",
				frappe.ValidationError,
			)
		self.size_bytes = cint(self.size_bytes)
		if self.size_bytes < 0:
			frappe.throw("Ukuran APK tidak boleh bernilai negatif.", frappe.ValidationError)
		self.min_ota_compatible = cint(self.min_ota_compatible)
		if self.min_ota_compatible < 0 or self.min_ota_compatible > MAX_VERSION_CODE:
			frappe.throw(
				f"Min OTA compatible harus di antara 0 dan {MAX_VERSION_CODE}.",
				frappe.ValidationError,
			)

		if self.is_published == 1:
			self._validate_publish_requirements()
			if not self.published_at:
				self.published_at = now_datetime()

	def after_insert(self):
		self._link_private_apk_file()

	def on_update(self):
		self._link_private_apk_file()

	def _auto_fill_from_attached_apk(self):
		if not self.apk_file:
			return
		if not self.apk_file.startswith("/private/files/"):
			if self.apk_file.startswith("/files/"):
				frappe.throw(
					"File APK wajib bersifat Privat (centang Private saat Attach).",
					frappe.ValidationError,
				)
			return

		disk_path = self._resolve_private_disk_path(self.apk_file)
		if disk_path is None or not disk_path.is_file():
			return

		size_on_disk = disk_path.stat().st_size
		if size_on_disk < 1 or size_on_disk > MAX_APK_BYTES:
			frappe.throw(
				f"Ukuran APK harus di antara 1 dan {MAX_APK_BYTES} byte.",
				frappe.ValidationError,
			)
		content = disk_path.read_bytes()
		if not content.startswith(_ZIP_MAGIC):
			frappe.throw("Lampiran bukan arsip APK/ZIP yang valid.", frappe.ValidationError)

		try:
			meta = inspect_apk_bytes(content)
		except ValueError as exc:
			frappe.throw(str(exc), frappe.ValidationError)

		self.size_bytes = meta["size_bytes"]
		self.sha256 = meta["sha256"]
		if meta["manifest_detected"]:
			self.version_name = meta["version_name"]
			self.version_code = meta["version_code"]

	def _link_private_apk_file(self):
		if not self.apk_file or not self.apk_file.startswith("/private/files/"):
			return
		rows = frappe.get_all(
			"File",
			filters={"file_url": self.apk_file},
			fields=["name", "attached_to_doctype", "attached_to_name", "attached_to_field", "owner", "is_private"],
		)
		for row in rows:
			belongs_here = (
				not row.attached_to_doctype
				or (row.attached_to_doctype == self.doctype and row.attached_to_name == self.name)
			)
			if not belongs_here:
				continue
			updates = {}
			if row.attached_to_doctype != self.doctype:
				updates["attached_to_doctype"] = self.doctype
			if row.attached_to_name != self.name:
				updates["attached_to_name"] = self.name
			if row.attached_to_field != "apk_file":
				updates["attached_to_field"] = "apk_file"
			if cint(row.is_private) != 1:
				updates["is_private"] = 1
			if row.owner != "Administrator":
				updates["owner"] = "Administrator"
			if updates:
				frappe.db.set_value("File", row.name, updates, update_modified=False)

	@staticmethod
	def _resolve_private_disk_path(file_url: str) -> Path | None:
		relative = file_url.removeprefix("/private/files/")
		if (
			not relative
			or "\x00" in relative
			or "/" in relative
			or "\\" in relative
			or relative in (".", "..")
		):
			return None
		private_root = Path(frappe.get_site_path("private", "files"))
		candidate = private_root / relative
		if candidate.is_symlink() or candidate.resolve().parent != private_root.resolve():
			return None
		return candidate

	def _validate_publish_requirements(self):
		if not self.apk_file or not self.apk_file.startswith("/private/files/"):
			frappe.throw(
				"File APK privat wajib dilampirkan sebelum publikasi.",
				frappe.ValidationError,
			)
		if not _SHA256_RE.fullmatch(self.sha256):
			frappe.throw(
				"SHA256 harus berupa 64 karakter heksadesimal huruf kecil.",
				frappe.ValidationError,
			)
		if self.size_bytes < 1 or self.size_bytes > MAX_APK_BYTES:
			frappe.throw(
				f"Ukuran APK harus di antara 1 dan {MAX_APK_BYTES} byte.",
				frappe.ValidationError,
			)

	def _validate_published_immutability(self):
		if self.is_new():
			return
		previous = frappe.db.get_value(
			self.doctype,
			self.name,
			["is_published", "apk_file", "sha256", "size_bytes", "version_code"],
			as_dict=True,
		)
		if not previous or not previous.is_published:
			return

		for fieldname, label in IMMUTABLE_PUBLISHED_FIELDS:
			old_val = previous.get(fieldname)
			new_val = self.get(fieldname)
			if fieldname in ("version_code", "is_published", "size_bytes"):
				changed = int(old_val or 0) != int(new_val or 0)
			else:
				changed = (old_val or "") != (new_val or "")
			if changed:
				frappe.throw(
					f"{label} tidak dapat diubah setelah rilis APK dipublikasikan.",
					frappe.ValidationError,
				)

	def on_trash(self):
		if int(frappe.db.get_value(self.doctype, self.name, "is_published") or 0) == 1:
			frappe.throw(
				"Rilis APK yang sudah dipublikasikan tidak dapat dihapus.",
				frappe.ValidationError,
			)
