<template>
	<div ref="rootEl" class="erp-search-card">
		<div class="erp-search-row">
			<div class="erp-search-wrap">
				<span class="ms erp-search-ico" aria-hidden="true">search</span>
				<input
					:value="search"
					type="search"
					class="form-input erp-search-input"
					data-filter-search
					:aria-label="placeholder"
					:placeholder="placeholder"
					@input="onSearchInput"
				/>
			</div>

			<div v-if="fields.length || $slots['popover-extra']" class="erp-filter-anchor">
				<button
					type="button"
					class="erp-filter-btn"
					:class="{ 'is-active': open || activeCount > 0 }"
					data-erp-filter-toggle
					:aria-expanded="String(open)"
					@click="togglePopover"
				>
					<span>{{ t("common.filter") }}</span>
					<span
						v-if="activeCount > 0"
						class="erp-filter-badge tabular-nums"
						data-erp-filter-badge
					>
						{{ activeCount }}
					</span>
				</button>

				<div
					v-if="open"
					class="erp-popover"
					role="dialog"
					:aria-label="t('common.filter')"
					data-erp-filter-popover
				>
					<div v-if="fields.length" class="erp-popover-rows">
						<div
							v-for="(row, idx) in draftRows"
							:key="row.id"
							class="erp-condition-row"
							data-erp-filter-row
						>
							<select
								:value="row.field"
								class="form-input form-select erp-ctrl"
								:data-erp-filter-field="idx"
								@change="onFieldChange(idx, $event.target.value)"
							>
								<option v-for="f in fields" :key="f.key" :value="f.key">
									{{ f.label }}
								</option>
							</select>

							<select
								v-model="row.operator"
								class="form-input form-select erp-ctrl erp-op-ctrl"
								:data-erp-filter-op="idx"
							>
								<option
									v-for="op in operatorsFor(row.field)"
									:key="op.value"
									:value="op.value"
								>
									{{ t(op.labelKey) }}
								</option>
							</select>

							<select
								v-if="fieldDef(row.field)?.type === 'select'"
								v-model="row.value"
								class="form-input form-select erp-ctrl erp-val-ctrl"
								:data-erp-filter-val="idx"
							>
								<option value="">{{ t("filters.chooseValue") }}</option>
								<option
									v-for="opt in fieldDef(row.field)?.options || []"
									:key="opt.value"
									:value="opt.value"
								>
									{{ opt.label }}
								</option>
							</select>

							<input
								v-else
								v-model="row.value"
								:type="fieldDef(row.field)?.type === 'number' ? 'number' : 'text'"
								class="form-input erp-ctrl erp-val-ctrl"
								:data-erp-filter-val="idx"
								:placeholder="t('filters.valuePlaceholder')"
								@keydown.enter.prevent="applyDraft"
							/>

							<button
								type="button"
								class="erp-remove-btn"
								:aria-label="t('filters.removeRow')"
								:data-erp-filter-remove="idx"
								@click="removeRow(idx)"
							>
								<span class="ms" aria-hidden="true">close</span>
							</button>
						</div>
					</div>

					<div v-if="$slots['popover-extra']" class="erp-popover-extra">
						<slot name="popover-extra" />
					</div>

					<div class="erp-popover-foot">
						<button
							type="button"
							class="erp-add-link"
							data-erp-filter-add
							@click="addRow"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("filters.add") }}</span>
						</button>

						<div class="erp-popover-actions">
							<button
								type="button"
								class="btn btn-secondary btn-sm erp-foot-btn"
								data-erp-filter-clear
								@click="clearAll"
							>
								{{ t("filters.clearAll") }}
							</button>
							<button
								type="button"
								class="btn btn-primary btn-sm erp-foot-btn"
								data-erp-filter-apply
								@click="applyDraft"
							>
								{{ t("filters.apply") }}
							</button>
						</div>
					</div>
				</div>
			</div>

			<div v-if="$slots.actions" class="erp-toolbar-actions">
				<slot name="actions" />
			</div>
		</div>

		<div v-if="activeConditions.length" class="erp-active-pills">
			<span
				v-for="(cond, idx) in activeConditions"
				:key="`${cond.field}-${cond.operator}-${cond.value}-${idx}`"
				class="erp-pill"
				data-erp-filter-pill
			>
				<span>{{ pillLabel(cond) }}</span>
				<button
					type="button"
					class="erp-pill-x"
					:aria-label="t('filters.removeRow')"
					@click="removeActiveCondition(idx)"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</span>
		</div>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { getOperatorsForField, sanitizeConditions } from "@/utils/erpFilters"
