import { formatRupiah, t } from "@/utils/i18n"
import { toFiniteNumber } from "@/utils/inventoryHelpers"
import { formatShortDate } from "@/utils/masterHelpers"
import { todayIsoDate } from "@/utils/purchasingHelpers"

export const PERIOD_PRESETS = Object.freeze(["today", "last7", "last30", "month", "custom"])

const ISO_DATE_RE = /^(\d{4})-(\d{2})-(\d{2})$/
const CHART_COLOR_SALES = "#0070cc"
const CHART_COLOR_EXPENSES = "#d97706"
const CHART_COLOR_PROFIT = "#059669"
const CHART_COLOR_LOSS = "#dc2626"

export function isValidIsoDate(value) {
	const text = String(value || "").trim()
	const match = ISO_DATE_RE.exec(text)
	if (!match) {
		return false
	}
	const year = Number(match[1])
	const month = Number(match[2])
	const day = Number(match[3])
	if (!Number.isInteger(year) || !Number.isInteger(month) || !Number.isInteger(day)) {
		return false
	}
	const parsed = new Date(year, month - 1, day)
	return (
		parsed.getFullYear() === year &&
		parsed.getMonth() === month - 1 &&
		parsed.getDate() === day
	)
}

export function validateRequiredDateRange(dateFrom, dateTo) {
	const from = String(dateFrom || "").trim()
	const to = String(dateTo || "").trim()
	if (!from || !to) {
		return t("reports.dateRangeRequired")
	}
	if (!isValidIsoDate(from) || !isValidIsoDate(to)) {
		return t("reports.invalidDateFormat")
	}
	if (to < from) {
		return t("reports.dateOrderInvalid")
	}
	return ""
}

export function computePresetDates(preset, baseDateIso = todayIsoDate()) {
	const base = isValidIsoDate(baseDateIso) ? baseDateIso.trim() : todayIsoDate()
	const [year, month, day] = base.split("-").map(Number)
	if (preset === "today") {
		return { dateFrom: base, dateTo: base }
	}
	if (preset === "last7") {
		return { dateFrom: formatLocalIsoDate(new Date(year, month - 1, day - 6)), dateTo: base }
	}
	if (preset === "last30") {
		return { dateFrom: formatLocalIsoDate(new Date(year, month - 1, day - 29)), dateTo: base }
	}
	if (preset === "month") {
		return { dateFrom: formatLocalIsoDate(new Date(year, month - 1, 1)), dateTo: base }
	}
	return null
}

export function safeFilenameSegment(value, fallback = "outlet") {
	return (
		String(value || "")
			.toLowerCase()
			.replace(/[^a-z0-9-]+/g, "-")
			.replace(/^-+|-+$/g, "") || fallback
	)
}

export function formatMarginPct(value) {
	const numeric = toFiniteNumber(value, 0)
	const rounded = Number(numeric.toFixed(2))
	const safe = Object.is(rounded, -0) || rounded === 0 ? 0 : rounded
	return `${safe.toLocaleString("id-ID", { maximumFractionDigits: 2 })}%`
}

export function formatCompactAxisAmount(value) {
	const numeric = toFiniteNumber(value, 0)
	if (numeric === 0) {
		return "Rp 0"
	}
	const sign = numeric < 0 ? "-" : ""
	const abs = Math.abs(numeric)
	if (abs >= 1_000_000_000) {
		return `${sign}${formatCompactUnit(abs / 1_000_000_000)} M`
	}
	if (abs >= 1_000_000) {
		return `${sign}${formatCompactUnit(abs / 1_000_000)} jt`
	}
	if (abs >= 1_000) {
		return `${sign}${formatCompactUnit(abs / 1_000)} rb`
	}
	return formatRupiah(numeric)
}

export function stockReportStatusMeta(row) {
	if (!Number(row?.track_stock)) {
		return { label: t("inventory.statusUntracked"), tone: "gray" }
	}
	if (row?.is_out_of_stock) {
		return { label: t("reports.statusOutOfStock"), tone: "danger" }
	}
	if (row?.is_low_stock) {
		return { label: t("reports.statusLowStock"), tone: "warning" }
	}
	return { label: t("inventory.statusSafe"), tone: "success" }
}

/**
 * Computes responsive pure-SVG grouped bar geometry for the daily sales/profit/expense chart.
 * Always returns finite numbers (never NaN) for empty, all-zero, and negative series.
 */
