<template>
	<aside
		id="cashier-cart-panel"
		class="cashier-cart-panel"
		:class="{ 'is-mobile-open': mobileOpen }"
		data-cashier-cart-pane
		:role="mobileOpen ? 'dialog' : undefined"
		:aria-modal="mobileOpen ? 'true' : undefined"
		:aria-label="t('cashier.cartTitle')"
	>
		<div class="cart-sheet-grab" aria-hidden="true"><span /></div>
		<div class="cart-sheet-head">
			<div class="cart-sheet-title">
				<span>{{ t("cashier.cartTitle") }}</span>
				<span v-if="cart.itemCount > 0" class="cart-sheet-count tabular-nums">
					{{ formatQty(cart.itemCount) }}
				</span>
			</div>
			<button
				type="button"
				class="cart-sheet-close"
				data-mobile-cart-close
				:aria-label="t('cashier.cartClose')"
				@click="emit('close-mobile')"
			>
				<span class="ms" aria-hidden="true">close</span>
			</button>
		</div>

		<div class="cart-head">
			<CashierCustomerPicker :outlet="outlet" />
		</div>

		<div v-if="hasPendingAttempt" class="cart-pending-box" data-cart-pending-bar>
			<div class="cart-pending-copy">
				<span class="ms" aria-hidden="true">warning</span>
				<div>
					<strong>{{ t("cashier.pendingRecoveryTitle") }}</strong>
					<small>{{ t("cashier.pendingRecoveryBody") }}</small>
				</div>
			</div>
			<button
				type="button"
				class="btn btn-secondary cart-pending-btn"
				data-cart-open-recovery
				@click="emit('open-recovery')"
			>
				<span class="ms" aria-hidden="true">replay</span>
				<span>{{ t("cashier.pendingRecoveryBtn") }}</span>
			</button>
		</div>

		<div class="cart-items-wrap">
			<EmptyState
				v-if="!cart.items.length"
				icon="shopping_cart"
				:title="t('cashier.cartEmptyTitle')"
				:message="t('cashier.cartEmptyBody')"
			/>
			<ul v-else class="cart-items-list">
				<li
					v-for="line in cart.items"
					:key="line.lineKey"
					class="cart-line"
					:class="{ 'is-package': Boolean(line.is_package) }"
					:data-cart-line="line.lineKey"
				>
					<div class="cart-line-top">
						<div class="cart-line-copy">
							<strong class="cart-line-name">{{ line.name }}</strong>
							<span class="cart-line-unit tabular-nums">
								{{ formatRupiah(line.unit_price) }}
							</span>
						</div>
						<button
							type="button"
							class="cart-icon-btn cart-remove-btn"
							:data-cart-remove="line.lineKey"
							:aria-label="t('cashier.itemRemove', { name: line.name })"
							@click="cart.removeItem(line.lineKey)"
						>
							<span class="ms" aria-hidden="true">delete</span>
						</button>
					</div>

					<div v-if="line.selected_options?.length" class="cart-opt-chips">
						<span
							v-for="(opt, idx) in line.selected_options"
							:key="opt.name || `${opt.group_title}-${opt.product}-${idx}`"
							class="cart-opt-chip"
						>
							+ {{ opt.product_name || opt.product }}
							<template v-if="Number(opt.extra_price) > 0">
								(+{{ formatRupiah(opt.extra_price) }})
							</template>
						</span>
					</div>

					<p v-if="line.item_note && !isNoteOpen(line.lineKey)" class="cart-note-preview">
						{{ line.item_note }}
					</p>

					<input
						v-if="isNoteOpen(line.lineKey)"
						type="text"
						class="form-input cart-note-input"
						:data-cart-note-input="line.lineKey"
						:aria-label="t('cashier.itemNoteToggle', { name: line.name })"
						:value="line.item_note"
						:placeholder="t('cashier.itemNotePlaceholder')"
						@input="cart.updateNote(line.lineKey, $event.target.value)"
					/>

					<div class="cart-line-bottom">
						<div class="cart-line-controls">
							<div class="cart-stepper">
								<button
									type="button"
									class="cart-step-btn"
									:data-cart-dec="line.lineKey"
									:aria-label="t('cashier.itemDecrease', { name: line.name })"
									@click="cart.updateQty(line.lineKey, line.qty - 1)"
								>
									<span class="ms" aria-hidden="true">remove</span>
								</button>
								<span class="cart-step-qty tabular-nums">{{ formatQty(line.qty) }}</span>
								<button
									type="button"
									class="cart-step-btn"
									:data-cart-inc="line.lineKey"
									:disabled="isLineIncDisabled(line)"
									:aria-label="t('cashier.itemIncrease', { name: line.name })"
									@click="handleIncrement(line)"
								>
									<span class="ms" aria-hidden="true">add</span>
								</button>
							</div>
							<button
								type="button"
								class="cart-icon-btn"
								:class="{ 'is-active': isNoteOpen(line.lineKey) || Boolean(line.item_note) }"
								:data-cart-note-toggle="line.lineKey"
								:aria-label="t('cashier.itemNoteToggle', { name: line.name })"
								:aria-pressed="String(isNoteOpen(line.lineKey))"
								@click="toggleNote(line.lineKey)"
							>
								<span class="ms" aria-hidden="true">edit_note</span>
							</button>
						</div>
						<strong class="cart-line-subtotal tabular-nums">
							{{ formatRupiah(line.unit_price * line.qty) }}
						</strong>
					</div>
				</li>
			</ul>
		</div>

		<div class="cart-footer">
			<div class="cart-discounts">
				<div
					v-if="cart.preview?.discount_source === 'Promo' && discountAmountRounded > 0"
					class="cart-auto-promo"
					data-auto-promo-pill
				>
					<span class="ms" aria-hidden="true">local_offer</span>
					<span class="cart-auto-promo-label">
						{{ t("cashier.autoPromoApplied", { label: cart.preview.discount_label || t("cashier.discount") }) }}
					</span>
					<strong class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</strong>
				</div>

				<div class="cart-coupon-row">
					<input
						v-model="couponDraft"
						type="text"
						class="form-input cart-disc-input"
						data-coupon-input
						:aria-label="t('cashier.couponLabel')"
						:placeholder="t('cashier.couponPlaceholder')"
						@keydown.enter.prevent="submitCoupon"
					/>
					<button
						type="button"
						class="btn btn-secondary cart-disc-btn"
						data-coupon-apply
						@click="submitCoupon"
					>
						{{ t("cashier.couponApply") }}
					</button>
					<button
						v-if="cart.discountMode === 'coupon'"
						type="button"
						class="btn btn-ghost cart-disc-btn cart-disc-clear"
						data-coupon-clear
						@click="clearCoupon"
					>
						{{ t("cashier.couponClear") }}
					</button>
				</div>

				<div v-if="canManualDiscount" class="cart-manual-box" data-manual-discount-section>
					<div class="cart-manual-head">
						<span class="cart-manual-label">{{ t("cashier.manualDiscountLabel") }}</span>
						<div
							class="cart-manual-toggle"
							role="group"
							:aria-label="t('cashier.manualDiscountTypeLabel')"
						>
							<button
								type="button"
								class="cart-type-btn"
								:class="{ active: manualTypeDraft === 'pct' }"
								data-manual-type-pct
								:aria-pressed="String(manualTypeDraft === 'pct')"
								@click="manualTypeDraft = 'pct'"
							>
								{{ t("cashier.manualDiscountPct") }}
							</button>
							<button
								type="button"
								class="cart-type-btn"
								:class="{ active: manualTypeDraft === 'amount' }"
								data-manual-type-amount
								:aria-pressed="String(manualTypeDraft === 'amount')"
								@click="manualTypeDraft = 'amount'"
							>
								{{ t("cashier.manualDiscountAmount") }}
							</button>
						</div>
					</div>
					<div class="cart-coupon-row">
						<IndonesianNumberInput
							v-model="manualValueDraft"
							class="cart-disc-input"
							data-manual-value-input
							:aria-label="t('cashier.manualDiscountLabel')"
							:placeholder="t('cashier.manualDiscountPlaceholder')"
							@keydown.enter.prevent="submitManualDiscount"
						/>
						<button
							type="button"
							class="btn btn-secondary cart-disc-btn"
							data-manual-apply
							@click="submitManualDiscount"
						>
							{{ t("cashier.manualApply") }}
						</button>
						<button
							v-if="cart.discountMode === 'manual'"
							type="button"
							class="btn btn-ghost cart-disc-btn cart-disc-clear"
							data-manual-clear
							@click="clearManual"
						>
							{{ t("cashier.manualClear") }}
						</button>
					</div>
				</div>

				<p v-if="discountInputError" class="cart-input-error" role="alert">
					{{ discountInputError }}
				</p>
			</div>

			<NoticeBanner
				v-if="cart.previewError"
				type="error"
				:inline="true"
				:dismissible="false"
				data-cart-preview-error
				:message="cart.previewError"
			/>

			<NoticeBanner
				v-if="stockWarningMessage"
				type="warning"
				:inline="true"
				:dismissible="false"
				data-cart-stock-warning
				:message="stockWarningMessage"
			/>

			<div class="cart-totals">
				<div v-if="cart.previewLoading" class="cart-preview-loading">
					{{ t("cashier.calculating") }}
				</div>
				<div class="cart-total-row">
					<span>{{ t("cashier.subtotal") }}</span>
					<span class="tabular-nums">{{ formatRupiah(previewData.subtotal) }}</span>
				</div>
				<div v-if="discountAmountRounded > 0" class="cart-total-row is-discount">
					<span>{{ previewData.discount_label || t("cashier.discount") }}</span>
					<span class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</span>
				</div>
				<div v-if="serviceChargeRounded > 0" class="cart-total-row">
					<span>{{ serviceChargeLabel }}</span>
					<span class="tabular-nums">{{ formatRupiah(serviceChargeRounded) }}</span>
				</div>
				<div v-if="taxAmountRounded > 0" class="cart-total-row">
					<span>{{ taxLabel }}</span>
					<span class="tabular-nums">{{ formatRupiah(taxAmountRounded) }}</span>
				</div>
				<div v-if="roundingRounded !== 0" class="cart-total-row">
					<span>{{ t("cashier.rounding") }}</span>
					<span class="tabular-nums">{{ formatSignedRupiah(roundingRounded) }}</span>
				</div>
				<div class="cart-grand-total">
					<span>{{ t("cashier.grandTotal") }}</span>
					<strong class="tabular-nums" data-cart-grand-total>
						{{ formatRupiah(roundedGrandTotal) }}
					</strong>
				</div>
			</div>

			<div class="cart-actions">
				<button
					type="button"
					class="btn btn-secondary cart-clear-all-btn"
					data-cashier-clear-btn
					:disabled="!cart.items.length"
					:aria-label="t('cashier.clearCartAria')"
					@click="emit('clear-cart')"
				>
					{{ t("cashier.clearCart") }}
				</button>
				<button
					type="button"
					class="btn btn-primary cart-pay-btn"
					data-cashier-pay-btn
					:disabled="!cart.items.length || shiftDisabled || hasPendingAttempt"
					@click="emit('open-checkout')"
				>
					<span class="ms" aria-hidden="true">payments</span>
					<span>{{ t("cashier.pay") }}</span>
				</button>
			</div>
		</div>
	</aside>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import CashierCustomerPicker from "@/components/cashier/CashierCustomerPicker.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useCartStore } from "@/stores/cart"
import { formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	outlet: { type: String, default: "" },
	outletInfo: { type: Object, default: null },
	products: { type: Array, default: () => [] },
	shiftDisabled: { type: Boolean, default: false },
	canManualDiscount: { type: Boolean, default: false },
	mobileOpen: { type: Boolean, default: false },
})

const emit = defineEmits([
	"close-mobile",
	"open-checkout",
	"open-recovery",
	"apply-coupon",
	"clear-coupon",
	"apply-manual",
	"clear-manual",
	"clear-cart",
	"stock-blocked",
])

const cart = useCartStore()

const couponDraft = ref("")
const manualTypeDraft = ref("pct")
const manualValueDraft = ref("")
const discountInputError = ref("")
const openNoteKeys = ref({})

const allowNegativeStock = computed(
	() => Number(props.outletInfo?.allow_negative_stock) === 1,
)
const hasPendingAttempt = computed(() =>
	Boolean(
		props.outlet &&
			cart.pendingAttempt &&
			cart.pendingAttempt.outlet === props.outlet,
	),
)
const productMap = computed(() => {
	const map = new Map()
	for (const product of props.products || []) {
		if (product?.name) {
			map.set(product.name, product)
		}
	}
	return map
})
const directQtyByProduct = computed(() => {
	const totals = {}
	for (const line of cart.items) {
		if (!line.is_package && line.product) {
			totals[line.product] = (totals[line.product] || 0) + (Number(line.qty) || 0)
		}
	}
	return totals
})
const previewData = computed(
	() =>
		cart.preview || {
			subtotal: cart.localSubtotal,
			discount_label: "",
			discount_amount: 0,
			service_charge_label: t("cashier.serviceCharge"),
			service_charge_pct: 0,
			service_charge_amount: 0,
			tax_label: t("cashier.tax"),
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
		previewData.value.service_charge_label || t("cashier.serviceCharge"),
		previewData.value.service_charge_pct,
	),
)
const taxLabel = computed(() =>
	formatRateLabel(
		previewData.value.tax_label || t("cashier.tax"),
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
			t("cashier.stockWarningItem", {
				name: entry.product_name || entry.product,
				available: entry.available_qty ?? 0,
				required: entry.required_qty ?? 0,
			}),
		)
		.join(", ")
	return t("cashier.stockWarning", { items })
})

