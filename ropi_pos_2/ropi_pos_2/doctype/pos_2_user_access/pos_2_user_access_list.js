frappe.listview_settings["POS 2 User Access"] = {
	onload(listview) {
		listview.page.add_inner_button(__("Buat Akun POS Baru"), () => {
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
							frappe.show_alert({
								message: __("Akun {0} berhasil dibuat.", [r.message?.user || values.email]),
								indicator: "green",
							});
							listview.refresh();
						},
					});
				},
			});
			d.show();
		});
	},
};
