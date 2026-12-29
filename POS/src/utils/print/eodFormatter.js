import { columnsForPaper, wrapText } from "./escpos"
import {
	createDualWriter,
	escapeHtml,
	formatEodDateTime,
	formatPosMoney,
	formatQtyCompact,
	formatSignedPosMoney,
	isFlagOn,
	isForceClosed,
	resolvePaperWidth,
	safeCount,
	writeTrainingBanner,
} from "./printFormatHelpers"

/**
 * Formats a POS 2 Shift Closing receipt mirroring pos_next_eod_report (SALES RECAP)
 * line for line for both HTML/browser printing and ESC/POS thermal printing.
 */
export function formatShiftClosingReceipt(shift, outlet, options = {}) {
	const safeShift = shift || {}
	const mergedOutlet = mergeOutletInfo(safeShift.outlet_info, outlet)
	const paperWidth = resolvePaperWidth(options, mergedOutlet)
	const training = isFlagOn(mergedOutlet.is_training)
	const recap = deriveShiftRecap(safeShift)
	const shiftRef = safeShift.shift_label || safeShift.shift_slot || safeShift.name || "-"
	const metaRows = [
		["Cashier", safeShift.cashier_name || safeShift.cashier || "-"],
		["Shift", safeShift.shift_label && safeShift.name && safeShift.shift_label !== safeShift.name
			? `${safeShift.shift_label} (${safeShift.name})`
			: shiftRef],
	]
	if (isForceClosed(safeShift)) {
		metaRows.push(["Closed By", safeShift.closed_by_name || safeShift.closed_by || "-"])
	}
	metaRows.push(
		["Start", formatEodDateTime(safeShift.opened_at)],
		["Closing", formatEodDateTime(safeShift.closed_at)],
		["Print Date", formatEodDateTime(options.printedAt || new Date().toISOString())],
	)

	return renderEodSalesRecap({
		title: `EOD ${safeShift.name || shiftRef}`,
		outletName: mergedOutlet.outlet_name || mergedOutlet.name || "ROPI POS 2",
		outletAddress: mergedOutlet.address || "",
		outletPhone: mergedOutlet.phone || "",
		paperWidth,
		training,
		metaRows,
		recap,
		closingNotes: safeShift.closing_notes || "",
		profitSection: null,
	})
}

/**
 * Formats the Daily Thermal Recap mirroring pos_next_eod_report (SALES RECAP),
 * appending the optional HPP/Profit summary only when total_hpp is permitted.
 */
export function formatDailyThermalSummary(summary, outlet, options = {}) {
	const safeSummary = summary || {}
	const safeOutlet = outlet || {}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const training = isFlagOn(safeSummary.is_training ?? safeOutlet.is_training)
	const outletName =
		safeSummary.outlet_name ||
		safeOutlet.outlet_name ||
		safeOutlet.name ||
		safeSummary.outlet ||
		"ROPI POS 2"
	const recap = deriveDailyRecap(safeSummary)
	const shifts = safeSummary.shifts || {}
	const dateFrom = safeSummary.date_from || ""
	const dateTo = safeSummary.date_to || ""
	const reportDate =
		dateFrom && dateTo && dateFrom !== dateTo
			? `${dateFrom} s/d ${dateTo}`
			: safeSummary.date || dateTo || dateFrom || "-"
	const metaRows = [
		[dateFrom && dateTo && dateFrom !== dateTo ? "Period" : "Date", reportDate],
		["Shift", `${safeCount(shifts.shift_count)} (${safeCount(shifts.closed_count)} tutup, ${safeCount(shifts.open_count)} buka)`],
		["Print Date", formatEodDateTime(safeSummary.printed_at || new Date().toISOString())],
	]
	const hasHpp = safeSummary.total_hpp !== undefined && safeSummary.total_hpp !== null
	const profitSection = hasHpp
		? {
				totalHpp: safeSummary.total_hpp,
				grossProfit: safeSummary.gross_profit,
				totalExpenses: safeSummary.total_expenses,
				netProfit: safeSummary.net_profit,
			}
		: null

	return renderEodSalesRecap({
		title: `SALES RECAP ${reportDate}`,
		outletName,
		outletAddress: safeSummary.outlet_address || safeOutlet.address || "",
		outletPhone: safeSummary.outlet_phone || safeOutlet.phone || "",
		paperWidth,
		training,
		metaRows,
		recap,
		closingNotes: "",
		profitSection,
	})
}

