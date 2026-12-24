const SELECT_OPERATORS = Object.freeze([
	{ value: "=", labelKey: "filters.opEq" },
	{ value: "!=", labelKey: "filters.opNeq" },
])

const TEXT_OPERATORS = Object.freeze([
	{ value: "like", labelKey: "filters.opLike" },
	{ value: "=", labelKey: "filters.opEq" },
	{ value: "!=", labelKey: "filters.opNeq" },
])

const NUMBER_OPERATORS = Object.freeze([
	{ value: ">=", labelKey: "filters.opGte" },
	{ value: "<=", labelKey: "filters.opLte" },
	{ value: "=", labelKey: "filters.opEq" },
	{ value: "!=", labelKey: "filters.opNeq" },
])

export function getOperatorsForField(fieldDef) {
	const type = fieldDef?.type || "text"
	if (type === "select") {
		return SELECT_OPERATORS
	}
	if (type === "number") {
		return NUMBER_OPERATORS
	}
	return TEXT_OPERATORS
}

export function sanitizeConditions(conditions) {
	if (!Array.isArray(conditions)) {
		return []
	}
	return conditions
		.filter((cond) => cond && cond.field && String(cond.value ?? "").trim() !== "")
		.map((cond) => ({
			field: String(cond.field),
			operator: String(cond.operator || "="),
			value: String(cond.value).trim(),
		}))
}

export function applyErpFilters(rows, conditions, fieldDefs = []) {
	if (!Array.isArray(rows)) {
		return []
	}
	const active = sanitizeConditions(conditions)
	if (!active.length) {
		return rows
	}
	const fieldMap = new Map(fieldDefs.map((def) => [def.key, def]))
	return rows.filter((row) =>
		active.every((cond) => matchesCondition(row, cond, fieldMap.get(cond.field))),
	)
}

function matchesCondition(row, cond, fieldDef) {
	const raw = typeof fieldDef?.getValue === "function"
		? fieldDef.getValue(row)
		: row?.[cond.field]
	const type = fieldDef?.type || "text"

	if (type === "number") {
		const rowNum = Number(raw)
		const targetNum = Number(cond.value)
		if (!Number.isFinite(rowNum) || !Number.isFinite(targetNum)) {
			return false
		}
		if (cond.operator === ">=") {
			return rowNum >= targetNum
		}
		if (cond.operator === "<=") {
			return rowNum <= targetNum
		}
		if (cond.operator === "!=") {
			return rowNum !== targetNum
		}
		return rowNum === targetNum
	}

	const rowText = String(raw ?? "").trim().toLowerCase()
	const targetText = String(cond.value ?? "").trim().toLowerCase()

	if (cond.operator === "like") {
		return rowText.includes(targetText)
	}
	if (cond.operator === "!=") {
		return rowText !== targetText
	}
	return rowText === targetText
}
