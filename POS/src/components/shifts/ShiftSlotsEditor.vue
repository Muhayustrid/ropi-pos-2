<template>
	<div class="shift-slots-editor" data-shift-slots-editor>
		<div class="slots-head">
			<div class="slots-head-copy">
				<h3 class="slots-title">{{ title }}</h3>
				<p v-if="hint" class="slots-hint">{{ hint }}</p>
			</div>
			<div class="slots-head-actions">
				<button
					v-if="showCopyButton"
					type="button"
					class="btn btn-outline slots-action-btn"
					data-copy-global-shift-slots
					:disabled="disabled"
					@click="copyFromSource"
				>
					<span class="ms" aria-hidden="true">content_copy</span>
					<span>{{ copyLabel || t("shifts.copyGlobalSlots") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary slots-action-btn"
					data-add-shift-slot
					:disabled="disabled"
					@click="addRow"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("shifts.addSlot") }}</span>
				</button>
			</div>
		</div>

		<p v-if="!rows.length" class="slots-empty" data-shift-slots-empty>
			{{ emptyMessage || t("shifts.slotsEmptyHint") }}
		</p>

		<div v-else class="slots-list">
			<div
				v-for="(row, idx) in rows"
				:key="row._key"
				class="slot-editor-card"
				:data-shift-slot-row="idx"
			>
				<div class="slot-fields-grid">
					<div class="form-field slot-name-field">
						<label :for="`slot-name-${uid}-${row._key}`" class="form-label">
							{{ t("shifts.slotNameField") }} <span class="required">*</span>
						</label>
						<input
							:id="`slot-name-${uid}-${row._key}`"
							v-model="row.slot_name"
							type="text"
							maxlength="80"
							class="form-input field-control"
							:data-shift-slot-name="idx"
							:disabled="disabled"
							:placeholder="t('shifts.slotNamePlaceholder')"
						/>
					</div>
					<div class="form-field">
						<label :for="`slot-start-${uid}-${row._key}`" class="form-label">
							{{ t("shifts.slotStartTime") }}
						</label>
						<input
							:id="`slot-start-${uid}-${row._key}`"
							v-model="row.start_time"
							type="time"
							class="form-input field-control tabular-nums"
							:data-shift-slot-start="idx"
							:disabled="disabled"
						/>
					</div>
					<div class="form-field">
						<label :for="`slot-end-${uid}-${row._key}`" class="form-label">
							{{ t("shifts.slotEndTime") }}
						</label>
						<input
							:id="`slot-end-${uid}-${row._key}`"
							v-model="row.end_time"
							type="time"
							class="form-input field-control tabular-nums"
							:data-shift-slot-end="idx"
							:disabled="disabled"
						/>
					</div>
				</div>

				<div class="slot-card-foot">
					<label class="checkbox-control slot-require-check">
						<input
							v-model="row.require_opening_cash"
							type="checkbox"
							:data-shift-slot-require-cash="idx"
							:disabled="disabled"
						/>
						<span>{{ t("shifts.slotRequireOpeningCash") }}</span>
					</label>
					<div class="slot-row-actions">
						<template v-if="rows.length > 1">
							<button
								type="button"
								class="btn btn-secondary slot-move-btn"
								:data-move-shift-slot-up="idx"
								:disabled="disabled || idx === 0"
								:aria-label="t('shifts.moveSlotUp', { name: row.slot_name || idx + 1 })"
								@click="moveRow(idx, -1)"
							>
								<span class="ms" aria-hidden="true">arrow_upward</span>
							</button>
							<button
								type="button"
								class="btn btn-secondary slot-move-btn"
								:data-move-shift-slot-down="idx"
								:disabled="disabled || idx === rows.length - 1"
								:aria-label="t('shifts.moveSlotDown', { name: row.slot_name || idx + 1 })"
								@click="moveRow(idx, 1)"
							>
								<span class="ms" aria-hidden="true">arrow_downward</span>
							</button>
						</template>
						<button
							type="button"
							class="btn btn-outline slot-remove-btn"
							:data-remove-shift-slot="idx"
							:disabled="disabled"
							:aria-label="t('shifts.removeSlotAria', { name: row.slot_name || idx + 1 })"
							@click="removeRow(idx)"
						>
							<span class="ms" aria-hidden="true">delete</span>
						</button>
					</div>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, useId } from "vue"
