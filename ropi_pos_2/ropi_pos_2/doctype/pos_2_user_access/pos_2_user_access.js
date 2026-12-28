frappe.ui.form.on("POS 2 User Access", {
	refresh(frm) {
		frm.add_custom_button(__("Buat Akun POS Baru"), () => open_provision_user_dialog(), __("Aksi Cepat"));

		if (frm.is_new()) {
			frm.dashboard.set_headline(
				__("Gunakan 'Aksi Cepat → Buat Akun POS Baru' untuk membuat User Frappe + Password + Akses POS dalam 1 langkah."),
				"blue"
			);
			return;
		}

		frm.dashboard.set_headline(
			__("Role dapat diubah kapan saja via Role Profile — sistem otomatis menyinkronkan akses Desk/SPA dan modul ROPI POS 2."),
			"blue"
		);

		frm.add_custom_button(
			__("Reset Password & Logout Sesi"),
			() => open_reset_password_dialog(frm),
			__("Aksi Cepat")
		);
	},
});

function open_provision_user_dialog() {
	const d = new frappe.ui.Dialog({
		title: __("Buat Akun Pengguna ROPI POS 2"),
		fields: [
			{ fieldname: "email", fieldtype: "Data", options: "Email", label: __("Email"), reqd: 1 },
			{ fieldname: "full_name", fieldtype: "Data", label: __("Nama Lengkap"), reqd: 1 },
			{
				fieldname: "password",
				fieldtype: "Password",
				label: __("Kata Sandi (min. 8 karakter)"),
				reqd: 1,
			},
			{
				fieldname: "role_profile",
				fieldtype: "Link",
				options: "POS 2 Role Profile",
				label: __("Role Profile"),
				default: "Cashier",
				reqd: 1,
			},
			{
				fieldname: "outlets",
				fieldtype: "Table MultiSelect",
				options: "POS 2 User Access Outlet",
				label: __("Outlet (kosongkan jika role Admin Global)"),
			},
		],
		primary_action_label: __("Buat Akun"),
		primary_action(values) {
			const outlets = (values.outlets || []).map((row) => row.outlet).filter(Boolean);
			frappe.call({
				method: "ropi_pos_2.provisioning.provision_new_pos2_user",
				args: {
					email: values.email,
					full_name: values.full_name,
					password: values.password,
					role_profile: values.role_profile,
					outlets: JSON.stringify(outlets),
				},
				freeze: true,
				callback(r) {
					d.hide();
					const created = r.message;
					frappe.show_alert({
						message: __("Akun {0} berhasil dibuat.", [created?.user || values.email]),
						indicator: "green",
					});
					if (created?.user) {
						frappe.set_route("Form", "POS 2 User Access", created.user);
					}
				},
			});
		},
	});
	d.show();
}

function open_reset_password_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Reset Kata Sandi — {0}", [frm.doc.user]),
		fields: [
			{
				fieldname: "new_password",
				fieldtype: "Password",
				label: __("Kata Sandi Baru (min. 8 karakter)"),
				reqd: 1,
			},
		],
		primary_action_label: __("Simpan & Logout Sesi"),
		primary_action(values) {
			frappe.call({
				method: "ropi_pos_2.provisioning.reset_pos2_user_password",
				args: {
					user: frm.doc.user,
					new_password: values.new_password,
				},
				freeze: true,
				callback() {
					d.hide();
					frappe.show_alert({
						message: __("Kata sandi diperbarui dan seluruh sesi aktif pengguna telah di-logout."),
						indicator: "green",
					});
				},
			});
		},
	});
	d.show();
}
