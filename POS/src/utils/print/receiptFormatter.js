import { columnsForPaper } from "./escpos"
import {
	createDualWriter,
	escapeHtml,
	formatPosMoney,
	formatQtyCompact,
	formatQueuePadded,
	formatReceiptDiscountLabel,
	formatReceiptTimestamp,
	formatSignedPosMoney,
	groupPackageSelections,
	isFlagOn,
	isOrderTraining,
	resolvePaperWidth,
	resolveReceiptLogoUrl,
	writeTrainingBanner,
} from "./printFormatHelpers"
export { escapeHtml } from "./printFormatHelpers"
export { formatDailyThermalSummary, formatShiftClosingReceipt } from "./eodFormatter"

const TOTAL_LABEL_WIDTH = 8

/**
 * Formats a customer sales or return receipt mirroring pos_next_receipt
 * (POS Next Receipt HTML + ESC/POS text/logo layout) for 58mm and 80mm rolls.
 */
export function formatCustomerReceipt(order, outlet, options = {}) {
	const safeOrder = order || {}
	const safeOutlet = outlet || {}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const cols = columnsForPaper(paperWidth)
	const training = isOrderTraining(safeOrder, safeOutlet)
	const isReturn = isFlagOn(safeOrder.is_return)
	const logoUrl = resolveReceiptLogoUrl(safeOutlet, options)
	const writer = createDualWriter(cols)
	const htmlParts = []

	if (training) {
		writeTrainingBanner(writer, htmlParts)
	}

	const queueNum = Number(safeOrder.queue_number || 0)
	if (queueNum > 0 && options.showQueueOnSlip !== false) {
		const padded = formatQueuePadded(queueNum)
		writer.align("center").textLine("NO. ANTRIAN").doubleSize(true).bold(true).textLine(padded)
		writer.doubleSize(false).bold(false).blank()
		htmlParts.push(
			`<div class="text-center queue-block">` +
				`<div class="queue-label">NO. ANTRIAN</div>` +
				`<div class="queue-value">${escapeHtml(padded)}</div>` +
				`</div>`,
		)
	}

	if (logoUrl) {
		if (options.logoRaster) {
			writer.raster(options.logoRaster)
		}
		htmlParts.push(
			`<div class="logo-wrap"><img src="${escapeHtml(logoUrl)}" class="receipt-logo" alt=""></div>`,
		)
	}

	const outletName = safeOutlet.outlet_name || safeOutlet.name || "ROPI POS 2"
	writer.align("center").bold(true).wrappedLines(outletName).bold(false)
	htmlParts.push(`<div class="text-center bold company-line">${escapeHtml(outletName)}</div>`)

	if (safeOutlet.address) {
		writer.wrappedLines(safeOutlet.address)
		htmlParts.push(`<div class="text-center sub-line pre-wrap">${escapeHtml(safeOutlet.address)}</div>`)
	}
	if (safeOutlet.phone) {
		writer.wrappedLines(safeOutlet.phone)
		htmlParts.push(`<div class="text-center sub-line">${escapeHtml(safeOutlet.phone)}</div>`)
	}
	if (safeOutlet.receipt_header) {
		writer.bold(true).wrappedLines(safeOutlet.receipt_header).bold(false)
		htmlParts.push(`<div class="text-center bold sub-line pre-wrap">${escapeHtml(safeOutlet.receipt_header)}</div>`)
	}
	if (isReturn) {
		writer.bold(true).textLine("RETURN").bold(false)
		htmlParts.push(`<div class="text-center bold return-banner">RETURN</div>`)
	}

	writer.align("left").divider("-")
	htmlParts.push(`<div class="divider divider-head"></div>`)

	const infoRows = []
	const orderNo = safeOrder.order_no || safeOrder.name || "-"
	pushReceiptInfoRow(writer, infoRows, "Invoice", orderNo)

	if (isReturn) {
		const origOrderRef = safeOrder.return_against_order_no || safeOrder.return_against
		if (origOrderRef) {
			pushReceiptInfoRow(writer, infoRows, "Origin", origOrderRef)
		}
		if (safeOrder.return_reason) {
			pushReceiptInfoRow(writer, infoRows, "Reason", safeOrder.return_reason)
		}
	}

	const cashier = String(safeOrder.cashier_name || safeOrder.cashier || "").trim()
	if (cashier) {
		pushReceiptInfoRow(writer, infoRows, "Cashier", cashier)
	}

	const timestamp = formatReceiptTimestamp(safeOrder.order_datetime)
	if (timestamp) {
		pushReceiptInfoRow(writer, infoRows, "Date", timestamp)
	}

	pushReceiptPartyRows(writer, infoRows, safeOrder)
	htmlParts.push(`<div class="info-block">${infoRows.join("")}</div>`)

	writer.divider("-")
	htmlParts.push(`<div class="divider divider-head"></div>`)

	let totalQty = 0
	for (const item of safeOrder.items || []) {
		const qtyNum = Number(item?.qty || 0)
		totalQty += qtyNum
		const qtyLabel = formatQtyCompact(qtyNum)
		const itemName = item?.item_name_snapshot || item?.product || item?.package || "-"
		const lineTotal = Number(item?.line_total ?? qtyNum * Number(item?.unit_price || 0))
		const lineTotalText = formatPosMoney(lineTotal)
		const lead = `${qtyLabel}x `

		writer.leftRight(`${lead}${itemName}`, lineTotalText, lead.length)

		const itemHtml = [
			`<div class="item-section">`,
			`<div class="row item-line"><span>${escapeHtml(lead + itemName)}</span><span>${escapeHtml(lineTotalText)}</span></div>`,
		]

		const lineDiscount = Number(item?.line_discount || 0)
		if (lineDiscount > 0) {
			const discText = `-${formatPosMoney(lineDiscount)}`
			writer.leftRight("  Discount", discText, 2)
			itemHtml.push(
				`<div class="row discount-line"><span>Discount</span><span>${escapeHtml(discText)}</span></div>`,
			)
		}

		for (const sel of groupPackageSelections(item)) {
			const qtyPrefix = `- ${sel.count}x `
			if (sel.extraTotal > 0) {
				const extraText = `+${formatPosMoney(sel.extraTotal)}`
				writer.leftRight(`  ${qtyPrefix}${sel.label}`, extraText, 6)
				itemHtml.push(
					`<div class="row pkg-extra-row"><span class="pkg-component"><span>${escapeHtml(`- ${sel.count}x`)}&nbsp;</span><span>${escapeHtml(sel.label)}</span></span><span>${escapeHtml(extraText)}</span></div>`,
				)
			} else {
				writer.leftRight(`  ${qtyPrefix}${sel.label}`, "", 6)
				itemHtml.push(
					`<div class="pkg-component"><span>${escapeHtml(`- ${sel.count}x`)}&nbsp;</span><span>${escapeHtml(sel.label)}</span></div>`,
				)
			}
		}

		if (item?.item_note) {
			const noteText = `Note: ${item.item_note}`
			writer.wrappedLines(noteText, "  ")
			itemHtml.push(`<div class="item-note pre-wrap">${escapeHtml(noteText)}</div>`)
		}

		itemHtml.push(`</div>`)
		htmlParts.push(itemHtml.join(""))
	}

	if (safeOrder.order_note) {
		const orderNoteText = `Note: ${safeOrder.order_note}`
		writer.wrappedLines(orderNoteText)
		htmlParts.push(`<div class="order-note pre-wrap">${escapeHtml(orderNoteText)}</div>`)
	}

	writer.blank()
	const qtyStr = formatQtyCompact(totalQty)
	writer.leftRight("Total Qty:", qtyStr)
	htmlParts.push(
		`<div class="info-row total-qty-row"><span class="info-label">Total Qty</span><span class="info-value">${escapeHtml(qtyStr)}</span></div>`,
	)

	const discountAmount = Number(safeOrder.discount_amount || 0)
	const serviceAmount = Number(safeOrder.service_charge_amount || 0)
	const taxAmount = Number(safeOrder.tax_amount || 0)
	const rounding = Number(safeOrder.rounding_adjustment || 0)
	const hasAdjustments =
		discountAmount !== 0 || serviceAmount !== 0 || taxAmount !== 0 || rounding !== 0

	if (hasAdjustments) {
		const subText = formatPosMoney(safeOrder.subtotal)
		writer.leftRight("Subtotal:", subText)
		htmlParts.push(`<div class="row"><span>Subtotal:</span><span>${escapeHtml(subText)}</span></div>`)
	}
	if (serviceAmount !== 0) {
		const svcLabel = safeOutlet.service_charge_label || safeOrder.service_charge_label || "Service"
		const svcText = formatPosMoney(serviceAmount)
		writer.leftRight(`${svcLabel}:`, svcText)
		htmlParts.push(
			`<div class="row"><span>${escapeHtml(svcLabel)}:</span><span>${escapeHtml(svcText)}</span></div>`,
		)
	}
	if (taxAmount !== 0) {
		const taxLabel = safeOutlet.tax_label || safeOrder.tax_label || "Tax"
		const taxText = formatPosMoney(taxAmount)
		writer.leftRight(`${taxLabel}:`, taxText)
		htmlParts.push(
			`<div class="row"><span>${escapeHtml(taxLabel)}:</span><span>${escapeHtml(taxText)}</span></div>`,
		)
	}
	if (discountAmount !== 0) {
		const discLabel = formatReceiptDiscountLabel(safeOrder.discount_label)
		const discText = isReturn
			? formatSignedPosMoney(-discountAmount)
			: `-${formatPosMoney(Math.abs(discountAmount))}`
		writer.leftRight(`${discLabel}:`, discText)
		htmlParts.push(
			`<div class="row discount-total-row"><span>${escapeHtml(discLabel)}:</span><span>${escapeHtml(discText)}</span></div>`,
		)
	}
	if (rounding !== 0) {
		const roundText = formatSignedPosMoney(rounding)
		writer.leftRight("Pembulatan:", roundText)
		htmlParts.push(
			`<div class="row"><span>Pembulatan:</span><span>${escapeHtml(roundText)}</span></div>`,
		)
	}

	writer.divider("-")
	const totalRows = []
	pushTotalGroupRow(writer, totalRows, "TOTAL", formatPosMoney(safeOrder.grand_total), {
		bold: true,
		isTotal: true,
	})

	const paymentLabel = safeOrder.payment_method_name || safeOrder.payment_category || ""
	if (paymentLabel) {
		const paymentAmount = isReturn
			? Number(safeOrder.grand_total || 0)
			: Number(safeOrder.grand_total || 0)
		pushTotalGroupRow(writer, totalRows, paymentLabel, formatPosMoney(paymentAmount))
	}

	if (isReturn) {
		const refundAbs = Math.abs(Number(safeOrder.tender_amount || safeOrder.grand_total || 0))
		pushTotalGroupRow(writer, totalRows, "Refund", formatPosMoney(refundAbs))
	} else if (safeOrder.payment_category === "Tunai") {
		pushTotalGroupRow(writer, totalRows, "Paid", formatPosMoney(safeOrder.tender_amount))
		pushTotalGroupRow(writer, totalRows, "Change", formatPosMoney(safeOrder.change_amount))
	} else if (Number(safeOrder.grand_total || 0) > 0) {
		pushTotalGroupRow(writer, totalRows, "Paid", formatPosMoney(safeOrder.grand_total))
	}

	htmlParts.push(`<div class="total-group">${totalRows.join("")}</div>`)

	writer.divider("-")
	const footerMessage = String(safeOutlet.receipt_footer || "").trim() || "Thank you"
	writer.align("center").wrappedLines(footerMessage).textLine("Powered by ROPI POS").align("left")
	htmlParts.push(
		`<div class="footer">` +
			`<div class="footer-msg pre-wrap">${escapeHtml(footerMessage)}</div>` +
			`<div class="footer-brand">Powered by ROPI POS</div>` +
			`</div>`,
	)

	if (training) {
		writeTrainingBanner(writer, htmlParts)
	}

	const { text, escposBytes } = writer.finish()
	return {
		text,
		escposBytes,
		logoUrl,
		html: buildReceiptHtml({
			title: `${isReturn ? "Return" : "Receipt"} ${orderNo}`,
			paperWidth,
			bodyHtml: htmlParts.join("\n"),
		}),
	}
}

