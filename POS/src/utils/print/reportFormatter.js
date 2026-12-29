import { buildEodHtml } from "./eodFormatter"
import { columnsForPaper, wrapText } from "./escpos"
import {
	createDualWriter,
	escapeHtml,
	formatEodDateTime,
	formatPosMoney,
	formatQtyCompact,
	formatSignedPosMoney,
	isFlagOn,
	resolvePaperWidth,
	safeCount,
	writeTrainingBanner,
} from "./printFormatHelpers"

const MAX_SHIFT_HISTORY_ROWS = 40
const MAX_STOCK_REPORT_ROWS = 60

function formatPeriodLabel(dateFrom, dateTo) {
	const from = String(dateFrom || "").trim()
	const to = String(dateTo || "").trim()
	if (from && to && from !== to) {
		return `${from} s/d ${to}`
	}
	return from || to || "-"
}

function formatPctLabel(value) {
	const num = Number(value || 0)
	if (!Number.isFinite(num)) return "0%"
	return `${num.toFixed(1).replace(".", ",")}%`
}

function createReportCanvas({ title, heading, outlet, paperWidth, training }) {
	const cols = columnsForPaper(paperWidth)
	const writer = createDualWriter(cols)
	const htmlParts = []
	const outletName = outlet.outlet_name || outlet.name || "ROPI POS 2"
	const outletAddress = outlet.address || ""
	const outletPhone = outlet.phone || ""

	const sectionDivider = () => {
		writer.blank().divider("-").blank()
		htmlParts.push(`<hr class="divider">`)
	}
	const subDivider = () => {
		writer.divider("-")
		htmlParts.push(`<hr class="subtotal-divider">`)
	}
	const groupTitle = (label) => {
		writer.align("center").bold(true).wrappedLines(label).bold(false).align("left").blank()
		htmlParts.push(`<div class="group-title">${escapeHtml(label)}</div>`)
	}
	const row = (label, value, { bold = false, sub = false } = {}) => {
		const prefix = sub ? "  " : ""
		const safeVal = String(value ?? "-")
		if (bold) writer.bold(true)
		writer.leftRight(`${prefix}${label}`, safeVal)
		if (bold) writer.bold(false)
		const cls = ["row", bold ? "bold" : "", sub ? "sub" : ""].filter(Boolean).join(" ")
		htmlParts.push(
			`<div class="${cls}"><span>${escapeHtml(label)}</span><span>${escapeHtml(safeVal)}</span></div>`,
		)
	}
	const headRow = (label, value) => {
		const safeVal = String(value || "-")
		if (label.length + 1 + safeVal.length <= cols) {
			writer.leftRight(label, safeVal)
		} else {
			writer.textLine(label)
			for (const line of wrapText(safeVal, cols)) {
				writer.textLine(line.padStart(cols, " "))
			}
		}
		htmlParts.push(
			`<div class="row"><span>${escapeHtml(label)}</span><span>${escapeHtml(safeVal)}</span></div>`,
		)
	}
	const itemRow = (label, value, indent = 0) => {
		const safeVal = String(value ?? "-")
		writer.leftRight(label, safeVal, indent)
		htmlParts.push(
			`<div class="item-row"><span class="name">${escapeHtml(label)}</span><span>${escapeHtml(safeVal)}</span></div>`,
		)
	}
	const noteLine = (text) => {
		writer.wrappedLines(text)
		htmlParts.push(`<div class="note-block">${escapeHtml(text)}</div>`)
	}

	if (training) {
		writeTrainingBanner(writer, htmlParts)
	}

	writer.align("center").bold(true).doubleHeight(true).wrappedLines(heading).doubleHeight(false)
	writer.wrappedLines(outletName).bold(false)
	htmlParts.push(`<div class="center title">${escapeHtml(heading)}</div>`)
	htmlParts.push(`<div class="center company">${escapeHtml(outletName)}</div>`)
	if (outletAddress) {
		writer.wrappedLines(outletAddress)
		htmlParts.push(`<div class="center meta-sub">${escapeHtml(outletAddress)}</div>`)
	}
	if (outletPhone) {
		writer.wrappedLines(outletPhone)
		htmlParts.push(`<div class="center meta-sub">${escapeHtml(outletPhone)}</div>`)
	}
	writer.align("left")

	const finish = () => {
		sectionDivider()
		writer.align("center").textLine("Terima Kasih").align("left")
		htmlParts.push(`<div class="footer">Terima Kasih</div>`)
		if (training) {
			writeTrainingBanner(writer, htmlParts)
		}
		const { text, escposBytes } = writer.finish()
		return {
			text,
			escposBytes,
			html: buildEodHtml({ title, paperWidth, bodyHtml: htmlParts.join("\n") }),
		}
	}

	return {
		cols,
		writer,
		htmlParts,
		sectionDivider,
		subDivider,
		groupTitle,
		row,
		headRow,
		itemRow,
		noteLine,
		finish,
	}
}

