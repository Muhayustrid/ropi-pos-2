from frappe.model.document import Document
import frappe


def on_doctype_update():
	frappe.db.add_index("POS 2 Supplier Outlet", ["outlet"])


class POS2SupplierOutlet(Document):
	pass
