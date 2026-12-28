frappe.ui.form.on("POS 2 Outlet", {
	setup(frm) {
		configure_hq_link_fields(frm);
	},

	hq_bridge_mode(frm) {
		configure_hq_link_fields(frm);
	},

	refresh(frm) {
		configure_hq_link_fields(frm);
		frm.add_custom_button(__("Aktifkan Outlet FRC"), () => open_frc_activation_dialog(frm), __("Aksi Cepat"));

		if (frm.is_new()) {
			frm.dashboard.set_headline(
				__("Outlet baru otomatis mendapat metode bayar default (Tunai, QRIS, Transfer), satuan, dan kategori dasar."),
				"blue"
			);
			return;
		}

		render_readiness_banner(frm);

		frm.add_custom_button(__("Buka ROPI POS 2"), () => {
			window.open("/ropi-pos-2", "_blank");
		});

		if (frm.doc.hq_bridge_mode && frm.doc.hq_bridge_mode !== "Off") {
			frm.add_custom_button(__("Tes Koneksi HQ"), () => run_hq_connection_test(frm), __("Aksi Cepat"));
		}

		frm.add_custom_button(__("Duplikat Katalog"), () => open_duplicate_dialog(frm), __("Aksi Cepat"));

		if (frm.doc.is_training) {
			frm.add_custom_button(__("Isi Data Latihan (Seed)"), () => run_seed_training(frm), __("Training"));
			frm.add_custom_button(__("Reset Data Latihan"), () => open_reset_training_dialog(frm), __("Training"));
		}
	},
});

function configure_hq_link_fields(frm) {
	const is_remote = frm.doc.hq_bridge_mode === "Remote REST API";
	const pl_field = frm.fields_dict.hq_price_list;
	if (pl_field && pl_field.df && pl_field.df.fieldtype === "Link") {
		pl_field.df.ignore_link_validation = is_remote ? 1 : 0;
		frm.set_query("hq_price_list", () => ({
			filters: { enabled: 1, selling: 1 },
		}));
	}
	const cust_field = frm.fields_dict.hq_customer_name;
	if (cust_field && cust_field.df && cust_field.df.fieldtype === "Link") {
		cust_field.df.ignore_link_validation = is_remote ? 1 : 0;
		frm.set_query("hq_customer_name", () => ({
			filters: { disabled: 0 },
		}));
	}
}

function render_readiness_banner(frm) {
	frappe.call({
		method: "ropi_pos_2.provisioning.get_outlet_readiness",
		args: { outlet: frm.doc.name },
		callback(r) {
			const data = r.message;
			if (!data) return;
			if (data.ready) {
				frm.dashboard.set_headline(__("Outlet siap jualan di Kasir ROPI POS 2."), "green");
				return;
			}
			const missing = (data.checks || [])
				.filter((c) => !c.done)
				.map((c) => c.label)
				.join(" · ");
			frm.dashboard.set_headline(
				__("Outlet belum siap transaksi — lengkapi: {0}", [missing]),
				"orange"
			);
		},
	});
}

function run_hq_connection_test(frm) {
	frappe.call({
		method: "ropi_pos_2.api.admin.test_hq_connection",
		args: { outlet: frm.doc.name },
		freeze: true,
		freeze_message: __("Menguji koneksi HQ…"),
		callback(r) {
			const res = r.message || {};
			if (res.ok) {
				frappe.msgprint({
					title: __("Koneksi HQ Berhasil"),
					indicator: "green",
					message: __("Mode: {0}<br>Gudang HQ: {1}<br>Sample Item: {2}<br>Price List: {3}", [
						frappe.utils.escape_html(res.mode || "-"),
						res.warehouse_count || 0,
						res.sample_item_count || 0,
						frappe.utils.escape_html(res.price_list || "-"),
					]),
				});
			} else {
				frappe.msgprint({
					title: __("Koneksi HQ Gagal"),
					indicator: "red",
					message: frappe.utils.escape_html(res.error || "Gagal terhubung ke HQ."),
				});
			}
		},
	});
}

