const POS2_NAMING_TRANSACTIONS = [
	{
		doc_key: "order",
		label: "Pesanan / Faktur",
		default_pattern: ".OUTLET.-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "draft_order",
		label: "Draft Pesanan",
		default_pattern: ".OUTLET.-DRF-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "return_order",
		label: "Retur Pesanan",
		default_pattern: ".OUTLET.-RET-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "stock_entry",
		label: "Transaksi Stok",
		default_pattern: ".OUTLET.-SE-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "production",
		label: "Produksi",
		default_pattern: ".OUTLET.-PRD-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "opname",
		label: "Stock Opname",
		default_pattern: ".OUTLET.-OPN-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "purchase_order",
		label: "Purchase Order",
		default_pattern: "PO-.OUT3.-.YY..MM..DD.-.##",
	},
	{
		doc_key: "purchase_receipt",
		label: "Penerimaan Barang",
		default_pattern: ".OUTLET.-PR-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "purchase_payment",
		label: "Pembayaran Pembelian",
		default_pattern: ".OUTLET.-PAY-.YYYY..MM..DD.-.####",
	},
	{
		doc_key: "expense",
		label: "Pengeluaran",
		default_pattern: ".OUTLET.-EXP-.YYYY..MM..DD.-.####",
	},
];

const POS2_DATE_TO_PATTERN = {
	YYYYMMDD: ".YYYY..MM..DD.",
	YYMMDD: ".YY..MM..DD.",
	YYYYMM: ".YYYY..MM.",
	YYMM: ".YY..MM.",
	None: "",
};

function pos2_structured_row_to_pattern(row, fallback_pattern) {
	if (row && row.series_pattern && String(row.series_pattern).trim()) {
		return String(row.series_pattern).trim().toUpperCase();
	}
	if (!row || row.separator === ".") {
		return fallback_pattern;
	}
	const sep = row.separator === undefined || row.separator === null ? "-" : String(row.separator);
	const outlet_token = Number(row.include_outlet)
		? row.outlet_format === "Short3"
			? ".OUT3."
			: ".OUTLET."
		: "";
	const date_token = POS2_DATE_TO_PATTERN[row.date_format || "None"] || "";
	const prefix = String(row.prefix || "").trim().toUpperCase();
	const ordered =
		row.doc_key === "purchase_order"
			? [prefix, outlet_token, date_token]
			: [outlet_token, prefix, date_token];
	const parts = ordered.filter(Boolean);
	const digits = Math.min(6, Math.max(2, Number(row.digits) || 4));
	const hashes = "." + "#".repeat(digits);
	return parts.length ? `${parts.join(sep)}${sep}${hashes}` : hashes;
}

function pos2_iso_week(dateObj) {
	const d = new Date(Date.UTC(dateObj.getFullYear(), dateObj.getMonth(), dateObj.getDate()));
	const dayNum = d.getUTCDay() || 7;
	d.setUTCDate(d.getUTCDate() + 4 - dayNum);
	const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1));
	return String(Math.ceil(((d - yearStart) / 86400000 + 1) / 7)).padStart(2, "0");
}

function pos2_preview_pattern_local(pattern, sample_outlet = "OUT01") {
	const cleaned = String(pattern || "").trim().toUpperCase();
	if (!cleaned) return "";
	const now = new Date();
	const yyyy = String(now.getFullYear());
	const tokens = {
		OUTLET: sample_outlet,
		OUT3: "OUT",
		ABBR: "OUT",
		YYYY: yyyy,
		YY: yyyy.slice(-2),
		MM: String(now.getMonth() + 1).padStart(2, "0"),
		DD: String(now.getDate()).padStart(2, "0"),
		WW: pos2_iso_week(now),
	};
	let digits = 5;
	const out = [];
	for (const seg of cleaned.split(".")) {
		if (!seg) continue;
		if (/^#+$/.test(seg)) {
			digits = seg.length;
			continue;
		}
		out.push(Object.prototype.hasOwnProperty.call(tokens, seg) ? tokens[seg] : seg);
	}
	return `${out.join("")}${"1".padStart(digits, "0")}`;
}

