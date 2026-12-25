import frappe
from frappe.model.document import Document
from frappe.utils import cint

from ropi_pos_2.validation import validate_unique_per_outlet


def on_doctype_update():
	frappe.db.add_unique("POS 2 Supplier", ["outlet", "supplier_name"])
	frappe.db.add_index("POS 2 Supplier", ["is_global"])


class POS2Supplier(Document):
	def validate(self):
		self.supplier_name = (self.supplier_name or "").strip()
		self.phone = (self.phone or "").strip()
		self.is_global = 1 if cint(self.is_global) else 0

		if self.is_global:
			self.outlet = None
			self._validate_unique_global_name()
			self._deduplicate_allowed_outlets()
			return

		if not (self.outlet or "").strip():
			frappe.throw("Outlet wajib diisi untuk supplier lokal.", frappe.ValidationError)
		self.set("allowed_outlets", [])
		validate_unique_per_outlet(self, "supplier_name", "Nama supplier")

	def _validate_unique_global_name(self):
		if not self.supplier_name:
			return
		existing = frappe.get_all(
			"POS 2 Supplier",
			filters={"is_global": 1},
			fields=["name", "supplier_name"],
			ignore_permissions=True,
		)
		target = self.supplier_name.casefold()
		for row in existing:
			if row.name == self.name:
				continue
			if (row.supplier_name or "").strip().casefold() == target:
				frappe.throw(
					f"Nama supplier global '{self.supplier_name}' sudah digunakan.",
					frappe.DuplicateEntryError,
				)

	def _deduplicate_allowed_outlets(self):
		seen: set[str] = set()
		unique_outlets: list[str] = []
		for row in self.allowed_outlets or []:
			code = (row.outlet or "").strip()
			if not code or code in seen:
				continue
			seen.add(code)
			unique_outlets.append(code)
		self.set("allowed_outlets", [{"outlet": code} for code in unique_outlets])
