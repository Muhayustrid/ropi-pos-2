import { formatRupiah, t } from "@/utils/i18n"

const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/

export function isPlainObject(value) {
	return Boolean(value) && typeof value === "object" && !Array.isArray(value)
}

export function parseStrictNumber(
	value,
	{ allowZero = true, allowEmpty = false, defaultValue = 0 } = {},
) {
	if (typeof value === "boolean") {
		return null
	}
	if (value === "" || value === null || value === undefined) {
		return allowEmpty ? defaultValue : null
	}
	if (typeof value === "string" && !value.trim()) {
		return allowEmpty ? defaultValue : null
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return null
	}
	if (!allowZero && numeric === 0) {
		return null
	}
	return numeric
}

export function parseCleanPositiveInt(
	value,
	{ min = 1, max = 500, defaultValue = 100 } = {},
) {
	if (typeof value === "boolean") {
		return null
	}
	if (value === "" || value === null || value === undefined) {
		return defaultValue
	}
	if (typeof value === "string" && !value.trim()) {
		return defaultValue
	}
	const numeric = Number(value)
	if (!Number.isInteger(numeric) || numeric < min || numeric > max) {
		return null
	}
	return numeric
}

export function toFiniteNumber(value, fallback = 0) {
	if (typeof value === "boolean" || value === "" || value === null || value === undefined) {
		return fallback
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) ? numeric : fallback
}

export function roundQty(value) {
	const numeric = toFiniteNumber(value, 0)
	const rounded = Number(numeric.toFixed(9))
	return Object.is(rounded, -0) ? 0 : rounded
}

export function formatQuantity(value) {
	return roundQty(value).toLocaleString("id-ID", { maximumFractionDigits: 9 })
}

export function formatSignedQuantity(value) {
	const clean = roundQty(value)
	if (clean > 0) {
		return `+${formatQuantity(clean)}`
	}
	return formatQuantity(clean)
}

export function formatQuantityWithUnit(value, unitName) {
	const qtyText = formatQuantity(value)
	const cleanUnit = String(unitName || "").trim()
	return cleanUnit ? `${qtyText} ${cleanUnit}` : qtyText
}

export function formatSignedQuantityWithUnit(value, unitName) {
	const qtyText = formatSignedQuantity(value)
	const cleanUnit = String(unitName || "").trim()
	return cleanUnit ? `${qtyText} ${cleanUnit}` : qtyText
}

export function formatSignedRupiah(value) {
	const rounded = Math.round(toFiniteNumber(value, 0))
	if (rounded > 0) {
		return `+${formatRupiah(rounded)}`
	}
	return formatRupiah(rounded)
}

export function qtyToneClass(value) {
	const clean = roundQty(value)
	if (clean > 0) {
		return "qty-positive"
	}
	return clean < 0 ? "qty-negative" : "qty-zero"
}

export function computeWeightedAverageHpp(oldStock, oldHpp, qty, unitCost) {
	const safeStock = toFiniteNumber(oldStock, 0)
	const safeHpp = toFiniteNumber(oldHpp, 0)
	const safeCost = toFiniteNumber(unitCost, 0)
	if (safeStock <= 0) {
		return Math.round(safeCost)
	}
	return Math.round((safeStock * safeHpp + qty * safeCost) / (safeStock + qty))
}

export function validateDateRange(dateFrom, dateTo) {
	const from = String(dateFrom || "").trim()
	const to = String(dateTo || "").trim()
	if (from && !ISO_DATE_RE.test(from)) {
		return t("inventory.invalidDateRange")
	}
	if (to && !ISO_DATE_RE.test(to)) {
		return t("inventory.invalidDateRange")
	}
	if (from && to && to < from) {
		return t("inventory.dateOrderInvalid")
	}
	return ""
}

export function entryTypeMeta(entryType) {
	if (entryType === "Stock In") {
		return { label: t("inventory.typeStockIn"), tone: "success" }
	}
	if (entryType === "Stock Out") {
		return { label: t("inventory.typeStockOut"), tone: "danger" }
	}
	if (entryType === "Production") {
		return { label: t("inventory.typeProduction"), tone: "info" }
	}
	return { label: t("inventory.typeAdjustment"), tone: "info" }
}

export function entryStatusMeta(status) {
	if (status === "Cancelled") {
		return { label: t("inventory.statusCancelled"), tone: "gray" }
	}
	return { label: t("inventory.statusPosted"), tone: "success" }
}

export function voucherTypeLabel(voucherType) {
	if (voucherType === "POS 2 Order") {
		return t("inventory.voucherOrder")
	}
	if (voucherType === "POS 2 Purchase Receipt") {
		return t("inventory.voucherReceipt")
	}
	if (voucherType === "POS 2 Stock Entry") {
		return t("inventory.voucherStockEntry")
	}
	return voucherType || "-"
}

export function hppSourceMeta(source) {
	if (source === "Purchase Receipt") {
		return { label: t("inventory.sourceReceipt"), tone: "info" }
	}
	if (source === "Stock In") {
		return { label: t("inventory.sourceStockIn"), tone: "success" }
	}
	if (source === "Production") {
		return { label: t("inventory.sourceProduction"), tone: "info" }
	}
	return { label: t("inventory.sourceManual"), tone: "warning" }
}
