frappe.ui.form.on("POS 2 Role Profile", {
	refresh(frm) {
		frm.dashboard.clear_headline();
		frm.dashboard.set_headline(
			__("Perubahan hak akses atau izin Desk pada Profil Role ini otomatis disinkronkan ke seluruh akun pengguna yang memakainya."),
			"blue"
		);

		if (frm.is_new()) {
			frm.add_custom_button(__("Templat Admin Outlet"), () => apply_role_preset(frm, "admin_outlet"), __("Isi Templat"));
			frm.add_custom_button(__("Templat Staff Gudang"), () => apply_role_preset(frm, "warehouse"), __("Isi Templat"));
			frm.add_custom_button(__("Templat Kasir"), () => apply_role_preset(frm, "cashier"), __("Isi Templat"));
		}
	},
});

function apply_role_preset(frm, preset) {
	const presets = {
		admin_outlet: {
			is_cashier_role: 0,
			all_outlets: 0,
			allow_desk_access: 1,
			can_sell: 1,
			can_join_shift: 1,
			can_view_hpp: 1,
			can_manage_catalog: 1,
			can_copy_erpnext_items: 0,
			can_manage_global_price_lists: 0,
			can_manage_inventory: 1,
			can_manage_purchasing: 1,
			can_manage_expenses: 1,
			can_view_reports: 1,
			can_manage_outlet_settings: 1,
			can_manage_outlet_users: 1,
			can_manage_global_admin: 0,
		},
		warehouse: {
			is_cashier_role: 0,
			all_outlets: 0,
			allow_desk_access: 0,
			can_sell: 0,
			can_join_shift: 0,
			can_view_hpp: 1,
			can_manage_catalog: 0,
			can_copy_erpnext_items: 0,
			can_manage_global_price_lists: 0,
			can_manage_inventory: 1,
			can_manage_purchasing: 1,
			can_manage_expenses: 0,
			can_view_reports: 1,
			can_manage_outlet_settings: 0,
			can_manage_outlet_users: 0,
			can_manage_global_admin: 0,
		},
		cashier: {
			is_cashier_role: 1,
			all_outlets: 0,
			allow_desk_access: 0,
			can_sell: 1,
			can_join_shift: 0,
			can_view_hpp: 0,
			can_manage_catalog: 0,
			can_copy_erpnext_items: 0,
			can_manage_global_price_lists: 0,
			can_manage_inventory: 0,
			can_manage_purchasing: 0,
			can_manage_expenses: 0,
			can_view_reports: 0,
			can_manage_outlet_settings: 0,
			can_manage_outlet_users: 0,
			can_manage_global_admin: 0,
		},
	};
	const values = presets[preset];
	if (!values) return;
	Object.entries(values).forEach(([key, val]) => frm.set_value(key, val));
}
