import re

import frappe
from frappe.model.document import Document
from frappe.utils import cint, now_datetime

MAX_APK_BYTES = 32 * 1024 * 1024
MAX_VERSION_CODE = 2_147_483_647
MAX_VERSION_NAME_LENGTH = 64
_SHA256_RE = re.compile(r"^[0-9a-f]{64}$")

IMMUTABLE_PUBLISHED_FIELDS = (
	("apk_file", "APK File"),
	("sha256", "SHA256"),
	("size_bytes", "Ukuran APK"),
	("version_code", "Version Code"),
	("is_published", "Status publikasi"),
)


class POS2APKRelease(Document):
	def validate(self):
		self.version_name = (self.version_name or "").strip()
		if len(self.version_name) > MAX_VERSION_NAME_LENGTH:
			frappe.throw(
				f"Nama versi maksimal {MAX_VERSION_NAME_LENGTH} karakter.",
				frappe.ValidationError,
			)
		self.apk_file = (self.apk_file or "").strip()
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
		self.is_published = 1 if cint(self.is_published) else 0

		self._validate_published_immutability()

		if self.is_published == 1:
			self._validate_publish_requirements()
			if not self.published_at:
				self.published_at = now_datetime()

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