function stockInfoForLine(line) {
	if (line.is_package || !line.product) {
		return { tracked: false, available: Infinity }
	}
	const prod = productMap.value.get(line.product)
	const tracked =
		prod !== undefined
			? Number(prod.track_stock) === 1
			: Number(line.track_stock) === 1
	const available =
		prod !== undefined
			? Number(prod.current_stock) || 0
			: Number(line.current_stock) || 0
	return { tracked, available }
}

function isLineIncDisabled(line) {
	const info = stockInfoForLine(line)
	if (!info.tracked || allowNegativeStock.value) {
		return false
	}
	const used = directQtyByProduct.value[line.product] || 0
	return used + 1 > info.available
}

function handleIncrement(line) {
	if (isLineIncDisabled(line)) {
		const info = stockInfoForLine(line)
		emit("stock-blocked", { name: line.name, available: info.available })
		return
	}
	cart.updateQty(line.lineKey, line.qty + 1)
}

function isNoteOpen(lineKey) {
	return Boolean(openNoteKeys.value[lineKey])
}

function toggleNote(lineKey) {
	openNoteKeys.value = {
		...openNoteKeys.value,
		[lineKey]: !openNoteKeys.value[lineKey],
	}
}

function submitCoupon() {
	discountInputError.value = ""
	const code = couponDraft.value.trim().toUpperCase()
	if (!code) {
		discountInputError.value = t("cashier.couponRequired")
		return
	}
	manualValueDraft.value = ""
	couponDraft.value = code
	emit("apply-coupon", code)
}