function renderEodSalesRecap({
	title,
	outletName,
	outletAddress,
	outletPhone,
	paperWidth,
	training,
	metaRows,
	recap,
	closingNotes,
	profitSection,
}) {
	const cols = columnsForPaper(paperWidth)
	const writer = createDualWriter(cols)
	const htmlParts = []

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
		if (bold) writer.bold(true)
		writer.leftRight(`${prefix}${label}`, value)
		if (bold) writer.bold(false)
		const cls = ["row", bold ? "bold" : "", sub ? "sub" : ""].filter(Boolean).join(" ")
		htmlParts.push(
			`<div class="${cls}"><span>${escapeHtml(label)}</span><span>${escapeHtml(value)}</span></div>`,
		)
	}
	const headRow = (label, value) => {
		const v = String(value || "-")
		if (label.length + 1 + v.length <= cols) {
			writer.leftRight(label, v)
		} else {
			writer.textLine(label)
			for (const line of wrapText(v, cols)) {
				writer.textLine(line.padStart(cols, " "))
			}
		}
		htmlParts.push(
			`<div class="row"><span>${escapeHtml(label)}</span><span>${escapeHtml(v)}</span></div>`,
		)
	}
	const itemRow = (label, value, indent = 0) => {
		writer.leftRight(label, value, indent)
		htmlParts.push(
			`<div class="item-row"><span class="name">${escapeHtml(label)}</span><span>${escapeHtml(value)}</span></div>`,
		)
	}

	if (training) {
		writeTrainingBanner(writer, htmlParts)
	}

	writer.align("center").bold(true).doubleHeight(true).textLine("SALES RECAP").doubleHeight(false)
	writer.wrappedLines(outletName).bold(false)
	htmlParts.push(`<div class="center title">SALES RECAP</div>`)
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

	sectionDivider()
	for (const [lbl, val] of metaRows) {
		headRow(lbl, val)
	}

	sectionDivider()
	groupTitle("SALES SUMMARY")
	row("Total Sales", formatPosMoney(recap.total_sales))
	row("Total Order", String(safeCount(recap.total_order)))
	row("Average / Order", formatPosMoney(recap.average_per_order))

	sectionDivider()
	groupTitle("CASH SUMMARY")
	const cash = recap.cash || {}
	row("Modal Awal", formatPosMoney(cash.opening_balance))
	row("Cash Payment", formatPosMoney(cash.cash_payment))
	row("Total Expense", formatPosMoney(cash.total_expense))
	row("Cash in Hand", formatPosMoney(cash.cash_in_hand))
	if (cash.expected_cash !== null && cash.expected_cash !== undefined) {
		row("Kas Sistem", formatPosMoney(cash.expected_cash))
	}
	if (cash.cash_difference !== null && cash.cash_difference !== undefined) {
		row("Selisih Kas", formatSignedPosMoney(cash.cash_difference), { bold: true })
	}

	if (recap.expenses?.length) {
		subDivider()
		groupTitle("EXPENSES")
		for (const exp of recap.expenses) {
			const label = String(exp.label || exp.voucher_no || "-")
			const amt = formatPosMoney(exp.amount)
			if (label.length + 1 + amt.length <= cols) {
				itemRow(label, amt)
			} else {
				writer.wrappedLines(label)
				writer.leftRight("", amt)
				htmlParts.push(
					`<div class="item-row"><span class="name">${escapeHtml(label)}</span><span>${escapeHtml(amt)}</span></div>`,
				)
			}
		}
	}

	sectionDivider()
	groupTitle("PAYMENT METHOD")
	const methods = recap.payment_methods || []
	if (methods.length === 0) {
		writer.align("center").textLine("-").align("left")
		htmlParts.push(`<div class="center">-</div>`)
	} else {
		for (const pm of methods) {
			const pmLabel = pm.mode_of_payment || pm.payment_method_name || "-"
			row(pmLabel, formatPosMoney(pm.amount))
		}
	}
	subDivider()
	row("Total Cash", formatPosMoney(recap.total_cash))
	row("Total Non Cash", formatPosMoney(recap.total_non_cash))
	row("GRAND TOTAL", formatPosMoney(recap.methods_grand_total), { bold: true })

	sectionDivider()
	groupTitle("CHARGE")
	row("Service Charge", formatPosMoney(recap.service_charge))
	row("Tax / PPN", formatPosMoney(recap.tax_total))
	if (Math.abs(Number(recap.rounding_total || 0)) >= 0.005) {
		row("Pembulatan", formatSignedPosMoney(recap.rounding_total))
	}

	sectionDivider()
	groupTitle("DISCOUNT")
	const pkgDisc = Number(recap.package_discount || 0)
	const prodDisc = Number(recap.product_discount || 0)
	const invDisc = Number(recap.invoice_discount || 0)
	const hasPkgDisc = Math.abs(pkgDisc) >= 0.005
	const hasProdDisc = Math.abs(prodDisc) >= 0.005
	if (hasPkgDisc) {
		row("Package Discount", formatPosMoney(pkgDisc))
	}
	if (hasProdDisc) {
		row("Product Discount", formatPosMoney(prodDisc))
	}
	if (Math.abs(invDisc) >= 0.005) {
		row("Invoice Discount", formatPosMoney(invDisc))
	}
	row("Payment Discount", formatPosMoney(recap.payment_discount || 0))

	sectionDivider()
	groupTitle("REFUND")
	const refundLabel =
		recap.refund_count == null ? "Total Refund" : `${safeCount(recap.refund_count)}x Refund`
	row(refundLabel, formatPosMoney(recap.refund_total))
	if (safeCount(recap.void_count) > 0 || Math.abs(Number(recap.void_total || 0)) >= 0.005) {
		const voidLabel = safeCount(recap.void_count) > 0 ? `${safeCount(recap.void_count)}x Void` : "Void"
		row(voidLabel, formatPosMoney(recap.void_total))
	}

	sectionDivider()
	groupTitle("SALES BY CATEGORY")
	const categories = recap.categories || []
	if (categories.length > 0) {
		categories.forEach((cat, idx) => {
			if (idx > 0) writer.blank()
			writer.align("center").bold(true).wrappedLines(cat.category || "-").bold(false).align("left")
			const catHtml = [`<div class="category"><div class="category-name">${escapeHtml(cat.category || "-")}</div>`]
			for (const item of cat.items || []) {
				const lead = `${formatQtyCompact(item.qty_net ?? item.qty ?? 0)}x `
				const tag = item.is_package ? " (paket)" : ""
				const fullName = `${lead}${item.item_name || "-"}${tag}`
				const amt = formatPosMoney(item.amount_net ?? item.amount ?? 0)
				writer.leftRight(fullName, amt, lead.length)
				catHtml.push(
					`<div class="item-row"><span class="name">${escapeHtml(fullName)}</span><span>${escapeHtml(amt)}</span></div>`,
				)
				for (const comp of item.components || []) {
					const compLine = `${formatQtyCompact(comp.qty_net ?? comp.qty ?? 0)}x ${comp.item_name || ""}`
					writer.wrappedLines(compLine, "  ")
					catHtml.push(`<div class="component-row">${escapeHtml(compLine)}</div>`)
				}
			}
			catHtml.push(`</div>`)
			htmlParts.push(catHtml.join(""))
		})
	} else {
		writer.align("center").textLine("-").align("left")
		htmlParts.push(`<div class="center">-</div>`)
	}

	sectionDivider()
	groupTitle("SALES BY ITEM")
	const itemsNet = recap.items_net || []
	if (itemsNet.length > 0) {
		for (const item of itemsNet) {
			const lead = `${formatQtyCompact(item.qty_net ?? item.qty ?? 0)}x `
			const fullName = `${lead}${item.item_name || "-"}`
			const amt = formatPosMoney(item.amount_net ?? item.amount ?? 0)
			itemRow(fullName, amt, lead.length)
		}
	} else {
		writer.align("center").textLine("-").align("left")
		htmlParts.push(`<div class="center">-</div>`)
	}

	if (profitSection) {
		sectionDivider()
		groupTitle("PROFIT SUMMARY")
		row("Total HPP", formatPosMoney(profitSection.totalHpp))
		row("Gross Profit", formatPosMoney(profitSection.grossProfit))
		row("Total Expense", formatPosMoney(profitSection.totalExpenses))
		row("NET PROFIT", formatPosMoney(profitSection.netProfit), { bold: true })
	}

	sectionDivider()
	if (hasPkgDisc || hasProdDisc) {
		row("Discount", "")
		if (hasPkgDisc) row("Package", formatPosMoney(-pkgDisc), { sub: true })
		if (hasProdDisc) row("Product", formatPosMoney(-prodDisc), { sub: true })
	}
	row("Total Sales", formatPosMoney(recap.total_sales), { bold: true })

	if (closingNotes) {
		const noteLine = `Catatan: ${closingNotes}`
		subDivider()
		writer.wrappedLines(noteLine)
		htmlParts.push(`<div class="note-block">${escapeHtml(noteLine)}</div>`)
	}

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

