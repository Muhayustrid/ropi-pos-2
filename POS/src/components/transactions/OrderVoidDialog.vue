<template>
	<CashierDialog
		form-sheet
		size="medium"
		data-order-void-dialog
		:busy="submitting"
		:title="t('transactions.voidTitle', { no: order.order_no || order.name })"
		@close="!submitting && emit('close')"
	>
		<form
			:id="`${uid}-void-form`"
			data-void-form
			class="dialog-form"
			@submit.prevent="handleSubmit"
		>
			<NoticeBanner
				type="warning"
				:inline="true"
				:dismissible="false"
				:message="t('transactions.voidWarning')"
			/>

			<dl class="target-summary">
				<div>
					<dt>{{ t("transactions.colOrderNo") }}</dt>
					<dd class="tabular-nums"><strong>{{ order.order_no || order.name }}</strong></dd>
				</div>
				<div>
					<dt>{{ t("transactions.colPayment") }}</dt>
					<dd>{{ order.payment_method_name || order.payment_category || "-" }}</dd>
				</div>
				<div>
					<dt>{{ t("transactions.colTotal") }}</dt>
					<dd class="tabular-nums"><strong>{{ formatRupiah(order.grand_total) }}</strong></dd>
				</div>
			</dl>

			<NoticeBanner
				v-if="displayError"
				type="error"
				:inline="true"
				:message="displayError"
				@close="localError = ''; emit('clear-error')"
			/>

			<div class="form-field">
				<label :for="`${uid}-void-reason`" class="form-label">
					{{ t("transactions.voidReasonLabel") }} <span class="required">*</span>
				</label>
				<textarea
					:id="`${uid}-void-reason`"
					v-model="reason"
					rows="3"
					class="form-input form-textarea"
					data-void-reason
					:disabled="submitting"
					:placeholder="t('transactions.voidReasonPlaceholder')"
				/>
			</div>

			<div v-if="requireRefundCode" class="form-field">
				<label :for="`${uid}-void-refund-code`" class="form-label">
					{{ t("transactions.refundCodeLabel") }} <span class="required">*</span>
				</label>
				<input
					:id="`${uid}-void-refund-code`"
					v-model="refundCode"
					type="text"
					autocomplete="off"
					class="form-input refund-code-input"
					data-void-refund-code
					:disabled="submitting"
					:placeholder="t('transactions.refundCodePlaceholder')"
				/>
			</div>
		</form>

		<template #footer>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				:disabled="submitting"
				@click="emit('close')"
			>
				{{ t("common.cancel") }}
			</button>
			<button
				type="submit"
				:form="`${uid}-void-form`"
				class="btn btn-danger action-btn"
				data-void-submit
				:disabled="submitting"
			>
				{{ submitting ? t("transactions.voiding") : t("transactions.voidSubmit") }}
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, ref, useId } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	order: { type: Object, required: true },
	requireRefundCode: { type: Boolean, default: false },
	submitting: { type: Boolean, default: false },
	formError: { type: String, default: "" },
})

const emit = defineEmits(["submit", "close", "clear-error"])

const uid = useId()
const reason = ref("")
const refundCode = ref("")
const localError = ref("")
const displayError = computed(() => localError.value || props.formError)

function handleSubmit() {
	if (props.submitting) {
		return
	}
	localError.value = ""
	const cleanReason = String(reason.value || "").trim()
	if (!cleanReason) {
		localError.value = t("transactions.voidReasonRequired")
		return
	}
	const cleanCode = String(refundCode.value || "").trim().toUpperCase()
	if (props.requireRefundCode && !cleanCode) {
		localError.value = t("transactions.refundCodeRequired")
		return
	}
	emit("submit", { reason: cleanReason, refundCode: cleanCode })
}
</script>

<style scoped>
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.target-summary {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	margin: 0;
	padding: 12px 14px;
	background: var(--v2-bg, #f8fafc);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
}
.target-summary dt {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	margin-bottom: 2px;
}
.target-summary dd {
	margin: 0;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.refund-code-input {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-weight: 700;
	letter-spacing: 0.08em;
	text-transform: uppercase;
}
.action-btn {
	min-height: 40px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.target-summary {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn {
		min-height: 44px;
	}
}
</style>