function pos2_naming_help_html() {
	return `
		<ul>
			<li>${__("Karakter pemisah yang diizinkan adalah '/' dan '-'")}</li>
			<li>
				${__(
					"Atur jumlah digit nomor urut menggunakan titik (.) diikuti tanda pagar (#). Contoh: '.####' untuk 4 digit (0001) atau '.##' untuk 2 digit (01). Rentang 2 sampai 6 digit; jika tidak ditulis, default 5 digit."
				)}
			</li>
			<li>
				${__("Variabel yang didukung (diapit titik '.'):")}
				<ul>
					<li><code>.OUTLET.</code> - ${__("Kode outlet lengkap (contoh: OUT01)")}</li>
					<li><code>.OUT3.</code> / <code>.ABBR.</code> - ${__("Singkatan outlet 3 huruf (contoh: ACH)")}</li>
					<li><code>.YYYY.</code> - ${__("Tahun 4 digit")}</li>
					<li><code>.YY.</code> - ${__("Tahun 2 digit")}</li>
					<li><code>.MM.</code> - ${__("Bulan 2 digit")}</li>
					<li><code>.DD.</code> - ${__("Tanggal 2 digit")}</li>
					<li><code>.WW.</code> - ${__("Minggu ke- dalam tahun")}</li>
				</ul>
			</li>
		</ul>
		${__("Contoh:")}
		<ul>
			<li><code>.OUTLET.-.YYYY..MM..DD.-.####</code></li>
			<li><code>PO-.OUT3.-.YY..MM..DD.-.##</code></li>
			<li><code>INV-.YYYY.-.MM.-.####</code></li>
			<li><code>PR-.ABBR.-.YY..MM..DD.###</code></li>
		</ul>
		<br>
	`;
}

function pos2_badge_class() {
	return document.documentElement.getAttribute("data-theme") === "dark"
		? "badge-dark"
		: "badge-light";
}

function pos2_series_cell_html(pattern) {
	const badge_class = pos2_badge_class();
	const preview = pos2_preview_pattern_local(pattern);
	return `
		<div style="display: flex; flex-wrap: wrap; align-items: center; gap: 4px 8px;">
			<span class="badge ${badge_class}"
				style="margin: 0; font-family: monospace; font-weight: normal; white-space: nowrap;">
				${frappe.utils.escape_html(pattern)}
			</span>
			<span class="text-muted small" style="font-family: monospace; white-space: nowrap;">
				${frappe.utils.escape_html(preview)}
			</span>
		</div>
	`;
}

function pos2_get_pattern_map(frm) {
	const by_key = {};
	for (const row of frm.doc.naming_series || []) {
		if (row.doc_key && !by_key[row.doc_key]) {
			by_key[row.doc_key] = row;
		}
	}
	const map = {};
	for (const item of POS2_NAMING_TRANSACTIONS) {
		map[item.doc_key] = pos2_structured_row_to_pattern(
			by_key[item.doc_key],
			item.default_pattern
		);
	}
	return map;
}

function pos2_apply_pattern_to_form(frm, doc_key, new_pattern, digits) {
	const current_map = pos2_get_pattern_map(frm);
	current_map[doc_key] = new_pattern;

	const existing_by_key = {};
	for (const row of frm.doc.naming_series || []) {
		if (row.doc_key && !existing_by_key[row.doc_key]) {
			existing_by_key[row.doc_key] = row;
		}
	}

	frm.clear_table("naming_series");
	for (const item of POS2_NAMING_TRANSACTIONS) {
		const prev = existing_by_key[item.doc_key] || {};
		const pattern = current_map[item.doc_key] || item.default_pattern;
		const row = frm.add_child("naming_series");
		row.doc_key = item.doc_key;
		row.series_pattern = pattern;
		row.prefix = prev.prefix || "";
		row.include_outlet = prev.include_outlet !== undefined ? prev.include_outlet : 1;
		row.outlet_format = prev.outlet_format || (item.doc_key === "purchase_order" ? "Short3" : "Full");
		row.date_format = prev.date_format || (item.doc_key === "purchase_order" ? "YYMMDD" : "YYYYMMDD");
		row.separator = prev.separator !== undefined ? prev.separator : "-";
		row.digits =
			item.doc_key === doc_key && digits
				? digits
				: prev.digits || (item.doc_key === "purchase_order" ? 2 : 4);
	}
	frm.refresh_field("naming_series");
}

