from frappe.model.document import Document
from frappe.utils import flt


class POS2PurchaseReceiptItem(Document):
	def validate(self):
		if flt(self.conversion_factor) <= 0:
			self.conversion_factor = 1.0
		if flt(self.stock_qty) <= 0 and flt(self.qty) > 0:
			self.stock_qty = flt(self.qty) * flt(self.conversion_factor)