import { t } from "@/utils/i18n"

const props = defineProps({
	search: { type: String, default: "" },
	conditions: { type: Array, default: () => [] },
	fields: { type: Array, default: () => [] },
	placeholder: { type: String, default: "" },
	extraActiveCount: { type: Number, default: 0 },
})

const emit = defineEmits(["update:search", "update:conditions", "search-input", "apply", "reset"])

const rootEl = ref(null)
const open = ref(false)
const draftRows = ref([])
let rowCounter = 0

const activeConditions = computed(() => sanitizeConditions(props.conditions))
const activeCount = computed(() => activeConditions.value.length + Number(props.extraActiveCount || 0))

function fieldDef(key) {
	return props.fields.find((item) => item.key === key) || props.fields[0] || null
}

function operatorsFor(key) {
	return getOperatorsForField(fieldDef(key))
}

function makeEmptyRow() {
	const first = props.fields[0]
	const ops = getOperatorsForField(first)
	rowCounter += 1
	return {
		id: rowCounter,
		field: first?.key || "",
		operator: ops[0]?.value || "=",
		value: "",
	}
}

function syncDraftFromProps() {
	const clean = sanitizeConditions(props.conditions)
	if (clean.length) {
		draftRows.value = clean.map((item) => {
			rowCounter += 1
			return { id: rowCounter, ...item }
		})
	} else {
		draftRows.value = props.fields.length ? [makeEmptyRow()] : []
	}
}

watch(
	() => props.fields,
	() => {
		if (!open.value) {
			syncDraftFromProps()
		}
	},
)

function togglePopover() {
	if (!open.value) {
		syncDraftFromProps()
		open.value = true
	} else {
		open.value = false
	}
}

function onSearchInput(event) {
	const val = event.target.value
	emit("update:search", val)
	emit("search-input", val)
}

function onFieldChange(idx, nextField) {
	const row = draftRows.value[idx]
	if (!row) {
		return
	}
	row.field = nextField
	const ops = operatorsFor(nextField)
	if (!ops.some((op) => op.value === row.operator)) {
		row.operator = ops[0]?.value || "="
	}
	row.value = ""
}

function addRow() {
	if (!props.fields.length) {
		return
	}
	draftRows.value.push(makeEmptyRow())
}

function removeRow(idx) {
	draftRows.value.splice(idx, 1)
	if (!draftRows.value.length && props.fields.length) {
		draftRows.value.push(makeEmptyRow())
	}
}

function applyDraft() {
	const next = sanitizeConditions(draftRows.value)
	open.value = false
	emit("update:conditions", next)
	emit("apply", next)
}

function clearAll() {
	draftRows.value = props.fields.length ? [makeEmptyRow()] : []
	open.value = false
	emit("update:conditions", [])
	emit("reset")
}

function removeActiveCondition(idx) {
	const next = activeConditions.value.filter((_, i) => i !== idx)
	emit("update:conditions", next)
	emit("apply", next)
}

function pillLabel(cond) {
	const def = fieldDef(cond.field)
	const fieldLabel = def?.label || cond.field
	const opObj = operatorsFor(cond.field).find((op) => op.value === cond.operator)
	const opLabel = opObj ? t(opObj.labelKey) : cond.operator
	let valLabel = cond.value
	if (def?.type === "select" && Array.isArray(def.options)) {
		const match = def.options.find((opt) => String(opt.value) === String(cond.value))
		if (match) {
			valLabel = match.label
		}
	}
	return `${fieldLabel} ${opLabel} ${valLabel}`
}

function handleOutsideClick(event) {
	if (!open.value) {
		return
	}
	if (rootEl.value && !rootEl.value.contains(event.target)) {
		open.value = false
	}
}

function handleEscape(event) {
	if (open.value && event.key === "Escape") {
		open.value = false
	}
}

onMounted(() => {
	document.addEventListener("mousedown", handleOutsideClick)
	document.addEventListener("keydown", handleEscape)
})

onBeforeUnmount(() => {
	document.removeEventListener("mousedown", handleOutsideClick)
	document.removeEventListener("keydown", handleEscape)
})
</script>