import { t } from "@/utils/i18n"
import { makeShiftSlotRow } from "@/utils/shiftSlots"

const props = defineProps({
	modelValue: { type: Array, default: () => [] },
	title: { type: String, required: true },
	hint: { type: String, default: "" },
	emptyMessage: { type: String, default: "" },
	copySource: { type: Array, default: () => [] },
	copyLabel: { type: String, default: "" },
	disabled: { type: Boolean, default: false },
})

const emit = defineEmits(["update:modelValue"])
const uid = useId()

const rows = computed(() => (Array.isArray(props.modelValue) ? props.modelValue : []))
const showCopyButton = computed(
	() => Array.isArray(props.copySource) && props.copySource.length > 0,
)

function addRow() {
	emit("update:modelValue", [...rows.value, makeShiftSlotRow()])
}

function moveRow(index, delta) {
	const target = index + delta
	if (target < 0 || target >= rows.value.length) {
		return
	}
	const next = [...rows.value]
	const [moved] = next.splice(index, 1)
	next.splice(target, 0, moved)
	emit("update:modelValue", next)
}

function removeRow(index) {
	const next = rows.value.filter((_, idx) => idx !== index)
	emit("update:modelValue", next)
}

function copyFromSource() {
	if (!showCopyButton.value) {
		return
	}
	const cloned = props.copySource.map((item) => makeShiftSlotRow(item))
	emit("update:modelValue", cloned)
}
</script>

<style scoped>
.shift-slots-editor {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.slots-head {
	display: flex;
	flex-wrap: wrap;
	align-items: flex-start;
	justify-content: space-between;
	gap: 10px;
}
.slots-head-copy {
	flex: 1 1 220px;
	min-width: 0;
}
.slots-title {
	margin: 0;
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.slots-hint {
	margin: 3px 0 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.45;
}
.slots-head-actions {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.slots-action-btn {
	min-height: 38px;
	padding: 0 12px;
	display: inline-flex;
	align-items: center;
	gap: 5px;
	font-size: 13px;
	white-space: nowrap;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.slots-action-btn .ms {
	font-size: 17px;
}
.slots-empty {
	margin: 0;
	padding: 12px 14px;
	border-radius: 10px;
	border: 1px dashed #cbd5e1;
	background: #f8fafc;
	font-size: 13px;
	color: #475569;
	line-height: 1.45;
}
.slots-list {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.slot-editor-card {
	padding: 12px;
	border-radius: 12px;
	border: 1px solid #e2e8f0;
	background: #f8fafc;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.slot-fields-grid {
	display: grid;
	grid-template-columns: minmax(160px, 1.8fr) repeat(2, minmax(112px, 1fr));
	gap: 10px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
}
.field-control {
	min-height: 40px;
}
.slot-card-foot {
	display: flex;
	flex-wrap: nowrap;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding-top: 2px;
}
.slot-require-check {
	flex: 1 1 auto;
	min-width: 0;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	line-height: 1.35;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.slot-require-check input[type="checkbox"] {
	flex-shrink: 0;
	width: 17px;
	height: 17px;
	accent-color: var(--primary, #0070cc);
}
.slot-row-actions {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
.slot-move-btn,
.slot-remove-btn {
	flex-shrink: 0;
	min-width: 38px;
	min-height: 38px;
	padding: 0 8px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.slot-remove-btn {
	color: #b91c1c;
	border-color: #fecaca;
}
.slot-move-btn .ms,
.slot-remove-btn .ms {
	font-size: 18px;
}
@media (hover: hover) and (pointer: fine) {
	.slot-remove-btn:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
@media (max-width: 680px) {
	.slot-fields-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.slot-name-field {
		grid-column: 1 / -1;
	}
	.slots-action-btn,
	.field-control,
	.slot-move-btn,
	.slot-remove-btn {
		min-height: 44px;
	}
	.slot-move-btn,
	.slot-remove-btn {
		min-width: 44px;
	}
}
</style>