/**
 * Formats a kitchen/crew slip mirroring pos_next crew_slip.js (ORDER slip):
 * big NO. ANTRIAN, ORDER title, aligned Invoice/Cashier/Date/Customer header,
 * and bold larger item lines with ZERO prices or currency symbols.
 */
export function formatKitchenSlip(order, outlet, options = {}) {
	const safeOrder = order || {}
	const safeOutlet = outlet || {}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const cols = columnsForPaper(paperWidth)
	const training = isOrderTraining(safeOrder, safeOutlet)
	const writer = createDualWriter(cols)
	const htmlParts = []

	if (training) {
		writeTrainingBanner(writer, htmlParts)
	}

	const queueNum = Number(safeOrder.queue_number || 0)
	if (queueNum > 0 && options.showQueueOnSlip !== false) {
		const padded = formatQueuePadded(queueNum)
		writer.align("center").textLine("NO. ANTRIAN").doubleSize(true).bold(true).textLine(padded)
		writer.doubleSize(false).bold(false).blank()
		htmlParts.push(
			`<div class="slip-queue">` +
				`<div class="slip-queue-label">NO. ANTRIAN</div>` +
				`<div class="slip-queue-value">${escapeHtml(padded)}</div>` +
				`</div>`,
		)
	}

	writer.align("center").bold(true).textLine("ORDER").bold(false).align("left")
	htmlParts.push(`<div class="slip-title">ORDER</div>`)

	const orderNo = safeOrder.order_no || safeOrder.name || "-"
	const cashier = String(safeOrder.cashier_name || safeOrder.cashier || "").trim()
	const timestamp = formatReceiptTimestamp(safeOrder.order_datetime)
	const party = String(safeOrder.buyer_name || safeOrder.customer_name || "").trim()

	const headerRows = []
	writer.divider("-")
	pushSlipHeaderRow(writer, headerRows, "Invoice", orderNo)
	if (cashier) pushSlipHeaderRow(writer, headerRows, "Cashier", cashier)
	if (timestamp) pushSlipHeaderRow(writer, headerRows, "Date", timestamp)
	if (party) pushSlipHeaderRow(writer, headerRows, "Customer", party)
	htmlParts.push(`<div class="slip-rule"></div>${headerRows.join("")}`)

	writer.divider("-")
	const itemHtml = []
	for (const item of safeOrder.items || []) {
		const itemName = item?.item_name_snapshot || item?.product || item?.package || "-"
		const lead = `${formatQtyCompact(item?.qty)}x `
		writer.bold(true).doubleHeight(true).leftRight(`${lead}${itemName}`, "", lead.length)
		writer.doubleHeight(false).bold(false)
		itemHtml.push(`<div class="slip-line pre-wrap">${escapeHtml(lead + itemName)}</div>`)

		// Crew/kitchen slips omit all prices and extra charges.
		for (const sel of groupPackageSelections(item)) {
			const compPrefix = `- ${sel.count}x `
			writer.bold(true).leftRight(`  ${compPrefix}${sel.label}`, "", 6).bold(false)
			itemHtml.push(
				`<div class="slip-line slip-pkg-component pre-wrap">${escapeHtml(compPrefix + sel.label)}</div>`,
			)
		}

		if (item?.item_note) {
			const noteText = `Note: ${item.item_note}`
			writer.wrappedLines(noteText, "  ")
			itemHtml.push(`<div class="slip-note pre-wrap">${escapeHtml(noteText)}</div>`)
		}
	}
	htmlParts.push(`<div class="slip-rule"></div>${itemHtml.join("")}`)

	if (safeOrder.order_note) {
		const orderNoteText = `Note: ${safeOrder.order_note}`
		writer.divider("-")
		writer.wrappedLines(orderNoteText)
		htmlParts.push(`<div class="slip-rule"></div><div class="slip-note pre-wrap">${escapeHtml(orderNoteText)}</div>`)
	}

	if (training) {
		writeTrainingBanner(writer, htmlParts)
	}

	const { text, escposBytes } = writer.finish()
	return {
		text,
		escposBytes,
		html: buildCrewSlipHtml({
			title: `Order ${orderNo}`,
			paperWidth,
			bodyHtml: htmlParts.join("\n"),
		}),
	}
}

