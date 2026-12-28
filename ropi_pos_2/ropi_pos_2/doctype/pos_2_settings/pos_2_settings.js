frappe.ui.form.on("POS 2 Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Buka ROPI POS 2"), () => {
			window.open("/ropi-pos-2", "_blank");
		});
	},
});
