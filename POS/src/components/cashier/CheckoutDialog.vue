<template>
	<CashierDialog
		v-if="open"
		form-sheet
		:class="['checkout-dialog-shell', completedOrder ? 'is-success-mode' : 'is-payment-mode']"
		:size="completedOrder ? 'compact' : 'medium'"
		:title="dialogTitle"
		:footer-close="Boolean(completedOrder)"
		:busy="submitting || printing"
		@close="closeDialog"
	>
		<div v-if="completedOrder" class="checkout-success" data-checkout-success>
			<div v-if="isCompletedTraining" class="training-receipt-banner">
				<span class="ms" aria-hidden="true">warning</span>
				<span>{{ t("checkout.trainingBanner") }}</span>
			</div>

			<div class="success-hero">
				<div class="success-icon-ring" aria-hidden="true">
					<svg
						class="success-check-svg"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="3"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<path d="M5 12.5l4.2 4.2L19 7" />
					</svg>
				</div>
				<h2 class="success-heading">{{ t("checkout.successTitle") }}</h2>
				<div v-if="completedQueueNumber > 0" class="queue-pill">
					<span>{{ t("checkout.queueLabel") }}</span>
					<strong class="tabular-nums">#{{ completedQueueNumber }}</strong>
				</div>
			</div>

			<NoticeBanner
				v-if="printWarning"
				type="warning"
				:inline="true"
				:message="printWarning"
				@close="printWarning = ''"
			/>

			<div class="success-receipt-card">
				<div class="success-receipt-method">
					<span>{{ completedOrder.payment_method_name || completedOrder.payment_category || "-" }}</span>
					<span class="ms" aria-hidden="true">{{ paymentIcon(completedOrder) }}</span>
				</div>
				<dl class="success-receipt-rows">
					<div class="success-receipt-row is-total">
						<dt>{{ t("checkout.grandTotal") }}</dt>
						<dd class="tabular-nums">{{ formatRupiah(completedOrder.grand_total) }}</dd>
					</div>
					<template v-if="completedOrder.payment_category === 'Tunai'">
						<div class="success-receipt-row">
							<dt>{{ t("checkout.tenderedLabel") }}</dt>
							<dd class="tabular-nums">{{ formatRupiah(completedOrder.tender_amount) }}</dd>
						</div>
						<div class="success-receipt-row">
							<dt>{{ t("checkout.changeLabel") }}</dt>
							<dd class="tabular-nums change-positive">
								{{ formatRupiah(completedOrder.change_amount) }}
							</dd>
						</div>
					</template>
					<div class="success-receipt-row">
						<dt>{{ t("checkout.orderNoLabel") }}</dt>
						<dd class="tabular-nums">{{ completedOrder.order_no || completedOrder.name }}</dd>
					</div>
				</dl>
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
				:within-dialog="true"
				:message="errorMessage"
				@close="errorMessage = ''"
			/>

			<div class="checkout-grid">
				<section class="summary-card" data-checkout-summary>
					<div class="summary-top">
						<div class="summary-head-row">
							<span class="summary-heading">{{ t("checkout.summaryTitle") }}</span>
							<span v-if="cart.itemCount > 0" class="summary-count-pill tabular-nums">
								{{ t("checkout.itemCountBadge", { count: formatQty(cart.itemCount) }) }}
							</span>
						</div>

						<div v-if="cart.items.length" class="summary-items">
							<div
								v-for="item in cart.items"
								:key="item.lineKey"
								class="summary-item-row"
							>
								<span class="summary-item-name">
									{{ formatQty(item.qty) }}x {{ item.name }}
								</span>
								<strong class="summary-item-price tabular-nums">
									{{ formatRupiah(lineSubtotal(item)) }}
								</strong>
							</div>
						</div>

						<div class="summary-breakdown">
							<div v-if="cart.previewLoading" class="preview-loading">
								{{ t("checkout.calculating") }}
							</div>
							<div class="summary-row">
								<span class="summary-muted">{{ t("checkout.customerLabel") }}</span>
								<span class="summary-val">{{ customerDisplayName }}</span>
							</div>
							<div class="summary-row">
								<span class="summary-muted">{{ subtotalLabel }}</span>
								<span class="summary-val tabular-nums">{{ formatRupiah(previewData.subtotal) }}</span>
							</div>
							<div v-if="discountAmountRounded > 0" class="summary-row discount-row">
								<span>{{ previewData.discount_label || t("checkout.discount") }}</span>
								<span class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</span>
							</div>
							<div v-if="serviceChargeRounded > 0" class="summary-row">
								<span class="summary-muted">{{ serviceChargeLabel }}</span>
								<span class="summary-val tabular-nums">{{ formatRupiah(serviceChargeRounded) }}</span>
							</div>
							<div v-if="taxAmountRounded > 0" class="summary-row">
								<span class="summary-muted">{{ taxLabel }}</span>
								<span class="summary-val tabular-nums">{{ formatRupiah(taxAmountRounded) }}</span>
							</div>
							<div v-if="roundingRounded !== 0" class="summary-row">
								<span class="summary-muted">{{ t("checkout.rounding") }}</span>
								<span class="summary-val tabular-nums">{{ formatSignedRupiah(roundingRounded) }}</span>
							</div>
							<p v-if="!cart.preview && !cart.previewLoading" class="estimate-note">
								{{ t("checkout.estimateNote") }}
							</p>
						</div>
					</div>

					<div class="summary-total-box">
						<span class="summary-total-label">{{ t("checkout.grandTotal") }}</span>
						<strong class="summary-total-value tabular-nums" data-checkout-grand-total>
							<AnimatedNumber
								:text="formatRupiah(roundedGrandTotal)"
								:value="roundedGrandTotal"
							/>
						</strong>
					</div>
				</section>

				<div class="payment-col">
					<section class="checkout-section">
						<span class="section-caption">{{ t("checkout.paymentMethodLabel") }}</span>
						<p v-if="!activePaymentMethods.length" class="muted-note">
							{{ t("checkout.noPaymentMethods") }}
						</p>
						<div
							v-else
							ref="paymentGridRef"
							class="payment-grid"
							:class="{ 'has-indicator': payMethodIndicator.visible.value }"
							role="group"
							:aria-label="t('checkout.paymentMethodLabel')"
						>
							<span
								v-show="payMethodIndicator.visible.value"
								class="checkout-pay-indicator"
								:class="{ 'is-ready': payMethodIndicator.ready.value }"
								:style="payMethodIndicator.style.value"
								aria-hidden="true"
							/>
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
								<span class="payment-name">{{ pm.method_name || pm.name }}</span>
							</button>
						</div>
					</section>

					<section v-if="selectedMethod" class="payment-detail-card">
						<Transition :name="paymentDirection" mode="out-in">
							<div v-if="isCash" key="cash" class="payment-detail-stage">
								<label :for="tenderId" class="tender-label">{{ t("checkout.tenderAmountLabel") }}</label>
								<div class="tender-input-wrap" :class="{ 'is-bumped': tenderBumped }">
									<span class="tender-prefix" aria-hidden="true">Rp</span>
									<IndonesianNumberInput
										:id="tenderId"
										:model-value="tenderAmount"
										class="tender-input"
										placeholder="0"
										:disabled="submitting"
										data-checkout-tender
										@update:model-value="handleTenderUpdate"
									/>
									<button
										v-if="tenderAmount !== '' && tenderAmount !== null && !submitting"
										type="button"
										class="tender-clear-btn"
										data-checkout-tender-clear
										:aria-label="t('checkout.clearTender')"
										@click="clearTender"
									>
										<span class="ms" aria-hidden="true">close</span>
									</button>
								</div>
								<div class="denom-grid" :class="{ 'is-single': quickDenominations.length === 1 }">
									<button
										v-for="denom in quickDenominations"
										:key="denom.key"
										type="button"
										class="denom-btn tabular-nums"
										:class="{ 'is-active': parsedTender === denom.value }"
										:aria-pressed="String(parsedTender === denom.value)"
										:disabled="submitting"
										:data-quick-denom="denom.key"
										@click="pickQuickTender(denom.value)"
									>
										{{ denom.label }}
									</button>
								</div>
								<div
									v-if="roundedGrandTotal > 0"
									class="tender-add-row"
									role="group"
									:aria-label="t('checkout.addCashShortcutLabel')"
								>
									<button
										v-for="delta in TENDER_ADD_DELTAS"
										:key="delta"
										type="button"
										class="tender-add-btn tabular-nums"
										:disabled="submitting"
										:data-tender-add="delta"
										@click="addTenderDelta(delta)"
									>
										+{{ delta / 1000 }} rb
									</button>
								</div>
								<div
									class="cash-status-box"
									:class="cashStatusTone"
									aria-live="polite"
									data-cash-status
								>
									<div v-if="tenderInvalid" class="cash-status-copy">
										<span class="cash-status-label">{{ t("checkout.tenderNegativeError") }}</span>
									</div>
									<template v-else-if="cashDiff !== null && cashDiff >= 0">
										<div class="cash-status-copy">
											<span class="cash-status-label">{{ t("checkout.changeLabel") }}</span>
											<strong class="cash-status-amount tabular-nums">
												<AnimatedNumber
													:text="formatRupiah(cashDiff)"
													:value="cashDiff"
												/>
											</strong>
										</div>
										<span class="ms cash-status-icon" aria-hidden="true">check_circle</span>
									</template>
									<template v-else-if="shortfallAmount > 0">
										<div class="cash-status-copy">
											<span class="cash-status-label">{{ t("checkout.shortfallTitle") }}</span>
											<strong class="cash-status-amount tabular-nums">
												<AnimatedNumber
													:text="formatRupiah(shortfallAmount)"
													:value="shortfallAmount"
												/>
											</strong>
										</div>
										<span class="ms cash-status-icon" aria-hidden="true">error_outline</span>
									</template>
									<span v-else class="muted-note">{{ t("checkout.tenderHint") }}</span>
								</div>
							</div>
							<div v-else :key="selectedMethod.name" class="non-cash-box tabular-nums">
								<span class="ms" aria-hidden="true">check_circle</span>
								<span>{{ t("checkout.nonCashNotice", { amount: formatRupiah(roundedGrandTotal) }) }}</span>
							</div>
						</Transition>
					</section>

					<div class="order-note-wrap">
						<label :for="orderNoteId" class="sr-only">{{ t("checkout.orderNoteLabel") }}</label>
						<textarea
							:id="orderNoteId"
							:value="orderNote"
							rows="1"
							class="form-input order-note-input"
							:disabled="submitting"
							data-checkout-order-note
							:placeholder="t('checkout.orderNotePlaceholder')"
							@input="handleOrderNoteInput"
						/>
					</div>
				</div>
			</div>
		</div>

		<template #footer>
			<div v-if="completedOrder" class="success-actions-stack">
				<button
					type="button"
					class="btn btn-primary success-action-btn"
					data-print-receipt
					:disabled="printing"
					@click="handlePrintReceipt"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ printingTarget === "receipt" ? t("checkout.printing") : t("checkout.printReceipt") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary success-action-btn"
					data-print-kitchen
					:disabled="printing"
					@click="handlePrintKitchen"
				>
					<span class="ms" aria-hidden="true">restaurant</span>
					<span>{{ printingTarget === "kitchen" ? t("checkout.printing") : t("checkout.printKitchen") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary success-action-btn"
					data-checkout-new-order
					:disabled="printing"
					@click="closeDialog"
				>
					{{ t("checkout.newOrder") }}
				</button>
			</div>
			<template v-else>
				<button
					type="button"
					class="btn-cancel action-btn"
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
					<svg
						v-if="submitting"
						class="pn-pay-spinner"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2.6"
						stroke-linecap="round"
						aria-hidden="true"
					>
						<circle cx="12" cy="12" r="9" stroke-dasharray="40 20" />
					</svg>
					<span>{{ submitting ? t("checkout.submitting") : t("checkout.submit") }}</span>
				</button>
			</template>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import AnimatedNumber from "@/components/ui/AnimatedNumber.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useSlidingIndicator } from "@/composables/useSlidingIndicator"
import { PAYMENT_CATEGORY_ICONS } from "@/constants/icons"
import { PENDING_ATTEMPT_KEY, useCartStore } from "@/stores/cart"
import { formatRupiah, t } from "@/utils/i18n"
import { resolveRolePrinter } from "@/utils/print/printerConfig"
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

const TENDER_ADD_DELTAS = [5000, 10000, 20000, 50000]

const selectedMethodName = ref("")
const paymentGridRef = ref(null)
const paymentDirection = ref("pn-pay-next")
const tenderAmount = ref("")
const tenderBumped = ref(false)
let tenderBumpTimer = null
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
const payMethodIndicator = useSlidingIndicator(
	paymentGridRef,
	".payment-card.is-selected",
	[selectedMethodName, activePaymentMethods, () => props.open],
	{ trackY: true, trackHeight: true },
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
const customerDisplayName = computed(
	() =>
		cart.customerName?.trim() ||
		cart.buyerName?.trim() ||
		t("checkout.walkInCustomer"),
)
const subtotalLabel = computed(() =>
	cart.itemCount > 0
		? t("checkout.subtotalWithCount", { count: formatQty(cart.itemCount) })
		: t("checkout.subtotal"),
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
const shortfallAmount = computed(() => {
	if (!isCash.value || tenderInvalid.value) {
		return 0
	}
	if (parsedTender.value === null) {
		return roundedGrandTotal.value
	}
	return cashDiff.value !== null && cashDiff.value < 0
		? Math.abs(cashDiff.value)
		: 0
})
const cashStatusTone = computed(() => {
	if (tenderInvalid.value) {
		return "is-error"
	}
	if (cashDiff.value !== null && cashDiff.value >= 0) {
		return "is-change"
	}
	if (shortfallAmount.value > 0) {
		return "is-shortfall"
	}
	return ""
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
		const draftName = cart.activeDraftName
		const res = draftName
			? await callMethod("ropi_pos_2.api.cashier.pay_draft_order", {
					outlet: targetOutlet,
					order: draftName,
					payload: attempt.payload,
				})
			: await callMethod("ropi_pos_2.api.cashier.submit_order", {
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
	const receiptRole = resolveRolePrinter(settings, "receipt")
	const kitchenRole = resolveRolePrinter(settings, "kitchen")
	const willPrintReceipt = Boolean(settings.auto_print_receipt)
	const willPrintKitchen = Boolean(settings.auto_print_kitchen_slip)

	if (!willPrintReceipt && !willPrintKitchen) {
		return
	}

	printingTarget.value = "auto"
	const warnings = []
	try {
		let receiptProceedsToKitchen = true
		if (willPrintReceipt) {
			try {
				if (receiptRole.adapter === "imin") {
					await printCustomerReceipt(order, outletInfo, {
						automatic: true,
						waitForPaper: willPrintKitchen,
					})
				} else {
					await printCustomerReceipt(order, outletInfo)
				}
			} catch (error) {
				warnings.push(
					t("checkout.printReceiptFailed", {
						reason: error?.message || t("common.loadFailed"),
					}),
				)
				// iMin V1 may have printed without confirmation; still print kitchen slip on postPrint.
				if (willPrintKitchen && !error?.postPrint && receiptRole.adapter === "imin") {
					receiptProceedsToKitchen = false
				}
			}
			if (seq !== actionSeq) {
				return
			}
		}

		if (willPrintKitchen && receiptProceedsToKitchen) {
			if (willPrintReceipt) {
				const delaySec = Number(settings.print_delay_seconds)
				const effectiveDelay = Number.isFinite(delaySec)
					? Math.min(30, Math.max(0, Math.round(delaySec)))
					: 0
				const needsPause =
					effectiveDelay > 0 &&
					(settings.kitchen_same_as_receipt !== false ||
						receiptRole.adapter === "imin" ||
						kitchenRole.adapter === "imin")
				if (needsPause) {
					await new Promise((resolve) => setTimeout(resolve, effectiveDelay * 1000))
					if (seq !== actionSeq) {
						return
					}
				}
			}
			try {
				if (kitchenRole.adapter === "imin") {
					await printKitchenSlip(order, outletInfo, { automatic: true })
				} else {
					await printKitchenSlip(order, outletInfo)
				}
			} catch (error) {
				warnings.push(
					t("checkout.printKitchenFailed", {
						reason: error?.message || t("common.loadFailed"),
					}),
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
	const prevIdx = activePaymentMethods.value.findIndex(
		(item) => item.name === selectedMethodName.value,
	)
	const nextIdx = activePaymentMethods.value.findIndex(
		(item) => item.name === pm.name,
	)
	if (prevIdx >= 0 && nextIdx >= 0 && prevIdx !== nextIdx) {
		paymentDirection.value = nextIdx > prevIdx ? "pn-pay-next" : "pn-pay-prev"
	}
	selectedMethodName.value = pm.name
	cart.paymentMethod = pm.name
	errorMessage.value = ""
}

function bumpTenderFeedback() {
	tenderBumped.value = false
	if (tenderBumpTimer) {
		clearTimeout(tenderBumpTimer)
	}
	tenderBumped.value = true
	tenderBumpTimer = setTimeout(() => {
		tenderBumped.value = false
		tenderBumpTimer = null
	}, 200)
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

function pickQuickTender(value) {
	if (submitting.value) {
		return
	}
	handleTenderUpdate(value)
	bumpTenderFeedback()
}

function addTenderDelta(delta) {
	if (submitting.value) {
		return
	}
	const current = parseOptionalTender(tenderAmount.value)
	const base = current !== null && current > 0 ? current : 0
	handleTenderUpdate(base + delta)
	bumpTenderFeedback()
}

function clearTender() {
	if (submitting.value) {
		return
	}
	handleTenderUpdate("")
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

function lineSubtotal(item) {
	return roundAmount(Number(item?.unit_price || 0) * Number(item?.qty || 0))
}

function formatQty(value) {
	const numeric = Number(value)
	if (!Number.isFinite(numeric)) {
		return "0"
	}
	return numeric.toLocaleString("id-ID", { maximumFractionDigits: 3 })
}

function buildQuickDenominations(total) {
	if (total <= 0) {
		return [{ key: "exact", label: t("checkout.exactAmount"), value: 0 }]
	}
	const presets =
		total <= 100000
			? [20000, 50000, 100000]
			: [
					Math.ceil(total / 50000) * 50000,
					Math.ceil(total / 100000) * 100000,
					Math.ceil(total / 100000) * 100000 + 50000,
					Math.ceil(total / 100000) * 100000 + 100000,
				]
	const unique = [...new Set(presets.filter((val) => val > total))]
		.sort((a, b) => a - b)
		.slice(0, 3)
	return [
		{ key: "exact", label: t("checkout.exactAmount"), value: total },
		...unique.map((val) => ({
			key: String(val),
			label: formatRupiah(val),
			value: val,
		})),
	]
}

onBeforeUnmount(() => {
	if (tenderBumpTimer) {
		clearTimeout(tenderBumpTimer)
		tenderBumpTimer = null
	}
})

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

<style>
.checkout-dialog-shell.is-payment-mode .cashier-modal-window.medium {
	width: min(820px, calc(100vw - 32px));
	max-width: 820px;
	border-radius: 20px;
}
.checkout-dialog-shell .cashier-modal-header {
	padding: 20px 24px 12px;
	border-bottom: none;
}
.checkout-dialog-shell .cashier-modal-title {
	font-size: 18px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.checkout-dialog-shell .cashier-modal-close {
	width: 36px;
	height: 36px;
	min-width: 36px;
	min-height: 36px;
	border-radius: 10px;
	background: transparent;
	color: #64748b;
}
.checkout-dialog-shell .cashier-modal-close:hover {
	background: #f1f5f9;
	color: #0f172a;
}
.checkout-dialog-shell .cashier-modal-body {
	padding: 6px 24px 14px;
}
.checkout-dialog-shell.is-success-mode .cashier-modal-header {
	display: none;
}
.checkout-dialog-shell.is-success-mode .cashier-modal-body {
	padding: 26px 24px 16px;
}
.checkout-dialog-shell.is-success-mode .cashier-modal-footer {
	padding: 14px 24px 20px;
	border-top: 1px solid #e2e8f0;
	background: #ffffff;
}
.checkout-dialog-shell.is-payment-mode .cashier-modal-footer {
	justify-content: space-between;
	padding: 14px 24px 22px;
	border-top: none;
	background: #ffffff;
}
@media (max-width: 767px) {
	.checkout-dialog-shell .cashier-modal-header {
		padding: 16px 16px 10px;
	}
	.checkout-dialog-shell .cashier-modal-body {
		padding: 4px 16px 12px;
	}
	.checkout-dialog-shell.is-success-mode .cashier-modal-header {
	display: none;
}
.checkout-dialog-shell.is-success-mode .cashier-modal-body {
	padding: 26px 24px 16px;
}
.checkout-dialog-shell.is-success-mode .cashier-modal-footer {
	padding: 14px 24px 20px;
	border-top: 1px solid #e2e8f0;
	background: #ffffff;
}
.checkout-dialog-shell.is-payment-mode .cashier-modal-footer {
		padding: 12px 16px calc(16px + env(safe-area-inset-bottom, 0px));
	}
}
</style>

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
.checkout-grid {
	display: grid;
	grid-template-columns: minmax(0, 0.94fr) minmax(0, 1.16fr);
	gap: 18px;
	align-items: stretch;
}
.summary-card {
	display: flex;
	flex-direction: column;
	justify-content: space-between;
	gap: 18px;
	padding: 16px;
	border-radius: 14px;
	background: #f8fafc;
	border: 1px solid #e8eef6;
	min-width: 0;
}
.summary-top {
	display: flex;
	flex-direction: column;
	gap: 12px;
	min-width: 0;
}
.summary-head-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.summary-heading {
	font-size: 12.5px;
	font-weight: 700;
	color: #334155;
}
.summary-count-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 9px;
	border-radius: 999px;
	background: #eaf2fb;
	color: var(--primary-dark, #005ba6);
	font-size: 11.5px;
	font-weight: 700;
}
.summary-items {
	display: flex;
	flex-direction: column;
	gap: 8px;
	max-height: 156px;
	overflow-y: auto;
	padding-bottom: 12px;
	border-bottom: 1px solid #e8eef6;
}
.summary-item-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	font-size: 13px;
}
.summary-item-name {
	color: #334155;
	line-height: 1.35;
	min-width: 0;
	overflow-wrap: anywhere;
}
.summary-item-price {
	color: #0f172a;
	font-weight: 700;
	flex-shrink: 0;
}
.summary-breakdown {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.summary-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	font-size: 13px;
}
.summary-muted {
	color: #64748b;
}
.summary-val {
	color: #334155;
	font-weight: 500;
	text-align: right;
}
.summary-total-box {
	display: flex;
	flex-direction: column;
	gap: 4px;
	padding: 14px 16px;
	border-radius: 12px;
	background: #eef6ff;
	border: 1px solid #d5e7fc;
}
.summary-total-label {
	font-size: 12px;
	font-weight: 600;
	color: var(--primary, #0070cc);
}
.summary-total-value {
	font-size: 24px;
	font-weight: 800;
	line-height: 1.15;
	letter-spacing: -0.02em;
	color: var(--primary, #0070cc);
}
.payment-col {
	display: flex;
	flex-direction: column;
	gap: 12px;
	min-width: 0;
}
.checkout-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.section-caption {
	font-size: 12.5px;
	font-weight: 600;
	color: #64748b;
}
.payment-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 10px;
}
.payment-card {
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 74px;
	padding: 10px 8px;
	border-radius: 12px;
	border: 1px solid #e2e8f0;
	background: #ffffff;
	color: #0f172a;
	font: inherit;
	text-align: center;
	cursor: pointer;
	transition: border-color 140ms ease, background 140ms ease, color 140ms ease;
}
.payment-card:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.payment-card:hover:not(:disabled) {
	border-color: #93c5fd;
	background: #f8fbff;
}
.payment-card.is-selected {
	border-color: var(--primary, #0070cc);
	background: #f0f7ff;
	color: var(--primary, #0070cc);
	box-shadow: inset 0 0 0 0.5px var(--primary, #0070cc);
}
.payment-icon {
	font-size: 21px;
	color: #1e293b;
	flex-shrink: 0;
}
.payment-card.is-selected .payment-icon {
	color: var(--primary, #0070cc);
}
.payment-name {
	font-size: 13px;
	font-weight: 600;
	line-height: 1.25;
	overflow-wrap: anywhere;
}
.payment-detail-card {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding: 16px;
	border-radius: 14px;
	border: 1px solid #e2e8f0;
	background: #ffffff;
}
.payment-detail-stage {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.tender-label {
	font-size: 13px;
	font-weight: 700;
	color: #1e293b;
}
.tender-input-wrap {
	position: relative;
	display: flex;
	align-items: center;
}
.tender-prefix {
	position: absolute;
	left: 14px;
	font-size: 15px;
	font-weight: 700;
	color: #64748b;
	pointer-events: none;
	z-index: 1;
}
.tender-input {
	width: 100%;
	height: 52px;
	min-height: 52px;
	padding: 0 44px 0 42px;
	border-radius: 12px;
	border: 1.5px solid #cbd5e1;
	background: #f8fafc;
	font-size: 20px;
	font-weight: 800;
	color: #0f172a;
	transition:
		border-color 180ms ease,
		background-color 180ms ease,
		box-shadow 180ms ease;
}
.tender-input::placeholder {
	color: #94a3b8;
	font-weight: 600;
}
.tender-input:focus {
	background: #ffffff;
	border-color: var(--primary, #0070cc);
	box-shadow: 0 0 0 3px rgba(0, 112, 204, 0.14);
}
.tender-input-wrap.is-bumped .tender-input {
	border-color: var(--primary, #0070cc);
	background: #f4f9ff;
}
.tender-clear-btn {
	position: absolute;
	right: 6px;
	width: 38px;
	height: 38px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: #64748b;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		color 150ms ease,
		background-color 150ms ease,
		transform var(--dur-press, 120ms) var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.tender-clear-btn:active {
	transform: scale(0.92);
}
.tender-clear-btn .ms {
	font-size: 18px;
}
.denom-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 8px;
}
.denom-grid.is-single {
	grid-template-columns: 1fr;
}
.denom-btn {
	min-height: 46px;
	padding: 8px 12px;
	border-radius: 12px;
	border: 1.5px solid #dce6f2;
	background: #ffffff;
	color: #0f172a;
	font: inherit;
	font-size: 14px;
	font-weight: 700;
	cursor: pointer;
	transition:
		border-color 150ms ease,
		background-color 150ms ease,
		color 150ms ease,
		box-shadow 150ms ease,
		transform var(--dur-press, 120ms) var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.denom-btn.is-active {
	border-color: var(--primary, #0070cc);
	background: #eef6ff;
	color: #0059a8;
	box-shadow: inset 0 0 0 1px var(--primary, #0070cc);
}
.denom-btn:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.tender-add-row {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 8px;
}
.tender-add-btn {
	min-height: 42px;
	padding: 0 8px;
	border-radius: 10px;
	border: 1px dashed #b9cde2;
	background: #f8fafc;
	color: #334155;
	font: inherit;
	font-size: 13px;
	font-weight: 700;
	white-space: nowrap;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 150ms ease,
		border-color 150ms ease,
		color 150ms ease,
		transform var(--dur-press, 120ms) var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.tender-add-btn:active:not(:disabled) {
	transform: scale(0.96);
}
.tender-add-btn:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
@media (hover: hover) and (pointer: fine) {
	.tender-clear-btn:hover {
		background: #f1f5f9;
		color: #0f172a;
	}
	.denom-btn:hover:not(:disabled):not(.is-active) {
		border-color: #93c5fd;
		background: #f8fbff;
		color: #0059a8;
	}
	.tender-add-btn:hover:not(:disabled) {
		border-color: var(--primary, #0070cc);
		background: #eef6ff;
		color: #0059a8;
	}
}
@media (max-width: 420px) {
	.tender-add-row {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
.cash-status-box {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 12px 14px;
	border-radius: 10px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	color: #334155;
}
.cash-status-box.is-shortfall {
	background: #fef3c7;
	border-color: #fde68a;
	color: #92400e;
}
.cash-status-box.is-change {
	background: #ecfdf3;
	border-color: #bbf7d0;
	color: #15803d;
}
.cash-status-box.is-error {
	background: #fef2f2;
	border-color: #fecaca;
	color: #b91c1c;
}
.cash-status-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.cash-status-label {
	font-size: 12px;
	font-weight: 600;
}
.cash-status-amount {
	font-size: 18px;
	font-weight: 800;
	line-height: 1.2;
	letter-spacing: -0.01em;
}
.cash-status-icon {
	font-size: 22px;
	flex-shrink: 0;
}
.non-cash-box {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 12px 14px;
	border-radius: 10px;
	background: #eef6ff;
	border: 1px solid #d5e7fc;
	color: var(--primary-dark, #005ba6);
	font-size: 14px;
	font-weight: 600;
}
.order-note-wrap {
	display: flex;
}
.order-note-input {
	width: 100%;
	min-height: 38px;
	padding: 8px 12px;
	border-radius: 10px;
	border: 1px solid #e8eef6;
	background: #f8fafc;
	font-size: 12.5px;
	color: #0f172a;
	resize: none;
}
.order-note-input:focus {
	background: #ffffff;
	border-color: var(--primary, #0070cc);
	box-shadow: 0 0 0 3px rgba(0, 112, 204, 0.12);
}
.sr-only {
	position: absolute;
	width: 1px;
	height: 1px;
	padding: 0;
	margin: -1px;
	overflow: hidden;
	clip: rect(0, 0, 0, 0);
	white-space: nowrap;
	border: 0;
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
.success-hero {
	display: flex;
	flex-direction: column;
	align-items: center;
	text-align: center;
	gap: 10px;
}
.success-icon-ring {
	position: relative;
	width: 72px;
	height: 72px;
	border-radius: 50%;
	background: #dcfce7;
	color: #16a34a;
	display: flex;
	align-items: center;
	justify-content: center;
	animation: pn-success-settle 240ms var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1)) 30ms both;
}
.success-icon-ring::after {
	content: "";
	position: absolute;
	inset: 0;
	border-radius: 50%;
	border: 2px solid currentColor;
	opacity: 0;
	pointer-events: none;
	animation: pn-success-ring 460ms var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1)) 45ms both;
}
.success-check-svg {
	width: 36px;
	height: 36px;
}
.success-check-svg path {
	stroke-dasharray: 28;
	stroke-dashoffset: 0;
	animation: pn-success-check-draw 220ms var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.success-heading {
	margin: 2px 0 0;
	font-size: 21px;
	font-weight: 800;
	letter-spacing: -0.02em;
	color: #0f172a;
}
.queue-pill {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px 12px;
	border-radius: 999px;
	background: var(--primary-light, #eaf2fb);
	border: 1px solid #bfdaf5;
	color: var(--primary-dark, #005ba6);
	font-size: 13px;
	font-weight: 700;
}
.success-receipt-card {
	padding: 16px;
	border-radius: 14px;
	border: 1px solid #e2e8f0;
	background: #ffffff;
}
.success-receipt-method {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	padding-bottom: 10px;
	border-bottom: 1px solid #e2e8f0;
	color: #0f172a;
	font-size: 13px;
	font-weight: 700;
}
.success-receipt-method .ms {
	color: var(--primary, #0070cc);
	font-size: 20px;
}
.success-receipt-rows {
	display: grid;
	gap: 10px;
	margin: 12px 0 0;
}
.success-receipt-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13px;
}
.success-receipt-row.is-total {
	padding-bottom: 10px;
	border-bottom: 1px solid #e2e8f0;
}
.success-receipt-row.is-total dt {
	color: #0f172a;
	font-weight: 700;
}
.success-receipt-row.is-total dd {
	font-size: 20px;
	font-weight: 800;
	color: #0f172a;
}
.success-receipt-row dt {
	color: #64748b;
	font-weight: 500;
}
.success-receipt-row dd {
	margin: 0;
	color: #0f172a;
	font-weight: 700;
	text-align: right;
	overflow-wrap: anywhere;
}
.success-actions-stack {
	width: 100%;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.success-action-btn {
	width: 100%;
	min-height: 46px;
	border-radius: 10px;
	font-size: 14.5px;
	font-weight: 700;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 8px;
}
@keyframes pn-success-settle {
	0% {
		transform: scale(0.92);
	}
	50% {
		transform: scale(1.05);
	}
	100% {
		transform: scale(1);
	}
}
@keyframes pn-success-ring {
	from {
		transform: scale(1);
		opacity: 0.5;
	}
	to {
		transform: scale(1.55);
		opacity: 0;
	}
}
@keyframes pn-success-check-draw {
	from {
		stroke-dashoffset: 28;
	}
	to {
		stroke-dashoffset: 0;
	}
}
@media (prefers-reduced-motion: reduce) {
	.success-icon-ring,
	.success-icon-ring::after,
	.success-check-svg path {
		animation: none;
	}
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
.change-positive {
	color: #15803d;
}
.muted-note {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.action-btn {
	min-height: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
}
.btn-cancel {
	padding: 0 18px;
	border-radius: 10px;
	border: 1px solid #dce5f0;
	background: #ffffff;
	color: #334155;
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	cursor: pointer;
	transition: background 120ms ease, border-color 120ms ease;
}
.btn-cancel:hover:not(:disabled) {
	background: #f8fafc;
	border-color: #cbd5e1;
}
.btn-cancel:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.pay-btn {
	min-width: 190px;
	padding: 0 22px;
	border-radius: 10px;
	font-size: 14px;
	font-weight: 700;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 719px) {
	.checkout-grid {
		grid-template-columns: 1fr;
		gap: 14px;
	}
	.payment-grid {
		grid-template-columns: repeat(auto-fill, minmax(100px, 1fr));
	}
	.denom-btn,
	.tender-input,
	.action-btn {
		min-height: 44px;
	}
	.pay-btn {
		flex: 1;
	}
}
</style>