export function formatTestReceipt(outlet = {}, options = {}) {
	return formatCustomerReceipt(
		{
			order_no: "TEST-0001",
			order_datetime: new Date().toISOString(),
			cashier_name: "Test Printer",
			queue_number: 1,
			items: [
				{
					item_name_snapshot: "Roti Contoh",
					qty: 1,
					unit_price: 15000,
					line_total: 15000,
				},
			],
			subtotal: 15000,
			grand_total: 15000,
			payment_method_name: "Tunai",
			payment_category: "Tunai",
			tender_amount: 20000,
			change_amount: 5000,
		},
		{
			...outlet,
			receipt_footer: outlet?.receipt_footer || "Printer struk siap digunakan.",
		},
		options,
	)
}

export function formatTestKitchenSlip(outlet = {}, options = {}) {
	return formatKitchenSlip(
		{
			order_no: "TEST-0001",
			order_datetime: new Date().toISOString(),
			cashier_name: "Test Dapur",
			queue_number: 1,
			items: [
				{
					item_name_snapshot: "Roti Coklat (Contoh)",
					qty: 2,
					item_note: "Hangatkan",
				},
			],
		},
		outlet,
		options,
	)
}

function pushReceiptInfoRow(writer, htmlRows, label, value) {
	writer.leftRight(`${label}:`, value)
	htmlRows.push(
		`<div class="info-row"><span class="info-label">${escapeHtml(label)}</span><span class="info-value pre-wrap">${escapeHtml(value)}</span></div>`,
	)
}

