<template>
	<div class="period-wrap">
		<div
			ref="periodBarRef"
			class="period-bar"
			:class="{ 'has-indicator': periodIndicator.visible.value }"
			role="group"
			:aria-label="ariaLabel"
		>
			<span
				v-show="periodIndicator.visible.value"
				class="period-indicator"
				:class="{ 'is-ready': periodIndicator.ready.value }"
				:style="periodIndicator.style.value"
				aria-hidden="true"
			/>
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
import { useSlidingIndicator } from "@/composables/useSlidingIndicator"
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
const periodBarRef = ref(null)
const monthValue = ref(currentMonthIso())
const draftFrom = ref(props.dateFrom)
const draftTo = ref(props.dateTo)
const customOpen = ref(false)
const rangeError = ref("")

const periodIndicator = useSlidingIndicator(
	periodBarRef,
	".period-btn.is-active",
	[() => props.preset, customOpen],
)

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
	gap: 8px;
	min-width: 0;
}
.period-bar {
	display: flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	overflow-x: auto;
	overscroll-behavior-x: contain;
	-webkit-overflow-scrolling: touch;
	scrollbar-width: none;
}
.period-bar::-webkit-scrollbar {
	display: none;
}
.period-btn {
	flex: 1 0 auto;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 3px;
	min-height: 36px;
	padding: 0 10px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 12.5px;
	font-weight: 500;
	cursor: pointer;
	white-space: nowrap;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out,
		transform 100ms ease-out;
}
.period-btn:active {
	transform: scale(0.98);
}
.period-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
}
@media (hover: hover) and (pointer: fine) {
	.period-btn:hover:not(.is-active) {
		color: #0f172a;
		background: rgba(255, 255, 255, 0.55);
	}
}
.period-btn.is-active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.period-caret {
	font-size: 16px;
	margin-right: -2px;
}
.period-subbar {
	display: flex;
	align-items: flex-end;
	gap: 10px;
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
	flex: 1 1 140px;
	min-width: 0;
}
.period-sub-label {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
}
.period-sub-input {
	min-height: 40px;
	width: 100%;
	min-width: 0;
}
.period-apply-btn {
	min-height: 40px;
	flex-shrink: 0;
}
.period-error {
	margin: 0;
	width: 100%;
	font-size: 12px;
	color: #b91c1c;
}
@media (max-width: 640px) {
	.period-btn {
		min-height: 40px;
		padding: 0 9px;
		font-size: 12px;
	}
	.period-sub-input,
	.period-apply-btn {
		min-height: 44px;
	}
	.period-apply-btn {
		width: 100%;
		justify-content: center;
	}
}
@media (pointer: coarse) {
	.period-sub-input {
		font-size: 16px;
	}
}
</style>