function pos2_open_naming_dialog(frm, item, current_pattern, $wrapper) {
	const dialog = new frappe.ui.Dialog({
		title: __("{0} Naming Series", [__(item.label)]),
		size: "medium",
		fields: [
			{
				fieldtype: "Data",
				fieldname: "series_pattern",
				label: __("Series"),
				reqd: 1,
				default: current_pattern,
			},
			{
				fieldtype: "Data",
				fieldname: "preview",
				label: __("Preview"),
				read_only: 1,
				default: pos2_preview_pattern_local(current_pattern),
			},
			{
				fieldtype: "Section Break",
				label: __("Aturan Penulisan Series"),
				collapsible: 1,
			},
			{
				fieldtype: "HTML",
				fieldname: "rules_html",
			},
		],
		secondary_action_label: __("Reset Default"),
		secondary_action: () => {
			dialog.set_value("series_pattern", item.default_pattern);
			dialog.set_value("preview", pos2_preview_pattern_local(item.default_pattern));
		},
		primary_action_label: __("Update"),
		primary_action: async (values) => {
			const raw_pattern = String(values.series_pattern || "").trim().toUpperCase();
			if (!raw_pattern) {
				frappe.msgprint(__("Format series wajib diisi."));
				return;
			}
			const was_dirty = frm.is_dirty();
			try {
				const res = await frappe.call({
					method: "ropi_pos_2.api.admin.preview_naming_series",
					args: {
						doc_key: item.doc_key,
						series_pattern: raw_pattern,
					},
					freeze: true,
				});
				const normalized = res.message?.series_pattern || raw_pattern;
				const digits = res.message?.digits || 4;
				pos2_apply_pattern_to_form(frm, item.doc_key, normalized, digits);
				$wrapper
					.find(`.pos2-series-cell-${frappe.scrub(item.doc_key)}`)
					.html(pos2_series_cell_html(normalized));
				dialog.hide();

				if (!was_dirty) {
					await frm.save();
					frappe.show_alert({
						message: __("Penomoran {0} berhasil diperbarui", [__(item.label)]),
						indicator: "green",
					});
				} else {
					frappe.show_alert({
						message: __("Format series diperbarui. Klik Simpan untuk menyimpan semua perubahan."),
						indicator: "blue",
					});
				}
			} catch {
				// Server validation error is already shown by frappe.call.
			}
		},
	});

	dialog.fields_dict.rules_html.$wrapper.html(pos2_naming_help_html());
	const $input = dialog.fields_dict.series_pattern.$input;
	if ($input) {
		$input.css("font-family", "monospace");
		$input.on("input", () => {
			const val = String($input.val() || "").trim().toUpperCase();
			dialog.set_value("preview", pos2_preview_pattern_local(val));
		});
	}
	dialog.show();
}

function pos2_render_naming_series_table(frm) {
	const field = frm.get_field("naming_series_html");
	if (!field || !field.$wrapper) return;

	const $wrapper = field.$wrapper;
	const pattern_map = pos2_get_pattern_map(frm);

	const rows_html = POS2_NAMING_TRANSACTIONS.map(
		(item) => `
			<tr>
				<td style="width: 28%; padding: 8px 12px; vertical-align: middle; background-color: var(--card-bg);">
					${frappe.utils.escape_html(__(item.label))}
				</td>
				<td class="pos2-series-cell-${frappe.scrub(item.doc_key)}"
					style="width: 67%; padding: 8px 12px; border-left: 1px solid var(--border-color); white-space: normal; vertical-align: middle; background-color: var(--card-bg);">
					${pos2_series_cell_html(pattern_map[item.doc_key])}
				</td>
				<td class="text-center"
					style="width: 5%; padding: 8px 12px; border-left: 1px solid var(--border-color); vertical-align: middle; background-color: var(--card-bg);">
					<a class="btn-link pos2-configure-btn"
						data-doc-key="${frappe.utils.escape_html(item.doc_key)}"
						title="${__("Ubah Series")}"
						style="cursor: pointer; color: var(--text-muted);">
						${frappe.utils.icon("pencil", "sm")}
					</a>
				</td>
			</tr>
		`
	).join("");

	$wrapper.html(`
		<div class="form-grid" style="margin-bottom: 24px;">
			<table class="table" style="margin: 0;">
				<thead class="grid-heading-row" style="background-color: var(--subtle-fg);">
					<tr>
						<td style="width: 28%; padding: 8px 12px; text-align: left;">
							${__("Transaction")}
						</td>
						<td colspan="2"
							style="width: 72%; padding: 8px 12px; text-align: left; border-left: 1px solid var(--border-color);">
							${__("Current Series")}
						</td>
					</tr>
				</thead>
				<tbody class="naming-series-table-rows">
					${rows_html}
				</tbody>
			</table>
		</div>
	`);

	$wrapper.off("click", ".pos2-configure-btn").on("click", ".pos2-configure-btn", (e) => {
		e.preventDefault();
		const doc_key = $(e.currentTarget).attr("data-doc-key");
		const item = POS2_NAMING_TRANSACTIONS.find((t) => t.doc_key === doc_key);
		if (!item) return;
		const latest_map = pos2_get_pattern_map(frm);
		pos2_open_naming_dialog(frm, item, latest_map[doc_key], $wrapper);
	});

	if (frm._pos2_theme_observer) {
		frm._pos2_theme_observer.disconnect();
	}
	frm._pos2_theme_observer = new MutationObserver(() => {
		const badge_class = pos2_badge_class();
		$wrapper
			.find(".badge")
			.removeClass("badge-light badge-dark")
			.addClass(badge_class);
	});
	frm._pos2_theme_observer.observe(document.documentElement, {
		attributes: true,
		attributeFilter: ["data-theme"],
	});
}

frappe.ui.form.on("POS 2 Settings", {
	refresh(frm) {
		frm.add_custom_button(__("Buka ROPI POS 2"), () => {
			window.open("/ropi-pos-2", "_blank");
		});
		pos2_render_naming_series_table(frm);
	},
});