function pushReceiptPartyRows(writer, htmlRows, order) {
	const buyer = String(order.buyer_name || "").trim()
	const customer = String(order.customer_name || "").trim()
	if (buyer && customer && buyer !== customer) {
		pushReceiptInfoRow(writer, htmlRows, "Customer", customer)
		pushReceiptInfoRow(writer, htmlRows, "Buyer", buyer)
	} else if (buyer) {
		pushReceiptInfoRow(writer, htmlRows, "Buyer", buyer)
	} else if (customer) {
		pushReceiptInfoRow(writer, htmlRows, "Customer", customer)
	}
}

function pushTotalGroupRow(writer, htmlRows, label, formattedAmount, { bold = false, isTotal = false } = {}) {
	const padded = `${String(label).padEnd(TOTAL_LABEL_WIDTH, " ")}:`
	if (bold) writer.bold(true)
	writer.leftRight(padded, formattedAmount)
	if (bold) writer.bold(false)
	const cls = isTotal ? "info-row total-row" : "info-row"
	htmlRows.push(
		`<div class="${cls}"><span class="info-label">${escapeHtml(label)}</span><span class="info-colon">:</span><span class="info-value">${escapeHtml(formattedAmount)}</span></div>`,
	)
}

function pushSlipHeaderRow(writer, htmlRows, label, value) {
	writer.leftRight(`${label}:`, value)
	htmlRows.push(
		`<div class="slip-row"><span class="slip-label">${escapeHtml(label)}</span><span class="slip-value pre-wrap">${escapeHtml(value)}</span></div>`,
	)
}