export function buildDailyChartGeometry(dailySeries, options = {}) {
	const baseWidth = finiteOr(options.width, 760)
	const height = finiteOr(options.height, 260)
	const paddingLeft = finiteOr(options.paddingLeft, 72)
	const paddingRight = finiteOr(options.paddingRight, 20)
	const paddingTop = finiteOr(options.paddingTop, 20)
	const paddingBottom = finiteOr(options.paddingBottom, 40)
	const includeExpenses = options.includeExpenses !== false
	const rows = Array.isArray(dailySeries) ? dailySeries.filter((item) => item && typeof item === "object") : []
	const barSeriesCount = includeExpenses ? 3 : 2
	const minSlotWidth = barSeriesCount * 1.5 + 2
	const width = rows.length
		? Math.max(baseWidth, Math.ceil(paddingLeft + paddingRight + rows.length * minSlotWidth))
		: baseWidth
	const plotWidth = Math.max(1, width - paddingLeft - paddingRight)
	const plotHeight = Math.max(1, height - paddingTop - paddingBottom)

	if (!rows.length) {
		const zeroY = roundSvg(paddingTop + plotHeight)
		return {
			width,
			height,
			plotWidth,
			plotHeight,
			paddingLeft,
			paddingRight,
			paddingTop,
			zeroY,
			minVal: 0,
			maxVal: 0,
			hasData: false,
			hasNonZero: false,
			yTicks: [{ value: 0, y: zeroY, label: "Rp 0" }],
			bars: [],
			summaryText: t("reports.chartEmptyTitle"),
		}
	}

	let rawMin = 0
	let rawMax = 0
	let totalSales = 0
	let totalExpenses = 0
	let totalProfit = 0

	const normalized = rows.map((row, idx) => {
		const salesValue = toFiniteNumber(row.net_sales_excl_tax, 0)
		const expenseValue = includeExpenses ? toFiniteNumber(row.expenses, 0) : 0
		const profitValue = toFiniteNumber(row.net_profit, 0)
		const orderCount = Math.max(0, Math.round(toFiniteNumber(row.order_count, 0)))

		totalSales += salesValue
		totalExpenses += expenseValue
		totalProfit += profitValue

		const candidates = includeExpenses ? [salesValue, expenseValue, profitValue] : [salesValue, profitValue]
		for (const val of candidates) {
			if (val < rawMin) rawMin = val
			if (val > rawMax) rawMax = val
		}
		return {
			key: row.date || `day-${idx}`,
			date: row.date || "",
			shortDate: formatShortAxisDate(row.date),
			salesValue,
			expenseValue,
			profitValue,
			orderCount,
		}
	})

	const hasNonZero = rawMin !== 0 || rawMax !== 0
	const safeMax = hasNonZero ? rawMax : 1
	const safeMin = hasNonZero ? rawMin : 0
	const range = Math.max(1e-6, safeMax - safeMin)

	const toY = (value) => {
		const ratio = (safeMax - finiteOr(value, 0)) / range
		return roundSvg(paddingTop + ratio * plotHeight)
	}
	const zeroY = toY(0)

	const yTicks = buildYTicks(safeMin, safeMax, hasNonZero).map((val) => ({
		value: val,
		y: toY(val),
		label: formatCompactAxisAmount(val),
	}))

	const count = normalized.length
	const slotWidth = plotWidth / Math.max(1, count)
	const innerGap = slotWidth >= 14 ? 1.5 : slotWidth >= 8 ? 0.75 : 0
	const groupWidth = Math.max(barSeriesCount, slotWidth * (count > 45 ? 0.86 : 0.72))
	const barWidth = Math.max(1, (groupWidth - innerGap * (barSeriesCount - 1)) / barSeriesCount)
	const maxLabels = Math.max(2, Math.floor(plotWidth / 70))
	const labelStride = Math.max(1, Math.ceil(count / maxLabels))

	const bars = normalized.map((item, idx) => {
		const slotStart = paddingLeft + idx * slotWidth
		const groupStart = slotStart + (slotWidth - (barWidth * barSeriesCount + innerGap * (barSeriesCount - 1))) / 2
		const salesX = roundSvg(groupStart)
		const expenseX = roundSvg(groupStart + barWidth + innerGap)
		const profitX = roundSvg(
			includeExpenses ? groupStart + (barWidth + innerGap) * 2 : groupStart + barWidth + innerGap,
		)
		const salesRect = buildBarRect(salesX, barWidth, item.salesValue, zeroY, toY, CHART_COLOR_SALES)
		const expenseRect = includeExpenses
			? buildBarRect(expenseX, barWidth, item.expenseValue, zeroY, toY, CHART_COLOR_EXPENSES)
			: null
		const profitRect = buildBarRect(
			profitX,
			barWidth,
			item.profitValue,
			zeroY,
			toY,
			item.profitValue < 0 ? CHART_COLOR_LOSS : CHART_COLOR_PROFIT,
		)
		const dateLabel = formatShortDate(item.date) || item.date || "-"
		const tooltipParts = [
			`${dateLabel} (${item.orderCount} order)`,
			`${t("reports.chartLegendSales")}: ${formatRupiah(item.salesValue)}`,
		]
		if (includeExpenses) {
			tooltipParts.push(`${t("reports.chartLegendExpenses")}: ${formatRupiah(item.expenseValue)}`)
		}
		tooltipParts.push(`${t("reports.chartLegendProfit")}: ${formatRupiah(item.profitValue)}`)

		const showLabel =
			count <= 10 || idx === 0 || idx === count - 1 || (idx % labelStride === 0 && count - 1 - idx >= Math.ceil(labelStride / 2))

		return {
			...item,
			salesRect,
			expenseRect,
			profitRect,
			showLabel,
			labelX: roundSvg(slotStart + slotWidth / 2),
			tooltip: tooltipParts.join(" · "),
		}
	})

	const summaryText = includeExpenses
		? t("reports.chartAriaSummaryWithExpenses", {
				days: count,
				sales: formatRupiah(totalSales),
				expenses: formatRupiah(totalExpenses),
				profit: formatRupiah(totalProfit),
			})
		: t("reports.chartAriaSummary", {
				days: count,
				sales: formatRupiah(totalSales),
				profit: formatRupiah(totalProfit),
			})

	return {
		width,
		height,
		plotWidth,
		plotHeight,
		paddingLeft,
		paddingRight,
		paddingTop,
		zeroY,
		minVal: safeMin,
		maxVal: safeMax,
		hasData: true,
		hasNonZero,
		yTicks,
		bars,
		summaryText,
	}
}

