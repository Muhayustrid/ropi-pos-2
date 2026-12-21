import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime

IMMUTABLE_PUBLISHED_FIELDS = (
	("apk_file", "APK File"),
	("sha256", "SHA256"),
	("version_code", "Version Code"),
	("is_published", "Status publikasi"),
)


class POS2APKRelease(Document):
	def validate(self):
		self.version_name = (self.version_name or "").strip()
		self.apk_file = (self.apk_file or "").strip()
		self.sha256 = (self.sha256 or "").strip().lower()
		if int(self.version_code or 0) <= 0:
			frappe.throw("Version code harus lebih dari 0.", frappe.ValidationError)

		self._validate_published_immutability()

		if self.is_published and not self.published_at:
			self.published_at = now_datetime()

	def _validate_published_immutability(self):
		if self.is_new():
			return
		previous = frappe.db.get_value(
			self.doctype,
			self.name,
			["is_published", "apk_file", "sha256", "version_code"],
			as_dict=True,
		)
		if not previous or not previous.is_published:
			return

		for fieldname, label in IMMUTABLE_PUBLISHED_FIELDS:
			old_val = previous.get(fieldname)
			new_val = self.get(fieldname)
			if fieldname in ("version_code", "is_published"):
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