function buildReceiptHtml({ title, paperWidth, bodyHtml }) {
	const paperMm = paperWidth === "80mm" ? "80mm" : "58mm"
	return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>${escapeHtml(title)}</title>
<style>
@page { size: ${paperMm} auto; margin: 0mm; }
* { box-sizing: border-box; }
body {
	font-family: 'DejaVu Sans', 'Arial', sans-serif;
	font-weight: normal;
	width: ${paperMm};
	max-width: ${paperMm};
	margin: 0 auto;
	padding: 10px 8px 18px;
	font-size: 11px;
	line-height: 1.4;
	color: #000;
	background: #fff;
	font-variant-numeric: tabular-nums;
}
.text-center { text-align: center; }
.bold { font-weight: bold; }
.pre-wrap { white-space: pre-wrap; word-break: break-word; }
.training-banner { border: 1px dashed #000; padding: 3px 4px; margin: 4px 0; }
.queue-block { margin-bottom: 14px; }
.queue-label { font-size: 11px; }
.queue-value { font-size: 26px; font-weight: bold; line-height: 1.1; }
.logo-wrap { text-align: center; margin-bottom: 6px; }
.receipt-logo { display: block; margin: 0 auto; width: 14mm; height: auto; }
.company-line { margin-bottom: 2px; }
.sub-line { font-size: 10px; margin-bottom: 2px; }
.return-banner { margin-top: 2px; letter-spacing: 0.5px; }
.divider { border-top: 2px dashed #333; margin: 6px 0; padding: 0; }
.divider-head { margin-top: 12px; margin-bottom: 4px; }
.info-block { margin-bottom: 4px; line-height: 1.25; }
.info-row { display: flex; margin-bottom: 1px; }
.info-label { min-width: 54px; flex-shrink: 0; }
.info-value::before { content: ": "; }
.total-qty-row { margin-top: 10px; }
.total-group { margin-top: 12px; }
.total-group .info-row { margin: 1px 0; }
.total-group .info-label { padding-right: 4px; }
.total-group .info-colon { width: 4px; flex-shrink: 0; }
.total-group .info-value { flex: 1; text-align: right; }
.total-group .info-value::before { content: ""; }
.row { display: table; width: 100%; margin: 2px 0; }
.row > span:first-child { display: table-cell; text-align: left; width: 62%; word-break: break-word; }
.row > span:last-child { display: table-cell; text-align: right; width: 38%; white-space: nowrap; }
.item-section { margin-bottom: 6px; }
.pkg-component { display: flex; width: 62%; box-sizing: border-box; padding-left: 12px; margin: 2px 0; }
.pkg-component > span:first-child { white-space: nowrap; }
.pkg-extra-row .pkg-component { width: auto; }
.discount-line { color: #28a745; padding-left: 10px; }
.discount-total-row { color: #28a745; }
.item-note, .order-note { padding-left: 10px; font-size: 10px; color: #333; margin-top: 2px; }
.total-row { font-weight: bold; border-top: 2px dashed #000; padding-top: 4px; }
.total-row span { font-weight: bold; }
.footer { border-top: 2px dashed #000; margin-top: 14px; padding-top: 10px; text-align: center; }
.footer-msg { margin-bottom: 4px; }
.footer-brand { color: #000; }
@media print {
	body { width: ${paperMm}; max-width: ${paperMm}; padding: 3mm; }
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

function buildCrewSlipHtml({ title, paperWidth, bodyHtml }) {
	const paperMm = paperWidth === "80mm" ? "80mm" : "58mm"
	return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>${escapeHtml(title)}</title>
<style>
@page { size: ${paperMm} auto; margin: 0mm; }
* { margin: 0; padding: 0; box-sizing: border-box; }
body {
	font-family: 'DejaVu Sans', 'Arial', sans-serif;
	padding: 6px 8px 16px;
	width: ${paperMm};
	max-width: ${paperMm};
	margin: 0 auto;
	font-weight: normal;
	color: #000;
	background: #fff;
	line-height: 1.3;
}
.pre-wrap { white-space: pre-wrap; word-break: break-word; }
.training-banner { text-align: center; font-weight: bold; border: 1px dashed #000; padding: 3px 4px; margin: 4px 0; }
.slip-rule { border-top: 1px dashed #000; margin: 10px 0 4px; }
.slip-title { text-align: center; font-weight: bold; font-size: 11px; margin: 2px 0; }
.slip-queue { text-align: center; margin: 2px 0 6px; }
.slip-queue-label { font-size: 11px; }
.slip-queue-value { font-size: 24px; font-weight: bold; }
.slip-row { display: flex; margin: 1px 0; font-size: 11px; }
.slip-label { min-width: 54px; flex-shrink: 0; }
.slip-value { font-size: 11px; }
.slip-value::before { content: ": "; }
.slip-line { font-size: 14px; font-weight: bold; margin: 4px 0; }
.slip-pkg-component { padding-left: 12px; font-size: 12px; }
.slip-note { padding-left: 12px; font-size: 11px; color: #333; margin-bottom: 4px; }
@media print {
	body { width: ${paperMm}; max-width: ${paperMm}; padding: 2mm; }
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