function deriveShiftRecap(shift) {
	if (shift.eod_recap && typeof shift.eod_recap === "object") {
		return shift.eod_recap
	}
	const payments = (shift.payments || []).map((row) => {
		const label = row?.payment_method_name || row?.payment_category || "-"
		const cat = row?.payment_category || ""
		return {
			mode_of_payment: label,
			payment_category: cat,
			order_count: safeCount(row?.order_count),
			amount: Number(row?.total_amount || 0),
			is_cash: cat === "Tunai" || label.trim().toLowerCase() === "tunai",
		}
	})
	const totalCash = payments.filter((p) => p.is_cash).reduce((s, p) => s + p.amount, 0)
	const totalNonCash = payments.filter((p) => !p.is_cash).reduce((s, p) => s + p.amount, 0)
	const totalOrders = safeCount(shift.total_orders)
	const totalSales = Number(shift.total_net_sales || 0)
	const cashExpenses = (shift.cash_expenses || []).map((e) => ({
		label: e.description || e.category_name || e.expense_no || "-",
		voucher_no: e.expense_no || "",
		amount: Number(e.amount || 0),
	}))
	return {
		total_sales: totalSales,
		total_order: totalOrders,
		average_per_order: totalOrders > 0 ? Math.round(totalSales / totalOrders) : 0,
		cash: {
			opening_balance: Number(shift.opening_cash || 0),
			cash_payment: totalCash,
			total_expense: Number(shift.total_cash_expenses || 0),
			cash_in_hand: Number(shift.closing_cash || 0),
			expected_cash: shift.blind_closing ? null : shift.expected_cash,
			cash_difference: shift.blind_closing ? null : shift.cash_difference,
		},
		expenses: cashExpenses,
		payment_methods: payments,
		total_cash: totalCash,
		total_non_cash: totalNonCash,
		methods_grand_total: totalCash + totalNonCash,
		service_charge: Number(shift.total_service_charge || 0),
		tax_total: Number(shift.total_tax || 0),
		rounding_total: Number(shift.total_rounding || 0),
		product_discount: 0,
		package_discount: 0,
		invoice_discount: Number(shift.total_discounts || 0),
		payment_discount: 0,
		refund_count: shift.return_count ?? null,
		refund_total: Number(shift.total_returns || 0),
		void_count: shift.void_count ?? 0,
		void_total: Number(shift.total_voids || 0),
		categories: [],
		items_net: [],
	}
}