function buildBarRect(x, width, value, zeroY, toY, color) {
	const val = finiteOr(value, 0)
	const valY = toY(val)
	if (val >= 0) {
		return {
			x: roundSvg(x),
			y: roundSvg(valY),
			width: roundSvg(Math.max(1, width)),
			height: roundSvg(Math.max(0, zeroY - valY)),
			color,
		}
	}
	return {
		x: roundSvg(x),
		y: roundSvg(zeroY),
		width: roundSvg(Math.max(1, width)),
		height: roundSvg(Math.max(0, valY - zeroY)),
		color,
	}
}

function buildYTicks(minVal, maxVal, hasNonZero) {
	if (!hasNonZero) {
		return [0]
	}
	if (minVal < 0 && maxVal > 0) {
		return [maxVal, maxVal / 2, 0, minVal / 2, minVal]
	}
	if (minVal < 0) {
		return [0, minVal / 2, minVal]
	}
	return [maxVal, (maxVal * 2) / 3, maxVal / 3, 0]
}

function formatLocalIsoDate(dateObj) {
	const year = dateObj.getFullYear()
	const month = String(dateObj.getMonth() + 1).padStart(2, "0")
	const day = String(dateObj.getDate()).padStart(2, "0")
	return `${year}-${month}-${day}`
}

function formatShortAxisDate(rawDate) {
	const text = String(rawDate || "").trim()
	const match = ISO_DATE_RE.exec(text)
	if (!match) {
		return text
	}
	return `${match[3]}/${match[2]}`
}

function formatCompactUnit(value) {
	const rounded = Number(value.toFixed(1))
	return rounded.toLocaleString("id-ID", { maximumFractionDigits: 1 })
}

function finiteOr(value, fallback = 0) {
	const numeric = Number(value)
	return Number.isFinite(numeric) ? numeric : fallback
}

function roundSvg(value) {
	const safe = finiteOr(value, 0)
	return Number(safe.toFixed(2))
}
