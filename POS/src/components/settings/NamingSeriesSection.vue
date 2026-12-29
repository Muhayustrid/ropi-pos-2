<template>
	<div class="naming-section" data-naming-series-section>
		<div class="naming-head">
			<div class="naming-head-copy">
				<h2 class="section-heading">{{ t("settings.numberingTitle") }}</h2>
				<p class="section-subtitle">{{ t("settings.numberingHint") }}</p>
			</div>
			<button
				type="button"
				class="btn btn-secondary action-btn naming-reset-all-btn"
				data-naming-reset-all
				:disabled="disabled || saving || isAllDefault"
				@click="resetAllToDefault"
			>
				<span class="ms" aria-hidden="true">restore</span>
				<span>{{ t("settings.numberingResetAll") }}</span>
			</button>
		</div>

		<div class="erp-naming-grid" role="region" :aria-label="t('settings.numberingTitle')">
			<table class="erp-naming-table">
				<thead>
					<tr>
						<th scope="col" class="col-transaction">{{ t("settings.numberingColDoc") }}</th>
						<th scope="col" colspan="2" class="col-series">
							{{ t("settings.numberingColSeries") }}
						</th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="row in rows"
						:key="row.doc_key"
						class="erp-naming-row"
						:data-naming-row="row.doc_key"
					>
						<td class="cell-transaction">
							<span class="doc-name">{{ docLabel(row.doc_key) }}</span>
						</td>
						<td class="cell-series">
							<div class="series-cell-inner">
								<code
									class="series-pill"
									:data-naming-pattern="row.doc_key"
								>
									{{ row.series_pattern }}
								</code>
								<span
									class="series-sample tabular-nums"
									:data-naming-preview="row.doc_key"
								>
									{{ formatNamingPreview(row, sampleOutlet) }}
								</span>
							</div>
						</td>
						<td class="cell-action">
							<button
								type="button"
								class="edit-series-btn"
								:data-naming-edit="row.doc_key"
								:disabled="disabled || saving"
								:aria-label="t('settings.numberingEditAction', { doc: docLabel(row.doc_key) })"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
						</td>
					</tr>
				</tbody>
			</table>
		</div>

		<CashierDialog
			v-if="editingRow"
			:title="t('settings.numberingDialogTitle', { doc: docLabel(editingRow.doc_key) })"
			form-sheet
			:closable="!saving"
			@close="closeEditDialog"
		>
			<div class="dialog-body" data-naming-dialog>
				<NoticeBanner
					v-if="dialogError"
					type="error"
					:inline="true"
					:message="dialogError"
					@close="dialogError = ''"
				/>

				<div class="dialog-field">
					<label for="naming-dialog-pattern" class="form-label">
						{{ t("settings.numberingSeriesLabel") }} <span class="required">*</span>
					</label>
					<input
						id="naming-dialog-pattern"
						ref="patternInputRef"
						:value="draftPattern"
						type="text"
						maxlength="80"
						autocapitalize="characters"
						autocorrect="off"
						spellcheck="false"
						class="form-input field-control pattern-input"
						data-naming-dialog-pattern
						:disabled="saving"
						:placeholder="defaultPattern(editingRow.doc_key)"
						@input="onPatternInput($event.target.value)"
						@keydown.enter.prevent="submitDialog"
					/>
				</div>

				<div class="dialog-field">
					<span class="form-label">{{ t("settings.numberingPreviewLabel") }}</span>
					<div class="preview-box tabular-nums" data-naming-dialog-preview>
						{{ dialogPreview || "-" }}
					</div>
				</div>

				<div class="token-bar">
					<span class="token-bar-label">{{ t("settings.numberingQuickTokens") }}</span>
					<div class="token-chips">
						<button
							v-for="tok in QUICK_TOKENS"
							:key="tok.token"
							type="button"
							class="token-chip"
							:data-naming-token="tok.token"
							:disabled="saving"
							:title="tok.hint"
							@click="insertToken(tok.token)"
						>
							{{ tok.token }}
						</button>
					</div>
				</div>

				<details class="rules-details">
					<summary class="rules-summary">
						<span class="ms rules-chevron" aria-hidden="true">expand_more</span>
						<span>{{ t("settings.numberingRulesTitle") }}</span>
					</summary>
					<div class="rules-body">
						<ul>
							<li>Pemisah yang diizinkan: <code>-</code> dan <code>/</code>.</li>
							<li>
								Jumlah digit nomor urut memakai titik diikuti tanda pagar (<code>#</code>),
								misalnya <code>.####</code> untuk 4 digit (<code>0001</code>) atau
								<code>.##</code> untuk 2 digit (<code>01</code>). Rentang 2 sampai 6 digit;
								jika dikosongkan, default 5 digit.
							</li>
							<li>
								Variabel yang didukung:
								<code>.OUTLET.</code> (kode outlet),
								<code>.OUT3.</code> / <code>.ABBR.</code> (singkatan 3 huruf),
								<code>.YYYY.</code>, <code>.YY.</code>, <code>.MM.</code>,
								<code>.DD.</code>, <code>.WW.</code>.
							</li>
						</ul>
					</div>
				</details>
			</div>

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-naming-dialog-reset
					:disabled="saving || draftPattern === defaultPattern(editingRow.doc_key)"
					@click="resetDraftToDefault"
				>
					<span>{{ t("settings.numberingResetRow") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-naming-dialog-save
					:disabled="saving || Boolean(liveValidationError)"
					@click="submitDialog"
				>
					<span>{{ saving ? t("common.saving") : t("settings.numberingUpdate") }}</span>
				</button>
			</template>
		</CashierDialog>
	</div>
</template>

<script>
export const NAMING_DOC_KEYS = [
	"order",
	"draft_order",
	"return_order",
	"stock_entry",
	"production",
	"opname",
	"purchase_order",
	"purchase_receipt",
	"purchase_payment",
	"expense",
]

export const DEFAULT_NAMING_RULES = {
	order: {
		doc_key: "order",
		series_pattern: ".OUTLET.-.YYYY..MM..DD.-.####",
		prefix: "",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	draft_order: {
		doc_key: "draft_order",
		series_pattern: ".OUTLET.-DRF-.YYYY..MM..DD.-.####",
		prefix: "DRF",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	return_order: {
		doc_key: "return_order",
		series_pattern: ".OUTLET.-RET-.YYYY..MM..DD.-.####",
		prefix: "RET",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	stock_entry: {
		doc_key: "stock_entry",
		series_pattern: ".OUTLET.-SE-.YYYY..MM..DD.-.####",
		prefix: "SE",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	production: {
		doc_key: "production",
		series_pattern: ".OUTLET.-PRD-.YYYY..MM..DD.-.####",
		prefix: "PRD",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	opname: {
		doc_key: "opname",
		series_pattern: ".OUTLET.-OPN-.YYYY..MM..DD.-.####",
		prefix: "OPN",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	purchase_order: {
		doc_key: "purchase_order",
		series_pattern: "PO-.OUT3.-.YY..MM..DD.-.##",
		prefix: "PO",
		include_outlet: 1,
		outlet_format: "Short3",
		date_format: "YYMMDD",
		separator: "-",
		digits: 2,
	},
	purchase_receipt: {
		doc_key: "purchase_receipt",
		series_pattern: ".OUTLET.-PR-.YYYY..MM..DD.-.####",
		prefix: "PR",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	purchase_payment: {
		doc_key: "purchase_payment",
		series_pattern: ".OUTLET.-PAY-.YYYY..MM..DD.-.####",
		prefix: "PAY",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
	expense: {
		doc_key: "expense",
		series_pattern: ".OUTLET.-EXP-.YYYY..MM..DD.-.####",
		prefix: "EXP",
		include_outlet: 1,
		outlet_format: "Full",
		date_format: "YYYYMMDD",
		separator: "-",
		digits: 4,
	},
}

const VALID_SEPARATORS = new Set(["", "-", "/", "."])
const VALID_DATE_FORMATS = new Set(["YYYYMMDD", "YYMMDD", "YYYYMM", "YYMM", "None"])
const VALID_OUTLET_FORMATS = new Set(["Full", "Short3"])
const SUPPORTED_TOKENS = new Set(["OUTLET", "OUT3", "ABBR", "YYYY", "YY", "MM", "DD", "WW"])
const PATTERN_CHARS_RE = /^[A-Z0-9\-/.#]+$/
const HASH_SEGMENT_RE = /^#+$/
const TOKEN_CANDIDATE_RE = /^[A-Z][A-Z0-9]*$/
const DATE_TO_PATTERN = {
	YYYYMMDD: ".YYYY..MM..DD.",
	YYMMDD: ".YY..MM..DD.",
	YYYYMM: ".YYYY..MM.",
	YYMM: ".YY..MM.",
	None: "",
}
const GENERIC_OUTLET_WORDS = new Set([
	"CUST",
	"OUT",
	"OUTLET",
	"FRC",
	"POS",
	"ROPI",
	"ROTI",
	"STORE",
	"CABANG",
	"TOKO",
	"PT",
	"CV",
	"KOTA",
])

export function deriveShortOutletTag(outletCode = "OUT01") {
	const upper = String(outletCode || "").toUpperCase()
	const codeParts = upper.split(/[^A-Z0-9]+/).filter(Boolean)
	for (const part of codeParts) {
		if (part.length === 3 && /^[A-Z]{3}$/.test(part) && !GENERIC_OUTLET_WORDS.has(part)) {
			return part
		}
	}
	const fallback = upper.replace(/[^A-Z0-9]/g, "").slice(0, 3)
	return (fallback || "OUT").padEnd(3, "X")
}

export function structuredRuleToPattern(rule) {
	if (!rule) return ""
	if (rule.separator === ".") {
		return ""
	}
	const sep = rule.separator === undefined || rule.separator === null ? "-" : String(rule.separator)
	const outletToken = Number(rule.include_outlet)
		? rule.outlet_format === "Short3"
			? ".OUT3."
			: ".OUTLET."
		: ""
	const dateToken = DATE_TO_PATTERN[rule.date_format || "None"] || ""
	const prefixPart = String(rule.prefix || "").trim().toUpperCase()
	const ordered =
		rule.doc_key === "purchase_order"
			? [prefixPart, outletToken, dateToken]
			: [outletToken, prefixPart, dateToken]
	const parts = ordered.filter(Boolean)
	const digits = Math.min(6, Math.max(2, Number(rule.digits) || 4))
	const hashToken = `.${"#".repeat(digits)}`
	return parts.length ? `${parts.join(sep)}${sep}${hashToken}` : hashToken
}

export function validateSeriesPattern(pattern) {
	const cleaned = String(pattern || "").trim().toUpperCase()
	if (!cleaned) {
		return { ok: false, error: "Format series wajib diisi.", pattern: "", digits: 5 }
	}
	if (cleaned.length > 80) {
		return { ok: false, error: "Format series maksimal 80 karakter.", pattern: "", digits: 5 }
	}
	if (!PATTERN_CHARS_RE.test(cleaned)) {
		return {
			ok: false,
			error: "Hanya huruf A-Z, angka 0-9, '-', '/', '.', dan '#' yang diizinkan.",
			pattern: "",
			digits: 5,
		}
	}
	const rawParts = cleaned.split(".")
	const nonEmpty = rawParts
		.map((part, idx) => ({ idx, part }))
		.filter((entry) => Boolean(entry.part))
	if (!nonEmpty.length) {
		return { ok: false, error: "Format series tidak valid.", pattern: "", digits: 5 }
	}

	const lastNonEmptyIdx = nonEmpty[nonEmpty.length - 1].idx
	let digits = 5
	for (const { idx, part } of nonEmpty) {
		if (part.includes("#")) {
			if (!HASH_SEGMENT_RE.test(part)) {
				return {
					ok: false,
					error: "Gunakan titik sebelum tanda # (contoh: INV-.####).",
					pattern: "",
					digits: 5,
				}
			}
			if (idx !== lastNonEmptyIdx) {
				return {
					ok: false,
					error: "Tanda # harus berada di bagian paling akhir.",
					pattern: "",
					digits: 5,
				}
			}
			if (part.length < 2 || part.length > 6) {
				return {
					ok: false,
					error: "Jumlah digit (#) harus antara 2 sampai 6.",
					pattern: "",
					digits: 5,
				}
			}
			digits = part.length
			continue
		}

		const flankedByDots = idx > 0 && idx < rawParts.length - 1
		if (flankedByDots && TOKEN_CANDIDATE_RE.test(part) && !SUPPORTED_TOKENS.has(part)) {
			return {
				ok: false,
				error: `Variabel '.${part}.' tidak dikenali. Gunakan .OUTLET., .OUT3., .ABBR., .YYYY., .YY., .MM., .DD., atau .WW.`,
				pattern: "",
				digits: 5,
			}
		}
	}

	return { ok: true, error: "", pattern: cleaned, digits }
}

function isoWeekNumber(dateObj) {
	const d = new Date(Date.UTC(dateObj.getFullYear(), dateObj.getMonth(), dateObj.getDate()))
	const dayNum = d.getUTCDay() || 7
	d.setUTCDate(d.getUTCDate() + 4 - dayNum)
	const yearStart = new Date(Date.UTC(d.getUTCFullYear(), 0, 1))
	return String(Math.ceil(((d - yearStart) / 86400000 + 1) / 7)).padStart(2, "0")
}

export function formatSeriesPatternPreview(pattern, sampleOutlet = "OUT01", refDate = new Date()) {
	const cleaned = String(pattern || "").trim().toUpperCase()
	if (!cleaned) {
		return ""
	}
	const yyyy = String(refDate.getFullYear())
	const shortTag = deriveShortOutletTag(sampleOutlet)
	const tokens = {
		OUTLET: String(sampleOutlet || "OUT01").trim(),
		OUT3: shortTag,
		ABBR: shortTag,
		YYYY: yyyy,
		YY: yyyy.slice(-2),
		MM: String(refDate.getMonth() + 1).padStart(2, "0"),
		DD: String(refDate.getDate()).padStart(2, "0"),
		WW: isoWeekNumber(refDate),
	}
	let digits = 5
	const rendered = []
	for (const seg of cleaned.split(".")) {
		if (!seg) continue
		if (HASH_SEGMENT_RE.test(seg)) {
			digits = Math.min(6, Math.max(2, seg.length))
			continue
		}
		rendered.push(Object.prototype.hasOwnProperty.call(tokens, seg) ? tokens[seg] : seg)
	}
	return `${rendered.join("")}${"1".padStart(digits, "0")}`
}

export function mergeNamingSeriesRows(rawRows) {
	const incoming = new Map()
	if (Array.isArray(rawRows)) {
		for (const item of rawRows) {
			if (!item || !item.doc_key || !DEFAULT_NAMING_RULES[item.doc_key]) {
				continue
			}
			incoming.set(item.doc_key, item)
		}
	}
	return NAMING_DOC_KEYS.map((key) => {
		const base = DEFAULT_NAMING_RULES[key]
		const raw = incoming.get(key)
		if (!raw) {
			return { ...base }
		}
		const prefix =
			raw.prefix === undefined || raw.prefix === null
				? base.prefix
				: String(raw.prefix).trim().toUpperCase()
		const includeOutlet =
			raw.include_outlet === undefined || raw.include_outlet === null
				? base.include_outlet
				: Number(raw.include_outlet)
					? 1
					: 0
		const outletFormat = VALID_OUTLET_FORMATS.has(raw.outlet_format)
			? raw.outlet_format
			: base.outlet_format
		const dateFormat = VALID_DATE_FORMATS.has(raw.date_format)
			? raw.date_format
			: base.date_format
		const separator =
			raw.separator === undefined || raw.separator === null
				? base.separator
				: VALID_SEPARATORS.has(String(raw.separator))
					? String(raw.separator)
					: base.separator
		const parsedDigits = Number(raw.digits)
		const digits =
			Number.isInteger(parsedDigits) && parsedDigits >= 2 && parsedDigits <= 6
				? parsedDigits
				: base.digits
		const normalized = {
			doc_key: key,
			prefix,
			include_outlet: includeOutlet,
			outlet_format: outletFormat,
			date_format: dateFormat,
			separator,
			digits,
		}
		const explicitPattern = String(raw.series_pattern || "").trim().toUpperCase()
		normalized.series_pattern =
			explicitPattern || structuredRuleToPattern(normalized) || base.series_pattern
		return normalized
	})
}

export function formatNamingPreview(rule, sampleOutlet = "OUT01", refDate = new Date()) {
	if (!rule) {
		return ""
	}
	const pattern = String(rule.series_pattern || "").trim()
	if (pattern) {
		return formatSeriesPatternPreview(pattern, sampleOutlet, refDate)
	}
	return formatSeriesPatternPreview(
		structuredRuleToPattern(rule) || DEFAULT_NAMING_RULES[rule.doc_key]?.series_pattern || "",
		sampleOutlet,
		refDate,
	)
}

export function validateAndNormalizeNamingSeries(rows, translateDoc) {
	const merged = mergeNamingSeriesRows(rows)
	const payload = []
	for (const row of merged) {
		const check = validateSeriesPattern(row.series_pattern)
		if (!check.ok) {
			const label = typeof translateDoc === "function" ? translateDoc(row.doc_key) : row.doc_key
			return { ok: false, invalidDoc: label, error: check.error, rows: [] }
		}
		payload.push({
			doc_key: row.doc_key,
			series_pattern: check.pattern,
			prefix: String(row.prefix || "").trim().toUpperCase(),
			include_outlet: row.include_outlet ? 1 : 0,
			outlet_format: VALID_OUTLET_FORMATS.has(row.outlet_format) ? row.outlet_format : "Full",
			date_format: VALID_DATE_FORMATS.has(row.date_format) ? row.date_format : "YYYYMMDD",
			separator: VALID_SEPARATORS.has(row.separator) ? row.separator : "-",
			digits: check.digits,
		})
	}
	return { ok: true, invalidDoc: "", error: "", rows: payload }
}
</script>

<script setup>
import { computed, nextTick, ref } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { t } from "@/utils/i18n"

const QUICK_TOKENS = [
	{ token: ".OUTLET.", hint: "Kode outlet lengkap" },
	{ token: ".OUT3.", hint: "Singkatan outlet 3 huruf" },
	{ token: ".YYYY.", hint: "Tahun 4 digit" },
	{ token: ".YY.", hint: "Tahun 2 digit" },
	{ token: ".MM.", hint: "Bulan 2 digit" },
	{ token: ".DD.", hint: "Tanggal 2 digit" },
	{ token: ".####", hint: "4 digit nomor urut" },
	{ token: ".##", hint: "2 digit nomor urut" },
]

const props = defineProps({
	modelValue: { type: Array, default: () => [] },
	disabled: { type: Boolean, default: false },
	saving: { type: Boolean, default: false },
	sampleOutlet: { type: String, default: "OUT01" },
})

const emit = defineEmits(["update:modelValue", "commit"])

const editingRow = ref(null)
const draftPattern = ref("")
const dialogError = ref("")
const patternInputRef = ref(null)

const rows = computed(() => mergeNamingSeriesRows(props.modelValue))

const isAllDefault = computed(() =>
	rows.value.every((row) => row.series_pattern === DEFAULT_NAMING_RULES[row.doc_key]?.series_pattern),
)

const liveValidation = computed(() => validateSeriesPattern(draftPattern.value))
const liveValidationError = computed(() => (draftPattern.value ? (liveValidation.value.ok ? "" : liveValidation.value.error) : "Format series wajib diisi."))
const dialogPreview = computed(() => {
	if (!draftPattern.value.trim()) return ""
	if (!liveValidation.value.ok) return ""
	return formatSeriesPatternPreview(liveValidation.value.pattern, props.sampleOutlet)
})

function docLabel(docKey) {
	return t(`settings.numberingDoc.${docKey}`)
}

function defaultPattern(docKey) {
	return DEFAULT_NAMING_RULES[docKey]?.series_pattern || ""
}

async function openEditDialog(row) {
	editingRow.value = { ...row }
	draftPattern.value = row.series_pattern || defaultPattern(row.doc_key)
	dialogError.value = ""
	await nextTick()
	patternInputRef.value?.focus?.()
}

function closeEditDialog() {
	if (props.saving) return
	editingRow.value = null
	dialogError.value = ""
}

function onPatternInput(rawValue) {
	draftPattern.value = String(rawValue || "")
		.toUpperCase()
		.replace(/\s+/g, "")
		.slice(0, 80)
	dialogError.value = liveValidation.value.ok ? "" : liveValidation.value.error
}

function insertToken(token) {
	const input = patternInputRef.value
	const current = draftPattern.value
	if (input && typeof input.selectionStart === "number" && typeof input.selectionEnd === "number") {
		const start = input.selectionStart
		const end = input.selectionEnd
		const nextVal = `${current.slice(0, start)}${token}${current.slice(end)}`.slice(0, 80)
		onPatternInput(nextVal)
		nextTick(() => {
			const pos = Math.min(start + token.length, nextVal.length)
			input.focus?.()
			input.setSelectionRange?.(pos, pos)
		})
		return
	}
	onPatternInput(`${current}${token}`)
}

function resetDraftToDefault() {
	if (!editingRow.value) return
	onPatternInput(defaultPattern(editingRow.value.doc_key))
}

function submitDialog() {
	if (!editingRow.value || props.saving) return
	const check = validateSeriesPattern(draftPattern.value)
	if (!check.ok) {
		dialogError.value = check.error
		return
	}
	const targetKey = editingRow.value.doc_key
	const nextRows = rows.value.map((row) =>
		row.doc_key === targetKey
			? { ...row, series_pattern: check.pattern, digits: check.digits }
			: { ...row },
	)
	emit("update:modelValue", nextRows)
	emit("commit", { rows: nextRows, docKey: targetKey })
	editingRow.value = null
	dialogError.value = ""
}

function resetAllToDefault() {
	if (props.disabled || props.saving) return
	const nextRows = NAMING_DOC_KEYS.map((key) => ({ ...DEFAULT_NAMING_RULES[key] }))
	emit("update:modelValue", nextRows)
	emit("commit", { rows: nextRows, docKey: null })
}
</script>

<style scoped>
.naming-section {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.naming-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.naming-head-copy {
	flex: 1 1 260px;
	min-width: 0;
}
.section-heading {
	margin: 0 0 4px;
	font-size: 15.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-subtitle {
	margin: 0;
	font-size: 13px;
	color: #475569;
	line-height: 1.45;
}
.naming-reset-all-btn {
	min-height: 38px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
	cursor: pointer;
}
.naming-reset-all-btn:disabled {
	cursor: not-allowed;
}
.erp-naming-grid {
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	overflow: hidden;
	background: #ffffff;
}
.erp-naming-table {
	width: 100%;
	border-collapse: collapse;
	table-layout: auto;
}
.erp-naming-table thead tr {
	background: #f8fafc;
	border-bottom: 1px solid #e2e8f0;
}
.erp-naming-table th {
	padding: 10px 14px;
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
	text-align: left;
}
.col-transaction {
	width: 30%;
}
.col-series {
	border-left: 1px solid #e2e8f0;
}
.erp-naming-row {
	border-bottom: 1px solid #e2e8f0;
}
.erp-naming-row:last-child {
	border-bottom: 0;
}
.erp-naming-row td {
	padding: 10px 14px;
	vertical-align: middle;
	background: #ffffff;
}
.cell-transaction {
	font-size: 13.5px;
	font-weight: 500;
	color: #0f172a;
}
.cell-series {
	border-left: 1px solid #e2e8f0;
}
.series-cell-inner {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: 6px 10px;
}
.series-pill {
	display: inline-block;
	max-width: 100%;
	padding: 3px 8px;
	border-radius: 6px;
	background: #f1f5f9;
	color: #0f172a;
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 12px;
	font-weight: 500;
	overflow-wrap: anywhere;
}
.series-sample {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 12px;
	color: #64748b;
	white-space: nowrap;
}
.cell-action {
	width: 52px;
	text-align: center;
	border-left: 1px solid #e2e8f0;
	padding: 6px 8px;
}
.edit-series-btn {
	width: 36px;
	height: 36px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: #64748b;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	transition: background-color 120ms ease, color 120ms ease;
}
.edit-series-btn .ms {
	font-size: 18px;
}
.edit-series-btn:hover:not(:disabled) {
	background: #f1f5f9;
	color: #0f172a;
}
.edit-series-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 1px;
}
.edit-series-btn:disabled {
	opacity: 0.45;
	cursor: not-allowed;
}
.dialog-body {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.dialog-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.pattern-input {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-weight: 600;
	text-transform: uppercase;
	min-height: 42px;
}
.preview-box {
	padding: 10px 12px;
	border-radius: 8px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 13.5px;
	font-weight: 600;
	color: #0f172a;
}
.token-bar {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.token-bar-label {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
}
.token-chips {
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
}
.token-chip {
	min-height: 32px;
	padding: 4px 9px;
	border: 1px solid #cbd5e1;
	border-radius: 6px;
	background: #ffffff;
	color: #0f172a;
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 12px;
	font-weight: 500;
	cursor: pointer;
}
.token-chip:hover:not(:disabled) {
	border-color: var(--primary, #0070cc);
	color: var(--primary, #0070cc);
	background: #f0f7ff;
}
.rules-details {
	border: 1px solid #e2e8f0;
	border-radius: 8px;
	background: #f8fafc;
}
.rules-summary {
	list-style: none;
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 10px 12px;
	font-size: 13px;
	font-weight: 600;
	color: #334155;
	cursor: pointer;
	user-select: none;
}
.rules-summary::-webkit-details-marker {
	display: none;
}
.rules-chevron {
	font-size: 18px;
	transform: rotate(-90deg);
	transition: transform 140ms ease;
}
.rules-details[open] .rules-chevron {
	transform: rotate(0deg);
}
.rules-body {
	padding: 0 14px 12px 26px;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.5;
}
.rules-body ul {
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.rules-body code {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 11.5px;
	background: #e2e8f0;
	padding: 1px 4px;
	border-radius: 4px;
	color: #0f172a;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}

@media (max-width: 640px) {
	.erp-naming-table thead {
		display: none;
	}
	.erp-naming-table,
	.erp-naming-table tbody {
		display: block;
		width: 100%;
	}
	.erp-naming-row {
		display: grid;
		grid-template-columns: minmax(0, 1fr) 44px;
		align-items: center;
		padding: 10px 12px;
		gap: 6px 8px;
	}
	.erp-naming-row td {
		padding: 0;
		border: 0;
		background: transparent;
	}
	.cell-transaction {
		grid-column: 1 / 2;
		grid-row: 1 / 2;
		font-weight: 600;
	}
	.cell-action {
		grid-column: 2 / 3;
		grid-row: 1 / 3;
		width: 44px;
		padding: 0;
	}
	.cell-series {
		grid-column: 1 / 2;
		grid-row: 2 / 3;
	}
	.series-pill {
		font-size: 11px;
		padding: 3px 6px;
		letter-spacing: -0.02em;
	}
	.series-sample {
		font-size: 11.5px;
	}
	.edit-series-btn {
		width: 44px;
		height: 44px;
	}
	.naming-reset-all-btn {
		min-height: 44px;
	}
	.token-chip {
		min-height: 38px;
	}
}

@media (pointer: coarse) {
	.pattern-input {
		font-size: 16px;
	}
}
</style>
