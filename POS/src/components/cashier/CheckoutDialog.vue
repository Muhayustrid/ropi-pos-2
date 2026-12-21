<template>
	<CashierDialog
		v-if="open"
		form-sheet
		:size="completedOrder ? 'compact' : 'medium'"
		:title="dialogTitle"
		:busy="submitting || printing"
		@close="closeDialog"
	>
		<div v-if="completedOrder" class="checkout-success" data-checkout-success>
			<div v-if="isCompletedTraining" class="training-receipt-banner">
				<span class="ms" aria-hidden="true">warning</span>
				<span>{{ t("checkout.trainingBanner") }}</span>
			</div>

			<div class="success-head">
				<span class="ms success-icon" aria-hidden="true">check_circle</span>
				<div>
					<strong class="success-title">{{ t("checkout.successTitle") }}</strong>
					<div class="success-order-no tabular-nums">
						{{ t("checkout.orderNoLabel") }}: {{ completedOrder.order_no || completedOrder.name }}
					</div>
				</div>
			</div>

			<div v-if="completedQueueNumber > 0" class="queue-badge">
				<span class="queue-label">{{ t("checkout.queueLabel") }}</span>
				<strong class="queue-number tabular-nums">#{{ completedQueueNumber }}</strong>
			</div>

			<NoticeBanner
				v-if="printWarning"
				type="warning"
				:inline="true"
				:message="printWarning"
				@close="printWarning = ''"
			/>

			<div class="breakdown-card">
				<div class="breakdown-row breakdown-total">
					<span>{{ t("checkout.grandTotal") }}</span>
					<strong class="tabular-nums">{{ formatRupiah(completedOrder.grand_total) }}</strong>
				</div>
				<div class="breakdown-row">
					<span>{{ t("checkout.paymentLabel") }}</span>
					<span>{{ completedOrder.payment_method_name || completedOrder.payment_category || "-" }}</span>
				</div>
				<template v-if="completedOrder.payment_category === 'Tunai'">
					<div class="breakdown-row">
						<span>{{ t("checkout.tenderedLabel") }}</span>
						<span class="tabular-nums">{{ formatRupiah(completedOrder.tender_amount) }}</span>
					</div>
					<div class="breakdown-row">
						<span>{{ t("checkout.changeLabel") }}</span>
						<strong class="tabular-nums change-positive">
							{{ formatRupiah(completedOrder.change_amount) }}
						</strong>
					</div>
				</template>
			</div>
		</div>

		<div v-else class="checkout-body">
			<div v-if="existingPendingAttempt" class="pending-guard-box">
				<NoticeBanner
					type="warning"
					:inline="true"
					:dismissible="false"
					:message="t('checkout.pendingAttemptWarning')"
				/>
				<button
					type="button"
					class="btn btn-secondary action-btn pending-guard-btn"
					:disabled="submitting"
					data-checkout-open-recovery
					@click="openExistingRecovery"
				>
					<span class="ms" aria-hidden="true">replay</span>
					<span>{{ t("checkout.openRecovery") }}</span>
				</button>
			</div>
			<NoticeBanner
				v-if="shiftDisabled"
				type="warning"
				:inline="true"
				:dismissible="false"
				:message="t('checkout.shiftRequiredWarning')"
			/>
			<NoticeBanner
				v-if="stockWarningMessage"
				type="warning"
				:inline="true"
				:dismissible="false"
				:message="stockWarningMessage"
			/>
			<NoticeBanner
				v-if="cart.previewError"
				type="warning"
				:inline="true"
				:dismissible="false"
				:message="cart.previewError"
			/>
			<NoticeBanner
				v-if="errorMessage"
				type="error"
				:inline="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<section class="breakdown-card">
				<div v-if="cart.previewLoading" class="preview-loading">
					{{ t("checkout.calculating") }}
				</div>
				<div class="breakdown-row">
					<span>{{ t("checkout.subtotal") }}</span>
					<span class="tabular-nums">{{ formatRupiah(previewData.subtotal) }}</span>
				</div>
				<div v-if="discountAmountRounded > 0" class="breakdown-row discount-row">
					<span>{{ previewData.discount_label || t("checkout.discount") }}</span>
					<span class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</span>
				</div>
				<div v-if="serviceChargeRounded > 0" class="breakdown-row">
					<span>{{ serviceChargeLabel }}</span>
					<span class="tabular-nums">{{ formatRupiah(serviceChargeRounded) }}</span>
				</div>
				<div v-if="taxAmountRounded > 0" class="breakdown-row">
					<span>{{ taxLabel }}</span>
					<span class="tabular-nums">{{ formatRupiah(taxAmountRounded) }}</span>
				</div>
				<div v-if="roundingRounded !== 0" class="breakdown-row">
					<span>{{ t("checkout.rounding") }}</span>
					<span class="tabular-nums">{{ formatSignedRupiah(roundingRounded) }}</span>
				</div>
				<div class="breakdown-row breakdown-total">
					<span>{{ t("checkout.grandTotal") }}</span>
					<strong class="tabular-nums" data-checkout-grand-total>
						{{ formatRupiah(roundedGrandTotal) }}
					</strong>
				</div>
				<p v-if="!cart.preview && !cart.previewLoading" class="estimate-note">
					{{ t("checkout.estimateNote") }}
				</p>
			</section>

			<section class="checkout-section">
				<span class="form-label">{{ t("checkout.paymentMethodLabel") }}</span>
				<p v-if="!activePaymentMethods.length" class="muted-note">
					{{ t("checkout.noPaymentMethods") }}
				</p>
				<div v-else class="payment-grid" role="group" :aria-label="t('checkout.paymentMethodLabel')">
					<button
						v-for="pm in activePaymentMethods"
						:key="pm.name"
						type="button"
						class="payment-card"
						:class="{ 'is-selected': selectedMethodName === pm.name }"
						:aria-pressed="String(selectedMethodName === pm.name)"
						:disabled="submitting"
						:data-payment-method="pm.name"
						@click="selectPaymentMethod(pm)"
					>
						<span class="ms payment-icon" aria-hidden="true">{{ paymentIcon(pm) }}</span>
						<span class="payment-copy">
							<strong class="payment-name">{{ pm.method_name || pm.name }}</strong>
							<small class="payment-category">{{ pm.payment_category }}</small>
						</span>
					</button>
				</div>
			</section>

			<section v-if="selectedMethod" class="checkout-section">
				<template v-if="isCash">
					<label :for="tenderId" class="form-label">{{ t("checkout.tenderAmountLabel") }}</label>
					<IndonesianNumberInput
						:id="tenderId"
						:model-value="tenderAmount"
						class="field-control"
						:disabled="submitting"
						data-checkout-tender
						@update:model-value="handleTenderUpdate"
					/>
					<div class="denom-row">
						<button
							v-for="denom in quickDenominations"
							:key="denom.key"
							type="button"
							class="btn btn-secondary denom-btn tabular-nums"
							:disabled="submitting"
							:data-quick-denom="denom.key"
							@click="handleTenderUpdate(denom.value)"
						>
							{{ denom.label }}
						</button>
					</div>
					<div class="tender-feedback" aria-live="polite">
						<span v-if="tenderInvalid" class="change-negative">
							{{ t("checkout.tenderNegativeError") }}
						</span>
						<template v-else-if="cashDiff !== null && cashDiff >= 0">
							<span>{{ t("checkout.changeLabel") }}</span>
							<strong class="tabular-nums change-positive">{{ formatRupiah(cashDiff) }}</strong>
						</template>
						<span v-else-if="cashDiff !== null" class="change-negative tabular-nums">
							{{ t("checkout.shortfallLabel", { amount: formatRupiah(Math.abs(cashDiff)) }) }}
						</span>
						<span v-else class="muted-note">{{ t("checkout.tenderHint") }}</span>
					</div>
				</template>
				<div v-else class="non-cash-box tabular-nums">
					<span class="ms" aria-hidden="true">check_circle</span>
					<span>{{ t("checkout.nonCashNotice", { amount: formatRupiah(roundedGrandTotal) }) }}</span>
				</div>
			</section>

			<section class="checkout-section">
				<label :for="orderNoteId" class="form-label">{{ t("checkout.orderNoteLabel") }}</label>
				<textarea
					:id="orderNoteId"
					:value="orderNote"
					rows="2"
					class="form-input order-note-input"
					:disabled="submitting"
					data-checkout-order-note
					:placeholder="t('checkout.orderNotePlaceholder')"
					@input="handleOrderNoteInput"
				/>
			</section>
		</div>

		<template #footer>
			<template v-if="completedOrder">
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-print-receipt
					:disabled="printing"
					@click="handlePrintReceipt"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ printingTarget === "receipt" ? t("checkout.printing") : t("checkout.printReceipt") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-print-kitchen
					:disabled="printing"
					@click="handlePrintKitchen"
				>
					<span class="ms" aria-hidden="true">restaurant</span>
					<span>{{ printingTarget === "kitchen" ? t("checkout.printing") : t("checkout.printKitchen") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-checkout-new-order
					:disabled="printing"
					@click="closeDialog"
				>
					{{ t("checkout.newOrder") }}
				</button>
			</template>
			<template v-else>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="submitting"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn pay-btn"
					data-checkout-submit
					:disabled="submitDisabled"
					@click="handleSubmit"
				>
					<span class="ms" aria-hidden="true">payments</span>
					<span>{{ submitting ? t("checkout.submitting") : t("checkout.submit") }}</span>
				</button>
			</template>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { PAYMENT_CATEGORY_ICONS } from "@/constants/icons"
import { PENDING_ATTEMPT_KEY, useCartStore } from "@/stores/cart"
import { formatRupiah, t } from "@/utils/i18n"
import {
	getDevicePrintSettings,
	printCustomerReceipt,
	printKitchenSlip,
} from "@/utils/print/printService"

const props = defineProps({
	open: { type: Boolean, default: false },
	outlet: { type: String, default: "" },
	outletInfo: { type: Object, default: null },
	paymentMethods: { type: Array, default: () => [] },
	shiftDisabled: { type: Boolean, default: false },
	initialOrder: { type: Object, default: null },
})

const emit = defineEmits(["update:open", "completed", "needs-recovery"])

const cart = useCartStore()
const uid = useId()
const tenderId = `${uid}-tender`
const orderNoteId = `${uid}-order-note`

const selectedMethodName = ref("")
const tenderAmount = ref("")
const orderNote = ref("")
const completedOrder = ref(null)
const submitting = ref(false)
const printingTarget = ref(null)
const errorMessage = ref("")
const printWarning = ref("")

const printing = computed(() => Boolean(printingTarget.value))
let actionSeq = 0

const dialogTitle = computed(() =>
	completedOrder.value ? t("checkout.successTitle") : t("checkout.title"),
)
const activePaymentMethods = computed(() =>
	(Array.isArray(props.paymentMethods) ? props.paymentMethods : []).filter(
		(pm) => pm && (pm.is_active === undefined || Number(pm.is_active) === 1),
	),
)
const selectedMethod = computed(
	() =>
		activePaymentMethods.value.find(
			(pm) => pm.name === selectedMethodName.value,
		) || null,
)
const isCash = computed(() => selectedMethod.value?.payment_category === "Tunai")
const previewData = computed(
	() =>
		cart.preview || {
			subtotal: cart.localSubtotal,
			discount_label: "",
			discount_amount: 0,
			service_charge_label: t("checkout.serviceCharge"),
			service_charge_pct: 0,
			service_charge_amount: 0,
			tax_label: t("checkout.tax"),
			tax_pct: 0,
			tax_amount: 0,
			rounding_adjustment: 0,
			grand_total: cart.displayTotal,
			stock_warnings: [],
		},
)
const discountAmountRounded = computed(() =>
	roundAmount(previewData.value.discount_amount),
)
const serviceChargeRounded = computed(() =>
	roundAmount(previewData.value.service_charge_amount),
)
const taxAmountRounded = computed(() =>
	roundAmount(previewData.value.tax_amount),
)
const roundingRounded = computed(() =>
	roundAmount(previewData.value.rounding_adjustment),
)
const roundedGrandTotal = computed(() =>
	Math.max(0, roundAmount(previewData.value.grand_total)),
)
const serviceChargeLabel = computed(() =>
	formatRateLabel(
		previewData.value.service_charge_label || t("checkout.serviceCharge"),
		previewData.value.service_charge_pct,
	),
)
const taxLabel = computed(() =>
	formatRateLabel(
		previewData.value.tax_label || t("checkout.tax"),
		previewData.value.tax_pct,
	),
)
const stockWarningMessage = computed(() => {
	const list = previewData.value.stock_warnings
	if (!Array.isArray(list) || !list.length) {
		return ""
	}
	const items = list
		.map((entry) =>
			t("checkout.stockWarningItem", {
				name: entry.product_name || entry.product,
				available: entry.available_qty ?? 0,
				required: entry.required_qty ?? 0,
			}),
		)
		.join(", ")
	return t("checkout.stockWarning", { items })
})
const existingPendingAttempt = computed(() => {
	if (!props.open || !props.outlet || submitting.value) {
		return null
	}
	const outlet = props.outlet.trim()
	if (cart.pendingAttempt && cart.pendingAttempt.outlet === outlet) {
		return cart.pendingAttempt
	}
	return readStoredPendingAttempt(outlet)
})
const tenderInvalid = computed(() => isNegativeTender(tenderAmount.value))
const parsedTender = computed(() => parseOptionalTender(tenderAmount.value))
const cashDiff = computed(() => {
	if (!isCash.value || tenderInvalid.value) {
		return null
	}
	if (parsedTender.value === null) {
		return roundedGrandTotal.value === 0 ? 0 : null
	}
	return Math.round(parsedTender.value - roundedGrandTotal.value)
})
const quickDenominations = computed(() => buildQuickDenominations(roundedGrandTotal.value))
const submitDisabled = computed(() => {
	if (
		existingPendingAttempt.value ||
		!selectedMethod.value ||
		props.shiftDisabled ||
		submitting.value ||
		cart.items.length === 0 ||
		cart.previewLoading
	) {
		return true
	}
	if (isCash.value && tenderInvalid.value) {
		return true
	}
	if (isCash.value && roundedGrandTotal.value > 0) {
		return parsedTender.value === null || parsedTender.value < roundedGrandTotal.value
	}
	return false
})
const completedQueueNumber = computed(() =>
	Math.max(0, Number(completedOrder.value?.queue_number) || 0),
)
const isCompletedTraining = computed(
	() => Number(completedOrder.value?.is_training_order) === 1,
)
const resolvedOutletInfo = computed(
	() => props.outletInfo || { name: props.outlet },
)

async function handleSubmit() {
	if (submitting.value || !props.outlet) {
		return
	}
	const targetOutlet = props.outlet.trim()
	// Refuse to create a second request ID while an earlier attempt is still unresolved.
	const unresolved = readPendingForOutlet(targetOutlet)
	if (unresolved) {
		emit("needs-recovery", unresolved)
		emit("update:open", false)
		return
	}
	if (submitDisabled.value) {
		return
	}
	const seq = actionSeq
	const targetOutletInfo = props.outletInfo || { name: targetOutlet }
	const method = selectedMethod.value
	const isCashPayment = isCash.value
	const tenderValue = isCashPayment ? (parsedTender.value ?? 0) : null
	const payload = cart.buildCheckoutPayload({
		payment_method: method.name,
		// Pass null for non-cash so stale cash tender_amount is removed from payload.
		tender_amount: isCashPayment ? tenderValue : null,
	})

	const attempt = cart.createPendingAttempt(targetOutlet, payload, {
		total: roundedGrandTotal.value,
		item_count: cart.itemCount,
		payment_method_name: method.method_name || method.name,
	})

	submitting.value = true
	errorMessage.value = ""
	printWarning.value = ""
	let orderResult = null
	try {
		const res = await callMethod("ropi_pos_2.api.cashier.submit_order", {
			outlet: targetOutlet,
			payload: attempt.payload,
		})
		if (seq !== actionSeq) {
			return
		}
		if (!res?.order) {
			throw new Error(t("checkout.submitFailed"))
		}
		orderResult = res.order
		cart.clearPendingAttempt(targetOutlet)
		cart.clearCart()
		completedOrder.value = orderResult
		emit("completed", orderResult)
	} catch (error) {
		if (seq !== actionSeq) {
			return
		}
		if (isDefinitiveClientError(error?.status)) {
			cart.clearPendingAttempt(targetOutlet)
			errorMessage.value = error?.message || t("checkout.submitFailed")
		} else {
			emit("needs-recovery", attempt)
			emit("update:open", false)
		}
	} finally {
		if (seq === actionSeq) {
			submitting.value = false
		}
	}

	if (orderResult && seq === actionSeq) {
		await runAutoPrints(orderResult, targetOutletInfo, seq)
	}
}

async function runAutoPrints(order, outletInfo, seq) {
	const settings = getDevicePrintSettings(outletInfo)
	const tasks = []
	if (settings.auto_print_receipt) {
		tasks.push({
			fn: () => printCustomerReceipt(order, outletInfo),
			errorKey: "checkout.printReceiptFailed",
		})
	}
	if (settings.auto_print_kitchen_slip) {
		tasks.push({
			fn: () => printKitchenSlip(order, outletInfo),
			errorKey: "checkout.printKitchenFailed",
		})
	}
	if (!tasks.length) {
		return
	}
	printingTarget.value = "auto"
	const warnings = []
	try {
		for (const task of tasks) {
			try {
				await task.fn()
			} catch (error) {
				warnings.push(
					t(task.errorKey, { reason: error?.message || t("common.loadFailed") }),
				)
			}
			if (seq !== actionSeq) {
				return
			}
		}
		if (warnings.length) {
			printWarning.value = warnings.join(" ")
		}
	} finally {
		if (seq === actionSeq) {
			printingTarget.value = null
		}
	}
}

async function handlePrintReceipt() {
	await runManualPrint(
		"receipt",
		() => printCustomerReceipt(completedOrder.value, resolvedOutletInfo.value),
		"checkout.printReceiptFailed",
	)
}

async function handlePrintKitchen() {
	await runManualPrint(
		"kitchen",
		() => printKitchenSlip(completedOrder.value, resolvedOutletInfo.value),
		"checkout.printKitchenFailed",
	)
}

async function runManualPrint(target, printFn, errorKey) {
	if (!completedOrder.value || printing.value) {
		return
	}
	const seq = actionSeq
	printingTarget.value = target
	printWarning.value = ""
	try {
		await printFn()
	} catch (error) {
		if (seq !== actionSeq) {
			return
		}
		printWarning.value = t(errorKey, {
			reason: error?.message || t("common.loadFailed"),
		})
	} finally {
		if (seq === actionSeq) {
			printingTarget.value = null
		}
	}
}

function openExistingRecovery() {
	if (submitting.value) {
		return
	}
	const unresolved = readPendingForOutlet(props.outlet)
	if (!unresolved) {
		return
	}
	emit("needs-recovery", unresolved)
	emit("update:open", false)
}

function selectPaymentMethod(pm) {
	if (submitting.value) {
		return
	}
	selectedMethodName.value = pm.name
	cart.paymentMethod = pm.name
	errorMessage.value = ""
}

function handleTenderUpdate(value) {
	if (submitting.value) {
		return
	}
	tenderAmount.value = value
	if (value === "" || value === null || isNegativeTender(value)) {
		cart.tenderAmount = null
		return
	}
	cart.tenderAmount = Number(value)
}

function handleOrderNoteInput(event) {
	if (submitting.value) {
		return
	}
	const value = event.target.value
	orderNote.value = value
	cart.orderNote = value
}

function closeDialog() {
	if (submitting.value || printing.value) {
		return
	}
	emit("update:open", false)
}

function resetLocalState() {
	actionSeq += 1
	selectedMethodName.value = ""
	tenderAmount.value = ""
	orderNote.value = ""
	completedOrder.value = null
	submitting.value = false
	printingTarget.value = null
	errorMessage.value = ""
	printWarning.value = ""
}

function hydrateFromCart() {
	const validExisting = activePaymentMethods.value.find(
		(pm) => pm.name === cart.paymentMethod,
	)
	const defaultMethod = activePaymentMethods.value.find(
		(pm) => Number(pm.is_default) === 1,
	)
	const picked = validExisting || defaultMethod || activePaymentMethods.value[0] || null
	selectedMethodName.value = picked?.name || ""
	cart.paymentMethod = picked?.name || null
	tenderAmount.value =
		cart.tenderAmount === null || cart.tenderAmount === undefined
			? ""
			: cart.tenderAmount
	orderNote.value = cart.orderNote || ""
}

function paymentIcon(pm) {
	return PAYMENT_CATEGORY_ICONS[pm.payment_category] || "payments"
}

function roundAmount(value) {
	const numeric = Number(value)
	return Number.isFinite(numeric) ? Math.round(numeric) : 0
}

function formatRateLabel(label, pct) {
	const numeric = Number(pct)
	return Number.isFinite(numeric) && numeric > 0 ? `${label} (${numeric}%)` : label
}

function formatSignedRupiah(value) {
	const rounded = roundAmount(value)
	return rounded > 0 ? `+${formatRupiah(rounded)}` : formatRupiah(rounded)
}

function isNegativeTender(value) {
	if (value === "" || value === null || value === undefined) {
		return false
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) && numeric < 0
}

function parseOptionalTender(value) {
	if (value === "" || value === null || value === undefined) {
		return null
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) && numeric >= 0 ? numeric : null
}

function isDefinitiveClientError(status) {
	// Treat HTTP 408 Request Timeout as ambiguous so the pending attempt stays recoverable.
	return typeof status === "number" && status >= 400 && status < 500 && status !== 408
}

function orderKeyOf(order) {
	return order?.name || order?.order_no || ""
}

function readPendingForOutlet(targetOutlet) {
	const outlet = typeof targetOutlet === "string" ? targetOutlet.trim() : ""
	if (!outlet) {
		return null
	}
	if (cart.pendingAttempt && cart.pendingAttempt.outlet === outlet) {
		return cart.pendingAttempt
	}
	return readStoredPendingAttempt(outlet)
}

function readStoredPendingAttempt(outlet) {
	try {
		const storage = globalThis.window?.localStorage ?? globalThis.localStorage ?? null
		const raw = storage?.getItem(PENDING_ATTEMPT_KEY)
		if (!raw) {
			return null
		}
		const map = JSON.parse(raw)
		if (!map || typeof map !== "object" || Array.isArray(map)) {
			return null
		}
		return Object.hasOwn(map, outlet) ? map[outlet] : null
	} catch {
		return null
	}
}

function buildQuickDenominations(total) {
	if (total <= 0) {
		return [{ key: "exact", label: t("checkout.exactAmount"), value: 0 }]
	}
	const next50k = Math.ceil(total / 50000) * 50000
	const next100k = Math.ceil(total / 100000) * 100000
	const candidates = [10000, 20000, 50000, 100000, next50k, next100k]
	const unique = [...new Set(candidates.filter((val) => val > total))].sort(
		(a, b) => a - b,
	)
	return [
		{ key: "exact", label: t("checkout.exactAmount"), value: total },
		...unique.map((val) => ({
			key: String(val),
			label: formatRupiah(val),
			value: val,
		})),
	]
}

watch(
	() => [props.open, props.outlet, orderKeyOf(props.initialOrder)],
	([isOpen, outlet, orderKey], prev = []) => {
		const [wasOpen, prevOutlet, prevOrderKey] = prev
		if (isOpen && wasOpen && outlet === prevOutlet) {
			if (orderKey === prevOrderKey) {
				return
			}
			// Keep auto-print alive when parent mirrors the just-completed order into initialOrder.
			if (orderKey && orderKey === orderKeyOf(completedOrder.value)) {
				return
			}
		}
		resetLocalState()
		if (!isOpen) {
			return
		}
		if (props.initialOrder) {
			completedOrder.value = props.initialOrder
			return
		}
		hydrateFromCart()
	},
	{ immediate: true },
)

watch(activePaymentMethods, (methods) => {
	if (!props.open || completedOrder.value) {
		return
	}
	if (methods.some((pm) => pm.name === selectedMethodName.value)) {
		return
	}
	const defaultMethod = methods.find((pm) => Number(pm.is_default) === 1)
	const picked = defaultMethod || methods[0] || null
	selectedMethodName.value = picked?.name || ""
	cart.paymentMethod = picked?.name || null
})
</script>

<style scoped>
.checkout-body,
.checkout-success {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.pending-guard-box {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.pending-guard-btn {
	align-self: flex-start;
}
.estimate-note {
	margin: 4px 0 0;
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.training-receipt-banner {
	display: flex;
	align-items: center;
	justify-content: center;
	gap: 8px;
	padding: 10px 12px;
	border-radius: 10px;
	background: #fef3c7;
	border: 1px solid #f59e0b;
	color: #92400e;
	font-size: 13px;
	font-weight: 800;
	letter-spacing: 0.04em;
}
.success-head {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
	color: #15803d;
}
.success-icon {
	font-size: 28px;
	flex-shrink: 0;
}
.success-title {
	display: block;
	font-size: 16px;
}
.success-order-no {
	font-size: 13px;
	margin-top: 2px;
}
.queue-badge {
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 2px;
	padding: 14px;
	border-radius: 12px;
	background: var(--primary-light, #eaf2fb);
	border: 1px solid #bfdaf5;
	color: var(--primary-dark, #005ba6);
}
.queue-label {
	font-size: 12px;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.04em;
}
.queue-number {
	font-size: 32px;
	line-height: 1.1;
}
.breakdown-card {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 12px 14px;
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
}
.preview-loading {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.breakdown-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.discount-row {
	color: #15803d;
}
.breakdown-total {
	margin-top: 4px;
	padding-top: 8px;
	border-top: 1px dashed var(--v2-border, #cbd5e1);
	font-size: 16px;
	font-weight: 700;
}
.checkout-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.payment-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
	gap: 8px;
}
.payment-card {
	display: flex;
	align-items: center;
	gap: 10px;
	min-height: 52px;
	padding: 10px 12px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #dce5f0);
	background: #ffffff;
	color: var(--v2-ink, #0f172a);
	font: inherit;
	text-align: left;
	cursor: pointer;
}
.payment-card:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.payment-card:hover:not(:disabled) {
	border-color: var(--primary, #0070cc);
}
.payment-card.is-selected {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eaf2fb);
}
.payment-icon {
	font-size: 22px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
}
.payment-copy {
	display: flex;
	flex-direction: column;
	min-width: 0;
}
.payment-name {
	font-size: 13.5px;
	overflow-wrap: anywhere;
}
.payment-category {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.denom-row {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.denom-btn {
	min-height: 40px;
	font-size: 13px;
}
.tender-feedback {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 8px 12px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 14px;
}
.change-positive {
	color: #15803d;
}
.change-negative {
	color: #b91c1c;
	font-weight: 600;
}
.non-cash-box {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 10px 12px;
	border-radius: 10px;
	background: var(--primary-light, #eaf2fb);
	border: 1px solid #bfdaf5;
	color: var(--primary-dark, #005ba6);
	font-size: 14px;
	font-weight: 600;
}
.field-control {
	min-height: 40px;
}
.order-note-input {
	resize: vertical;
	min-height: 44px;
}
.muted-note {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.action-btn {
	min-height: 40px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.pay-btn {
	min-width: 120px;
	justify-content: center;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.denom-btn,
	.field-control,
	.action-btn {
		min-height: 44px;
	}
	.pay-btn {
		flex: 1;
	}
}
</style>