function clearCoupon() {
	discountInputError.value = ""
	couponDraft.value = ""
	emit("clear-coupon")
}

function submitManualDiscount() {
	discountInputError.value = ""
	const raw = manualValueDraft.value
	if (raw === "" || raw === null || raw === undefined || typeof raw === "boolean") {
		discountInputError.value = t("cashier.manualDiscountInvalid")
		return
	}
	const numeric = Number(raw)
	if (!Number.isFinite(numeric) || numeric <= 0) {
		discountInputError.value = t("cashier.manualDiscountInvalid")
		return
	}
	if (manualTypeDraft.value === "pct" && numeric > 100) {
		discountInputError.value = t("cashier.manualDiscountMaxPct")
		return
	}
	couponDraft.value = ""
	emit("apply-manual", { type: manualTypeDraft.value, value: numeric })
}

function clearManual() {
	discountInputError.value = ""
	manualValueDraft.value = ""
	manualTypeDraft.value = "pct"
	emit("clear-manual")
}

function resetDrafts() {
	couponDraft.value = ""
	manualTypeDraft.value = "pct"
	manualValueDraft.value = ""
	discountInputError.value = ""
	openNoteKeys.value = {}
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

function formatQty(value) {
	const num = Number(value)
	return Number.isFinite(num) ? num.toLocaleString("id-ID") : "0"
}

watch(
	() => props.outlet,
	() => {
		resetDrafts()
	},
)

watch(
	() => cart.discountMode,
	(mode) => {
		if (mode === "coupon") {
			manualValueDraft.value = ""
		} else if (mode === "manual") {
			couponDraft.value = ""
		}
	},
)

watch(
	() => cart.items.length,
	(len) => {
		if (len === 0 && cart.discountMode === "auto") {
			resetDrafts()
		}
	},
)
</script>

<style scoped>
.cashier-cart-panel {
	display: flex;
	flex-direction: column;
	min-height: 0;
	width: clamp(330px, 31vw, 400px);
	flex-shrink: 0;
	background: var(--v2-surface, #ffffff);
	border-left: 1px solid var(--v2-border, #e8eef6);
}
.cart-sheet-grab,
.cart-sheet-head {
	display: none;
}
.cart-head {
	padding: 12px 14px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	flex-shrink: 0;
}
.cart-pending-box {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	padding: 10px 14px;
	background: #fef3c7;
	border-bottom: 1px solid #fcd34d;
	color: #92400e;
	flex-shrink: 0;
}
.cart-pending-copy {
	display: flex;
	align-items: flex-start;
	gap: 8px;
	min-width: 0;
}
.cart-pending-copy .ms {
	font-size: 18px;
	flex-shrink: 0;
}
.cart-pending-copy strong {
	display: block;
	font-size: 12.5px;
}
.cart-pending-copy small {
	display: block;
	font-size: 11.5px;
	line-height: 1.3;
}
.cart-pending-btn {
	min-height: 40px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12.5px;
}
.cart-items-wrap {
	flex: 1 1 auto;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	padding: 10px 12px;
	background: var(--v2-bg, #f7f9fc);
}
.cart-items-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.cart-line {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 10px;
	border-radius: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.cart-line.is-package {
	border-color: #c9def5;
	background: #fbfdff;
}
.cart-line-top {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 8px;
}
.cart-line-copy {
	display: flex;
	flex-direction: column;
	min-width: 0;
}
.cart-line-name {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.cart-line-unit {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.cart-opt-chips {
	display: flex;
	flex-wrap: wrap;
	gap: 4px;
}
.cart-opt-chip {
	padding: 2px 7px;
	border-radius: 999px;
	background: var(--primary-light, #eef6ff);
	color: var(--primary-dark, #0059a8);
	font-size: 11px;
	font-weight: 600;
}
.cart-note-preview {
	margin: 0;
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	font-style: italic;
	overflow-wrap: anywhere;
}
.cart-note-input {
	min-height: 40px;
	font-size: 12.5px;
}
.cart-line-bottom {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.cart-line-controls {
	display: flex;
	align-items: center;
	gap: 6px;
}
.cart-stepper {
	display: inline-flex;
	align-items: center;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	background: #f4f7fb;
	overflow: hidden;
}
.cart-step-btn {
	min-width: 40px;
	min-height: 40px;
	border: 0;
	background: transparent;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.cart-step-btn:hover:not(:disabled) {
	background: #e6eef8;
	color: var(--primary, #0070cc);
}
.cart-step-btn:disabled {
	opacity: 0.4;
	cursor: not-allowed;
}
.cart-step-qty {
	min-width: 26px;
	text-align: center;
	font-size: 13px;
	font-weight: 700;
}
.cart-icon-btn {
	min-width: 40px;
	min-height: 40px;
	border: 0;
	border-radius: 10px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.cart-icon-btn:hover {
	background: #f1f5f9;
	color: var(--v2-ink, #0f172a);
}
.cart-icon-btn.is-active {
	color: var(--primary, #0070cc);
	background: var(--primary-light, #eef6ff);
}
.cart-remove-btn:hover {
	background: #fef2f2;
	color: #b91c1c;
}
.cart-line-subtotal {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.cart-footer {
	padding: 12px 14px 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	display: flex;
	flex-direction: column;
	gap: 10px;
	flex-shrink: 0;
	max-height: 55%;
	overflow-y: auto;
}
.cart-discounts {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.cart-auto-promo {
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 6px 10px;
	border-radius: 10px;
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
	color: #15803d;
	font-size: 12px;
}
.cart-auto-promo .ms {
	font-size: 16px;
	flex-shrink: 0;
}
.cart-auto-promo-label {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.cart-coupon-row {
	display: flex;
	align-items: center;
	gap: 6px;
}
.cart-disc-input {
	flex: 1;
	min-width: 0;
	min-height: 40px;
	font-size: 12.5px;
}
.cart-disc-btn {
	min-height: 40px;
	padding: 0 10px;
	font-size: 12px;
	flex-shrink: 0;
}
.cart-disc-clear {
	color: #b91c1c;
}
.cart-manual-box {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 8px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
}
.cart-manual-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.cart-manual-label {
	font-size: 11.5px;
	font-weight: 700;
	color: var(--v2-muted, #64748b);
}
.cart-manual-toggle {
	display: inline-flex;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 8px;
	overflow: hidden;
	background: #ffffff;
}
.cart-type-btn {
	min-width: 40px;
	min-height: 40px;
	border: 0;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 12px;
	font-weight: 700;
	cursor: pointer;
}
.cart-type-btn.active {
	background: var(--primary, #0070cc);
	color: #ffffff;
}
.cart-input-error {
	margin: 0;
	font-size: 12px;
	color: #b91c1c;
}
.cart-totals {
	display: flex;
	flex-direction: column;
	gap: 4px;
	font-size: 12.5px;
}
.cart-preview-loading {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
}
.cart-total-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	color: #475569;
}
.cart-total-row.is-discount {
	color: #15803d;
	font-weight: 600;
}
.cart-grand-total {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	margin-top: 4px;
	padding: 10px 12px;
	border-radius: 12px;
	background: var(--v2-primary-tint, #eef6ff);
	border: 1px solid #d7e8fb;
}
.cart-grand-total span {
	font-size: 13px;
	font-weight: 600;
	color: #475569;
}
.cart-grand-total strong {
	font-size: 20px;
	font-weight: 800;
	color: var(--primary, #0070cc);
}
.cart-actions {
	display: flex;
	align-items: center;
	gap: 8px;
}
.cart-clear-all-btn {
	min-height: 48px;
	padding: 0 14px;
	flex-shrink: 0;
}
.cart-pay-btn {
	flex: 1;
	min-height: 48px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 8px;
	font-size: 14.5px;
	font-weight: 700;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 1023px) {
	.cashier-cart-panel {
		display: none;
		position: fixed;
		left: 0;
		right: 0;
		bottom: 0;
		width: 100%;
		max-height: 88dvh;
		border-left: 0;
		border-radius: 20px 20px 0 0;
		box-shadow: 0 -20px 50px rgba(15, 23, 42, 0.22);
		z-index: 200;
		padding-bottom: env(safe-area-inset-bottom, 0px);
	}
	.cashier-cart-panel.is-mobile-open {
		display: flex;
	}
	.cart-sheet-grab {
		display: flex;
		justify-content: center;
		padding: 10px 0 4px;
		flex-shrink: 0;
	}
	.cart-sheet-grab span {
		width: 40px;
		height: 4px;
		border-radius: 999px;
		background: #cbd5e1;
	}
	.cart-sheet-head {
		display: flex;
		align-items: center;
		justify-content: space-between;
		padding: 4px 14px 10px;
		border-bottom: 1px solid var(--v2-border, #e8eef6);
		flex-shrink: 0;
	}
	.cart-sheet-title {
		display: flex;
		align-items: center;
		gap: 8px;
		font-size: 15px;
		font-weight: 700;
		color: var(--v2-ink, #0f172a);
	}
	.cart-sheet-count {
		min-width: 22px;
		height: 22px;
		padding: 0 7px;
		border-radius: 999px;
		background: var(--v2-primary-tint, #eef6ff);
		color: var(--primary, #0070cc);
		font-size: 12px;
		font-weight: 700;
		display: inline-flex;
		align-items: center;
		justify-content: center;
	}
	.cart-sheet-close,
	.cart-step-btn,
	.cart-icon-btn,
	.cart-disc-input,
	.cart-disc-btn,
	.cart-type-btn,
	.cart-note-input,
	.cart-pending-btn {
		min-height: 44px;
	}
	.cart-sheet-close,
	.cart-step-btn,
	.cart-icon-btn,
	.cart-type-btn {
		min-width: 44px;
	}
	.cart-sheet-close {
		border: 0;
		border-radius: 12px;
		background: #f1f5f9;
		color: #475569;
		display: inline-flex;
		align-items: center;
		justify-content: center;
		cursor: pointer;
	}
}
</style>
