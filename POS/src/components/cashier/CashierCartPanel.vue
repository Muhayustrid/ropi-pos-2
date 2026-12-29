<template>
	<aside
		id="cashier-cart-panel"
		ref="panelRef"
		class="cashier-cart-panel"
		:class="{
			'is-mobile-open': mobileOpen,
			'is-sheet-expanded': mobileOpen && sheetDrag.isExpanded.value,
			'is-sheet-dragging': mobileOpen && sheetDrag.isDragging.value,
		}"
		:style="sheetDrag.sheetStyle.value"
		data-cashier-cart-pane
		:role="mobileOpen ? 'dialog' : undefined"
		:aria-modal="mobileOpen ? 'true' : undefined"
		:aria-label="t('cashier.cartTitle')"
	>
		<button
			type="button"
			class="cart-sheet-grab"
			data-sheet-handle
			:aria-expanded="String(sheetDrag.isExpanded.value)"
			:aria-label="t('common.sheetDragHandle')"
			@click="sheetDrag.toggleExpanded($event)"
			@pointerdown="sheetDrag.handlePointerDown"
			@pointermove="sheetDrag.handlePointerMove"
			@pointerup="sheetDrag.handlePointerUp"
			@pointercancel="sheetDrag.handlePointerCancel"
			@lostpointercapture="sheetDrag.handlePointerCancel"
		>
			<span aria-hidden="true" />
		</button>
		<div
			class="cart-sheet-head"
			@pointerdown="sheetDrag.handlePointerDown"
			@pointermove="sheetDrag.handlePointerMove"
			@pointerup="sheetDrag.handlePointerUp"
			@pointercancel="sheetDrag.handlePointerCancel"
			@lostpointercapture="sheetDrag.handlePointerCancel"
		>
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

			<div class="cart-tools-row">
				<button
					type="button"
					class="cart-tool-btn"
					:class="{
						'is-active': activeTool === 'promo' || isPromoOrManualApplied,
					}"
					data-tool-promo
					:aria-expanded="String(activeTool === 'promo')"
					@click="toggleTool('promo')"
				>
					<span class="ms" aria-hidden="true">local_offer</span>
					<span>{{ t("cashier.promoTool") }}</span>
				</button>
				<button
					type="button"
					class="cart-tool-btn"
					:class="{
						'is-active': activeTool === 'coupon' || cart.discountMode === 'coupon',
					}"
					data-tool-coupon
					:aria-expanded="String(activeTool === 'coupon')"
					@click="toggleTool('coupon')"
				>
					<span class="ms" aria-hidden="true">confirmation_number</span>
					<span>{{ t("cashier.couponTool") }}</span>
				</button>
				<button
					type="button"
					class="cart-tool-btn"
					:class="{ 'is-active': draftCount > 0 || Boolean(cart.activeDraftName) }"
					data-tool-drafts
					@click="emit('open-drafts')"
				>
					<span class="ms" aria-hidden="true">receipt_long</span>
					<span>{{ t("cashier.draftsTool") }}</span>
					<span v-if="draftCount > 0" class="cart-draft-badge tabular-nums" data-draft-count-badge>
						{{ draftCount }}
					</span>
				</button>
				<button
					v-if="cart.items.length > 0"
					type="button"
					class="cart-clear-icon-btn"
					data-cashier-clear-btn
					:aria-label="t('cashier.clearCartAria')"
					:title="t('cashier.clearCart')"
					@click="emit('clear-cart')"
				>
					<span class="ms" aria-hidden="true">delete</span>
				</button>
			</div>

			<Transition name="pn-reveal" mode="out-in">
				<div
					v-if="activeTool === 'promo'"
					key="promo"
					class="cart-tool-drawer"
					data-promo-drawer
				>
				<div v-if="activePromos.length || manualPromos.length" class="cart-promo-list">
					<div
						v-for="promo in activePromos"
						:key="promo.name"
						class="cart-promo-item"
					>
						<span class="cart-promo-name">{{ promo.promo_name }}</span>
						<span class="cart-promo-right">
							<span class="cart-promo-meta tabular-nums">
								{{ formatPromoSummary(promo) }}
							</span>
							<span class="cart-promo-badge">{{ t("cashier.promoAutoBadge") }}</span>
						</span>
					</div>
					<button
						v-for="promo in manualPromos"
						:key="promo.name"
						type="button"
						class="cart-promo-item is-selectable"
						:class="{
							'is-selected': cart.discountMode === 'promo' && cart.selectedPromo === promo.name,
						}"
						:data-select-manual-promo="promo.name"
						:aria-pressed="String(cart.discountMode === 'promo' && cart.selectedPromo === promo.name)"
						@click="toggleManualPromo(promo.name)"
					>
						<span class="cart-promo-name">{{ promo.promo_name }}</span>
						<span class="cart-promo-right">
							<span class="cart-promo-meta tabular-nums">
								{{ formatPromoSummary(promo) }}
							</span>
							<span class="cart-promo-badge is-manual">
								{{
									cart.discountMode === "promo" && cart.selectedPromo === promo.name
										? t("cashier.promoManualSelected")
										: t("cashier.promoManualBadge")
								}}
							</span>
						</span>
					</button>
				</div>
				<p v-else-if="!canManualDiscount" class="cart-promo-empty">
					{{ t("cashier.noActivePromos") }}
				</p>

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

				<div
					v-else-if="activeTool === 'coupon'"
					key="coupon"
					class="cart-tool-drawer"
					data-coupon-drawer
				>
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
					<p v-if="discountInputError" class="cart-input-error" role="alert">
						{{ discountInputError }}
					</p>
				</div>
			</Transition>

			<div
				v-if="
					cart.discountMode === 'promo' &&
						cart.selectedPromo &&
						!cart.previewError &&
						cart.preview?.discount_source === 'Promo' &&
						discountAmountRounded > 0
				"
				class="cart-applied-pill"
				data-applied-promo-pill
			>
				<span class="ms" aria-hidden="true">local_offer</span>
				<span class="cart-applied-label">
					{{ cart.preview.discount_label || t("cashier.discount") }}
				</span>
				<strong class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</strong>
				<button
					type="button"
					class="cart-applied-remove"
					data-promo-clear
					:aria-label="t('cashier.promoClear')"
					@click="clearManualPromo"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>
			<div
				v-else-if="cart.preview?.discount_source === 'Promo' && discountAmountRounded > 0"
				class="cart-applied-pill"
				data-auto-promo-pill
			>
				<span class="ms" aria-hidden="true">local_offer</span>
				<span class="cart-applied-label">
					{{ t("cashier.autoPromoApplied", { label: cart.preview.discount_label || t("cashier.discount") }) }}
				</span>
				<strong class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</strong>
			</div>
			<div
				v-else-if="cart.discountMode === 'coupon' && cart.couponCode && !cart.previewError"
				class="cart-applied-pill"
				data-applied-coupon-pill
			>
				<span class="ms" aria-hidden="true">confirmation_number</span>
				<span class="cart-applied-label">
					{{ previewData.discount_label || cart.couponCode }}
				</span>
				<strong v-if="discountAmountRounded > 0" class="tabular-nums">
					-{{ formatRupiah(discountAmountRounded) }}
				</strong>
				<button
					type="button"
					class="cart-applied-remove"
					:aria-label="t('cashier.couponClear')"
					@click="clearCoupon"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>
			<div
				v-else-if="cart.discountMode === 'manual' && !cart.previewError"
				class="cart-applied-pill"
				data-applied-manual-pill
			>
				<span class="ms" aria-hidden="true">local_offer</span>
				<span class="cart-applied-label">
					{{ previewData.discount_label || t("cashier.manualDiscountLabel") }}
				</span>
				<strong v-if="discountAmountRounded > 0" class="tabular-nums">
					-{{ formatRupiah(discountAmountRounded) }}
				</strong>
				<button
					type="button"
					class="cart-applied-remove"
					:aria-label="t('cashier.manualClear')"
					@click="clearManual"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>

			<div
				v-if="cart.activeDraftName"
				class="cart-draft-banner"
				data-cart-editing-draft
			>
				<span class="ms" aria-hidden="true">edit_note</span>
				<span class="cart-draft-banner-text">
					{{ t("cashier.draftEditingBanner", { label: cart.tableLabel || cart.buyerName || cart.activeDraftName }) }}
				</span>
				<button
					type="button"
					class="cart-applied-remove"
					data-cart-cancel-draft-edit
					:aria-label="t('cashier.draftCancelEdit')"
					@click="emit('clear-cart')"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>

			<div v-if="cart.items.length > 0" class="cart-table-label-row">
				<input
					v-model="cart.tableLabel"
					type="text"
					class="form-input cart-table-input"
					data-draft-table-input
					:aria-label="t('cashier.draftTableLabel')"
					:placeholder="t('cashier.draftTablePlaceholder')"
				/>
			</div>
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

		<div class="cart-items-wrap" :class="{ 'is-empty': !cart.items.length }">
			<div v-if="!cart.items.length" class="cart-empty-state" data-cart-empty-state>
				<div class="cart-empty-icon" aria-hidden="true">
					<span class="ms">shopping_cart</span>
				</div>
				<strong class="cart-empty-title">{{ t("cashier.cartEmptyTitle") }}</strong>
				<p class="cart-empty-desc">{{ t("cashier.cartEmptyBody") }}</p>
			</div>

			<TransitionGroup
				v-else
				tag="ul"
				name="pn-cart-item"
				class="cart-items-list"
			>
				<li
					v-for="line in cart.items"
					:key="line.lineKey"
					class="cart-line"
					:class="{ 'is-package': Boolean(line.is_package) }"
					:data-cart-line="line.lineKey"
				>
					<div class="cart-line-main">
						<button
							type="button"
							class="cart-line-info-btn"
							:data-cart-note-toggle="line.lineKey"
							:aria-label="t('cashier.itemNoteToggle', { name: line.name })"
							:aria-pressed="String(isNoteOpen(line.lineKey))"
							@click="toggleNote(line.lineKey)"
						>
							<div class="cart-line-thumb">
								<img
									v-if="lineImage(line) && !brokenThumbs[line.lineKey]"
									:src="lineImage(line)"
									:alt="line.name"
									class="cart-line-img"
									loading="lazy"
									@error="markThumbBroken(line.lineKey)"
								/>
								<span v-else class="ms cart-line-placeholder" aria-hidden="true">
									{{ line.is_package ? "shopping_bag" : "bakery_dining" }}
								</span>
							</div>
							<div class="cart-line-copy">
								<strong class="cart-line-name">{{ line.name }}</strong>
								<span class="cart-line-meta tabular-nums">
									<span>{{ formatRupiah(line.unit_price) }} × {{ formatQty(line.qty) }}</span>
									<span v-if="lineUnit(line)" class="cart-line-unit-tag">
										{{ lineUnit(line) }}
									</span>
								</span>
								<strong class="cart-line-subtotal tabular-nums">
									{{ formatRupiah(line.unit_price * line.qty) }}
								</strong>
							</div>
						</button>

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
					</div>

					<div v-if="line.selected_options?.length" class="cart-opt-chips">
						<span
							v-for="opt in summarizeLineOptions(line.selected_options)"
							:key="opt.key"
							class="cart-opt-chip"
						>
							<template v-if="opt.count > 1">{{ opt.count }}× </template><template v-else>+ </template>{{ opt.label }}
							<template v-if="opt.extraPrice > 0">
								(+{{ formatRupiah(opt.extraPrice) }})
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
				</li>
			</TransitionGroup>
		</div>

		<div class="cart-footer">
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
					<span class="cart-total-val tabular-nums">{{ formatRupiah(previewData.subtotal) }}</span>
				</div>
				<div v-if="discountAmountRounded > 0" class="cart-total-row is-discount">
					<span>{{ previewData.discount_label || t("cashier.discount") }}</span>
					<span class="tabular-nums">-{{ formatRupiah(discountAmountRounded) }}</span>
				</div>
				<div v-if="serviceChargeRounded > 0" class="cart-total-row">
					<span>{{ serviceChargeLabel }}</span>
					<span class="cart-total-val tabular-nums">{{ formatRupiah(serviceChargeRounded) }}</span>
				</div>
				<div v-if="taxAmountRounded > 0" class="cart-total-row">
					<span>{{ taxLabel }}</span>
					<span class="cart-total-val tabular-nums">{{ formatRupiah(taxAmountRounded) }}</span>
				</div>
				<div v-if="roundingRounded !== 0" class="cart-total-row">
					<span>{{ t("cashier.rounding") }}</span>
					<span class="cart-total-val tabular-nums">{{ formatSignedRupiah(roundingRounded) }}</span>
				</div>
				<div class="cart-grand-total">
					<span>{{ t("cashier.grandTotal") }}</span>
					<strong class="tabular-nums" data-cart-grand-total>
						<AnimatedNumber
							:text="formatRupiah(roundedGrandTotal)"
							:value="roundedGrandTotal"
						/>
					</strong>
				</div>
			</div>

			<div class="cart-footer-actions">
				<button
					v-if="cart.items.length > 0"
					type="button"
					class="btn btn-secondary cart-draft-btn"
					data-cashier-save-draft-btn
					:aria-label="
						cart.activeDraftName
							? t('cashier.updateDraftAria')
							: t('cashier.saveDraftAria')
					"
					:disabled="!cart.items.length || shiftDisabled || savingDraft"
					@click="emit('save-draft')"
				>
					<span class="ms" aria-hidden="true">draft</span>
					<span>
						{{
							savingDraft
								? t("cashier.savingDraft")
								: cart.activeDraftName
									? t("cashier.updateDraft")
									: t("cashier.saveDraft")
						}}
					</span>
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
import AnimatedNumber from "@/components/ui/AnimatedNumber.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useDraggableSheet } from "@/composables/useDraggableSheet"
import { useCartStore } from "@/stores/cart"
import { formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	outlet: { type: String, default: "" },
	outletInfo: { type: Object, default: null },
	products: { type: Array, default: () => [] },
	packages: { type: Array, default: () => [] },
	activePromos: { type: Array, default: () => [] },
	manualPromos: { type: Array, default: () => [] },
	shiftDisabled: { type: Boolean, default: false },
	canManualDiscount: { type: Boolean, default: false },
	draftCount: { type: Number, default: 0 },
	savingDraft: { type: Boolean, default: false },
	mobileOpen: { type: Boolean, default: false },
	backdropEl: { type: Object, default: null },
})

