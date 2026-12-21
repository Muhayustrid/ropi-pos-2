import { t } from "@/utils/i18n"

const SHORT_DATE_FORMATTER = new Intl.DateTimeFormat("id-ID", {
	day: "2-digit",
	month: "short",
	year: "numeric",
})

export function toFiniteNumber(value, fallback = 0) {
	if (value === "" || value === null || value === undefined) {
		return fallback
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) ? numeric : fallback
}

export function parseStrictNonNegative(
	value,
	{ allowEmpty = false, defaultValue = 0 } = {},
) {
	if (value === "" || value === null || value === undefined) {
		return allowEmpty ? defaultValue : null
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return null
	}
	return numeric
}

export function parseCleanInteger(
	value,
	{ defaultValue = 0, min = null } = {},
) {
	const normalized = typeof value === "string" ? value.trim() : value
	if (normalized === "" || normalized === null || normalized === undefined) {
		return defaultValue
	}
	const numeric = Number(normalized)
	if (!Number.isInteger(numeric)) {
		return null
	}
	if (min !== null && numeric < min) {
		return null
	}
	return numeric
}

export function formatOptionLabel(label, isActive) {
	return Number(isActive) ? label : `${label} ${t("common.inactiveSuffix")}`
}

export function formatShortDate(value) {
	if (!value) {
		return ""
	}
	const raw = String(value).trim()
	if (!raw) {
		return ""
	}
	// Anchor date-only strings to local midnight so UTC parsing does not shift the day.
	const normalized = /^\d{4}-\d{2}-\d{2}$/.test(raw) ? `${raw}T00:00:00` : raw
	const date = new Date(normalized)
	if (Number.isNaN(date.getTime())) {
		return raw
	}
	return SHORT_DATE_FORMATTER.format(date).replace(/\u00a0/g, " ")
}

export function formatValidityRange(validFrom, validUpto, fallback = "") {
	const from = formatShortDate(validFrom)
	const upto = formatShortDate(validUpto)
	if (from && upto) {
		return `${from} – ${upto}`
	}
	if (from) {
		return t("common.validFromPrefix", { date: from })
	}
	if (upto) {
		return t("common.validUptoPrefix", { date: upto })
	}
	return fallback || t("packages.alwaysValid")
}

export function formatPercent(value) {
	const numeric = toFiniteNumber(value, 0)
	return `${numeric.toLocaleString("id-ID", { maximumFractionDigits: 2 })}%`
}

export function formatDiscountSummary(row, formatRupiah) {
	if (row?.discount_type === "Percentage") {
		const base = formatPercent(row.discount_value)
		const maxAmount = toFiniteNumber(row.max_discount_amount, 0)
		return maxAmount > 0
			? t("promo.discountPercentMax", {
					percent: base,
					max: formatRupiah(maxAmount),
				})
			: base
	}
	return formatRupiah(row?.discount_value)
}

export function assignOptionalField(payload, key, currentValue, previousValue = "") {
	const cleaned = String(currentValue || "").trim()
	if (cleaned) {
		payload[key] = cleaned
	} else if (previousValue) {
		payload[key] = null
	}
}

export function formatByteSize(bytes) {
	const size = Number(bytes)
	if (!Number.isFinite(size) || size < 0) {
		return "0 B"
	}
	if (size >= 1024 * 1024) {
		return `${(size / (1024 * 1024)).toFixed(2)} MB`
	}
	if (size >= 1024) {
		return `${(size / 1024).toFixed(1)} KB`
	}
	return `${Math.round(size)} B`
}
