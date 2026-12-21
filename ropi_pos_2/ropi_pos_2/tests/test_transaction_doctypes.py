import frappe
from frappe.tests import IntegrationTestCase
from frappe.utils import today

from ropi_pos_2.install import ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER
from ropi_pos_2.ropi_pos_2.tests.test_master_doctypes import make_outlet, make_user


def make_shift(outlet: str, cashier: str, **overrides):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Shift",
			"outlet": outlet,
			"cashier": cashier,
			"status": "Open",
			"opening_cash": 100000,
			**overrides,
		}
	)
	return doc.insert(ignore_permissions=True)


def make_order(outlet: str, cashier: str, **overrides):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 Order",
			"outlet": outlet,
			"cashier": cashier,
			"status": "Paid",
			"subtotal": 20000,
			"grand_total": 20000,
			**overrides,
		}
	)
	return doc.insert(ignore_permissions=True)


def make_apk_release(version_code: int, **overrides):
	doc = frappe.get_doc(
		{
			"doctype": "POS 2 APK Release",
			"version_name": f"1.0.{version_code}",
			"version_code": version_code,
			"apk_file": f"/private/files/ropi-pos-2-{version_code}.apk",
			"sha256": f"{version_code:064x}",
			"size_bytes": 1024,
			"is_published": 0,
			**overrides,
		}
	)
	return doc.insert(ignore_permissions=True)


