const TIME_HM_RE = /^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$/
let slotRowKey = 1

export function makeShiftSlotRow(item = {}) {
	return {
		_key: slotRowKey++,
		slot_name: String(item?.slot_name || "").trim(),
		start_time: formatTimeInputValue(item?.start_time),
		end_time: formatTimeInputValue(item?.end_time),
		require_opening_cash:
			item?.require_opening_cash === undefined ? true : Boolean(Number(item.require_opening_cash)),
	}
}

export function formatTimeInputValue(raw) {
	if (!raw) {
		return ""
	}
	const text = String(raw).trim()
	const match = TIME_HM_RE.exec(text)
	if (!match) {
		return text
	}
	return `${match[1]}:${match[2]}`
}

export function validateAndNormalizeShiftSlots(rows, messages) {
	const seen = new Set()
	const normalized = []
	for (let idx = 0; idx < rows.length; idx += 1) {
		const row = rows[idx] || {}
		const name = String(row.slot_name || "").trim()
		if (!name) {
			return { ok: false, error: messages.nameRequired }
		}
		const key = name.toLowerCase()
		if (seen.has(key)) {
			return { ok: false, error: messages.duplicate }
		}
		seen.add(key)

		const start = String(row.start_time || "").trim()
		const end = String(row.end_time || "").trim()
		if (Boolean(start) !== Boolean(end)) {
			return { ok: false, error: messages.timePair }
		}
		if (start && (!TIME_HM_RE.test(start) || !TIME_HM_RE.test(end))) {
			return { ok: false, error: messages.timeInvalid }
		}

		// Derive sort_order from visual card position so users never manage raw order numbers.
		normalized.push({
			slot_name: name,
			start_time: start ? formatTimeInputValue(start) : "",
			end_time: end ? formatTimeInputValue(end) : "",
			require_opening_cash: row.require_opening_cash ? 1 : 0,
			sort_order: (idx + 1) * 10,
		})
	}
	return { ok: true, rows: normalized }
}