<style scoped>
.erp-search-card {
	display: flex;
	flex-direction: column;
	gap: 8px;
	min-width: 0;
}
.erp-search-row {
	display: flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
}
.erp-search-wrap {
	position: relative;
	flex: 1;
	min-width: 0;
}
.erp-search-ico {
	position: absolute;
	left: 12px;
	top: 50%;
	transform: translateY(-50%);
	font-size: 18px;
	color: #64748b;
	pointer-events: none;
}
.erp-search-input {
	width: 100%;
	min-height: 40px;
	padding-left: 38px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	font-size: 13.5px;
}
.erp-filter-anchor {
	position: relative;
	flex-shrink: 0;
}
.erp-toolbar-actions {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.erp-filter-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 40px;
	padding: 0 13px;
	border-radius: 10px;
	border: 1px solid #e2e8f0;
	background: #ffffff;
	color: #1e293b;
	font: inherit;
	font-size: 13px;
	font-weight: 600;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		border-color 120ms ease-out,
		color 120ms ease-out;
}
.erp-filter-btn:active {
	background: #f1f5f9;
}
.erp-filter-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
@media (hover: hover) and (pointer: fine) {
	.erp-filter-btn:hover {
		background: #f8fafc;
		border-color: #cbd5e1;
	}
}
.erp-filter-btn.is-active {
	background: #eff6ff;
	border-color: #93c5fd;
	color: var(--primary, #0070cc);
}
.erp-filter-badge {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 19px;
	height: 19px;
	padding: 0 5px;
	border-radius: 999px;
	background: var(--primary, #0070cc);
	color: #ffffff;
	font-size: 11px;
	font-weight: 700;
}
.erp-popover {
	position: absolute;
	top: calc(100% + 8px);
	right: 0;
	z-index: 45;
	width: min(560px, calc(100vw - 24px));
	padding: 14px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	box-shadow: 0 14px 34px rgba(15, 23, 42, 0.12);
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.erp-popover-rows {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.erp-condition-row {
	display: grid;
	grid-template-columns: minmax(120px, 1.15fr) minmax(110px, 0.9fr) minmax(130px, 1.25fr) 36px;
	gap: 8px;
	align-items: center;
}
.erp-ctrl {
	min-height: 36px;
	padding: 4px 10px;
	font-size: 13px;
	border-radius: 8px;
}
.erp-remove-btn {
	width: 36px;
	height: 36px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: #475569;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
	.erp-remove-btn:hover {
		background: #f1f5f9;
		color: #0f172a;
	}
}
.erp-remove-btn .ms {
	font-size: 18px;
}
.erp-popover-extra {
	padding-top: 10px;
	border-top: 1px solid #f1f5f9;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.erp-popover-foot {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding-top: 10px;
	border-top: 1px solid #f1f5f9;
	flex-wrap: wrap;
}
.erp-add-link {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	border: none;
	background: transparent;
	color: var(--primary, #0070cc);
	font: inherit;
	font-size: 13px;
	font-weight: 600;
	padding: 6px 8px;
	border-radius: 6px;
	cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
	.erp-add-link:hover {
		background: #eff6ff;
	}
}
.erp-add-link .ms {
	font-size: 17px;
}
.erp-popover-actions {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.erp-foot-btn {
	min-height: 36px;
	padding: 0 12px;
	font-size: 13px;
}
.erp-active-pills {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.erp-pill {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 3px 8px 3px 10px;
	border-radius: 999px;
	background: #f1f5f9;
	border: 1px solid #e2e8f0;
	color: #334155;
	font-size: 12px;
	font-weight: 500;
}
.erp-pill-x {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 22px;
	height: 22px;
	border: none;
	border-radius: 999px;
	background: transparent;
	color: #475569;
	cursor: pointer;
	padding: 0;
}
@media (hover: hover) and (pointer: fine) {
	.erp-pill-x:hover {
		background: #e2e8f0;
		color: #0f172a;
	}
}
.erp-pill-x .ms {
	font-size: 14px;
}
@media (max-width: 639px) {
	.erp-search-input,
	.erp-filter-btn,
	.erp-ctrl,
	.erp-foot-btn {
		min-height: 44px;
	}
	.erp-remove-btn {
		width: 44px;
		height: 44px;
	}
	.erp-condition-row {
		grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
	}
	.erp-val-ctrl {
		grid-column: 1 / 2;
	}
	.erp-remove-btn {
		justify-self: end;
	}
}
@media (pointer: coarse) {
	.erp-search-input,
	.erp-ctrl {
		font-size: 16px;
	}
}
</style>