class TestTransactionDoctypes(IntegrationTestCase):
	def setUp(self):
		self.outlet_a = make_outlet("TXN-A", "Transaction Outlet A")
		self.outlet_b = make_outlet("TXN-B", "Transaction Outlet B")
		self.cashier = make_user("pos2-txn-cashier@example.com", roles=[ROLE_CASHIER])
		self.manager = make_user("pos2-txn-manager@example.com", roles=[ROLE_MANAGER])

	def tearDown(self):
		frappe.db.rollback()

	def test_single_open_shift_per_outlet_cashier(self):
		pm_a = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_a.name,
				"method_name": "QRIS A",
				"payment_category": "QRIS",
			}
		).insert(ignore_permissions=True)
		pm_b = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_b.name,
				"method_name": "QRIS B",
				"payment_category": "QRIS",
			}
		).insert(ignore_permissions=True)

		shift_a1 = make_shift(
			self.outlet_a.name,
			self.cashier.name,
			shift_label="Pagi",
			payments=[
				{
					"payment_method": pm_a.name,
					"payment_method_name": pm_a.method_name,
					"payment_category": "QRIS",
					"order_count": 2,
					"total_amount": 50000,
				}
			],
		)
		self.assertEqual(shift_a1.status, "Open")
		self.assertEqual(shift_a1.payments[0].payment_category, "QRIS")

		with self.assertRaises(frappe.ValidationError):
			make_shift(self.outlet_a.name, self.cashier.name, shift_label="Duplikat")

		# Cross-outlet shift payment method must be rejected.
		shift_a1.append(
			"payments",
			{
				"payment_method": pm_b.name,
				"payment_method_name": pm_b.method_name,
				"payment_category": "QRIS",
			},
		)
		with self.assertRaises(frappe.ValidationError):
			shift_a1.save(ignore_permissions=True)
		shift_a1.reload()

		# Same cashier can hold an open shift in another outlet.
		shift_b = make_shift(self.outlet_b.name, self.cashier.name)
		self.assertEqual(shift_b.status, "Open")

		# Closing shift A1 allows opening a new shift in outlet A.
		shift_a1.status = "Closed"
		shift_a1.closed_by = self.cashier.name
		shift_a1.save(ignore_permissions=True)
		shift_a2 = make_shift(self.outlet_a.name, self.cashier.name, shift_label="Sore")
		self.assertEqual(shift_a2.status, "Open")

	def test_force_close_requires_closing_notes(self):
		shift = make_shift(self.outlet_a.name, self.cashier.name)
		shift.status = "Closed"
		shift.closed_by = self.manager.name
		shift.closing_notes = "   "
		with self.assertRaises(frappe.ValidationError):
			shift.save(ignore_permissions=True)

		shift.reload()
		shift.status = "Closed"
		shift.closed_by = self.manager.name
		shift.closing_notes = "Kasir pulang lebih awal karena sakit."
		shift.save(ignore_permissions=True)
		self.assertEqual(shift.status, "Closed")

	def test_order_cross_outlet_links_rejected(self):
		pm_b = frappe.get_doc(
			{
				"doctype": "POS 2 Payment Method",
				"outlet": self.outlet_b.name,
				"method_name": "Tunai B",
				"payment_category": "Tunai",
			}
		).insert(ignore_permissions=True)
		cust_b = frappe.get_doc(
			{
				"doctype": "POS 2 Customer",
				"outlet": self.outlet_b.name,
				"customer_name": "Pelanggan B",
			}
		).insert(ignore_permissions=True)
		promo_b = frappe.get_doc(
			{
				"doctype": "POS 2 Promo",
				"outlet": self.outlet_b.name,
				"promo_name": "Promo B",
				"discount_type": "Percentage",
				"discount_value": 10,
				"scope": "Order",
			}
		).insert(ignore_permissions=True)
		coupon_b = frappe.get_doc(
			{
				"doctype": "POS 2 Coupon",
				"outlet": self.outlet_b.name,
				"coupon_code": "KUPONB",
				"discount_type": "Amount",
				"discount_value": 5000,
			}
		).insert(ignore_permissions=True)
		prod_b = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_b.name,
				"product_name": "Roti B",
				"price": 15000,
			}
		).insert(ignore_permissions=True)
		pkg_b = frappe.get_doc(
			{
				"doctype": "POS 2 Package",
				"outlet": self.outlet_b.name,
				"package_name": "Paket B",
				"base_price": 25000,
			}
		).insert(ignore_permissions=True)
		shift_b = make_shift(self.outlet_b.name, self.cashier.name)
		order_b = make_order(self.outlet_b.name, self.cashier.name, order_no="TXN-B-0001")

		bad_payloads = [
			{"payment_method": pm_b.name},
			{"customer": cust_b.name},
			{"promo": promo_b.name},
			{"coupon": coupon_b.name},
			{"shift": shift_b.name},
			{"is_return": 1, "return_against": order_b.name, "return_reason": "Salah outlet"},
			{"items": [{"product": prod_b.name, "item_name_snapshot": "Roti B", "qty": 1, "unit_price": 15000}]},
			{
				"items": [
					{
						"package": pkg_b.name,
						"is_package": 1,
						"item_name_snapshot": "Paket B",
						"qty": 1,
						"unit_price": 25000,
					}
				]
			},
		]
		for extra in bad_payloads:
			with self.assertRaises(frappe.ValidationError, msg=f"Allowed cross-outlet link: {extra}"):
				make_order(self.outlet_a.name, self.cashier.name, **extra)

	def test_unique_client_request_id_per_outlet(self):
		make_order(self.outlet_a.name, self.cashier.name, client_request_id="REQ-001")

		with self.assertRaises(frappe.UniqueValidationError):
			make_order(self.outlet_a.name, self.cashier.name, client_request_id="REQ-001")

		# Same client_request_id in another outlet is permitted.
		other = make_order(self.outlet_b.name, self.cashier.name, client_request_id="REQ-001")
		self.assertEqual(other.outlet, self.outlet_b.name)

		# Blank/whitespace IDs normalize to NULL and do not collide.
		blank1 = make_order(self.outlet_a.name, self.cashier.name, client_request_id="")
		blank2 = make_order(self.outlet_a.name, self.cashier.name, client_request_id="   ")
		self.assertIsNone(blank1.client_request_id)
		self.assertIsNone(blank2.client_request_id)

	def test_order_hpp_snapshots_and_void_return_reasons(self):
		prod_a = frappe.get_doc(
			{
				"doctype": "POS 2 Product",
				"outlet": self.outlet_a.name,
				"product_name": "Roti Susu",
				"price": 15000,
				"hpp": 7000,
			}
		).insert(ignore_permissions=True)

		order = make_order(
			self.outlet_a.name,
			self.cashier.name,
			order_no="TXN-A-0001",
			subtotal=30000,
			grand_total=30000,
			total_hpp=14000,
			gross_profit=16000,
			restore_stock_on_return=1,
			payment_method_name="Tunai",
			payment_category="Tunai",
			items=[
				{
					"product": prod_a.name,
					"item_name_snapshot": "Roti Susu",
					"qty": 2,
					"unit_price": 15000,
					"unit_hpp_snapshot": 7000,
					"total_hpp": 14000,
					"line_total": 30000,
				}
			],
		)
		order.reload()
		self.assertEqual(order.total_hpp, 14000)
		self.assertEqual(order.gross_profit, 16000)
		self.assertEqual(order.restore_stock_on_return, 1)
		self.assertEqual(order.payment_category, "Tunai")
		self.assertEqual(order.items[0].unit_hpp_snapshot, 7000)
		self.assertEqual(order.items[0].total_hpp, 14000)

		with self.assertRaises(frappe.ValidationError):
			make_order(self.outlet_a.name, self.cashier.name, status="Voided", void_reason="  ")

		voided = make_order(
			self.outlet_a.name,
			self.cashier.name,
			status="Voided",
			void_reason="Salah input pesanan",
		)
		self.assertEqual(voided.status, "Voided")

		with self.assertRaises(frappe.ValidationError):
			make_order(
				self.outlet_a.name,
				self.cashier.name,
				status="Returned",
				is_return=1,
				return_reason="Produk rusak",
			)

		with self.assertRaises(frappe.ValidationError):
			make_order(
				self.outlet_a.name,
				self.cashier.name,
				status="Returned",
				is_return=1,
				return_against=order.name,
				return_reason=" ",
			)

		returned = make_order(
			self.outlet_a.name,
			self.cashier.name,
			status="Returned",
			is_return=1,
			return_against=order.name,
			return_reason="Kemasan rusak",
		)
		self.assertEqual(returned.return_against, order.name)

	def test_published_apk_release_immutable(self):
		release = make_apk_release(101)
		release.apk_file = "/private/files/ropi-pos-2-101-draft.apk"
		release.sha256 = "a" * 64
		release.version_code = 102
		release.save(ignore_permissions=True)

		release.is_published = 1
		release.save(ignore_permissions=True)
		release.reload()
		self.assertIsNotNone(release.published_at)

		mutations = [
			("apk_file", "/private/files/tampered.apk"),
			("sha256", "b" * 64),
			("version_code", 103),
			("is_published", 0),
		]
		for fieldname, value in mutations:
			release.reload()
			setattr(release, fieldname, value)
			with self.assertRaises(
				frappe.ValidationError, msg=f"Published APK allowed changing {fieldname}"
			):
				release.save(ignore_permissions=True)

	def test_published_apk_release_cannot_be_deleted(self):
		draft = make_apk_release(201, is_published=0)
		frappe.delete_doc("POS 2 APK Release", draft.name, ignore_permissions=True)
		self.assertFalse(frappe.db.exists("POS 2 APK Release", draft.name))

		published = make_apk_release(202, is_published=1)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("POS 2 APK Release", published.name, ignore_permissions=True)
		self.assertTrue(frappe.db.exists("POS 2 APK Release", published.name))

		# Even if in-memory flag is cleared, DB-backed guard still blocks deletion.
		published.is_published = 0
		with self.assertRaises(frappe.ValidationError):
			published.on_trash()

	def test_apk_release_min_ota_compatible_validated(self):
		with self.assertRaises(frappe.ValidationError):
			make_apk_release(301, min_ota_compatible=-1)
		with self.assertRaises(frappe.ValidationError):
			make_apk_release(304, min_ota_compatible=2_147_483_648)
		with self.assertRaises(frappe.ValidationError):
			make_apk_release(2_147_483_648)
		with self.assertRaises(frappe.ValidationError):
			make_apk_release(305, version_name="1" * 65)

		release = make_apk_release(302, min_ota_compatible="2")
		self.assertEqual(release.min_ota_compatible, 2)

		release_zero = make_apk_release(303, min_ota_compatible=None)
		self.assertEqual(release_zero.min_ota_compatible, 0)

	def test_non_training_outlet_with_orders_cannot_be_deleted(self):
		make_order(self.outlet_a.name, self.cashier.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("POS 2 Outlet", self.outlet_a.name, ignore_permissions=True)

		# Flipping in-memory is_training must not bypass the DB-backed trash guard.
		self.outlet_a.is_training = 1
		with self.assertRaises(frappe.ValidationError):
			self.outlet_a.on_trash()

		make_shift(self.outlet_b.name, self.cashier.name)
		with self.assertRaises(frappe.ValidationError):
			frappe.delete_doc("POS 2 Outlet", self.outlet_b.name, ignore_permissions=True)

	def test_training_outlet_with_orders_can_be_deleted(self):
		training = make_outlet("TXN-TRN", "Training Outlet", is_training=1)
		make_order(training.name, self.cashier.name)
		# Directly invoke on_trash to confirm the business guard permits training outlets
		# before Frappe's generic LinkExistsError check runs.
		training.on_trash()

		empty = make_outlet("TXN-EMP", "Empty Outlet", is_training=0)
		frappe.delete_doc("POS 2 Outlet", empty.name, ignore_permissions=True)
		self.assertFalse(frappe.db.exists("POS 2 Outlet", empty.name))

	def test_transaction_metadata_indexes_and_permissions(self):
		for doctype in ("POS 2 Shift", "POS 2 Order", "POS 2 Queue Counter"):
			self.assertEqual(
				frappe.get_meta(doctype).get_field("outlet").set_only_once,
				1,
				f"outlet should be set_only_once on {doctype}",
			)

		order_meta = frappe.get_meta("POS 2 Order")
		for fieldname in ("total_hpp", "gross_profit"):
			self.assertEqual(order_meta.get_field(fieldname).permlevel, 1)

		item_meta = frappe.get_meta("POS 2 Order Item")
		for fieldname in ("unit_hpp_snapshot", "total_hpp"):
			self.assertEqual(item_meta.get_field(fieldname).permlevel, 1)

		cashier_order_perms = [p for p in order_meta.permissions if p.role == ROLE_CASHIER]
		self.assertTrue(cashier_order_perms)
		self.assertFalse(any(p.permlevel == 1 for p in cashier_order_perms))
		self.assertTrue(all(not p.write and not p.delete for p in cashier_order_perms))

		for role in (ROLE_ADMIN, ROLE_MANAGER):
			perm_l1 = [p for p in order_meta.permissions if p.role == role and p.permlevel == 1]
			self.assertTrue(any(p.read and p.write for p in perm_l1))

		apk_meta = frappe.get_meta("POS 2 APK Release")
		self.assertEqual([p for p in apk_meta.permissions if p.role == ROLE_CASHIER], [])
		self.assertEqual([p for p in apk_meta.permissions if p.role == ROLE_MANAGER], [])

		shift_pm_meta = frappe.get_meta("POS 2 Shift Payment")
		self.assertEqual(
			shift_pm_meta.get_field("payment_category").options,
			"Tunai\nTransfer\nE-Wallet\nQRIS\nKartu",
		)

		shift_rows = frappe.db.sql("SHOW INDEX FROM `tabPOS 2 Shift`", as_dict=True)
		shift_index_cols = {}
		for row in shift_rows:
			shift_index_cols.setdefault(row["Key_name"], []).append(
				(row["Seq_in_index"], row["Column_name"])
			)
		self.assertTrue(
			any(
				[col for _, col in sorted(cols)] == ["outlet", "cashier", "status"]
				for cols in shift_index_cols.values()
			),
			f"Missing (outlet, cashier, status) index on tabPOS 2 Shift: {shift_index_cols}",
		)

		order_rows = frappe.db.sql("SHOW INDEX FROM `tabPOS 2 Order`", as_dict=True)
		order_index_cols = {}
		for row in order_rows:
			order_index_cols.setdefault(row["Key_name"], []).append(
				(row["Seq_in_index"], row["Column_name"])
			)
		self.assertTrue(
			any(
				[col for _, col in sorted(cols)] == ["outlet", "shift"]
				for cols in order_index_cols.values()
			),
			f"Missing (outlet, shift) index on tabPOS 2 Order: {order_index_cols}",
		)

		expected_indexes = [
			("POS 2 Order", "pos2_order_outlet_req_uniq", ["outlet", "client_request_id"]),
			("POS 2 Queue Counter", "pos2_queue_outlet_date_uniq", ["outlet", "queue_date"]),
		]
		for doctype, index_name, expected_cols in expected_indexes:
			rows = frappe.db.sql(
				f"SHOW INDEX FROM `tab{doctype}` WHERE Non_unique = 0 AND Key_name = %s",
				(index_name,),
				as_dict=True,
			)
			cols = [r["Column_name"] for r in sorted(rows, key=lambda r: r["Seq_in_index"])]
			self.assertEqual(
				cols,
				expected_cols,
				f"Missing or mismatched unique index {index_name} on tab{doctype}: {rows}",
			)

		# Queue counter uniqueness and outlet immutability.
		q_date = today()
		frappe.get_doc(
			{
				"doctype": "POS 2 Queue Counter",
				"outlet": self.outlet_a.name,
				"queue_date": q_date,
				"last_number": 5,
			}
		).insert(ignore_permissions=True)
		with self.assertRaises(frappe.UniqueValidationError):
			frappe.get_doc(
				{
					"doctype": "POS 2 Queue Counter",
					"outlet": self.outlet_a.name,
					"queue_date": q_date,
					"last_number": 6,
				}
			).insert(ignore_permissions=True)

		qc_b = frappe.get_doc(
			{
				"doctype": "POS 2 Queue Counter",
				"outlet": self.outlet_b.name,
				"queue_date": q_date,
				"last_number": 1,
			}
		).insert(ignore_permissions=True)
		self.assertEqual(qc_b.outlet, self.outlet_b.name)

		shift = make_shift(self.outlet_a.name, self.cashier.name)
		shift.outlet = self.outlet_b.name
		with self.assertRaises(frappe.CannotChangeConstantError):
			shift.save(ignore_permissions=True)

		order = make_order(self.outlet_a.name, self.cashier.name)
		order.outlet = self.outlet_b.name
		with self.assertRaises(frappe.CannotChangeConstantError):
			order.save(ignore_permissions=True)