export function formatProfitLossReport(report, outlet, options = {}) {
	const safeReport = report || {}
	const pnl = safeReport.pnl || {}
	const safeOutlet = {
		...(outlet || {}),
		outlet_name: safeReport.outlet_name || outlet?.outlet_name || outlet?.name || "ROPI POS 2",
	}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const training = isFlagOn(safeReport.is_training ?? safeOutlet.is_training)
	const period = formatPeriodLabel(
		options.dateFrom || safeReport.date_from,
		options.dateTo || safeReport.date_to,
	)
	const includeExpenses = options.includeExpenses !== false

	const doc = createReportCanvas({
		title: `LABA RUGI ${period}`,
		heading: "LAPORAN LABA RUGI",
		outlet: safeOutlet,
		paperWidth,
		training,
	})

	doc.sectionDivider()
	doc.headRow("Periode", period)
	doc.headRow("Transaksi", String(safeCount(pnl.order_count)))
	doc.headRow("Print Date", formatEodDateTime(options.printedAt || new Date().toISOString()))

	doc.sectionDivider()
	doc.groupTitle("PENDAPATAN")
	doc.row("Penjualan Kotor", formatPosMoney(pnl.gross_sales))
	if (Math.abs(Number(pnl.total_discounts || 0)) >= 0.005) {
		doc.row("Diskon", formatSignedPosMoney(-Math.abs(Number(pnl.total_discounts || 0))))
	}
	if (Math.abs(Number(pnl.total_returns || 0)) >= 0.005) {
		doc.row("Retur Penjualan", formatSignedPosMoney(-Math.abs(Number(pnl.total_returns || 0))))
	}
	doc.subDivider()
	doc.row("Penjualan Bersih", formatPosMoney(pnl.net_sales_excl_tax), { bold: true })

	doc.sectionDivider()
	doc.groupTitle("HPP & LABA KOTOR")
	doc.row("Harga Pokok (HPP)", formatPosMoney(pnl.total_hpp))
	doc.subDivider()
	doc.row("Laba Kotor", formatPosMoney(pnl.gross_profit), { bold: true })
	doc.row("Margin Kotor", formatPctLabel(pnl.gross_margin_pct))

	if (includeExpenses) {
		doc.sectionDivider()
		doc.groupTitle("BEBAN OPERASIONAL")
		const expenses = Array.isArray(pnl.expense_breakdown) ? pnl.expense_breakdown : []
		if (expenses.length) {
			for (const exp of expenses) {
				doc.itemRow(exp.category_name || exp.category || "Lainnya", formatPosMoney(exp.total_amount))
			}
			doc.subDivider()
		}
		doc.row("Total Beban", formatPosMoney(pnl.total_expenses), { bold: true })
	}

	doc.sectionDivider()
	doc.groupTitle("HASIL AKHIR")
	doc.row("LABA BERSIH", formatPosMoney(pnl.net_profit), { bold: true })
	doc.row("Margin Bersih", formatPctLabel(pnl.net_margin_pct))

	return doc.finish()
}

