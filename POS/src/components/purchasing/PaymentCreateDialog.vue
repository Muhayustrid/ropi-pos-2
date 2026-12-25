<template>
	<FormPageSheet
		data-payment-sheet
		max-width="820px"
		:busy="submitting || uploadingProof"
		:title="t('purchasing.paymentDialogTitle', { no: target.doc_no || target.name })"
		@close="!(submitting || uploadingProof) && emit('close')"
	>
		<template #actions>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				:disabled="submitting || uploadingProof"
				@click="emit('close')"
			>
				{{ t("common.cancel") }}
			</button>
			<button
				type="submit"
				:form="`${uid}-payment-form`"
				class="btn btn-primary action-btn"
				data-payment-submit
				:disabled="submitting || uploadingProof"
			>
				<span class="ms" aria-hidden="true">save</span>
				<span>
					{{
						uploadingProof
							? t("purchasing.proofUploading")
							: submitting
								? t("purchasing.savingPo")
								: t("purchasing.submitPayment")
					}}
				</span>
			</button>
		</template>

		<form
			:id="`${uid}-payment-form`"
			data-payment-form
			class="dialog-form"
			@submit.prevent="handleSubmit"
		>
			<fieldset :disabled="submitting" class="dialog-fieldset">
				<dl class="target-summary">
					<div>
						<dt>{{ t("purchasing.colDocNo") }}</dt>
						<dd class="tabular-nums"><strong>{{ target.doc_no || target.name }}</strong></dd>
					</div>
					<div>
						<dt>{{ t("purchasing.colSupplier") }}</dt>
						<dd>{{ target.supplier_name || target.supplier }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.colOutstanding") }}</dt>
						<dd class="tabular-nums outstanding-value">{{ formatRupiah(outstandingAmount) }}</dd>
					</div>
				</dl>

				<NoticeBanner
					v-if="displayError"
					type="error"
					:inline="true"
					:message="displayError"
					@close="localError = ''; emit('clear-error')"
				/>

				<div class="form-grid-2">
					<div class="form-field">
						<label :for="`${uid}-pay-date`" class="form-label">
							{{ t("purchasing.paymentDateLabel") }} <span class="required">*</span>
						</label>
						<input
							:id="`${uid}-pay-date`"
							v-model="paymentDate"
							type="date"
							:max="maxToday"
							class="form-input field-control"
							data-payment-date
						/>
					</div>

					<div class="form-field">
						<label :for="`${uid}-pay-method`" class="form-label">
							{{ t("purchasing.paymentMethodLabel") }} <span class="required">*</span>
						</label>
						<select
							:id="`${uid}-pay-method`"
							v-model="paymentMethodName"
							class="form-input form-select field-control"
							data-payment-method
						>
							<option v-for="method in methodOptions" :key="method" :value="method">
								{{ method }}
							</option>
						</select>
					</div>
				</div>

				<div class="form-field">
					<div class="label-row">
						<label :for="`${uid}-pay-amount`" class="form-label">
							{{ t("purchasing.paymentAmountLabel") }} <span class="required">*</span>
						</label>
						<button
							type="button"
							class="btn btn-secondary btn-sm pay-full-btn"
							data-pay-full
							@click="fillFullAmount"
						>
							{{ t("purchasing.payFull") }}
						</button>
					</div>
					<IndonesianNumberInput
						:id="`${uid}-pay-amount`"
						v-model="amount"
						class="field-control"
						data-payment-amount
					/>
				</div>

				<div class="form-field">
					<label :for="`${uid}-pay-ref`" class="form-label">
						{{ t("purchasing.paymentRefLabel") }}
					</label>
					<input
						:id="`${uid}-pay-ref`"
						v-model="referenceNo"
						type="text"
						class="form-input field-control tabular-nums"
						data-payment-ref
						:placeholder="t('purchasing.paymentRefPlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label :for="`${uid}-pay-proof`" class="form-label">
						{{ t("purchasing.proofFileLabel") }}
					</label>
					<div class="proof-box">
						<input
							:id="`${uid}-pay-proof`"
							type="file"
							class="proof-input"
							data-proof-input
							:accept="PROOF_ACCEPT"
							:disabled="uploadingProof || submitting"
							@change="handleProofPick"
						/>
						<p class="proof-hint">{{ t("purchasing.proofHint") }}</p>
						<div v-if="uploadingProof" class="proof-status">
							<span class="ms" aria-hidden="true">cloud_upload</span>
							<span>{{ t("purchasing.proofUploading") }}</span>
						</div>
						<div v-else-if="proofUrl" class="proof-selected">
							<span class="ms" aria-hidden="true">attach_file</span>
							<span class="proof-name">{{ proofFileName || proofUrl }}</span>
							<button
								type="button"
								class="btn btn-outline btn-sm clear-proof-btn"
								data-clear-proof
								@click="emit('clear-proof')"
							>
								{{ t("purchasing.proofClear") }}
							</button>
						</div>
					</div>
				</div>

				<div class="form-field">
					<label :for="`${uid}-pay-notes`" class="form-label">
						{{ t("purchasing.notesLabel") }}
					</label>
					<textarea
						:id="`${uid}-pay-notes`"
						v-model="notes"
						rows="2"
						class="form-input form-textarea"
						data-payment-notes
						:placeholder="t('purchasing.notesPlaceholder')"
					/>
				</div>
			</fieldset>
		</form>
	</FormPageSheet>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { formatRupiah, t } from "@/utils/i18n"
import { parseStrictNumber, toFiniteNumber } from "@/utils/inventoryHelpers"
import {
	FALLBACK_PAYMENT_METHODS,
	PROOF_ACCEPT,
	isIsoDate,
	todayIsoDate,
	validateProofFile,
} from "@/utils/purchasingHelpers"

const props = defineProps({
	target: { type: Object, required: true },
	paymentMethods: { type: Array, default: () => [] },
	submitting: { type: Boolean, default: false },
	uploadingProof: { type: Boolean, default: false },
	proofUrl: { type: String, default: "" },
	proofFileName: { type: String, default: "" },
	formError: { type: String, default: "" },
})

const emit = defineEmits(["upload-proof", "clear-proof", "submit", "close", "clear-error"])

const uid = useId()
const maxToday = computed(() => todayIsoDate())
const localError = ref("")
const paymentDate = ref(todayIsoDate())
const amount = ref("")
const referenceNo = ref("")
const notes = ref("")

const methodOptions = computed(() => {
	const names = props.paymentMethods
		.map((item) => String(item?.method_name || "").trim())
		.filter(Boolean)
	return names.length ? [...new Set(names)] : [...FALLBACK_PAYMENT_METHODS]
})

const defaultMethod = computed(() => {
	const flagged = props.paymentMethods.find((item) => Number(item?.is_default) === 1)
	return flagged?.method_name || methodOptions.value[0] || FALLBACK_PAYMENT_METHODS[0]
})

const paymentMethodName = ref(defaultMethod.value)
watch(methodOptions, (options) => {
	if (!options.includes(paymentMethodName.value)) {
		paymentMethodName.value = defaultMethod.value
	}
})
const outstandingAmount = computed(() => Math.round(toFiniteNumber(props.target?.outstanding_amount, 0)))
const displayError = computed(() => localError.value || props.formError)

function fillFullAmount() {
	amount.value = outstandingAmount.value
	localError.value = ""
}

function handleProofPick(event) {
	localError.value = ""
	emit("clear-error")
	const file = event?.target?.files?.[0]
	if (event?.target) {
		event.target.value = ""
	}
	if (!file) {
		return
	}
	const validationError = validateProofFile(file)
	if (validationError) {
		localError.value = validationError
		return
	}
	emit("upload-proof", file)
}

function handleSubmit() {
	if (props.uploadingProof) {
		return
	}
	localError.value = ""
	if (!isIsoDate(paymentDate.value)) {
		localError.value = t("purchasing.paymentDateRequired")
		return
	}
	if (paymentDate.value > todayIsoDate()) {
		localError.value = t("purchasing.paymentDateFutureError")
		return
	}
	const numericAmount = parseStrictNumber(amount.value, { allowZero: false })
	if (numericAmount === null) {
		localError.value = t("purchasing.paymentAmountInvalid")
		return
	}
	if (Math.round(numericAmount) > outstandingAmount.value) {
		localError.value = t("purchasing.paymentAmountExceeds", {
			max: formatRupiah(outstandingAmount.value),
		})
		return
	}
	const cleanMethod = String(paymentMethodName.value || "").trim()
	if (!cleanMethod) {
		localError.value = t("purchasing.paymentMethodRequired")
		return
	}
	const data = {
		supplier: props.target.supplier,
		payment_date: paymentDate.value,
		amount: numericAmount,
		payment_method_name: cleanMethod,
		reference_no: String(referenceNo.value || "").trim(),
		notes: String(notes.value || "").trim(),
		...(props.proofUrl ? { proof_file: props.proofUrl } : {}),
	}
	if (props.target.doctype === "POS 2 Purchase Order") {
		data.purchase_order = props.target.name
	} else {
		data.purchase_receipt = props.target.name
	}
	emit("submit", data)
}
</script>

<style scoped>
.dialog-form,
.dialog-fieldset {
	display: flex;
	flex-direction: column;
	gap: 14px;
	border: 0;
	padding: 0;
	margin: 0;
	min-width: 0;
}
.target-summary {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	margin: 0;
	padding: 12px 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
}
.target-summary dt {
	font-size: 11px;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.03em;
	color: var(--v2-muted, #64748b);
	margin-bottom: 3px;
}
.target-summary dd {
	margin: 0;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.outstanding-value {
	font-weight: 700;
	color: var(--primary-dark, #005ba6);
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.label-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.pay-full-btn {
	min-height: 40px;
	padding: 0 12px;
}
.proof-box {
	display: flex;
	flex-direction: column;
	gap: 8px;
	padding: 12px;
	border: 1px dashed #cbd5e1;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
}
.proof-input {
	font-size: 13px;
	min-height: 40px;
}
.proof-hint {
	margin: 0;
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.proof-status,
.proof-selected {
	display: flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
}
.proof-name {
	flex: 1 1 auto;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	font-weight: 500;
}
.clear-proof-btn {
	min-height: 40px;
}
.action-btn,
.field-control {
	min-height: 40px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.target-summary,
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.field-control,
	.pay-full-btn,
	.clear-proof-btn,
	.proof-input {
		min-height: 44px;
	}
}
</style>