function deriveDailyRecap(summary) {
	if (summary.eod_recap && typeof summary.eod_recap === "object") {
		return summary.eod_recap
	}
	const payments = (summary.payment_methods || []).map((row) => {
		const label = row?.payment_method_name || row?.payment_category || "-"
		const cat = row?.payment_category || ""
		return {
			mode_of_payment: label,
			payment_category: cat,
			order_count: safeCount(row?.order_count),
			amount: Number(row?.net_amount || 0),
			is_cash: cat === "Tunai" || label.trim().toLowerCase() === "tunai",
		}
	})
	const totalCash = payments.filter((p) => p.is_cash).reduce((s, p) => s + p.amount, 0)
	const totalNonCash = payments.filter((p) => !p.is_cash).reduce((s, p) => s + p.amount, 0)
	const totalOrders = safeCount(summary.order_count)
	const totalSales = Number(summary.net_sales_incl_tax ?? summary.gross_sales ?? 0)
	const shifts = summary.shifts || {}
	const itemsNet = (Array.isArray(summary.top_items) ? summary.top_items.slice(0, 10) : []).map((row) => ({
		item_name: row?.item_name || "-",
		qty_net: Number(row?.qty || 0),
		amount_net: Number(row?.revenue || 0),
	}))
	return {
		total_sales: totalSales,
		total_order: totalOrders,
		average_per_order: totalOrders > 0 ? Math.round(totalSales / totalOrders) : 0,
		cash: {
			opening_balance: Number(shifts.total_opening_cash || 0),
			cash_payment: totalCash,
			total_expense: Number(summary.total_expenses || 0),
			cash_in_hand: Number(shifts.total_closing_cash || 0),
			expected_cash: null,
			cash_difference: shifts.total_cash_difference ?? null,
		},
		expenses: [],
		payment_methods: payments,
		total_cash: totalCash,
		total_non_cash: totalNonCash,
		methods_grand_total: totalCash + totalNonCash,
		service_charge: Number(summary.total_service_charge || 0),
		tax_total: Number(summary.total_tax || 0),
		rounding_total: Number(summary.total_rounding || 0),
		product_discount: 0,
		package_discount: 0,
		invoice_discount: Number(summary.total_discounts || 0),
		payment_discount: 0,
		refund_count: safeCount(summary.return_count),
		refund_total: Number(summary.total_returns || 0),
		void_count: safeCount(summary.void_count),
		void_total: 0,
		categories: [],
		items_net: itemsNet,
	}
}

