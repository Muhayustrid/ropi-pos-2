<template>
	<FormPageSheet
		data-expense-dialog
		max-width="640px"
		:busy="submitting || uploadingProof"
		:title="isEditing ? t('expenses.editExpense') : t('expenses.addExpense')"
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
				:form="`${uid}-expense-form`"
				class="btn btn-primary action-btn"
				data-save-expense
				:disabled="submitting || uploadingProof"
			>
				<span class="ms" aria-hidden="true">save</span>
				<span>
					{{
						uploadingProof
							? t("expenses.proofUploading")
							: submitting
								? t("common.saving")
								: t("common.save")
					}}
				</span>
			</button>
		</template>

		<form
			:id="`${uid}-expense-form`"
			data-expense-form
			class="dialog-form"
			@submit.prevent="handleSubmit"
		>
			<fieldset :disabled="submitting" class="dialog-fieldset">
				<NoticeBanner
					v-if="displayError"
					type="error"
					:inline="true"
					:message="displayError"
					@close="localError = ''; emit('clear-error')"
				/>

				<div class="form-grid-2">
					<div class="form-field">
						<label :for="`${uid}-exp-date`" class="form-label">
							{{ t("expenses.dateLabel") }} <span class="required">*</span>
						</label>
						<input
							:id="`${uid}-exp-date`"
							v-model="expenseDate"
							type="date"
							class="form-input field-control"
							data-expense-date
						/>
					</div>
					<div class="form-field">
						<label :for="`${uid}-exp-category`" class="form-label">
							{{ t("expenses.categoryLabel") }} <span class="required">*</span>
						</label>
						<select
							:id="`${uid}-exp-category`"
							v-model="category"
							class="form-input form-select field-control"
							data-expense-category
							:disabled="uploadingProof"
						>
							<option value="">{{ t("expenses.selectCategory") }}</option>
							<option
								v-for="cat in categoryOptions"
								:key="cat.name"
								:value="cat.name"
							>
								{{ cat.label }}
							</option>
						</select>
					</div>
				</div>

				<div class="form-field">
					<label :for="`${uid}-exp-desc`" class="form-label">
						{{ t("expenses.descriptionLabel") }} <span class="required">*</span>
					</label>
					<input
						:id="`${uid}-exp-desc`"
						v-model="description"
						type="text"
						maxlength="200"
						class="form-input field-control"
						data-expense-description
						:placeholder="t('expenses.descriptionPlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label :for="`${uid}-exp-amount`" class="form-label">
							{{ t("expenses.amountLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							:id="`${uid}-exp-amount`"
							v-model="amount"
							class="field-control"
							data-expense-amount
						/>
					</div>
					<div class="form-field">
						<label :for="`${uid}-exp-method`" class="form-label">
							{{ t("expenses.paymentMethodLabel") }} <span class="required">*</span>
						</label>
						<select
							:id="`${uid}-exp-method`"
							v-model="paymentMethodName"
							class="form-input form-select field-control"
							data-expense-payment-method
						>
							<option v-for="method in methodOptions" :key="method" :value="method">
								{{ method }}
							</option>
						</select>
					</div>
				</div>

				<div class="form-field">
					<label :for="`${uid}-exp-proof`" class="form-label">
						{{ t("expenses.proofLabel") }}
					</label>
					<div class="proof-box">
						<input
							:id="`${uid}-exp-proof`"
							type="file"
							class="proof-input"
							data-expense-proof-input
							:accept="PROOF_ACCEPT"
							:disabled="!category || uploadingProof || submitting"
							@change="handleProofPick"
						/>
						<p v-if="!category" class="proof-hint proof-warn">
							{{ t("expenses.proofSelectCategoryFirst") }}
						</p>
						<p v-else class="proof-hint">{{ t("purchasing.proofHint") }}</p>
						<div v-if="uploadingProof" class="proof-status">
							<span class="ms" aria-hidden="true">cloud_upload</span>
							<span>{{ t("expenses.proofUploading") }}</span>
						</div>
						<div v-else-if="proofUrl" class="proof-selected">
							<span class="ms" aria-hidden="true">attach_file</span>
							<a
								v-if="safeProofUrl(proofUrl)"
								:href="safeProofUrl(proofUrl)"
								target="_blank"
								rel="noopener noreferrer"
								class="proof-name proof-link"
							>
								{{ proofFileName || proofUrl }}
							</a>
							<span v-else class="proof-name">{{ proofFileName || proofUrl }}</span>
							<button
								type="button"
								class="btn btn-outline btn-sm clear-proof-btn"
								data-clear-expense-proof
								@click="emit('clear-proof')"
							>
								{{ t("expenses.proofClear") }}
							</button>
						</div>
					</div>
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
import { t } from "@/utils/i18n"
import { parseStrictNumber } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import {
	FALLBACK_PAYMENT_METHODS,
	PROOF_ACCEPT,
	isIsoDate,
	safeProofUrl,
	todayIsoDate,
	validateProofFile,
} from "@/utils/purchasingHelpers"

const props = defineProps({
	initial: { type: Object, default: null },
	categories: { type: Array, default: () => [] },
	paymentMethods: { type: Array, default: () => [] },
	submitting: { type: Boolean, default: false },
	uploadingProof: { type: Boolean, default: false },
	proofUrl: { type: String, default: "" },
	proofFileName: { type: String, default: "" },
	proofChanged: { type: Boolean, default: false },
	formError: { type: String, default: "" },
})

const emit = defineEmits(["upload-proof", "clear-proof", "submit", "close", "clear-error"])

const uid = useId()
const isEditing = computed(() => Boolean(props.initial?.name))
const localError = ref("")
const expenseDate = ref(todayIsoDate())
const category = ref("")
const description = ref("")
const amount = ref("")
const paymentMethodName = ref("")

const displayError = computed(() => localError.value || props.formError)

const categoryOptions = computed(() => {
	const options = []
	const seen = new Set()
	for (const cat of props.categories) {
		if (!cat?.name || !Number(cat.is_active ?? 1)) {
			continue
		}
		seen.add(cat.name)
		options.push({ name: cat.name, label: cat.category_name || cat.name })
	}
	// Preserve an archived category when editing an older expense referencing it.
	if (props.initial?.category && !seen.has(props.initial.category)) {
		options.unshift({
			name: props.initial.category,
			label: formatOptionLabel(
				props.initial.category_name || props.initial.category,
				0,
			),
		})
	}
	return options
})

const methodOptions = computed(() => {
	const names = props.paymentMethods
		.map((item) => String(item?.method_name || "").trim())
		.filter(Boolean)
	const list = names.length ? [...new Set(names)] : [...FALLBACK_PAYMENT_METHODS]
	const existing = String(props.initial?.payment_method_name || "").trim()
	if (existing && !list.includes(existing)) {
		list.unshift(existing)
	}
	return list
})

const defaultMethod = computed(() => {
	const flagged = props.paymentMethods.find((item) => Number(item?.is_default) === 1)
	return flagged?.method_name || methodOptions.value[0] || FALLBACK_PAYMENT_METHODS[0]
})

function syncFromInitial() {
	localError.value = ""
	if (props.initial?.name) {
		expenseDate.value = props.initial.expense_date || todayIsoDate()
		category.value = props.initial.category || ""
		description.value = props.initial.description || ""
		amount.value = Number(props.initial.amount || 0)
		paymentMethodName.value = props.initial.payment_method_name || defaultMethod.value
	} else {
		expenseDate.value = todayIsoDate()
		category.value = ""
		description.value = ""
		amount.value = ""
		paymentMethodName.value = defaultMethod.value
	}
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
	if (!category.value) {
		localError.value = t("expenses.proofSelectCategoryFirst")
		return
	}
	const validationError = validateProofFile(file)
	if (validationError) {
		localError.value = validationError
		return
	}
	// save_expense reattaches proof files by outlet ownership, so any active outlet category works.
	emit("upload-proof", { file, category: category.value })
}

function handleSubmit() {
	if (props.submitting || props.uploadingProof) {
		return
	}
	localError.value = ""
	if (!isIsoDate(expenseDate.value)) {
		localError.value = t("expenses.dateRequired")
		return
	}
	if (!category.value) {
		localError.value = t("expenses.categoryRequired")
		return
	}
	const cleanDescription = String(description.value || "").trim()
	if (!cleanDescription) {
		localError.value = t("expenses.descriptionRequired")
		return
	}
	const numericAmount = parseStrictNumber(amount.value, { allowZero: false })
	if (numericAmount === null) {
		localError.value = t("expenses.amountInvalid")
		return
	}
	const cleanMethod = String(paymentMethodName.value || "").trim()
	if (!cleanMethod) {
		localError.value = t("expenses.paymentMethodRequired")
		return
	}
	const data = {
		...(props.initial?.name ? { name: props.initial.name } : {}),
		expense_date: expenseDate.value,
		category: category.value,
		description: cleanDescription,
		amount: numericAmount,
		payment_method_name: cleanMethod,
	}
	if (props.proofChanged || (!isEditing.value && props.proofUrl)) {
		data.proof_file = props.proofUrl || null
	}
	emit("submit", data)
}

watch(
	() => props.initial,
	syncFromInitial,
	{ immediate: true },
)

watch(methodOptions, (options) => {
	if (!options.includes(paymentMethodName.value)) {
		paymentMethodName.value = defaultMethod.value
	}
})
</script>

<style scoped>
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.dialog-fieldset {
	border: 0;
	padding: 0;
	margin: 0;
	display: flex;
	flex-direction: column;
	gap: 16px;
	min-width: 0;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.proof-box {
	border: 1px dashed var(--v2-border, #cbd5e1);
	border-radius: 12px;
	padding: 12px;
	display: flex;
	flex-direction: column;
	gap: 8px;
	background: var(--v2-bg, #f8fafc);
}
.proof-input {
	font-size: 13px;
}
.proof-hint {
	margin: 0;
	font-size: 12px;
	color: #475569;
}
.proof-warn {
	color: #9a3412;
}
.proof-status,
.proof-selected {
	display: flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
	flex-wrap: wrap;
}
.proof-name {
	flex: 1 1 auto;
	min-width: 0;
	overflow-wrap: anywhere;
}
.proof-link {
	color: var(--primary, #0070cc);
	text-decoration: none;
}
.action-btn,
.field-control,
.clear-proof-btn {
	min-height: 40px;
}
@media (hover: hover) and (pointer: fine) {
	.proof-link:hover {
		text-decoration: underline;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.field-control,
	.clear-proof-btn {
		min-height: 44px;
	}
}
</style>