export function formatShiftHistoryReport(report, outlet, options = {}) {
	const safeReport = report || {}
	const summary = safeReport.summary || {}
	const shifts = Array.isArray(safeReport.shifts) ? safeReport.shifts : []
	const payments = Array.isArray(safeReport.payment_breakdown) ? safeReport.payment_breakdown : []
	const safeOutlet = {
		...(outlet || {}),
		outlet_name: safeReport.outlet_name || outlet?.outlet_name || outlet?.name || "ROPI POS 2",
	}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const training = isFlagOn(safeReport.is_training ?? safeOutlet.is_training)
	const period = formatPeriodLabel(
		options.dateFrom || safeReport.date_from,
		options.dateTo || safeReport.date_to,
	)

	const doc = createReportCanvas({
		title: `RIWAYAT SHIFT ${period}`,
		heading: "RIWAYAT SHIFT",
		outlet: safeOutlet,
		paperWidth,
		training,
	})

	doc.sectionDivider()
	doc.headRow("Periode", period)
	doc.headRow(
		"Jumlah Shift",
		`${safeCount(summary.shift_count)} (${safeCount(summary.closed_count)} tutup, ${safeCount(summary.open_count)} buka)`,
	)
	doc.headRow("Print Date", formatEodDateTime(options.printedAt || new Date().toISOString()))

	doc.sectionDivider()
	doc.groupTitle("RINGKASAN")
	doc.row("Penjualan Bersih", formatPosMoney(summary.total_net_sales), { bold: true })
	doc.row("Total Transaksi", String(safeCount(summary.total_orders)))
	doc.row("Total Modal Awal", formatPosMoney(summary.total_opening_cash))
	doc.row("Total Selisih Kas", formatSignedPosMoney(summary.total_cash_difference), { bold: true })
	if (safeCount(summary.diff_shift_count) > 0) {
		doc.row("Shift Berselisih", `${safeCount(summary.diff_shift_count)} shift`)
	}

	if (payments.length) {
		doc.sectionDivider()
		doc.groupTitle("METODE PEMBAYARAN")
		let totalPay = 0
		for (const pm of payments) {
			const amt = Number(pm.net_amount ?? pm.total_amount ?? pm.amount ?? 0)
			totalPay += amt
			doc.row(pm.payment_method_name || pm.payment_category || "-", formatPosMoney(amt))
		}
		doc.subDivider()
		doc.row("Total Pembayaran", formatPosMoney(totalPay), { bold: true })
	}

	doc.sectionDivider()
	doc.groupTitle("DAFTAR SHIFT")
	if (!shifts.length) {
		doc.noteLine("Belum ada riwayat shift pada periode ini.")
	} else {
		const visibleShifts = shifts.slice(0, MAX_SHIFT_HISTORY_ROWS)
		visibleShifts.forEach((row, idx) => {
			if (idx > 0) doc.subDivider()
			const rawLabel = String(row.shift_label || row.shift_slot || "Shift").trim()
			const heading = /^shift\b/i.test(rawLabel) ? rawLabel : `Shift ${rawLabel}`
			const statusLabel = row.status === "Open" ? "Buka" : "Tutup"
			doc.itemRow(heading, statusLabel)
			const cashier = row.cashier_name || row.cashier || "-"
			doc.noteLine(`${cashier} | ${formatEodDateTime(row.opened_at)}`)
			doc.row("Penjualan", formatPosMoney(row.total_net_sales))
			doc.row("Modal Awal", formatPosMoney(row.opening_cash))
			if (row.status === "Closed") {
				doc.row("Selisih Kas", formatSignedPosMoney(row.cash_difference), { bold: true })
			}
		})
		if (shifts.length > visibleShifts.length) {
			doc.subDivider()
			doc.noteLine(`+${shifts.length - visibleShifts.length} shift lainnya tidak ditampilkan.`)
		}
	}

	return doc.finish()
}

export function formatStockReport(report, outlet, options = {}) {
	const safeReport = report || {}
	const summary = safeReport.summary || {}
	const items = Array.isArray(safeReport.items) ? safeReport.items : []
	const safeOutlet = {
		...(outlet || {}),
		outlet_name: safeReport.outlet_name || outlet?.outlet_name || outlet?.name || "ROPI POS 2",
	}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const training = isFlagOn(safeReport.is_training ?? safeOutlet.is_training)
	const lookbackDays = safeCount(options.lookbackDays ?? safeReport.lookback_days ?? 14)

	const doc = createReportCanvas({
		title: `LAPORAN STOK ${lookbackDays}H`,
		heading: "LAPORAN STOK",
		outlet: safeOutlet,
		paperWidth,
		training,
	})

	doc.sectionDivider()
	doc.headRow("Acuan Penjualan", `${lookbackDays} hari`)
	doc.headRow("Print Date", formatEodDateTime(options.printedAt || new Date().toISOString()))

	doc.sectionDivider()
	doc.groupTitle("RINGKASAN STOK")
	doc.row("Produk Dipantau", String(safeCount(summary.total_tracked_products ?? items.length)))
	doc.row("Pesan Hari Ini", String(safeCount(summary.order_today_count)))
	doc.row("Pesan <= 3 Hari", String(safeCount(summary.order_within_3d_count)))
	doc.row("Habis <= 7 Hari", String(safeCount(summary.stockout_within_7d_count)))
	doc.row("Stok Habis", String(safeCount(summary.out_count ?? summary.out_of_stock_count)))
	if (summary.total_stock_value !== undefined && summary.total_stock_value !== null) {
		doc.subDivider()
		doc.row("Nilai Stok", formatPosMoney(summary.total_stock_value), { bold: true })
	}

	doc.sectionDivider()
	doc.groupTitle("DAFTAR STOK")
	if (!items.length) {
		doc.noteLine("Belum ada produk yang melacak stok.")
	} else {
		const visible = items.slice(0, MAX_STOCK_REPORT_ROWS)
		for (const item of visible) {
			const qty = `${formatQtyCompact(item.current_stock ?? 0)} ${item.unit_name || ""}`.trim()
			const daysVal = item.days_of_stock ?? item.days_remaining
			const est =
				item.status === "out" || item.status === "out_of_stock"
					? "Habis"
					: daysVal != null
						? `${Math.round(Number(daysVal))} hr`
						: "Aman"
			doc.itemRow(item.product_name || item.sku || "-", `${qty} (${est})`)
		}
		if (items.length > visible.length) {
			doc.subDivider()
			doc.noteLine(`+${items.length - visible.length} produk lainnya tidak ditampilkan.`)
		}
	}

	return doc.finish()
}
