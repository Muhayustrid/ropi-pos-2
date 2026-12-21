import frappe
from frappe.model.document import Document

from ropi_pos_2.validation import validate_non_negative

UNIQUE_QUEUE_INDEX = "pos2_queue_outlet_date_uniq"


def on_doctype_update():
	existing = frappe.db.sql(
		"SHOW INDEX FROM `tabPOS 2 Queue Counter` WHERE Key_name = %s",
		(UNIQUE_QUEUE_INDEX,),
		as_dict=True,
	)
	if not existing:
		frappe.db.sql(
			f"CREATE UNIQUE INDEX `{UNIQUE_QUEUE_INDEX}` "
			"ON `tabPOS 2 Queue Counter` (`outlet`, `queue_date`)"
		)


class POS2QueueCounter(Document):
	def validate(self):
		validate_non_negative(self.last_number, "Nomor antrean terakhir")
