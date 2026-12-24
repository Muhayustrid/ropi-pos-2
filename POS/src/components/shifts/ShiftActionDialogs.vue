<template>
	<CashierDialog
		v-if="open"
		:class="{ 'shift-mandatory-backdrop': isMandatoryOpen }"
		:form-sheet="!isMandatoryOpen"
		:inline="inline"
		:dismissible="!isMandatoryOpen"
		:size="mode === 'open' ? 'compact' : 'medium'"
		:title="dialogTitle"
		:busy="submitting || printing"
		@close="closeDialog"
	>
		<div v-if="closedShift" class="closed-step">
			<div class="closed-banner">
				<span class="ms closed-icon" aria-hidden="true">check_circle</span>
				<div>
					<strong>{{ t("shifts.closedSuccessTitle") }}</strong>
					<p>{{ t("shifts.closedSuccessBody", { name: closedShift.name }) }}</p>
				</div>
			</div>

			<NoticeBanner
				v-if="printError"
				type="error"
				:inline="true"
				:message="printError"
				@close="printError = ''"
			/>

			<ShiftSummaryMetrics :shift="closedShift" :show-closing-result="true" />
		</div>

		<form
			v-else-if="mode === 'open'"
			:id="formId"
			data-shift-form
			class="dialog-form"
			@submit.prevent="submitOpen"
		>
			<NoticeBanner
				v-if="isMandatoryOpen"
				type="warning"
				:inline="true"
				:dismissible="false"
				:message="t('cashier.shiftGateBody')"
			/>

			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<div class="form-field">
				<label :for="openingCashId" class="form-label">
					{{ t("shifts.openingCashLabel") }}
				</label>
				<IndonesianNumberInput
					:id="openingCashId"
					v-model="openingCash"
					class="field-control"
					data-opening-cash
				/>
			</div>

			<div class="form-field">
				<label :for="shiftLabelId" class="form-label">
					{{ t("shifts.shiftLabel") }}
				</label>
				<div class="preset-row">
					<button
						v-for="preset in SHIFT_PRESETS"
						:key="preset.value"
						type="button"
						class="btn preset-btn"
						:class="shiftLabel === preset.value ? 'btn-primary' : 'btn-secondary'"
						:aria-pressed="String(shiftLabel === preset.value)"
						:data-shift-preset="preset.value"
						@click="shiftLabel = preset.value"
					>
						{{ t(preset.key) }}
					</button>
				</div>
				<input
					:id="shiftLabelId"
					v-model="shiftLabel"
					type="text"
					class="form-input field-control"
					data-shift-label
					:placeholder="t('shifts.shiftLabelPlaceholder')"
				/>
			</div>
		</form>

		<div v-else class="dialog-form">
			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<div v-if="loadingSummary" class="loading-box">
				{{ t("common.loading") }}
			</div>

			<template v-else-if="summary">
				<NoticeBanner
					v-if="mode === 'force-close'"
					type="warning"
					:inline="true"
					:dismissible="false"
					:message="
						t('shifts.forceCloseWarning', {
							name: summary.cashier_name || summary.cashier,
						})
					"
				/>

				<ShiftSummaryMetrics :shift="summary" />

				<form
					:id="formId"
					data-shift-form
					class="dialog-form"
					@submit.prevent="submitClose"
				>
					<div class="form-field">
						<label :for="closingCashId" class="form-label">
							{{ t("shifts.closingCashLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							:id="closingCashId"
							v-model="closingCash"
							class="field-control"
							data-closing-cash
						/>
						<div class="live-diff-row" data-cash-diff>
							<span>{{ t("shifts.cashDiffLabel") }}</span>
							<strong class="tabular-nums" :class="diffToneClass">
								{{ formattedLiveDiff }}
							</strong>
						</div>
					</div>

					<div class="form-field">
						<label :for="closingNotesId" class="form-label">
							{{ t("shifts.closingNotesLabel") }}
							<span v-if="mode === 'force-close'" class="required">*</span>
						</label>
						<textarea
							:id="closingNotesId"
							v-model="closingNotes"
							rows="3"
							class="form-input form-textarea"
							data-closing-notes
							:aria-required="mode === 'force-close' ? 'true' : undefined"
							:aria-invalid="isForceCloseNotesMissing ? 'true' : undefined"
							:aria-describedby="
								isForceCloseNotesMissing ? closingNotesErrorId : undefined
							"
							:placeholder="
								mode === 'force-close'
									? t('shifts.closingNotesRequiredPlaceholder')
									: t('shifts.closingNotesPlaceholder')
							"
						/>
						<p
							v-if="isForceCloseNotesMissing"
							:id="closingNotesErrorId"
							class="field-hint-error"
						>
							{{ t("shifts.forceCloseNotesRequired") }}
						</p>
					</div>
				</form>
			</template>
		</div>

		<template #footer>
			<template v-if="closedShift">
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="printing"
					@click="closeDialog"
				>
					{{ t("common.close") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-print-closing
					:disabled="printing"
					@click="handlePrintClosing"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ printing ? t("shifts.printing") : t("shifts.printClosing") }}</span>
				</button>
			</template>
			<template v-else>
				<button
					v-if="!isMandatoryOpen"
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="submitting"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					:form="formId"
					class="btn action-btn"
					:class="[
						mode === 'force-close' ? 'btn-danger' : 'btn-primary',
						{ 'action-btn-full': isMandatoryOpen },
					]"
					data-shift-submit
					:disabled="submitDisabled"
				>
					{{ submitLabel }}
				</button>
			</template>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import ShiftSummaryMetrics from "@/components/shifts/ShiftSummaryMetrics.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { printShiftClosing } from "@/utils/print/printService"

const SHIFT_PRESETS = [
	{ value: "Pagi", key: "shifts.presetMorning" },
	{ value: "Siang", key: "shifts.presetAfternoon" },
	{ value: "Malam", key: "shifts.presetEvening" },
]

const props = defineProps({
	open: { type: Boolean, default: false },
	mode: {
		type: String,
		default: "open",
		validator: (value) => ["open", "close", "force-close"].includes(value),
	},
	outlet: { type: String, default: "" },
	shift: { type: Object, default: null },
	mandatory: { type: Boolean, default: false },
	inline: { type: Boolean, default: false },
})

const emit = defineEmits(["update:open", "completed"])

const auth = useAuthStore()
const formId = useId()
const openingCashId = `${formId}-opening-cash`
const shiftLabelId = `${formId}-label`
const closingCashId = `${formId}-closing-cash`
const closingNotesId = `${formId}-closing-notes`
const closingNotesErrorId = `${formId}-closing-notes-error`

const openingCash = ref(0)
const shiftLabel = ref("")
const closingCash = ref(0)
const closingNotes = ref("")
const summary = ref(null)
const closedShift = ref(null)
const loadingSummary = ref(false)
const submitting = ref(false)
const printing = ref(false)
const errorMessage = ref("")
const printError = ref("")

let loadSeq = 0

const isMandatoryOpen = computed(
	() => props.mandatory && props.mode === "open" && !closedShift.value,
)

const dialogTitle = computed(() => {
	if (closedShift.value) {
		return t("shifts.closedSuccessTitle")
	}
	if (props.mode === "open") {
		return props.mandatory ? t("cashier.shiftGateTitle") : t("shifts.openTitle")
	}
	return props.mode === "force-close"
		? t("shifts.forceCloseTitle")
		: t("shifts.closeTitle")
})

const liveDiff = computed(() => {
	const actual = parseNonNegativeCash(closingCash.value, false)
	if (actual === null || !summary.value) {
		return null
	}
	return Math.round(actual - Number(summary.value.expected_cash || 0))
})

const formattedLiveDiff = computed(() => {
	if (liveDiff.value === null) {
		return "-"
	}
	if (liveDiff.value > 0) {
		return `+${formatRupiah(liveDiff.value)}`
	}
	return formatRupiah(liveDiff.value)
})

const diffToneClass = computed(() => {
	if (liveDiff.value === null || liveDiff.value === 0) {
		return "diff-zero"
	}
	return liveDiff.value > 0 ? "diff-positive" : "diff-negative"
})

const isForceCloseNotesMissing = computed(
	() => props.mode === "force-close" && !closingNotes.value.trim(),
)

const submitDisabled = computed(() => {
	if (submitting.value) {
		return true
	}
	if (props.mode === "open") {
		return !props.outlet
	}
	if (loadingSummary.value || !summary.value) {
		return true
	}
	if (parseNonNegativeCash(closingCash.value, false) === null) {
		return true
	}
	if (props.mode === "force-close" && !closingNotes.value.trim()) {
		return true
	}
	return false
})

const submitLabel = computed(() => {
	if (props.mode === "open") {
		return submitting.value ? t("shifts.opening") : t("shifts.openSubmit")
	}
	if (submitting.value) {
		return t("shifts.closing")
	}
	return props.mode === "force-close"
		? t("shifts.forceCloseSubmit")
		: t("shifts.closeSubmit")
})

function resetState() {
	loadSeq += 1
	openingCash.value = 0
	shiftLabel.value = ""
	closingCash.value = 0
	closingNotes.value = ""
	summary.value = null
	closedShift.value = null
	loadingSummary.value = false
	submitting.value = false
	printing.value = false
	errorMessage.value = ""
	printError.value = ""
}

async function loadSummary() {
	const targetOutlet = props.outlet
	const fallbackShift =
		props.mode === "close" && targetOutlet === auth.activeOutlet?.name
			? auth.activeShift?.name
			: undefined
	const shiftName = props.shift?.name || fallbackShift
	if (!targetOutlet || (props.mode === "force-close" && !shiftName)) {
		return
	}
	const seq = ++loadSeq
	loadingSummary.value = true
	errorMessage.value = ""
	try {
		const args = { outlet: targetOutlet }
		if (shiftName) {
			args.shift = shiftName
		}
		const result = await callMethod("ropi_pos_2.api.shifts.get_shift_summary", args)
		if (seq !== loadSeq) {
			return
		}
		summary.value = result
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.summaryLoadFailed")
	} finally {
		if (seq === loadSeq) {
			loadingSummary.value = false
		}
	}
}

async function submitOpen() {
	if (submitting.value || !props.outlet) {
		return
	}
	const cash = parseNonNegativeCash(openingCash.value, true)
	if (cash === null) {
		errorMessage.value = t("shifts.openingCashInvalid")
		return
	}
	const seq = loadSeq
	const targetOutlet = props.outlet
	submitting.value = true
	errorMessage.value = ""
	try {
		const args = { outlet: targetOutlet, opening_cash: cash }
		const cleanLabel = shiftLabel.value.trim()
		if (cleanLabel) {
			args.shift_label = cleanLabel
		}
		const result = await callMethod("ropi_pos_2.api.shifts.open_shift", args)
		if (targetOutlet === auth.activeOutlet?.name) {
			auth.activeShift = result
		}
		if (seq !== loadSeq) {
			return
		}
		emit("completed", result)
		emit("update:open", false)
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.openFailed")
	} finally {
		if (seq === loadSeq) {
			submitting.value = false
		}
	}
}

async function submitClose() {
	if (submitting.value || !summary.value || !props.outlet) {
		return
	}
	const cash = parseNonNegativeCash(closingCash.value, false)
	if (cash === null) {
		errorMessage.value = t("shifts.closingCashInvalid")
		return
	}
	const notes = closingNotes.value.trim()
	if (props.mode === "force-close" && !notes) {
		errorMessage.value = t("shifts.forceCloseNotesRequired")
		return
	}
	const seq = loadSeq
	const targetOutlet = props.outlet
	const shiftName = summary.value.name
	const method =
		props.mode === "force-close"
			? "ropi_pos_2.api.shifts.force_close_shift"
			: "ropi_pos_2.api.shifts.close_shift"
	const args = {
		outlet: targetOutlet,
		shift: shiftName,
		closing_cash: cash,
	}
	if (notes) {
		args.closing_notes = notes
	}

	submitting.value = true
	errorMessage.value = ""
	try {
		const result = await callMethod(method, args)
		if (shiftName === auth.activeShift?.name) {
			auth.activeShift = null
		}
		if (seq !== loadSeq) {
			return
		}
		closedShift.value = result
		emit("completed", result)
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("shifts.closeFailed")
	} finally {
		if (seq === loadSeq) {
			submitting.value = false
		}
	}
}

async function handlePrintClosing() {
	if (!closedShift.value || printing.value) {
		return
	}
	const seq = loadSeq
	printing.value = true
	printError.value = ""
	try {
		await printShiftClosing(
			closedShift.value,
			closedShift.value.outlet_info || auth.activeOutlet,
		)
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		printError.value = error?.message || t("shifts.printFailed")
	} finally {
		if (seq === loadSeq) {
			printing.value = false
		}
	}
}

function closeDialog() {
	if (isMandatoryOpen.value || submitting.value || printing.value) {
		return
	}
	emit("update:open", false)
}

function parseNonNegativeCash(value, allowBlankAsZero) {
	if (value === "" || value === null || value === undefined) {
		return allowBlankAsZero ? 0 : null
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return null
	}
	return numeric
}

watch(
	() => [props.open, props.mode, props.outlet, props.shift?.name],
	([isOpen, mode, outlet, shiftName], prev = []) => {
		const [wasOpen, prevMode, prevOutlet, prevShiftName] = prev
		// Keep confirmation/in-flight state intact when parent clears shift ref after closing.
		const onlyShiftChangedWhileOpen =
			isOpen &&
			wasOpen &&
			mode === prevMode &&
			outlet === prevOutlet &&
			shiftName !== prevShiftName
		if (onlyShiftChangedWhileOpen && (closedShift.value || submitting.value)) {
			return
		}
		resetState()
		if (isOpen && (mode === "close" || mode === "force-close")) {
			loadSummary()
		}
	},
	{ immediate: true },
)
</script>

<style scoped>
.dialog-form,
.closed-step {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.preset-row {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.preset-btn,
.field-control,
.action-btn {
	min-height: 40px;
}
.preset-btn {
	flex: 1 1 0;
	justify-content: center;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.action-btn-full {
	width: 100%;
	justify-content: center;
}
.shift-mandatory-backdrop {
	position: absolute !important;
	inset: 0 !important;
	z-index: 60 !important;
	align-items: center !important;
	justify-content: center !important;
	padding: 16px !important;
	background: rgba(15, 23, 42, 0.48) !important;
	backdrop-filter: blur(4px) !important;
}
.shift-mandatory-backdrop :deep(.cashier-modal-window.compact) {
	max-height: calc(100% - 8px) !important;
}
.loading-box {
	padding: 24px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.live-diff-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 8px 12px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13.5px;
}
.diff-zero {
	color: #15803d;
}
.diff-positive {
	color: var(--primary-dark, #005ba6);
}
.diff-negative {
	color: #b91c1c;
}
.field-hint-error {
	margin: 0;
	font-size: 12.5px;
	color: #b91c1c;
}
.closed-banner {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
	color: #15803d;
}
.closed-banner strong {
	display: block;
	font-size: 14px;
}
.closed-banner p {
	margin: 2px 0 0;
	font-size: 13px;
}
.closed-icon {
	font-size: 22px;
	flex-shrink: 0;
}
.btn-danger {
	background: #b91c1c;
	color: #ffffff;
	border: 1px solid #b91c1c;
}
.btn-danger:hover:not(:disabled) {
	background: #991b1b;
}
.btn-danger:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.preset-btn,
	.field-control,
	.action-btn {
		min-height: 44px;
	}
}
</style>
