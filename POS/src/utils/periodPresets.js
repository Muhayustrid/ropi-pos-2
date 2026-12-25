export const PERIOD_PRESETS = Object.freeze([
	{ key: "today", labelKey: "transactions.periodToday" },
	{ key: "7d", labelKey: "transactions.period7d" },
	{ key: "30d", labelKey: "transactions.period30d" },
	{ key: "monthly", labelKey: "transactions.periodMonthly" },
	{ key: "custom", labelKey: "transactions.periodRange" },
])

export function toIsoDate(date) {
	const d = date instanceof Date ? date : new Date(date)
	const y = d.getFullYear()
	const m = String(d.getMonth() + 1).padStart(2, "0")
	const day = String(d.getDate()).padStart(2, "0")
	return `${y}-${m}-${day}`
}

export function currentMonthIso(now = new Date()) {
	const d = now instanceof Date ? now : new Date(now)
	return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`
}

export function resolvePresetRange(presetKey, { month = "", customFrom = "", customTo = "", now = new Date() } = {}) {
	const ref = now instanceof Date ? new Date(now.getTime()) : new Date(now)
	if (presetKey === "today") {
		const iso = toIsoDate(ref)
		return { dateFrom: iso, dateTo: iso }
	}
	if (presetKey === "7d") {
		const start = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate() - 6)
		return { dateFrom: toIsoDate(start), dateTo: toIsoDate(ref) }
	}
	if (presetKey === "30d") {
		const start = new Date(ref.getFullYear(), ref.getMonth(), ref.getDate() - 29)
		return { dateFrom: toIsoDate(start), dateTo: toIsoDate(ref) }
	}
	if (presetKey === "monthly") {
		const rawMonth = month || currentMonthIso(ref)
		const [yearStr, monthStr] = String(rawMonth).split("-")
		const year = Number(yearStr)
		const mon = Number(monthStr)
		if (year > 0 && mon >= 1 && mon <= 12) {
			const first = new Date(year, mon - 1, 1)
			const last = new Date(year, mon, 0)
			return { dateFrom: toIsoDate(first), dateTo: toIsoDate(last) }
		}
	}
	return {
		dateFrom: String(customFrom || ""),
		dateTo: String(customTo || ""),
	}
}

export function extractIsoDate(value) {
	if (!value) {
		return ""
	}
	const str = String(value).trim()
	const match = str.match(/^(\d{4}-\d{2}-\d{2})/)
	return match ? match[1] : ""
}

export function dateRangeOverlaps(validFrom, validUpto, periodFrom, periodTo) {
	const start = extractIsoDate(validFrom)
	const end = extractIsoDate(validUpto)
	const pFrom = extractIsoDate(periodFrom)
	const pTo = extractIsoDate(periodTo)

	if (!pFrom && !pTo) {
		return true
	}
	if (!start && !end) {
		return true
	}
	if (start && pTo && start > pTo) {
		return false
	}
	if (end && pFrom && end < pFrom) {
		return false
	}
	return true
}
