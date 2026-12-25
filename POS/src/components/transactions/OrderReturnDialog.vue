<template>
	<CashierDialog
		form-sheet
		size="large"
		data-order-return-dialog
		:busy="submitting"
		:title="t('transactions.returnTitle', { no: order.order_no || order.name })"
		@close="!submitting && emit('close')"
	>
		<form
			:id="`${uid}-return-form`"
			data-return-form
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

				<div class="section-header-row">
					<h3 class="section-heading">{{ t("transactions.itemsHeading") }}</h3>
					<button
						type="button"
						class="btn btn-secondary btn-sm action-btn"
						data-return-all
						@click="fillAllRemaining"
					>
						{{ t("transactions.returnAllBtn") }}
					</button>
				</div>

				<div class="table-wrap">
					<table class="data-table">
						<thead>
							<tr>
								<th>{{ t("transactions.colItem") }}</th>
								<th class="text-right">{{ t("transactions.colReturnable") }}</th>
								<th class="text-right">{{ t("transactions.colReturnQty") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="item in returnableItems" :key="item.name">
								<td>
									<div class="item-name">{{ item.item_name_snapshot || item.product || item.package || "-" }}</div>
									<div class="item-sub tabular-nums">{{ formatRupiah(item.unit_price) }}</div>
								</td>
								<td class="text-right tabular-nums">
									{{ formatQuantity(item.remaining_returnable_qty) }}
								</td>
								<td class="text-right qty-cell">
									<input
										v-model="qtyByItem[item.name]"
										type="text"
										inputmode="decimal"
										class="form-input field-control qty-input tabular-nums"
										:data-return-qty="item.name"
										:aria-label="`${t('transactions.colReturnQty')} ${item.item_name_snapshot || item.name}`"
										placeholder="0"
									/>
								</td>
							</tr>
						</tbody>
					</table>
				</div>

				<label class="checkbox-control">
					<input
						v-model="restoreStock"
						type="checkbox"
						data-return-restore-stock
					/>
					<span>{{ t("transactions.restoreStockLabel") }}</span>
				</label>

				<div class="form-field">
					<label :for="`${uid}-refund-method`" class="form-label">
						{{ t("transactions.refundMethodLabel") }}
					</label>
					<select
						v-if="canOverridePaymentMethod"
						:id="`${uid}-refund-method`"
						v-model="refundMethod"
						class="form-input form-select field-control"
						data-return-payment-select
					>
						<option v-for="method in refundMethodOptions" :key="method.name" :value="method.name">
							{{ method.label }}
						</option>
					</select>
					<template v-else>
						<div class="readonly-method" data-return-payment-readonly>
							{{ order.payment_method_name || order.payment_category || "-" }}
						</div>
						<p class="field-hint">{{ t("transactions.refundMethodCashierHint") }}</p>
					</template>
				</div>

				<div class="form-field">
					<label :for="`${uid}-return-reason`" class="form-label">
						{{ t("transactions.returnReasonLabel") }} <span class="required">*</span>
					</label>
					<textarea
						:id="`${uid}-return-reason`"
						v-model="reason"
						rows="3"
						class="form-input form-textarea"
						data-return-reason
						:placeholder="t('transactions.returnReasonPlaceholder')"
					/>
				</div>

				<div v-if="requireRefundCode" class="form-field">
					<label :for="`${uid}-return-refund-code`" class="form-label">
						{{ t("transactions.refundCodeLabel") }} <span class="required">*</span>
					</label>
					<input
						:id="`${uid}-return-refund-code`"
						v-model="refundCode"
						type="text"
						autocomplete="off"
						class="form-input field-control refund-code-input"
						data-return-refund-code
						:placeholder="t('transactions.refundCodePlaceholder')"
					/>
				</div>
			</fieldset>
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
				:form="`${uid}-return-form`"
				class="btn btn-primary action-btn"
				data-return-submit
				:disabled="submitting"
			>
				{{ submitting ? t("transactions.returning") : t("transactions.returnSubmit") }}
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import { formatEditableQty, parseReturnQtyInput } from "@/utils/transactionHelpers"

const props = defineProps({
	order: { type: Object, required: true },
	paymentMethods: { type: Array, default: () => [] },
	canOverridePaymentMethod: { type: Boolean, default: false },
	requireRefundCode: { type: Boolean, default: false },
	submitting: { type: Boolean, default: false },
	formError: { type: String, default: "" },
})

const emit = defineEmits(["submit", "close", "clear-error"])

const uid = useId()
const qtyByItem = reactive({})
const restoreStock = ref(true)
const refundMethod = ref(props.order?.payment_method || "")
const reason = ref("")
const refundCode = ref("")
const localError = ref("")

const displayError = computed(() => localError.value || props.formError)
const returnableItems = computed(() =>
	(props.order?.items || []).filter((item) => Number(item?.remaining_returnable_qty || 0) > 0),
)

const refundMethodOptions = computed(() => {
	const options = []
	const seen = new Set()
	for (const method of props.paymentMethods) {
		if (!method?.name || !Number(method.is_active ?? 1)) {
			continue
		}
		seen.add(method.name)
		options.push({
			name: method.name,
			label: method.method_name || method.name,
		})
	}
	// Keep the order's original method selectable even if it has since been archived.
	const origId = props.order?.payment_method
	if (origId && !seen.has(origId)) {
		options.unshift({
			name: origId,
			label: formatOptionLabel(props.order?.payment_method_name || origId, 0),
		})
	}
	return options
})

function resetQtyState() {
	for (const key of Object.keys(qtyByItem)) {
		delete qtyByItem[key]
	}
	for (const item of returnableItems.value) {
		qtyByItem[item.name] = ""
	}
}

function fillAllRemaining() {
	localError.value = ""
	for (const item of returnableItems.value) {
		qtyByItem[item.name] = formatEditableQty(item.remaining_returnable_qty)
	}
}

function handleSubmit() {
	if (props.submitting) {
		return
	}
	localError.value = ""
	const itemsPayload = []

	for (const item of returnableItems.value) {
		const parsed = parseReturnQtyInput(qtyByItem[item.name])
		const label = item.item_name_snapshot || item.product || item.package || item.name
		if (!parsed.valid) {
			localError.value = parsed.tooManyDecimals
				? t("transactions.returnQtyTooManyDecimals", { name: label })
				: t("transactions.returnQtyInvalid", { name: label })
			return
		}
		if (parsed.value === 0) {
			continue
		}
		const maxQty = Number(item.remaining_returnable_qty || 0)
		if (parsed.value > maxQty + 1e-12) {
			localError.value = t("transactions.returnQtyExceeds", {
				name: label,
				max: formatQuantity(maxQty),
			})
			return
		}
		itemsPayload.push({ order_item: item.name, qty: parsed.value })
	}

	if (itemsPayload.length === 0) {
		localError.value = t("transactions.returnSelectAtLeastOne")
		return
	}
	const cleanReason = String(reason.value || "").trim()
	if (!cleanReason) {
		localError.value = t("transactions.returnReasonRequired")
		return
	}
	const cleanCode = String(refundCode.value || "").trim().toUpperCase()
	if (props.requireRefundCode && !cleanCode) {
		localError.value = t("transactions.refundCodeRequired")
		return
	}

	const payload = {
		items: itemsPayload,
		return_reason: cleanReason,
		restore_stock_on_return: restoreStock.value ? 1 : 0,
	}
	if (cleanCode) {
		payload.refund_code = cleanCode
	}
	if (
		props.canOverridePaymentMethod &&
		refundMethod.value &&
		refundMethod.value !== props.order?.payment_method
	) {
		payload.payment_method = refundMethod.value
	}
	emit("submit", payload)
}

watch(
	() => props.order?.name,
	() => {
		resetQtyState()
		restoreStock.value = true
		refundMethod.value = props.order?.payment_method || ""
		reason.value = ""
		refundCode.value = ""
		localError.value = ""
	},
	{ immediate: true },
)
</script>

<style scoped>
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.dialog-fieldset {
	border: 0;
	padding: 0;
	margin: 0;
	display: flex;
	flex-direction: column;
	gap: 14px;
	min-width: 0;
}
.section-header-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.section-heading {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	margin: 0;
}
.table-wrap {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	overflow-x: auto;
}
.item-name {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.item-sub {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.qty-cell {
	width: 140px;
}
.qty-input {
	width: 120px;
	text-align: right;
	margin-left: auto;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.readonly-method {
	min-height: 40px;
	padding: 8px 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	background: var(--v2-bg, #f8fafc);
	color: var(--v2-ink, #0f172a);
	display: flex;
	align-items: center;
	font-size: 14px;
	font-weight: 500;
}
.field-hint {
	margin: 0;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.action-btn,
.field-control {
	min-height: 40px;
}
.refund-code-input {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-weight: 700;
	letter-spacing: 0.08em;
	text-transform: uppercase;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.action-btn,
	.field-control,
	.checkbox-control,
	.readonly-method {
		min-height: 44px;
	}
}
</style>