const emit = defineEmits([
	"close-mobile",
	"open-checkout",
	"open-drafts",
	"save-draft",
	"open-recovery",
	"apply-promo",
	"clear-promo",
	"apply-coupon",
	"clear-coupon",
	"apply-manual",
	"clear-manual",
	"clear-cart",
	"stock-blocked",
])

const cart = useCartStore()
const panelRef = ref(null)

const sheetDrag = useDraggableSheet({
	sheetRef: panelRef,
	backdropRef: () => props.backdropEl || null,
	isOpen: computed(() => props.mobileOpen),
	enabled: computed(() => props.mobileOpen),
	onClose: () => emit("close-mobile"),
	initialHeightRatio: 0.78,
	fullHeightRatio: 1,
	dismissThresholdPx: 100,
	dismissVelocity: 0.55,
	expandDeltaPx: 48,
})

const activeTool = ref("")
const couponDraft = ref("")
const manualTypeDraft = ref("pct")
const manualValueDraft = ref("")
const discountInputError = ref("")
const openNoteKeys = ref({})
const brokenThumbs = ref({})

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
const isPromoOrManualApplied = computed(
	() =>
		cart.discountMode === "manual" ||
		cart.discountMode === "promo" ||
		(cart.preview?.discount_source === "Promo" && discountAmountRounded.value > 0),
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
const packageMap = computed(() => {
	const map = new Map()
	for (const pkg of props.packages || []) {
		if (pkg?.name) {
			map.set(pkg.name, pkg)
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

function toggleTool(tool) {
	discountInputError.value = ""
	activeTool.value = activeTool.value === tool ? "" : tool
}

function formatPromoSummary(promo) {
	const val = Number(promo?.discount_value) || 0
	const disc =
		promo?.discount_type === "Percentage" ? `${val}%` : formatRupiah(val)
	const minOrder = Number(promo?.min_order_amount) || 0
	return minOrder > 0
		? `${disc} · ${t("cashier.promoMinOrder", { amount: formatRupiah(minOrder) })}`
		: disc
}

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

function lineImage(line) {
	if (line.image) {
		return line.image
	}
	if (line.is_package && line.package) {
		return packageMap.value.get(line.package)?.image || ""
	}
	if (line.product) {
		return productMap.value.get(line.product)?.image || ""
	}
	return ""
}

function lineUnit(line) {
	if (line.is_package) {
		return ""
	}
	return line.unit_name || productMap.value.get(line.product)?.unit_name || ""
}

function summarizeLineOptions(options) {
	const grouped = new Map()
	for (const opt of options || []) {
		const key = opt?.name || `${opt?.group_title || ""}:${opt?.product || ""}`
		const prev = grouped.get(key)
		if (prev) {
			prev.count += 1
		} else {
			grouped.set(key, {
				key,
				label: opt?.product_name || opt?.product || "",
				extraPrice: Number(opt?.extra_price) || 0,
				count: 1,
			})
		}
	}
	return [...grouped.values()]
}

function markThumbBroken(lineKey) {
	brokenThumbs.value = { ...brokenThumbs.value, [lineKey]: true }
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

function toggleManualPromo(promoName) {
	discountInputError.value = ""
	if (cart.discountMode === "promo" && cart.selectedPromo === promoName) {
		emit("clear-promo")
		return
	}
	couponDraft.value = ""
	manualValueDraft.value = ""
	emit("apply-promo", promoName)
}

function clearManualPromo() {
	discountInputError.value = ""
	emit("clear-promo")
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
	activeTool.value = ""
	couponDraft.value = ""
	manualTypeDraft.value = "pct"
	manualValueDraft.value = ""
	discountInputError.value = ""
	openNoteKeys.value = {}
	brokenThumbs.value = {}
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
	width: clamp(320px, 30vw, 390px);
	flex-shrink: 0;
	background: var(--v2-surface, #ffffff);
	border-left: 1px solid var(--v2-border, #e8eef6);
}
.cart-sheet-grab,
.cart-sheet-head {
	display: none;
}
.cart-head {
	display: flex;
	flex-direction: column;
	gap: 8px;
	padding: 10px 12px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	flex-shrink: 0;
}
.cart-tools-row {
	display: flex;
	align-items: center;
	gap: 6px;
}
.cart-tool-btn {
	flex: 1 1 0%;
	height: 36px;
	min-height: 36px;
	padding: 0 10px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	color: #475569;
	font: inherit;
	font-size: 12px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 5px;
	cursor: pointer;
	transition: border-color 120ms ease, background 120ms ease, color 120ms ease;
}
.cart-tool-btn .ms {
	font-size: 16px;
	color: var(--primary, #0070cc);
}
.cart-tool-btn.is-active {
	border-color: #bfdaf5;
	background: var(--v2-primary-tint, #eef6ff);
	color: var(--primary, #0070cc);
}
.cart-tool-btn:active {
	transform: scale(0.97);
}
.cart-clear-icon-btn {
	width: 36px;
	height: 36px;
	flex-shrink: 0;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	color: #b91c1c;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	transition: border-color 120ms ease-out, background-color 120ms ease-out, transform 100ms ease-out;
}
.cart-clear-icon-btn .ms {
	font-size: 17px;
}
.cart-clear-icon-btn:active {
	background: #fef2f2;
	transform: scale(0.95);
}
.cart-tool-drawer {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 8px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
}
.cart-promo-list {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.cart-promo-item {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	width: 100%;
	padding: 6px 8px;
	border-radius: 8px;
	background: #ffffff;
	border: 1px solid var(--v2-border, #e8eef6);
	font: inherit;
	font-size: 11.5px;
	text-align: left;
}
.cart-promo-item.is-selectable {
	min-height: 36px;
	cursor: pointer;
	transition: border-color 140ms ease, background 140ms ease;
}
.cart-promo-item.is-selectable:hover {
	border-color: var(--primary, #0070cc);
	background: #f0f7ff;
}
.cart-promo-item.is-selected {
	border-color: #16a34a;
	background: #ecfdf3;
}
.cart-promo-right {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
.cart-promo-badge {
	padding: 2px 6px;
	border-radius: 999px;
	font-size: 10.5px;
	font-weight: 700;
	background: #eff6ff;
	color: #1d4ed8;
}
.cart-promo-badge.is-manual {
	background: #f1f5f9;
	color: #334155;
}
.cart-promo-item.is-selected .cart-promo-badge.is-manual {
	background: #dcfce7;
	color: #15803d;
}
.cart-promo-name {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.cart-promo-meta {
	flex-shrink: 0;
	font-weight: 600;
	color: var(--primary, #0070cc);
}
.cart-promo-empty {
	margin: 0;
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	text-align: center;
	padding: 4px 0;
}
.cart-applied-pill {
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 5px 8px;
	border-radius: 9px;
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
	color: #15803d;
	font-size: 11.5px;
}
.cart-applied-pill .ms {
	font-size: 15px;
	flex-shrink: 0;
}
.cart-applied-label {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.cart-applied-remove {
	width: 28px;
	height: 28px;
	border: 0;
	border-radius: 6px;
	background: transparent;
	color: #15803d;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	flex-shrink: 0;
}
.cart-coupon-row {
	display: flex;
	align-items: center;
	gap: 6px;
}
.cart-disc-input {
	flex: 1;
	min-width: 0;
	height: 36px;
	min-height: 36px;
	font-size: 12.5px;
}
.cart-disc-btn {
	height: 36px;
	min-height: 36px;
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
	min-width: 34px;
	height: 28px;
	border: 0;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 11.5px;
	font-weight: 700;
	cursor: pointer;
}
.cart-type-btn.active {
	background: var(--primary, #0070cc);
	color: #ffffff;
}
.cart-input-error {
	margin: 0;
	font-size: 11.5px;
	color: #b91c1c;
}
.cart-pending-box {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	padding: 8px 12px;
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
	font-size: 12px;
}
.cart-pending-copy small {
	display: block;
	font-size: 11px;
	line-height: 1.3;
}
.cart-pending-btn {
	min-height: 34px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12px;
}
.cart-items-wrap {
	flex: 1 1 auto;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
	padding: 10px;
	background: var(--v2-bg, #f7f9fc);
}
.cart-items-wrap.is-empty {
	display: flex;
	align-items: center;
	justify-content: center;
	background: var(--v2-surface, #ffffff);
	padding: 18px 14px;
}
.cart-empty-state {
	width: 100%;
	display: flex;
	flex-direction: column;
	align-items: center;
	text-align: center;
}
.cart-empty-icon {
	width: 52px;
	height: 52px;
	border-radius: 999px;
	background: #eef3f9;
	color: #94a3b8;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	margin-bottom: 10px;
}
.cart-empty-icon .ms {
	font-size: 24px;
}
.cart-empty-title {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	margin-bottom: 4px;
}
.cart-empty-desc {
	margin: 0;
	max-width: 260px;
	font-size: 12.5px;
	line-height: 1.45;
	color: var(--v2-muted, #64748b);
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
	gap: 8px;
	padding: 11px 12px;
	border-radius: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
}
.cart-line.is-package {
	border-color: #c9def5;
	background: #fbfdff;
}
.cart-line-main {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
}
.cart-line-info-btn {
	flex: 1;
	min-width: 0;
	display: flex;
	align-items: center;
	gap: 11px;
	padding: 0;
	border: 0;
	background: transparent;
	color: inherit;
	font: inherit;
	text-align: left;
	cursor: pointer;
}
.cart-line-thumb {
	width: 46px;
	height: 46px;
	border-radius: 10px;
	background: #f4f7fb;
	border: 1px solid #eef2f7;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	overflow: hidden;
	flex-shrink: 0;
}
.cart-line-img {
	width: 100%;
	height: 100%;
	object-fit: cover;
}
.cart-line-placeholder {
	font-size: 20px;
	color: #b8c4d4;
}
.cart-line-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
	flex: 1;
}
.cart-line-name {
	font-size: 13.5px;
	font-weight: 700;
	line-height: 1.25;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.cart-line-meta {
	display: inline-flex;
	align-items: baseline;
	gap: 6px;
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	line-height: 1.3;
}
.cart-line-unit-tag {
	color: #94a3b8;
}
.cart-line-subtotal {
	font-size: 13.5px;
	font-weight: 700;
	line-height: 1.3;
	color: var(--primary, #0070cc);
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
	font-size: 10.5px;
	font-weight: 600;
}
.cart-note-preview {
	margin: 0;
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	overflow-wrap: anywhere;
}
.cart-note-input {
	min-height: 36px;
	font-size: 13px;
}
.cart-stepper {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.cart-step-btn {
	width: 32px;
	height: 32px;
	border-radius: 999px;
	border: 1px solid #e8eef6;
	background: #f4f7fb;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	transition: background-color 120ms ease-out, border-color 120ms ease-out, color 120ms ease-out, transform 100ms ease-out;
}
.cart-step-btn .ms {
	font-size: 16px;
}
.cart-step-btn:active:not(:disabled) {
	background: #eaf3fd;
	border-color: #bfdaf5;
	color: var(--primary, #0070cc);
	transform: scale(0.94);
}
.cart-step-btn:disabled {
	opacity: 0.4;
	cursor: not-allowed;
}
.cart-step-qty {
	min-width: 18px;
	text-align: center;
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.cart-footer {
	padding: 10px 12px 12px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	display: flex;
	flex-direction: column;
	gap: 8px;
	flex-shrink: 0;
}
.cart-totals {
	display: flex;
	flex-direction: column;
	gap: 4px;
	font-size: 12px;
}
.cart-preview-loading {
	font-size: 11px;
	color: var(--v2-muted, #64748b);
}
.cart-total-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	color: #64748b;
}
.cart-total-val {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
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
	padding: 10px 14px;
	border-radius: 12px;
	background: var(--v2-primary-tint, #eef6ff);
	border: 1px solid #d7e8fb;
}
.cart-grand-total > span {
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
}
.cart-grand-total > strong {
	font-size: 20px;
	font-weight: 700;
	letter-spacing: -0.02em;
	color: var(--primary, #0070cc);
	white-space: nowrap;
}
.cart-footer-actions {
	display: flex;
	align-items: stretch;
	gap: 8px;
}
.cart-draft-btn {
	flex: 0 0 auto;
	min-height: 46px;
	padding: 0 14px;
	border-radius: 12px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 5px;
	font-size: 13.5px;
	font-weight: 600;
	white-space: nowrap;
}
.cart-draft-btn .ms {
	font-size: 18px;
}
.cart-draft-badge {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 18px;
	height: 18px;
	padding: 0 5px;
	border-radius: 999px;
	background: var(--primary, #0070cc);
	color: #ffffff;
	font-size: 11px;
	font-weight: 700;
}
.cart-draft-banner {
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 6px 10px;
	border-radius: 8px;
	background: #eff6ff;
	border: 1px solid #bfdbfe;
	color: #1e40af;
	font-size: 12.5px;
	font-weight: 600;
}
.cart-draft-banner-text {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.cart-table-label-row {
	margin-top: 2px;
}
.cart-table-input {
	min-height: 34px;
	font-size: 13px;
}
.cart-pay-btn {
	flex: 1 1 0;
	width: 100%;
	min-height: 46px;
	border-radius: 12px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 7px;
	font-size: 14px;
	font-weight: 600;
	background: var(--primary, #0070cc);
	transition: background-color 120ms ease-out, transform 100ms ease-out;
}
.cart-pay-btn:active:not(:disabled) {
	transform: scale(0.99);
}
.cart-pay-btn:disabled {
	background: #cfd8e3;
	color: #8494a7;
	box-shadow: none;
	opacity: 1;
}
.cart-pay-btn .ms {
	font-size: 18px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}

@media (hover: hover) and (pointer: fine) {
	.cart-tool-btn:hover {
		border-color: #bfdaf5;
		background: var(--v2-primary-tint, #eef6ff);
		color: var(--primary, #0070cc);
	}
	.cart-clear-icon-btn:hover {
		border-color: #fecaca;
		background: #fef2f2;
	}
	.cart-applied-remove:hover {
		background: rgba(21, 128, 61, 0.12);
	}
	.cart-step-btn:hover:not(:disabled) {
		background: #eaf3fd;
		border-color: #bfdaf5;
		color: var(--primary, #0070cc);
	}
	.cart-pay-btn:hover:not(:disabled) {
		background: var(--primary-dark, #005ba6);
	}
}

@media (pointer: coarse) {
	.cart-table-input,
	.cart-disc-input,
	.cart-note-input {
		font-size: 16px;
	}
}
@media (max-height: 620px) {
	.cashier-cart-panel {
		overflow-y: auto;
		overscroll-behavior: contain;
		-webkit-overflow-scrolling: touch;
	}
	.cart-items-wrap {
		flex: 1 0 auto;
		min-height: 120px;
		overflow-y: visible;
	}
}
@media (max-width: 1023px) {
	.cashier-cart-panel {
		display: none;
		position: fixed;
		left: 0;
		right: 0;
		bottom: 0;
		width: 100%;
		max-height: 78dvh;
		border-left: 0;
		border-radius: 20px 20px 0 0;
		box-shadow: 0 -20px 50px rgba(15, 23, 42, 0.22);
		z-index: 200;
		padding-bottom: env(safe-area-inset-bottom, 0px);
	}
	.cashier-cart-panel.is-mobile-open {
		display: flex;
	}
	.cashier-cart-panel.is-sheet-expanded {
		height: 100dvh !important;
		max-height: 100dvh !important;
		border-radius: 0 !important;
		padding-top: env(safe-area-inset-top, 0px);
	}
	.cashier-cart-panel.is-sheet-dragging {
		transition: none !important;
	}
	.cart-sheet-grab {
		position: relative;
		display: flex;
		align-items: center;
		justify-content: center;
		width: 100%;
		height: 32px;
		padding: 10px 0 6px;
		border: 0;
		background: transparent;
		cursor: grab;
		touch-action: none;
		flex-shrink: 0;
	}
	.cart-sheet-grab::before {
		content: "";
		position: absolute;
		inset: -6px 0;
	}
	.cart-sheet-grab:active {
		cursor: grabbing;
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
		touch-action: none;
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
	.cart-tool-btn,
	.cart-clear-icon-btn,
	.cart-disc-input,
	.cart-disc-btn,
	.cart-type-btn,
	.cart-note-input,
	.cart-pending-btn {
		min-height: 44px;
	}
	.cart-step-btn {
		width: 44px;
		height: 44px;
	}
	.cart-applied-remove {
		width: 36px;
		height: 36px;
	}
	.cart-sheet-close,
	.cart-clear-icon-btn,
	.cart-type-btn {
		width: 44px;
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

@media (min-width: 680px) and (max-width: 1023px) and (max-height: 500px) {
	.cashier-cart-panel {
		display: flex;
		position: static;
		width: 270px;
		flex-shrink: 0;
		max-height: none;
		border-left: 1px solid var(--v2-border, #e8eef6);
		border-radius: 0;
		box-shadow: none;
		padding-bottom: 0;
		z-index: auto;
	}
	.cart-sheet-grab,
	.cart-sheet-head {
		display: none;
	}
}
</style>
