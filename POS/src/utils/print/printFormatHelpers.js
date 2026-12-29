import ropiReceiptLogo from "@/assets/ropi-receipt-logo.png"
import {
	EscPosBuilder,
	formatLeftRightIndented,
	formatTwoColumn,
	wrapText,
} from "./escpos"

export const TRAINING_WATERMARK = "*** STRUK TRAINING ***"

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

/**
 * Formats currency identically to pos_next thermal receipts:
 * glued Rp symbol, half-up integer rounding (Rp12.000, -Rp1.000, Rp0).
 */
export function formatPosMoney(value) {
	const numeric = Number(value)
	const safe = Number.isFinite(numeric) ? numeric : 0
	const whole = Math.round(Math.abs(safe))
	const sign = safe < 0 && whole !== 0 ? "-" : ""
	const formatted = whole.toString().replace(/\B(?=(\d{3})+(?!\d))/g, ".")
	return `${sign}Rp${formatted}`
}

export function formatSignedPosMoney(value) {
	const numeric = Number(value)
	const safe = Number.isFinite(numeric) ? numeric : 0
	const whole = Math.round(safe)
	if (whole > 0) {
		return `+${formatPosMoney(whole)}`
	}
	return formatPosMoney(whole)
}

export function formatQueuePadded(queueNumber) {
	const n = Number(queueNumber)
	if (!Number.isFinite(n) || n <= 0) {
		return ""
	}
	const whole = Math.trunc(n)
	return whole < 1000 ? String(whole).padStart(3, "0") : String(whole)
}

export function formatQtyCompact(value) {
	const numeric = Number(value)
	if (!Number.isFinite(numeric)) {
		return "0"
	}
	if (Number.isInteger(numeric)) {
		return String(numeric)
	}
	return String(Number(numeric.toFixed(3)))
}

/**
 * Formats order timestamp like pos_next receipt: YYYY-MM-DD HH:mm:ss
 * with fractional seconds dropped so browser and ESC/POS match.
 */
export function formatReceiptTimestamp(value) {
	if (!value) {
		return ""
	}
	const raw = String(value).trim()
	if (!raw) {
		return ""
	}
	return raw.replace("T", " ").replace(/Z$/, "").split(".")[0]
}

/**
 * Formats EOD timestamps like pos_next EOD template: DD/MM/YYYY HH:mm.
 */
export function formatEodDateTime(value) {
	if (!value) {
		return "-"
	}
	const raw = String(value).trim()
	const isoMatch = raw.match(/^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/)
	if (isoMatch) {
		const [, y, m, d, hh, mm] = isoMatch
		return hh && mm ? `${d}/${m}/${y} ${hh}:${mm}` : `${d}/${m}/${y}`
	}
	const parsed = new Date(raw)
	if (Number.isNaN(parsed.getTime())) {
		return raw
	}
	const dd = String(parsed.getDate()).padStart(2, "0")
	const mm = String(parsed.getMonth() + 1).padStart(2, "0")
	const yyyy = parsed.getFullYear()
	const hh = String(parsed.getHours()).padStart(2, "0")
	const mi = String(parsed.getMinutes()).padStart(2, "0")
	return `${dd}/${mm}/${yyyy} ${hh}:${mi}`
}

export function resolveReceiptLogoUrl(outlet = {}, options = {}) {
	if (options.logo === false) {
		return ""
	}
	const candidate = String(options.logoUrl || outlet?.logo || outlet?.outlet_logo || "").trim()
	if (candidate && isSafeImageSrc(candidate)) {
		return candidate
	}
	return ropiReceiptLogo
}

export function resolvePaperWidth(options, outlet) {
	if (options?.paperWidth === "80mm" || options?.paperWidth === "58mm") {
		return options.paperWidth
	}
	if (outlet?.receipt_paper_width === "80mm" || outlet?.receipt_paper_width === "58mm") {
		return outlet.receipt_paper_width
	}
	return "58mm"
}

export function isFlagOn(value) {
	return value === true || value === 1 || value === "1"
}

export function isOrderTraining(order, outlet) {
	if (order && order.is_training_order !== undefined && order.is_training_order !== null) {
		return isFlagOn(order.is_training_order)
	}
	return isFlagOn(outlet?.is_training)
}

export function isForceClosed(shift) {
	if (shift?.closed_by && shift?.cashier) {
		return shift.closed_by !== shift.cashier
	}
	const cashierName = shift?.cashier_name || shift?.cashier
	if (shift?.closed_by_name && cashierName && shift.closed_by_name !== cashierName) {
		return true
	}
	return false
}

export function formatReceiptDiscountLabel(rawLabel) {
	const raw = String(rawLabel || "").trim()
	if (!raw || raw.toLowerCase() === "diskon" || raw.toLowerCase() === "discount") {
		return "Additional Discount"
	}
	if (raw.toLowerCase().startsWith("diskon ") || raw.toLowerCase().startsWith("discount ")) {
		return raw
	}
	return `Discount (${raw})`
}

export function groupPackageSelections(item) {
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

export function safeCount(value) {
	const numeric = Number(value)
	return Number.isFinite(numeric) ? Math.max(0, Math.trunc(numeric)) : 0
}

export function writeTrainingBanner(writer, htmlParts) {
	writer.align("center").bold(true).textLine(TRAINING_WATERMARK).bold(false).align("left")
	htmlParts.push(`<div class="text-center bold training-banner">${escapeHtml(TRAINING_WATERMARK)}</div>`)
}

export function createDualWriter(cols) {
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
		doubleHeight(on) {
			builder.doubleHeight(on)
			return api
		},
		raster(imageData) {
			if (imageData) {
				builder.raster(imageData)
			}
			return api
		},
		blank() {
			builder.textLine("")
			textLines.push("")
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
		leftRight(left, right, indent = 0) {
			const lines = formatLeftRightIndented(left, right, cols, indent)
			for (const line of lines) {
				builder.textLine(line)
				textLines.push(line)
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

function isSafeImageSrc(src) {
	return (
		src.startsWith("data:image/") ||
		src.startsWith("/") ||
		src.startsWith("https://") ||
		src.startsWith("http://")
	)
}
