import { formatDateTime, formatRupiah } from "@/utils/i18n"
import {
	EscPosBuilder,
	columnsForPaper,
	formatTwoColumn,
	wrapText,
} from "./escpos"

const TRAINING_WATERMARK = "*** STRUK TRAINING ***"

export function escapeHtml(value) {
	if (value === null || value === undefined) {
		return ""
	}
	return String(value)
		.replace(/&/g, "&amp;")
		.replace(/</g, "&lt;")
		.replace(/>/g, "&gt;")
		.replace(/"/g, "&quot;")
		.replace(/'/g, "&#39;")
}

export function formatCustomerReceipt(order, outlet, options = {}) {
	const safeOrder = order || {}
	const safeOutlet = outlet || {}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const cols = columnsForPaper(paperWidth)
	const training = isOrderTraining(safeOrder, safeOutlet)
	const writer = createDualWriter(cols)
	const htmlParts = []

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const outletName = safeOutlet.outlet_name || safeOutlet.name || "ROPI POS 2"
	writer.align("center").bold(true).wrappedLines(outletName)
	htmlParts.push(`<div class="center bold title">${escapeHtml(outletName)}</div>`)

	if (safeOutlet.address) {
		writer.bold(false).wrappedLines(safeOutlet.address)
		htmlParts.push(`<div class="center pre-wrap">${escapeHtml(safeOutlet.address)}</div>`)
	}
	if (safeOutlet.phone) {
		writer.bold(false).wrappedLines(safeOutlet.phone)
		htmlParts.push(`<div class="center">${escapeHtml(safeOutlet.phone)}</div>`)
	}
	if (safeOutlet.receipt_header) {
		writer.bold(false).wrappedLines(safeOutlet.receipt_header)
		htmlParts.push(`<div class="center pre-wrap header-note">${escapeHtml(safeOutlet.receipt_header)}</div>`)
	}

	writer.align("left").bold(false).divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	const isReturn = isFlagOn(safeOrder.is_return)
	if (isReturn) {
		writer.align("center").bold(true).textLine("STRUK RETUR").bold(false).align("left")
		htmlParts.push(`<div class="center bold section-title">STRUK RETUR</div>`)
	}

	const orderNo = safeOrder.order_no || safeOrder.name || "-"
	pushMetaRow(writer, htmlParts, "No. Struk", orderNo)

	if (isReturn) {
		const origOrderRef = safeOrder.return_against_order_no || safeOrder.return_against
		if (origOrderRef) {
			pushMetaRow(writer, htmlParts, "Order Asal", origOrderRef)
		}
	}

	const orderTime = formatDateTime(safeOrder.order_datetime)
	if (orderTime) {
		pushMetaRow(writer, htmlParts, "Waktu", orderTime)
	}

	const cashier = safeOrder.cashier_name || safeOrder.cashier
	if (cashier) {
		pushMetaRow(writer, htmlParts, "Kasir", cashier)
	}

	const queueNum = Number(safeOrder.queue_number || 0)
	if (queueNum > 0 && options.showQueueOnSlip !== false) {
		pushMetaRow(writer, htmlParts, "Antrean", `#${queueNum}`)
	}

	pushPartyRows(writer, htmlParts, safeOrder)

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	for (const item of safeOrder.items || []) {
		const itemName = item?.item_name_snapshot || item?.product || item?.package || "-"
		const qtyLabel = formatQty(item?.qty)
		const unitPriceText = formatRupiah(item?.unit_price)
		const lineTotalText = formatRupiah(item?.line_total)

		writer.bold(true).wrappedLines(itemName)
		writer.bold(false).twoColumn(`${qtyLabel} x ${unitPriceText}`, lineTotalText)
		htmlParts.push(
			`<div class="item-block">` +
				`<div class="bold pre-wrap">${escapeHtml(itemName)}</div>` +
				htmlRow(`${qtyLabel} x ${unitPriceText}`, lineTotalText) +
				`</div>`,
		)

		for (const sel of groupPackageSelections(item)) {
			const prefix = sel.count > 1 ? `+ ${sel.count}x ${sel.label}` : `+ ${sel.label}`
			if (sel.extraTotal > 0) {
				const extraText = `+${formatRupiah(sel.extraTotal)}`
				writer.twoColumn(prefix, extraText, "  ")
				htmlParts.push(`<div class="sub">${htmlRow(prefix, extraText)}</div>`)
			} else {
				writer.wrappedLines(prefix, "  ")
				htmlParts.push(`<div class="sub pre-wrap">${escapeHtml(prefix)}</div>`)
			}
		}

		if (item?.item_note) {
			const noteText = `Catatan: ${item.item_note}`
			writer.wrappedLines(noteText, "  ")
			htmlParts.push(`<div class="note pre-wrap">${escapeHtml(noteText)}</div>`)
		}
	}

	if (safeOrder.order_note) {
		const orderNoteText = `Catatan Pesanan: ${safeOrder.order_note}`
		writer.divider("-")
		writer.wrappedLines(orderNoteText)
		htmlParts.push(`<div class="divider"></div>`)
		htmlParts.push(`<div class="note pre-wrap">${escapeHtml(orderNoteText)}</div>`)
	}

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	pushMoneyRow(writer, htmlParts, "Subtotal", formatRupiah(safeOrder.subtotal))

	const discountAmount = Number(safeOrder.discount_amount || 0)
	if (discountAmount !== 0) {
		const label = formatReceiptDiscountLabel(safeOrder.discount_label)
		const discountText = isReturn
			? formatSignedRupiah(-discountAmount)
			: `-${formatRupiah(discountAmount)}`
		pushMoneyRow(writer, htmlParts, label, discountText)
	}

	const serviceAmount = Number(safeOrder.service_charge_amount || 0)
	if (serviceAmount !== 0) {
		const label =
			safeOutlet.service_charge_label || safeOrder.service_charge_label || "Service"
		pushMoneyRow(writer, htmlParts, label, formatRupiah(serviceAmount))
	}

	const taxAmount = Number(safeOrder.tax_amount || 0)
	if (taxAmount !== 0) {
		const label = safeOutlet.tax_label || safeOrder.tax_label || "PB1"
		pushMoneyRow(writer, htmlParts, label, formatRupiah(taxAmount))
	}

	const rounding = Number(safeOrder.rounding_adjustment || 0)
	if (rounding !== 0) {
		pushMoneyRow(writer, htmlParts, "Pembulatan", formatSignedRupiah(rounding))
	}

	writer.divider("-")
	writer.bold(true).twoColumn("TOTAL", formatRupiah(safeOrder.grand_total)).bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(
		`<div class="bold total-row">${htmlRow("TOTAL", formatRupiah(safeOrder.grand_total))}</div>`,
	)

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	const paymentLabel =
		safeOrder.payment_method_name || safeOrder.payment_category || "-"
	pushMetaRow(writer, htmlParts, "Pembayaran", paymentLabel)

	if (safeOrder.payment_category === "Tunai" && !isReturn) {
		pushMoneyRow(writer, htmlParts, "Diterima", formatRupiah(safeOrder.tender_amount))
		pushMoneyRow(writer, htmlParts, "Kembalian", formatRupiah(safeOrder.change_amount))
	}

	if (safeOutlet.receipt_footer) {
		writer.divider("-")
		writer.align("center").wrappedLines(safeOutlet.receipt_footer).align("left")
		htmlParts.push(`<div class="divider"></div>`)
		htmlParts.push(`<div class="center pre-wrap footer-note">${escapeHtml(safeOutlet.receipt_footer)}</div>`)
	}

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const { text, escposBytes } = writer.finish()
	return {
		text,
		escposBytes,
		html: buildThermalHtml({
			title: `Struk ${orderNo}`,
			paperWidth,
			bodyHtml: htmlParts.join("\n"),
		}),
	}
}

export function formatKitchenSlip(order, outlet, options = {}) {
	const safeOrder = order || {}
	const safeOutlet = outlet || {}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const cols = columnsForPaper(paperWidth)
	const training = isOrderTraining(safeOrder, safeOutlet)
	const writer = createDualWriter(cols)
	const htmlParts = []

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	writer.align("center").bold(true).textLine("SLIP DAPUR")
	htmlParts.push(`<div class="center bold title">SLIP DAPUR</div>`)

	const queueNum = Number(safeOrder.queue_number || 0)
	const showQueue = queueNum > 0 && options.showQueueOnSlip !== false
	const orderNo = safeOrder.order_no || safeOrder.name || "-"

	if (showQueue) {
		const queueText = `ANTREAN #${queueNum}`
		writer.doubleSize(true).textLine(queueText).doubleSize(false)
		htmlParts.push(`<div class="center bold queue-box">${escapeHtml(queueText)}</div>`)
		writer.bold(false).wrappedLines(orderNo)
		htmlParts.push(`<div class="center">${escapeHtml(orderNo)}</div>`)
	} else {
		writer.doubleSize(true).wrappedLines(orderNo).doubleSize(false)
		htmlParts.push(`<div class="center bold queue-box">${escapeHtml(orderNo)}</div>`)
	}

	writer.align("left").bold(false).divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	const orderTime = formatDateTime(safeOrder.order_datetime)
	if (orderTime) {
		pushMetaRow(writer, htmlParts, "Waktu", orderTime)
	}

	pushPartyRows(writer, htmlParts, safeOrder)

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	for (const item of safeOrder.items || []) {
		const itemName = item?.item_name_snapshot || item?.product || item?.package || "-"
		const itemLine = `${formatQty(item?.qty)}x ${itemName}`
		writer.bold(true).wrappedLines(itemLine).bold(false)
		htmlParts.push(`<div class="bold kitchen-item pre-wrap">${escapeHtml(itemLine)}</div>`)

		// Kitchen slips intentionally omit all prices and extra charges.
		for (const sel of groupPackageSelections(item)) {
			const line = sel.count > 1 ? `+ ${sel.count}x ${sel.label}` : `+ ${sel.label}`
			writer.wrappedLines(line, "  ")
			htmlParts.push(`<div class="sub pre-wrap">${escapeHtml(line)}</div>`)
		}

		if (item?.item_note) {
			const noteText = `Catatan: ${item.item_note}`
			writer.wrappedLines(noteText, "  ")
			htmlParts.push(`<div class="note pre-wrap">${escapeHtml(noteText)}</div>`)
		}
	}

	if (safeOrder.order_note) {
		const orderNoteText = `Catatan Pesanan: ${safeOrder.order_note}`
		writer.divider("-")
		writer.wrappedLines(orderNoteText)
		htmlParts.push(`<div class="divider"></div>`)
		htmlParts.push(`<div class="note pre-wrap">${escapeHtml(orderNoteText)}</div>`)
	}

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const { text, escposBytes } = writer.finish()
	return {
		text,
		escposBytes,
		html: buildThermalHtml({
			title: `Slip Dapur ${orderNo}`,
			paperWidth,
			bodyHtml: htmlParts.join("\n"),
		}),
	}
}

export function formatShiftClosingReceipt(shift, outlet, options = {}) {
	const safeShift = shift || {}
	const mergedOutlet = { ...(safeShift.outlet_info || {}) }
	for (const [key, value] of Object.entries(outlet || {})) {
		if (value !== undefined && value !== null && value !== "") {
			mergedOutlet[key] = value
		}
	}
	const paperWidth = resolvePaperWidth(options, mergedOutlet)
	const cols = columnsForPaper(paperWidth)
	const training = isFlagOn(mergedOutlet.is_training)
	const writer = createDualWriter(cols)
	const htmlParts = []

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const outletName = mergedOutlet.outlet_name || mergedOutlet.name || "ROPI POS 2"
	writer.align("center").bold(true).wrappedLines(outletName)
	htmlParts.push(`<div class="center bold title">${escapeHtml(outletName)}</div>`)

	if (mergedOutlet.address) {
		writer.bold(false).wrappedLines(mergedOutlet.address)
		htmlParts.push(`<div class="center pre-wrap">${escapeHtml(mergedOutlet.address)}</div>`)
	}
	if (mergedOutlet.phone) {
		writer.bold(false).wrappedLines(mergedOutlet.phone)
		htmlParts.push(`<div class="center">${escapeHtml(mergedOutlet.phone)}</div>`)
	}

	writer.bold(true).textLine("STRUK CLOSING SHIFT").bold(false).align("left")
	htmlParts.push(`<div class="center bold section-title">STRUK CLOSING SHIFT</div>`)

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	const shiftId = safeShift.name || "-"
	pushMetaRow(writer, htmlParts, "Shift", shiftId)
	if (safeShift.shift_label) {
		pushMetaRow(writer, htmlParts, "Label", safeShift.shift_label)
	}
	pushMetaRow(
		writer,
		htmlParts,
		"Status",
		safeShift.status === "Closed" ? "Ditutup" : "Terbuka",
	)
	const cashierLabel = safeShift.cashier_name || safeShift.cashier || "-"
	pushMetaRow(writer, htmlParts, "Kasir", cashierLabel)

	const openedAt = formatDateTime(safeShift.opened_at)
	if (openedAt) {
		pushMetaRow(writer, htmlParts, "Buka", openedAt)
	}
	const closedAt = formatDateTime(safeShift.closed_at)
	if (closedAt) {
		pushMetaRow(writer, htmlParts, "Tutup", closedAt)
	}

	if (isForceClosed(safeShift)) {
		const closedByLabel = safeShift.closed_by_name || safeShift.closed_by
		pushMetaRow(writer, htmlParts, "Ditutup Oleh", closedByLabel)
	}

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)
	pushMoneyRow(writer, htmlParts, "Modal Awal", formatRupiah(safeShift.opening_cash))

	writer.divider("-")
	writer.bold(true).textLine("RINCIAN PEMBAYARAN").bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">RINCIAN PEMBAYARAN</div>`)

	const payments = safeShift.payments || []
	if (payments.length === 0) {
		writer.wrappedLines("Belum ada transaksi pembayaran.")
		htmlParts.push(`<div class="sub">Belum ada transaksi pembayaran.</div>`)
	} else {
		for (const row of payments) {
			const method = row?.payment_method_name || row?.payment_category || "-"
			const category = row?.payment_category || ""
			const label =
				category && row?.payment_method_name && method !== category
					? `${method} (${category})`
					: method
			const countText = `${safeCount(row?.order_count)} trx`
			const totalText = formatRupiah(row?.total_amount)
			writer.wrappedLines(label)
			writer.twoColumn(countText, totalText, "  ")
			htmlParts.push(
				`<div class="item-block">` +
					`<div class="pre-wrap">${escapeHtml(label)}</div>` +
					`<div class="sub">${htmlRow(countText, totalText)}</div>` +
					`</div>`,
			)
		}
	}

	writer.divider("-")
	writer.bold(true).textLine("RINGKASAN PENJUALAN").bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">RINGKASAN PENJUALAN</div>`)

	pushMetaRow(writer, htmlParts, "Jumlah Transaksi", String(Number(safeShift.total_orders || 0)))
	pushMoneyRow(writer, htmlParts, "Penjualan Kotor", formatRupiah(safeShift.total_gross_sales))
	pushMoneyRow(writer, htmlParts, "Diskon", formatRupiah(safeShift.total_discounts))
	pushMoneyRow(writer, htmlParts, "Void", formatRupiah(safeShift.total_voids))
	pushMoneyRow(writer, htmlParts, "Retur", formatRupiah(safeShift.total_returns))
	writer.bold(true).twoColumn("Omzet Bersih", formatRupiah(safeShift.total_net_sales)).bold(false)
	htmlParts.push(
		`<div class="bold total-row">${htmlRow("Omzet Bersih", formatRupiah(safeShift.total_net_sales))}</div>`,
	)

	writer.divider("-")
	writer.bold(true).textLine("REKONSILIASI KAS").bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">REKONSILIASI KAS</div>`)

	pushMoneyRow(writer, htmlParts, "Kas Sistem", formatRupiah(safeShift.expected_cash))
	pushMoneyRow(writer, htmlParts, "Kas Aktual", formatRupiah(safeShift.closing_cash))
	const diffText = formatSignedRupiah(safeShift.cash_difference)
	writer.bold(true).twoColumn("Selisih Kas", diffText).bold(false)
	htmlParts.push(`<div class="bold total-row">${htmlRow("Selisih Kas", diffText)}</div>`)

	if (safeShift.closing_notes) {
		const notesText = `Catatan: ${safeShift.closing_notes}`
		writer.divider("-")
		writer.wrappedLines(notesText)
		htmlParts.push(`<div class="divider"></div>`)
		htmlParts.push(`<div class="note pre-wrap">${escapeHtml(notesText)}</div>`)
	}

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const { text, escposBytes } = writer.finish()
	return {
		text,
		escposBytes,
		html: buildThermalHtml({
			title: `Closing Shift ${shiftId}`,
			paperWidth,
			bodyHtml: htmlParts.join("\n"),
		}),
	}
}

export function formatDailyThermalSummary(summary, outlet, options = {}) {
	const safeSummary = summary || {}
	const safeOutlet = outlet || {}
	const paperWidth = resolvePaperWidth(options, safeOutlet)
	const cols = columnsForPaper(paperWidth)
	const training = isFlagOn(safeSummary.is_training ?? safeOutlet.is_training)
	const writer = createDualWriter(cols)
	const htmlParts = []

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const outletName =
		safeSummary.outlet_name ||
		safeOutlet.outlet_name ||
		safeOutlet.name ||
		safeSummary.outlet ||
		"ROPI POS 2"
	const outletAddress = safeSummary.outlet_address || safeOutlet.address || ""
	const outletPhone = safeSummary.outlet_phone || safeOutlet.phone || ""

	writer.align("center").bold(true).wrappedLines(outletName)
	htmlParts.push(`<div class="center bold title">${escapeHtml(outletName)}</div>`)

	if (outletAddress) {
		writer.bold(false).wrappedLines(outletAddress)
		htmlParts.push(`<div class="center pre-wrap">${escapeHtml(outletAddress)}</div>`)
	}
	if (outletPhone) {
		writer.bold(false).wrappedLines(outletPhone)
		htmlParts.push(`<div class="center">${escapeHtml(outletPhone)}</div>`)
	}

	writer.bold(true).textLine("REKAP HARIAN THERMAL").bold(false).align("left")
	htmlParts.push(`<div class="center bold section-title">REKAP HARIAN THERMAL</div>`)

	writer.divider("-")
	htmlParts.push(`<div class="divider"></div>`)

	const reportDate = safeSummary.date || "-"
	pushMetaRow(writer, htmlParts, "Tanggal", reportDate)
	const printedAt = formatDateTime(safeSummary.printed_at) || safeSummary.printed_at || ""
	if (printedAt) {
		pushMetaRow(writer, htmlParts, "Dicetak", printedAt)
	}
	pushMetaRow(writer, htmlParts, "Transaksi", String(safeCount(safeSummary.order_count)))
	pushMetaRow(writer, htmlParts, "Void", String(safeCount(safeSummary.void_count)))
	pushMetaRow(writer, htmlParts, "Retur", String(safeCount(safeSummary.return_count)))

	const hasHppFields =
		safeSummary.total_hpp !== undefined && safeSummary.total_hpp !== null
	const pnlSectionTitle = hasHppFields ? "RINGKASAN LABA RUGI" : "RINGKASAN PENJUALAN"
	writer.divider("-")
	writer.bold(true).textLine(pnlSectionTitle).bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">${pnlSectionTitle}</div>`)

	pushMoneyRow(writer, htmlParts, "Penjualan Kotor", formatRupiah(safeSummary.gross_sales))
	pushMoneyRow(writer, htmlParts, "Diskon", formatRupiah(safeSummary.total_discounts))
	pushMoneyRow(writer, htmlParts, "Retur", formatRupiah(safeSummary.total_returns))
	pushMoneyRow(writer, htmlParts, "Service Charge", formatRupiah(safeSummary.total_service_charge))
	pushMoneyRow(writer, htmlParts, "Pajak", formatRupiah(safeSummary.total_tax))
	pushMoneyRow(writer, htmlParts, "Pembulatan", formatSignedRupiah(safeSummary.total_rounding))
	pushMoneyRow(writer, htmlParts, "Omzet (excl)", formatRupiah(safeSummary.net_sales_excl_tax))
	pushMoneyRow(writer, htmlParts, "Omzet (incl)", formatRupiah(safeSummary.net_sales_incl_tax))
	if (hasHppFields) {
		pushMoneyRow(writer, htmlParts, "Total HPP", formatRupiah(safeSummary.total_hpp))
		pushMoneyRow(writer, htmlParts, "Laba Kotor", formatRupiah(safeSummary.gross_profit))
	}
	pushMoneyRow(writer, htmlParts, "Pengeluaran", formatRupiah(safeSummary.total_expenses))
	if (hasHppFields) {
		writer.bold(true).twoColumn("LABA BERSIH", formatRupiah(safeSummary.net_profit)).bold(false)
		htmlParts.push(
			`<div class="bold total-row">${htmlRow("LABA BERSIH", formatRupiah(safeSummary.net_profit))}</div>`,
		)
	}

	writer.divider("-")
	writer.bold(true).textLine("METODE PEMBAYARAN").bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">METODE PEMBAYARAN</div>`)

	const methods = Array.isArray(safeSummary.payment_methods) ? safeSummary.payment_methods : []
	if (methods.length === 0) {
		writer.wrappedLines("Belum ada transaksi pembayaran.")
		htmlParts.push(`<div class="sub">Belum ada transaksi pembayaran.</div>`)
	} else {
		for (const row of methods) {
			const method = row?.payment_method_name || row?.payment_category || "-"
			const category = row?.payment_category || ""
			const label =
				category && row?.payment_method_name && method !== category
					? `${method} (${category})`
					: method
			const countText = `${safeCount(row?.order_count)} trx`
			const netText = formatRupiah(row?.net_amount)
			writer.wrappedLines(label)
			writer.twoColumn(countText, netText, "  ")
			htmlParts.push(
				`<div class="item-block">` +
					`<div class="pre-wrap">${escapeHtml(label)}</div>` +
					`<div class="sub">${htmlRow(countText, netText)}</div>` +
					`</div>`,
			)
		}
	}

	writer.divider("-")
	writer.bold(true).textLine("TOP 10 ITEM TERLARIS").bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">TOP 10 ITEM TERLARIS</div>`)

	const topItems = Array.isArray(safeSummary.top_items)
		? safeSummary.top_items.slice(0, 10)
		: []
	if (topItems.length === 0) {
		writer.wrappedLines("Belum ada item terjual.")
		htmlParts.push(`<div class="sub">Belum ada item terjual.</div>`)
	} else {
		for (const item of topItems) {
			const itemName = item?.item_name || "-"
			const qtyText = `${formatQty(item?.qty)}x`
			const revenueText = formatRupiah(item?.revenue)
			writer.wrappedLines(itemName)
			writer.twoColumn(qtyText, revenueText, "  ")
			htmlParts.push(
				`<div class="item-block">` +
					`<div class="pre-wrap">${escapeHtml(itemName)}</div>` +
					`<div class="sub">${htmlRow(qtyText, revenueText)}</div>` +
					`</div>`,
			)
		}
	}

	writer.divider("-")
	writer.bold(true).textLine("RINGKASAN SHIFT").bold(false)
	htmlParts.push(`<div class="divider"></div>`)
	htmlParts.push(`<div class="bold section-title">RINGKASAN SHIFT</div>`)

	const shifts = safeSummary.shifts || {}
	pushMetaRow(writer, htmlParts, "Jumlah Shift", String(safeCount(shifts.shift_count)))
	pushMetaRow(writer, htmlParts, "Shift Terbuka", String(safeCount(shifts.open_count)))
	pushMetaRow(writer, htmlParts, "Shift Ditutup", String(safeCount(shifts.closed_count)))
	pushMoneyRow(writer, htmlParts, "Total Modal Awal", formatRupiah(shifts.total_opening_cash))
	pushMoneyRow(writer, htmlParts, "Total Kas Akhir", formatRupiah(shifts.total_closing_cash))
	const shiftDiffText = formatSignedRupiah(shifts.total_cash_difference)
	writer.bold(true).twoColumn("Selisih Kas", shiftDiffText).bold(false)
	htmlParts.push(`<div class="bold total-row">${htmlRow("Selisih Kas", shiftDiffText)}</div>`)

	if (training) {
		writeTrainingBanner(writer, htmlParts, cols)
	}

	const { text, escposBytes } = writer.finish()
	return {
		text,
		escposBytes,
		html: buildThermalHtml({
			title: `Rekap Harian ${reportDate}`,
			paperWidth,
			bodyHtml: htmlParts.join("\n"),
		}),
	}
}

function createDualWriter(cols) {
	const builder = new EscPosBuilder().init()
	const textLines = []

	const api = {
		align(mode) {
			builder.align(mode)
			return api
		},
		bold(on) {
			builder.bold(on)
			return api
		},
		doubleSize(on) {
			builder.doubleSize(on)
			return api
		},
		textLine(text = "") {
			builder.textLine(text)
			textLines.push(String(text))
			return api
		},
		wrappedLines(text, indent = "") {
			const innerWidth = Math.max(1, cols - indent.length)
			const lines = wrapText(text, innerWidth)
			for (const line of lines) {
				const formatted = line ? `${indent}${line}` : ""
				builder.textLine(formatted)
				textLines.push(formatted)
			}
			return api
		},
		twoColumn(left, right, indent = "") {
			const innerWidth = Math.max(8, cols - indent.length)
			const lines = formatTwoColumn(left, right, innerWidth)
			for (const line of lines) {
				const formatted = `${indent}${line}`
				builder.textLine(formatted)
				textLines.push(formatted)
			}
			return api
		},
		divider(char = "-") {
			const glyph = String(char || "-")[0] || "-"
			const line = glyph.repeat(cols)
			builder.divider(glyph, cols)
			textLines.push(line)
			return api
		},
		finish() {
			builder.feed(3).cut()
			return {
				text: textLines.join("\n"),
				escposBytes: builder.build(),
			}
		},
	}

	return api
}

function writeTrainingBanner(writer, htmlParts) {
	writer.align("center").bold(true).textLine(TRAINING_WATERMARK).bold(false).align("left")
	htmlParts.push(`<div class="center bold training">${escapeHtml(TRAINING_WATERMARK)}</div>`)
}

function pushMetaRow(writer, htmlParts, label, value) {
	writer.twoColumn(label, value)
	htmlParts.push(htmlRow(label, value))
}

function pushMoneyRow(writer, htmlParts, label, formattedValue) {
	writer.twoColumn(label, formattedValue)
	htmlParts.push(htmlRow(label, formattedValue))
}

function pushPartyRows(writer, htmlParts, order) {
	const customer = String(order.customer_name || "").trim()
	const buyer = String(order.buyer_name || "").trim()
	if (customer && buyer && customer !== buyer) {
		pushMetaRow(writer, htmlParts, "Pelanggan", customer)
		pushMetaRow(writer, htmlParts, "Pembeli", buyer)
	} else if (buyer) {
		pushMetaRow(writer, htmlParts, "Pembeli", buyer)
	} else if (customer) {
		pushMetaRow(writer, htmlParts, "Pelanggan", customer)
	}
}

function htmlRow(left, right) {
	return (
		`<div class="row">` +
		`<span class="lbl pre-wrap">${escapeHtml(left)}</span>` +
		`<span class="val">${escapeHtml(right)}</span>` +
		`</div>`
	)
}

function buildThermalHtml({ title, paperWidth, bodyHtml }) {
	const paperMm = paperWidth === "80mm" ? "80mm" : "58mm"
	const contentMm = paperWidth === "80mm" ? "76mm" : "54mm"
	const fontSize = paperWidth === "80mm" ? "12px" : "11px"
	return `<!doctype html>
<html lang="id">
<head>
<meta charset="utf-8">
<title>${escapeHtml(title)}</title>
<style>
@page { size: ${paperMm} auto; margin: 2mm; }
* { box-sizing: border-box; }
body {
	margin: 0;
	padding: 0;
	width: ${contentMm};
	background: #fff;
	color: #000;
	font-family: "Courier New", Courier, ui-monospace, monospace;
	font-size: ${fontSize};
	line-height: 1.35;
	font-variant-numeric: tabular-nums;
}
.receipt { width: 100%; }
.center { text-align: center; }
.bold { font-weight: 700; }
.title { font-size: 1.15em; margin-bottom: 2px; }
.section-title { margin: 2px 0; }
.training { border: 1px dashed #000; padding: 3px 4px; margin: 4px 0; }
.divider { border-top: 1px dashed #000; margin: 5px 0; }
.row { display: flex; justify-content: space-between; align-items: flex-start; gap: 8px; }
.lbl { flex: 1 1 auto; min-width: 0; }
.val { flex: 0 0 auto; white-space: nowrap; text-align: right; font-variant-numeric: tabular-nums; }
.item-block { margin-bottom: 3px; }
.kitchen-item { font-size: 1.08em; margin-top: 3px; }
.sub { padding-left: 10px; }
.note { padding-left: 10px; font-style: italic; }
.header-note, .footer-note { margin-top: 3px; }
.queue-box { font-size: 1.4em; padding: 4px 0; margin: 3px 0; }
.total-row { font-size: 1.08em; }
.pre-wrap { white-space: pre-wrap; word-break: break-word; }
</style>
</head>
<body>
<main class="receipt">
${bodyHtml}
</main>
</body>
</html>`
}

function resolvePaperWidth(options, outlet) {
	if (options?.paperWidth === "80mm" || options?.paperWidth === "58mm") {
		return options.paperWidth
	}
	if (outlet?.receipt_paper_width === "80mm" || outlet?.receipt_paper_width === "58mm") {
		return outlet.receipt_paper_width
	}
	return "58mm"
}

function isFlagOn(value) {
	return value === true || value === 1 || value === "1"
}

function isOrderTraining(order, outlet) {
	if (order && order.is_training_order !== undefined && order.is_training_order !== null) {
		return isFlagOn(order.is_training_order)
	}
	return isFlagOn(outlet?.is_training)
}

function isForceClosed(shift) {
	if (shift.closed_by && shift.cashier) {
		return shift.closed_by !== shift.cashier
	}
	const cashierName = shift.cashier_name || shift.cashier
	if (shift.closed_by_name && cashierName && shift.closed_by_name !== cashierName) {
		return true
	}
	return false
}

function formatReceiptDiscountLabel(rawLabel) {
	const raw = String(rawLabel || "").trim()
	if (!raw || raw.toLowerCase() === "diskon") {
		return "Diskon"
	}
	if (raw.toLowerCase().startsWith("diskon ")) {
		return raw
	}
	return `Diskon (${raw})`
}

function groupPackageSelections(item) {
	const grouped = []
	const byKey = new Map()
	for (const sel of parsePackageSelections(item)) {
		const label = String(sel?.product_name || sel?.product || "").trim()
		if (!label) {
			continue
		}
		const extra = Number(sel?.extra_price || 0)
		const key = `${sel?.product || label}::${extra}`
		const existing = byKey.get(key)
		if (existing) {
			existing.count += 1
			existing.extraTotal += extra
		} else {
			const entry = { label, count: 1, extraTotal: extra }
			byKey.set(key, entry)
			grouped.push(entry)
		}
	}
	return grouped
}

function parsePackageSelections(item) {
	if (Array.isArray(item?.package_selections)) {
		return item.package_selections
	}
	if (typeof item?.package_selections_json === "string" && item.package_selections_json.trim()) {
		try {
			const parsed = JSON.parse(item.package_selections_json)
			return Array.isArray(parsed) ? parsed : []
		} catch {
			return []
		}
	}
	return []
}

function safeCount(value) {
	const numeric = Number(value)
	return Number.isFinite(numeric) ? Math.max(0, Math.trunc(numeric)) : 0
}

function formatQty(value) {
	const numeric = Number(value)
	if (!Number.isFinite(numeric)) {
		return "0"
	}
	if (Number.isInteger(numeric)) {
		return String(numeric)
	}
	return numeric.toLocaleString("id-ID", { maximumFractionDigits: 3 })
}

function formatSignedRupiah(value) {
	const numeric = Math.round(Number(value) || 0)
	if (numeric > 0) {
		return `+${formatRupiah(numeric)}`
	}
	return formatRupiah(numeric)
}
