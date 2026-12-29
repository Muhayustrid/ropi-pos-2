frappe.ui.form.on("POS 2 APK Release", {
	setup(frm) {
		const field = frm.fields_dict.apk_file;
		if (field && field.df) {
			field.df.make_attachment_public = 0;
			field.df.options = {
				make_attachments_public: 0,
				restrictions: {
					allowed_file_types: [".apk"],
				},
			};
		}
	},

	refresh(frm) {
		if (frm.doc.is_published) {
			frm.set_df_property("apk_file", "read_only", 1);
			frm.set_df_property("is_published", "read_only", 1);
		}
	},

	async apk_file(frm) {
		const fileUrl = (frm.doc.apk_file || "").trim();
		if (!fileUrl) {
			if (!frm.doc.is_published) {
				await frm.set_value({
					version_name: "",
					version_code: 0,
					size_bytes: 0,
					sha256: "",
				});
			}
			return;
		}

		try {
			const res = await frappe.call({
				method: "ropi_pos_2.api.updates.inspect_apk_file",
				args: { file_url: fileUrl },
			});
			const meta = res && res.message;
			if (!meta) return;

			const updates = {
				size_bytes: meta.size_bytes || 0,
				sha256: meta.sha256 || "",
			};
			if (meta.manifest_detected) {
				updates.version_name = meta.version_name || "";
				updates.version_code = meta.version_code || 0;
			}
			await frm.set_value(updates);

			if (meta.already_exists) {
				frappe.show_alert({
					message: __("Version code {0} sudah terdaftar di rilis lain.", [meta.version_code]),
					indicator: "orange",
				});
			} else if (meta.manifest_detected) {
				frappe.show_alert({
					message: __("APK terdeteksi: v{0} (kode {1})", [
						meta.version_name,
						meta.version_code,
					]),
					indicator: "green",
				});
			}
		} catch (err) {
			// Server validation already displays the error dialog; clear invalid attachment on drafts.
			if (!frm.doc.is_published) {
				await frm.set_value({
					apk_file: "",
					version_name: "",
					version_code: 0,
					size_bytes: 0,
					sha256: "",
				});
			}
		}
	},
});
