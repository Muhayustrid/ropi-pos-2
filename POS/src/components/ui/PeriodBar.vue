<template>
	<div class="period-wrap">
		<div class="period-bar" role="group" :aria-label="ariaLabel">
			<button
				v-for="item in PERIOD_PRESETS"
				:key="item.key"
				type="button"
				class="period-btn"
				:class="{ 'is-active': preset === item.key }"
				:data-period-preset="item.key"
				:aria-pressed="String(preset === item.key)"
				@click="selectPreset(item.key)"
			>
				<span>{{ t(item.labelKey) }}</span>
				<span
					v-if="item.key === 'custom'"
					class="ms period-caret"
					aria-hidden="true"
				>
					{{ customOpen ? "expand_less" : "expand_more" }}
				</span>
			</button>
		</div>

		<div v-if="preset === 'monthly'" class="period-subbar">
			<label :for="`${uid}-month`" class="period-sub-label">
				{{ t("transactions.periodMonthLabel") }}
			</label>
			<input
				:id="`${uid}-month`"
				v-model="monthValue"
				type="month"
				class="form-input period-sub-input"
				data-period-month-input
				@change="emitMonthly"
			/>
		</div>

		<div v-if="preset === 'custom' && customOpen" class="period-subbar">
			<div class="period-range-field">
				<label :for="`${uid}-custom-from`" class="period-sub-label">
					{{ t("transactions.filterDateFrom") }}
				</label>
				<input
					:id="`${uid}-custom-from`"
					v-model="draftFrom"
					type="date"
					class="form-input period-sub-input"
					data-custom-date-from
				/>
			</div>
			<div class="period-range-field">
				<label :for="`${uid}-custom-to`" class="period-sub-label">
					{{ t("transactions.filterDateTo") }}
				</label>
				<input
					:id="`${uid}-custom-to`"
					v-model="draftTo"
					type="date"
					class="form-input period-sub-input"
					data-custom-date-to
				/>
			</div>
			<button
				type="button"
				class="btn btn-primary btn-sm period-apply-btn"
				data-custom-apply
				@click="applyCustom"
			>
				{{ t("transactions.periodApply") }}
			</button>
			<p v-if="rangeError" class="period-error">{{ rangeError }}</p>
		</div>
	</div>
</template>

<script setup>
import { ref, useId, watch } from "vue"
import { t } from "@/utils/i18n"
import { currentMonthIso, PERIOD_PRESETS, resolvePresetRange } from "@/utils/periodPresets"

const props = defineProps({
	preset: { type: String, default: "30d" },
	dateFrom: { type: String, default: "" },
	dateTo: { type: String, default: "" },
	ariaLabel: { type: String, default: "Periode" },
})

const emit = defineEmits(["update:preset", "update:dateFrom", "update:dateTo", "change"])

const uid = useId()
const monthValue = ref(currentMonthIso())
const draftFrom = ref(props.dateFrom)
const draftTo = ref(props.dateTo)
const customOpen = ref(false)
const rangeError = ref("")

watch(
	() => [props.dateFrom, props.dateTo],
	([from, to]) => {
		draftFrom.value = from || ""
		draftTo.value = to || ""
	},
)

function emitRange(nextPreset, range) {
	emit("update:preset", nextPreset)
	emit("update:dateFrom", range.dateFrom)
	emit("update:dateTo", range.dateTo)
	emit("change", { preset: nextPreset, dateFrom: range.dateFrom, dateTo: range.dateTo })
}

function selectPreset(key) {
	rangeError.value = ""
	if (key === "custom") {
		if (props.preset === "custom") {
			customOpen.value = !customOpen.value
			return
		}
		customOpen.value = true
		draftFrom.value = props.dateFrom
		draftTo.value = props.dateTo
		emit("update:preset", "custom")
		return
	}
	customOpen.value = false
	const range = resolvePresetRange(key, { month: monthValue.value })
	emitRange(key, range)
}

function emitMonthly() {
	const range = resolvePresetRange("monthly", { month: monthValue.value })
	emitRange("monthly", range)
}

function applyCustom() {
	if (draftFrom.value && draftTo.value && draftFrom.value > draftTo.value) {
		rangeError.value = t("transactions.invalidDateRange")
		return
	}
	rangeError.value = ""
	customOpen.value = false
	emitRange("custom", { dateFrom: draftFrom.value, dateTo: draftTo.value })
}
</script>

<style scoped>
.period-wrap {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.period-bar {
	display: grid;
	grid-template-columns: repeat(5, minmax(0, 1fr));
	gap: 4px;
	padding: 5px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
}
.period-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 4px;
	min-height: 36px;
	padding: 6px 10px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: #334155;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	transition: background-color 0.14s ease, color 0.14s ease;
	white-space: nowrap;
}
.period-btn:hover {
	background: #f8fafc;
	color: var(--v2-ink, #0f172a);
}
.period-btn.is-active {
	background: var(--primary, #0070cc);
	color: #ffffff;
	font-weight: 600;
}
.period-caret {
	font-size: 16px;
}
.period-subbar {
	display: flex;
	align-items: flex-end;
	gap: 12px;
	flex-wrap: wrap;
	padding: 12px 14px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
}
.period-range-field {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.period-sub-label {
	font-size: 12px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.period-sub-input {
	min-height: 36px;
	min-width: 160px;
}
.period-apply-btn {
	min-height: 36px;
}
.period-error {
	margin: 0;
	width: 100%;
	font-size: 12px;
	color: #b91c1c;
}
@media (max-width: 639px) {
	.period-bar {
		grid-template-columns: repeat(3, minmax(0, 1fr));
	}
}
</style>
