import { t } from "@/utils/i18n"
import { toFiniteNumber } from "@/utils/inventoryHelpers"

const DECIMAL_INPUT_RE = /^(?:\d+)(?:\.\d+)?$/

export function orderStatusMeta(status) {
	if (status === "Draft") {
		return { label: t("transactions.statusDraft"), tone: "info" }
	}
	if (status === "Voided") {
		return { label: t("transactions.statusVoided"), tone: "danger" }
	}
	if (status === "Returned") {
		return { label: t("transactions.statusReturned"), tone: "warning" }
	}
	return { label: t("transactions.statusPaid"), tone: "success" }
}

export function formatCustomerDisplay(row) {
	const customer = String(row?.customer_name || "").trim()
	const buyer = String(row?.buyer_name || "").trim()
	if (customer && buyer && customer !== buyer) {
		return `${customer} (${buyer})`
	}
	return customer || buyer || t("transactions.walkIn")
}

export function parsePackageSelections(item) {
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

export function parseReturnQtyInput(rawValue) {
	if (typeof rawValue === "boolean") {
		return { valid: false, value: null, tooManyDecimals: false }
	}
	if (rawValue === null || rawValue === undefined) {
		return { valid: true, value: 0, tooManyDecimals: false }
	}
	const trimmed = String(rawValue).trim().replace(",", ".")
	if (!trimmed) {
		return { valid: true, value: 0, tooManyDecimals: false }
	}
	if (!DECIMAL_INPUT_RE.test(trimmed)) {
		return { valid: false, value: null, tooManyDecimals: false }
	}
	const fraction = trimmed.includes(".") ? trimmed.split(".")[1].replace(/0+$/, "") : ""
	if (fraction.length > 9) {
		return { valid: false, value: null, tooManyDecimals: true }
	}
	const numeric = Number(trimmed)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return { valid: false, value: null, tooManyDecimals: false }
	}
	return { valid: true, value: numeric, tooManyDecimals: false }
}

export function formatEditableQty(value) {
	const numeric = toFiniteNumber(value, 0)
	if (numeric <= 0) {
		return ""
	}
	return numeric.toFixed(9).replace(/\.?0+$/, "")
}
