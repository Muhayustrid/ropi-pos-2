const MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
const WEEKDAYS_ID = ["Min", "Sen", "Sel", "Rab", "Kam", "Jum", "Sab"]

export function formatDateId(raw) {
	if (!raw) return ""
	const text = String(raw).trim()
	const m = text.match(/^(\d{4})-(\d{2})-(\d{2})/)
	if (!m) return text
	const day = Number(m[3])
	const month = MONTHS_ID[Number(m[2]) - 1] || m[2]
	return `${day} ${month} ${m[1]}`
}

export function formatShortDayMonth(raw) {
	if (!raw) return ""
	const m = String(raw).trim().match(/^(\d{4})-(\d{2})-(\d{2})/)
	if (!m) return String(raw)
	return `${Number(m[3])} ${MONTHS_ID[Number(m[2]) - 1] || m[2]}`
}

export function formatWeekdayShortDate(raw) {
	if (!raw) return ""
	const m = String(raw).trim().match(/^(\d{4})-(\d{2})-(\d{2})/)
	if (!m) return String(raw)
	const dt = new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
	const wd = WEEKDAYS_ID[dt.getDay()] || ""
	const month = MONTHS_ID[Number(m[2]) - 1] || m[2]
	return `${wd} ${Number(m[3])} ${month}`
}

export function formatDateRangeBadge(from, to) {
	const a = formatDateId(from)
	const b = formatDateId(to)
	if (a && b) return a === b ? a : `${a} – ${b}`
	return a || b || ""
}

export function formatIsoRangeBadge(from, to) {
	const a = String(from || "").trim()
	const b = String(to || "").trim()
	if (a && b) return a === b ? a : `${a} s.d. ${b}`
	return a || b || ""
}

export function formatTimeHm(raw) {
	if (!raw) return ""
	const m = String(raw).match(/(\d{2}):(\d{2})/)
	return m ? `${m[1]}:${m[2]}` : ""
}

export function formatShiftTimeRange(openedAt, closedAt, status) {
	const start = formatTimeHm(openedAt)
	if (status === "Open") {
		return start ? `${start} – Aktif` : "Aktif"
	}
	const end = formatTimeHm(closedAt)
	if (start && end) return `${start} – ${end}`
	return start || end || ""
}

export function formatPct(value, maxDigits = 1) {
	const num = Number(value)
	if (!Number.isFinite(num)) return "0%"
	return `${num.toLocaleString("id-ID", { maximumFractionDigits: maxDigits })}%`
}

export function formatAxisRupiah(value) {
	const num = Number(value) || 0
	if (num === 0) return "Rp 0"
	if (Math.abs(num) >= 1_000_000) {
		const jt = num / 1_000_000
		const text = Number.isInteger(jt) ? String(jt) : Number(jt.toFixed(2)).toString().replace(".", ",")
		return `Rp ${text} jt`
	}
	if (Math.abs(num) >= 1_000) {
		const rb = Math.round(num / 1_000)
		return `Rp ${rb} rb`
	}
	return `Rp ${Math.round(num).toLocaleString("id-ID")}`
}

export function niceUpperBound(rawMax, fallback = 1000) {
	if (rawMax <= 0) return fallback
	const mag = 10 ** Math.floor(Math.log10(rawMax))
	const norm = rawMax / mag
	const steps = [1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10]
	const chosen = steps.find((s) => s >= norm) || 10
	return chosen * mag
}
