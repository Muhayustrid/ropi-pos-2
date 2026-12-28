frappe.ui.form.on("POS 2 Supplier", {
	refresh(frm) {
		if (frm.doc.is_global && frm.doc.is_hq_supplier) {
			frm.dashboard.set_headline(
				__("Supplier HQ Global ini otomatis tersedia untuk seluruh Outlet FRC yang terhubung ke ERPNext HQ."),
				"green"
			);
		}
	},
});