function mergeOutletInfo(base, overlay) {
	const merged = { ...(base || {}) }
	for (const [key, value] of Object.entries(overlay || {})) {
		if (value !== undefined && value !== null && value !== "") {
			merged[key] = value
		}
	}
	return merged
}

export function buildEodHtml({ title, paperWidth, bodyHtml }) {
	const paperMm = paperWidth === "80mm" ? "80mm" : "58mm"
	return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>${escapeHtml(title)}</title>
<style>
@page { size: ${paperMm} auto; margin: 0mm; }
* { box-sizing: border-box; font-weight: normal; }
body {
	font-family: 'DejaVu Sans', 'Arial', sans-serif;
	font-size: 11px;
	line-height: 1.4;
	color: #000;
	background: #fff;
	width: ${paperMm};
	max-width: ${paperMm};
	margin: 0 auto;
	padding: 10px 8px 24px;
	font-variant-numeric: tabular-nums;
}
.center, .text-center { text-align: center; }
.bold { font-weight: bold; }
.title { font-size: 17px; font-weight: bold; letter-spacing: 1px; }
.company { font-size: 12px; font-weight: bold; margin-top: 2px; }
.meta-sub { font-size: 10px; color: #222; }
.training-banner { border: 1px dashed #000; padding: 3px 4px; margin: 4px 0; font-weight: bold; }
.divider { border: none; border-top: 2px dashed #333; margin: 11px 0; }
.subtotal-divider { border: none; border-top: 1px dashed #333; margin: 8px 0; }
.group-title { text-align: center; font-size: 12px; font-weight: bold; margin: 2px 0 9px; }
.row { display: flex; justify-content: space-between; gap: 8px; }
.row.bold, .row.bold span { font-weight: bold; }
.row.sub { padding-left: 12px; }
.category + .category { margin-top: 10px; }
.category-name { text-align: center; font-size: 12px; font-weight: bold; margin-bottom: 7px; overflow-wrap: anywhere; }
.item-row { display: flex; justify-content: space-between; gap: 8px; }
.item-row .name { flex: 1; min-width: 0; padding-right: 8px; overflow-wrap: anywhere; word-break: break-word; }
.component-row { padding-left: 12px; font-size: 10px; overflow-wrap: anywhere; word-break: break-word; }
.note-block { font-size: 10px; white-space: pre-wrap; word-break: break-word; }
.footer { margin-top: 8px; text-align: center; font-size: 10px; }
@media print {
	body { width: ${paperMm}; max-width: ${paperMm}; padding: 3mm 3mm 8mm; }
}
</style>
</head>
<body>
<main class="receipt">
${bodyHtml}
</main>
</body>
</html>`
}