function open_frc_activation_dialog(frm) {
	frappe.call({
		method: "ropi_pos_2.api.admin.list_frc_customers",
		args: { status: "unregistered" },
		freeze: true,
		callback(r) {
			const data = r.message || {};
			if (!data.available) {
				frappe.msgprint(__("DocType Customer ERPNext tidak tersedia di site ini."));
				return;
			}
			const items = (data.items || []).filter((it) => !it.erpnext_disabled);
			if (!items.length) {
				frappe.msgprint(__("Semua Customer FRC aktif sudah terdaftar di ROPI POS 2."));
				return;
			}
			const d = new frappe.ui.Dialog({
				title: __("Aktifkan Outlet FRC dari ERPNext"),
				fields: [
					{
						fieldname: "customer",
						fieldtype: "Select",
						label: __("Pilih Customer FRC"),
						options: items.map((it) => ({
							label: `${it.customer_name} (${it.customer_id})`,
							value: it.customer_id,
						})),
						reqd: 1,
					},
				],
				primary_action_label: __("Aktifkan"),
				primary_action(values) {
					frappe.call({
						method: "ropi_pos_2.api.admin.set_frc_outlet_access",
						args: { customer: values.customer, enabled: 1 },
						freeze: true,
						callback(resp) {
							d.hide();
							const outlet = resp.message?.outlet;
							frappe.show_alert({
								message: __("Outlet FRC berhasil diaktifkan."),
								indicator: "green",
							});
							if (outlet?.name) {
								frappe.set_route("Form", "POS 2 Outlet", outlet.name);
							} else {
								frm.reload_doc();
							}
						},
					});
				},
			});
			d.show();
		},
	});
}

function open_duplicate_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Duplikat Katalog dari {0}", [frm.doc.outlet_name || frm.doc.name]),
		fields: [
			{
				fieldname: "target_outlet",
				fieldtype: "Link",
				label: __("Outlet Tujuan"),
				options: "POS 2 Outlet",
				reqd: 1,
				get_query: () => ({ filters: [["name", "!=", frm.doc.name]] }),
			},
			{
				fieldname: "include_suppliers",
				fieldtype: "Check",
				label: __("Sertakan Supplier Lokal"),
				default: 0,
			},
			{
				fieldname: "include_promos",
				fieldtype: "Check",
				label: __("Sertakan Promo"),
				default: 0,
			},
		],
		primary_action_label: __("Duplikat Sekarang"),
		primary_action(values) {
			frappe.call({
				method: "ropi_pos_2.api.admin.duplicate_outlet_catalog",
				args: {
					source_outlet: frm.doc.name,
					target_outlet: values.target_outlet,
					include_suppliers: values.include_suppliers ? 1 : 0,
					include_promos: values.include_promos ? 1 : 0,
				},
				freeze: true,
				callback(r) {
					d.hide();
					const copied = r.message?.copied || {};
					frappe.msgprint({
						title: __("Duplikat Katalog Selesai"),
						indicator: "green",
						message: __("Produk: {0}, Paket: {1}, Kategori: {2}, Metode Bayar: {3}", [
							copied.products || 0,
							copied.packages || 0,
							copied.categories || 0,
							copied.payment_methods || 0,
						]),
					});
				},
			});
		},
	});
	d.show();
}

function run_seed_training(frm) {
	frappe.confirm(
		__("Isi data contoh (produk, paket, kategori, pembayaran, stok awal 50) untuk outlet training ini?"),
		() => {
			frappe.call({
				method: "ropi_pos_2.api.admin.seed_training_data",
				args: { outlet: frm.doc.name },
				freeze: true,
				callback(r) {
					const created = r.message?.created || {};
					frappe.show_alert({
						message: __("Data latihan dibuat ({0} produk, {1} paket).", [
							created.products || 0,
							created.packages || 0,
						]),
						indicator: "green",
					});
					render_readiness_banner(frm);
				},
			});
		}
	);
}

function open_reset_training_dialog(frm) {
	const d = new frappe.ui.Dialog({
		title: __("Reset Outlet Training"),
		fields: [
			{
				fieldname: "confirm_outlet_code",
				fieldtype: "Data",
				label: __("Ketik kode outlet ({0}) untuk konfirmasi", [frm.doc.name]),
				reqd: 1,
			},
			{
				fieldname: "reset_catalog",
				fieldtype: "Check",
				label: __("Reset & isi ulang katalog contoh juga"),
				default: 0,
			},
		],
		primary_action_label: __("Reset Data Training"),
		primary_action(values) {
			frappe.call({
				method: "ropi_pos_2.api.admin.reset_training_data",
				args: {
					outlet: frm.doc.name,
					confirm_outlet_code: values.confirm_outlet_code,
					reset_catalog: values.reset_catalog ? 1 : 0,
				},
				freeze: true,
				callback() {
					d.hide();
					frappe.show_alert({
						message: __("Data training berhasil direset."),
						indicator: "green",
					});
					frm.reload_doc();
				},
			});
		},
	});
	d.show();
}
