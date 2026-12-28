<template>
	<SlideOverDrawer
		data-order-detail-drawer
		size="medium"
		:title="t('transactions.detailHeading')"
		:busy="busy || Boolean(printingKind)"
		@close="handleClose"
	>
		<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
		<NoticeBanner
			v-else-if="error"
			type="error"
			:inline="true"
			:dismissible="false"
			:message="error"
		/>
		<template v-else-if="detail">
			<NoticeBanner
				v-if="printError"
				type="error"
				:inline="true"
				:message="printError"
				@close="printError = ''"
			/>

			<div class="info-card">
							<div class="info-row">
								<span class="info-label">{{ t("common.status") }}</span>
								<span class="info-val info-status" :class="`tone-${statusInfo.tone}`">
									{{ statusInfo.label }}
								</span>
							</div>
							<div class="info-row">
								<span class="info-label">{{ t("transactions.metaReceiptNo") }}</span>
								<span class="info-val tabular-nums">{{ titleNo }}</span>
							</div>
							<div v-if="Number(detail.queue_number) > 0" class="info-row">
								<span class="info-label">{{ t("transactions.metaQueue") }}</span>
								<span class="info-val tabular-nums">
									{{ String(detail.queue_number).padStart(3, "0") }}
								</span>
							</div>
							<div class="info-row">
								<span class="info-label">{{ t("transactions.colDateTime") }}</span>
								<span class="info-val tabular-nums">{{ formatDateTime(detail.order_datetime) || "-" }}</span>
							</div>
							<div v-if="detail.status !== 'Draft' || detail.payment_method_name" class="info-row">
								<span class="info-label">{{ t("transactions.colPayment") }}</span>
								<span class="info-val">{{ detail.payment_method_name || detail.payment_category || "-" }}</span>
							</div>
							<div v-if="detail.table_label" class="info-row">
								<span class="info-label">{{ t("transactions.metaTableLabel") }}</span>
								<span class="info-val">{{ detail.table_label }}</span>
							</div>
							<div class="info-row">
								<span class="info-label">{{ t("transactions.metaCustomer") }}</span>
								<span class="info-val">{{ customerLabel }}</span>
							</div>
							<div v-if="detail.cashier_name || detail.cashier" class="info-row">
								<span class="info-label">{{ t("transactions.metaCashier") }}</span>
								<span class="info-val">{{ detail.cashier_name || detail.cashier }}</span>
							</div>
							<div v-if="shiftDisplayLabel" class="info-row">
								<span class="info-label">{{ t("transactions.metaShift") }}</span>
								<span class="info-val">{{ shiftDisplayLabel }}</span>
							</div>
							<div v-if="Number(detail.is_training_order) === 1" class="info-row">
								<span class="info-label">Mode</span>
								<span class="info-val tone-warning">{{ t("transactions.trainingBadge") }}</span>
							</div>
							<div v-if="detail.refund_code_used" class="info-row" data-detail-refund-code>
								<span class="info-label">{{ t("transactions.metaRefundCode") }}</span>
								<span class="info-val tabular-nums code-inline">{{ detail.refund_code_used }}</span>
							</div>
							<div v-if="detail.status === 'Voided' && detail.void_reason" class="info-row">
								<span class="info-label">{{ t("transactions.metaVoidReason") }}</span>
								<span class="info-val">{{ detail.void_reason }}</span>
							</div>
							<div v-if="Number(detail.is_return) === 1 && detail.return_reason" class="info-row">
								<span class="info-label">{{ t("transactions.metaReturnReason") }}</span>
								<span class="info-val">{{ detail.return_reason }}</span>
							</div>
							<div v-if="Number(detail.is_return) === 1 && (detail.return_against_order_no || detail.return_against)" class="info-row">
								<span class="info-label">{{ t("transactions.metaReturnAgainst") }}</span>
								<span class="info-val tabular-nums">{{ detail.return_against_order_no || detail.return_against }}</span>
							</div>
							<div v-if="detail.order_note" class="info-row">
								<span class="info-label">{{ t("transactions.orderNoteLabel") }}</span>
								<span class="info-val">{{ detail.order_note }}</span>
							</div>
						</div>

						<div class="items-section">
							<h3 class="section-label">{{ t("transactions.itemsHeading") }}</h3>
							<ul class="item-card-list">
								<li
									v-for="item in detail.items || []"
									:key="item.name || item.item_name_snapshot"
									class="item-card"
								>
									<div class="item-card-left">
										<div class="item-name">
											{{ item.item_name_snapshot || item.product || item.package || "-" }}
										</div>
										<div class="item-calc tabular-nums">
											{{ formatQuantity(item.qty) }} × {{ formatRupiah(item.unit_price) }}
										</div>
										<ul v-if="selectionsFor(item).length" class="selection-list">
											<li v-for="(sel, idx) in selectionsFor(item)" :key="idx">
												+ {{ sel.count > 1 ? `${sel.count}× ` : "" }}{{ sel.label }}
												<span v-if="sel.extraTotal > 0" class="tabular-nums">
													(+{{ formatRupiah(sel.extraTotal) }})
												</span>
											</li>
										</ul>
										<p v-if="item.item_note" class="item-note">{{ item.item_note }}</p>
										<span v-if="Number(item.returned_qty) > 0" class="returned-chip">
											{{ t("transactions.returnedQtyBadge", { qty: formatQuantity(item.returned_qty) }) }}
										</span>
									</div>
									<div class="item-card-right">
										<strong class="item-total tabular-nums">{{ formatRupiah(item.line_total) }}</strong>
										<small v-if="showItemHpp && hasNumber(item.total_hpp)" class="item-hpp tabular-nums">
											HPP {{ formatRupiah(item.total_hpp) }}
										</small>
									</div>
								</li>
							</ul>
						</div>

						<div class="totals-block">
							<div class="tot-row">
								<span class="tot-label">{{ t("transactions.subtotal") }}</span>
								<span class="tot-val tabular-nums">{{ formatRupiah(detail.subtotal) }}</span>
							</div>
							<div v-if="Number(detail.discount_amount) !== 0" class="tot-row">
								<span class="tot-label">{{ discountRowLabel }}</span>
								<span class="tot-val tabular-nums">{{ formatDiscountDisplay(detail) }}</span>
							</div>
							<div v-if="Number(detail.service_charge_amount) !== 0" class="tot-row">
								<span class="tot-label">{{ t("transactions.serviceCharge") }}</span>
								<span class="tot-val tabular-nums">{{ formatRupiah(detail.service_charge_amount) }}</span>
							</div>
							<div v-if="Number(detail.tax_amount) !== 0" class="tot-row">
								<span class="tot-label">{{ t("transactions.tax") }}</span>
								<span class="tot-val tabular-nums">{{ formatRupiah(detail.tax_amount) }}</span>
							</div>
							<div v-if="Number(detail.rounding_adjustment) !== 0" class="tot-row">
								<span class="tot-label">{{ t("transactions.rounding") }}</span>
								<span class="tot-val tabular-nums">{{ formatSignedRupiah(detail.rounding_adjustment) }}</span>
							</div>

							<div class="tot-row tot-grand">
								<span class="tot-grand-label">{{ t("transactions.grandTotal") }}</span>
								<span class="tot-grand-val tabular-nums">{{ formatRupiah(detail.grand_total) }}</span>
							</div>

							<template v-if="detail.status !== 'Draft' && !Number(detail.is_return) && detail.payment_category === 'Tunai'">
								<div class="tot-row">
									<span class="tot-label">{{ t("transactions.tendered") }}</span>
									<span class="tot-val tabular-nums">{{ formatRupiah(detail.tender_amount) }}</span>
								</div>
								<div class="tot-row">
									<span class="tot-label">{{ t("transactions.change") }}</span>
									<span class="tot-val tot-change tabular-nums">{{ formatRupiah(detail.change_amount) }}</span>
								</div>
							</template>
						</div>

						<div v-if="showOrderHpp" class="hpp-summary" data-detail-hpp>
							<div class="tot-row">
								<span class="tot-label">{{ t("transactions.colHpp") }}</span>
								<span class="tot-val tabular-nums">{{ formatRupiah(detail.total_hpp) }}</span>
							</div>
							<div class="tot-row">
								<span class="tot-label">{{ t("transactions.colGrossProfit") }}</span>
								<strong class="tot-val tabular-nums">{{ formatRupiah(detail.gross_profit) }}</strong>
							</div>
						</div>

						<div v-if="detail.returns?.length" class="returns-section" data-detail-returns>
							<h3 class="section-label">{{ t("transactions.returnsHeading") }}</h3>
							<ul class="item-card-list">
								<li v-for="ret in detail.returns" :key="ret.name" class="item-card">
									<div class="item-card-left">
										<strong class="item-name tabular-nums">{{ ret.order_no || ret.name }}</strong>
										<span class="item-calc">{{ ret.return_reason || "-" }}</span>
									</div>
									<strong class="item-total tabular-nums">{{ formatRupiah(ret.grand_total) }}</strong>
								</li>
							</ul>
						</div>
					</template>

		<template v-if="detail" #footer>
			<template v-if="detail.status === 'Draft'">
				<button
					type="button"
					class="btn btn-primary drawer-action-btn"
					data-detail-resume-draft
					:disabled="busy"
					@click="emit('resume-draft', detail)"
				>
					<span class="ms" aria-hidden="true">point_of_sale</span>
					<span>{{ t("transactions.resumeDraftInCashier") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-outline drawer-action-btn danger-outline"
					data-detail-delete-draft
					:disabled="busy"
					@click="emit('delete-draft', detail)"
				>
					<span class="ms" aria-hidden="true">delete</span>
					<span>{{ t("transactions.deleteDraftBtn") }}</span>
				</button>
			</template>
			<template v-else>
				<button
					type="button"
					class="btn btn-primary drawer-action-btn"
					data-detail-print-receipt
					:disabled="Boolean(printingKind)"
					@click="handlePrint('receipt')"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>
						{{ printingKind === "receipt" ? t("transactions.printing") : t("transactions.printReceipt") }}
					</span>
				</button>

				<button
					v-if="Number(detail.is_return) !== 1"
					type="button"
					class="btn btn-secondary drawer-action-btn"
					data-detail-print-kitchen
					:disabled="Boolean(printingKind)"
					@click="handlePrint('kitchen')"
				>
					<span class="ms" aria-hidden="true">receipt_long</span>
					<span>
						{{ printingKind === "kitchen" ? t("transactions.printing") : t("transactions.printKitchen") }}
					</span>
				</button>

				<button
					v-if="detail.can_return"
					type="button"
					class="btn btn-secondary drawer-action-btn"
					data-detail-return
					:disabled="busy || Boolean(printingKind)"
					@click="emit('request-return', detail)"
				>
					<span class="ms" aria-hidden="true">replay</span>
					<span>{{ t("transactions.actionReturn") }}</span>
				</button>

				<button
					v-if="detail.can_void"
					type="button"
					class="btn btn-outline drawer-action-btn danger-outline"
					data-detail-void
					:disabled="busy || Boolean(printingKind)"
					@click="emit('request-void', detail)"
				>
					<span class="ms" aria-hidden="true">cancel</span>
					<span>{{ t("transactions.actionVoid") }}</span>
				</button>
			</template>
		</template>
	</SlideOverDrawer>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, formatSignedRupiah } from "@/utils/inventoryHelpers"
import { printCustomerReceipt, printKitchenSlip } from "@/utils/print/printService"
import { formatCustomerDisplay, orderStatusMeta, parsePackageSelections } from "@/utils/transactionHelpers"

const props = defineProps({
	orderNo: { type: String, default: "" },
	detail: { type: Object, default: null },
	loading: { type: Boolean, default: false },
	error: { type: String, default: "" },
	outlet: { type: Object, default: null },
	canViewHpp: { type: Boolean, default: false },
	busy: { type: Boolean, default: false },
})

const emit = defineEmits(["close", "request-void", "request-return", "resume-draft", "delete-draft"])

const printingKind = ref("")
const printError = ref("")
let printSeq = 0
let unmounted = false

const titleNo = computed(() => props.detail?.order_no || props.detail?.name || props.orderNo || "-")
const statusInfo = computed(() => orderStatusMeta(props.detail?.status))
const customerLabel = computed(() => formatCustomerDisplay(props.detail) || "Walk-in Customer")
const shiftDisplayLabel = computed(() =>
	String(props.detail?.shift_label || props.detail?.shift_slot || "").trim(),
)
const discountRowLabel = computed(() => {
	const base = t("transactions.discount")
	const raw = String(props.detail?.discount_label || "").trim()
	if (!raw || raw.toLowerCase() === base.toLowerCase()) {
		return base
	}
	if (raw.toLowerCase().startsWith(`${base.toLowerCase()} `)) {
		return raw
	}
	return `${base} (${raw})`
})

const showOrderHpp = computed(
	() =>
		props.canViewHpp &&
		hasNumber(props.detail?.total_hpp) &&
		hasNumber(props.detail?.gross_profit),
)
const showItemHpp = computed(
	() =>
		props.canViewHpp &&
		Array.isArray(props.detail?.items) &&
		props.detail.items.some((item) => hasNumber(item?.total_hpp)),
)

function hasNumber(value) {
	return value !== undefined && value !== null && value !== "" && Number.isFinite(Number(value))
}

function formatDiscountDisplay(detail) {
	const amount = Number(detail?.discount_amount || 0)
	if (Number(detail?.is_return) === 1) {
		return formatSignedRupiah(-amount)
	}
	return `-${formatRupiah(Math.abs(amount))}`
}

function selectionsFor(item) {
	const grouped = []
	const byKey = new Map()
	for (const sel of parsePackageSelections(item)) {
		const label = String(sel?.product_name || sel?.product || "").trim()
		if (!label) continue
		const extra = Number(sel?.extra_price || 0)
		const key = `${sel?.product || label}::${extra}`
		const existing = byKey.get(key)
		if (existing) {
			existing.count += 1
			existing.extraTotal += extra
		} else {
			const entry = { label, count: 1, extraTotal: extra }
			byKey.set(key, entry)
			grouped.push(entry)
		}
	}
	return grouped
}

function handleClose() {
	if (!printingKind.value && !props.busy) {
		emit("close")
	}
}

async function handlePrint(kind) {
	if (!props.detail || printingKind.value) {
		return
	}
	const seq = ++printSeq
	printingKind.value = kind
	printError.value = ""
	try {
		if (kind === "kitchen") {
			await printKitchenSlip(props.detail, props.outlet)
		} else {
			await printCustomerReceipt(props.detail, props.outlet)
		}
	} catch (error) {
		if (unmounted || seq !== printSeq) {
			return
		}
		const reason = error?.message || t("common.loadFailed")
		printError.value =
			kind === "kitchen"
				? t("transactions.printKitchenFailed", { reason })
				: t("transactions.printReceiptFailed", { reason })
	} finally {
		if (!unmounted && seq === printSeq) {
			printingKind.value = ""
		}
	}
}

watch(
	() => props.detail?.name,
	() => {
		printSeq += 1
		printingKind.value = ""
		printError.value = ""
	},
)

onBeforeUnmount(() => {
	unmounted = true
	printSeq += 1
})
</script>

<style scoped>
.loading-box {
	padding: 36px 16px;
	text-align: center;
	color: var(--v2-muted, #64748b);
}
.info-card {
	background: #f8fafc;
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.info-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.info-label {
	color: #64748b;
	flex-shrink: 0;
}
.info-val {
	color: #0f172a;
	font-weight: 600;
	text-align: right;
	min-width: 0;
	overflow-wrap: anywhere;
}
.info-status.tone-success {
	color: #16a34a;
}
.info-status.tone-danger {
	color: #dc2626;
}
.info-status.tone-warning {
	color: #d97706;
}
.code-inline {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	letter-spacing: 0.06em;
	color: var(--primary, #0070cc);
}
.items-section,
.returns-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.section-label {
	margin: 0;
	font-size: 13px;
	font-weight: 600;
	color: #64748b;
}
.item-card-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.item-card {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	padding: 12px 14px;
	background: #f8fafc;
	border-radius: 12px;
}
.item-card-left {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
}
.item-name {
	font-size: 14px;
	font-weight: 600;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.item-calc {
	font-size: 12.5px;
	color: #64748b;
}
.selection-list {
	list-style: none;
	margin: 4px 0 0;
	padding: 0;
	font-size: 12px;
	color: #475569;
	overflow-wrap: anywhere;
}
.item-note {
	margin: 3px 0 0;
	font-size: 12px;
	color: #64748b;
	overflow-wrap: anywhere;
}
.returned-chip {
	align-self: flex-start;
	margin-top: 4px;
	padding: 2px 7px;
	border-radius: 999px;
	background: #fef3c7;
	color: #b45309;
	font-size: 11px;
	font-weight: 600;
}
.item-card-right {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
	flex-shrink: 0;
}
.item-total {
	font-size: 14px;
	font-weight: 700;
	color: #0f172a;
	white-space: nowrap;
}
.item-hpp {
	font-size: 11.5px;
	color: #94a3b8;
}
.totals-block {
	display: flex;
	flex-direction: column;
	gap: 8px;
	padding-top: 12px;
	border-top: 1px solid #f1f5f9;
}
.tot-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.tot-label {
	color: #64748b;
}
.tot-val {
	color: #0f172a;
	font-weight: 600;
}
.tot-grand {
	padding: 4px 0;
}
.tot-grand-label {
	font-size: 15px;
	font-weight: 700;
	color: #0f172a;
}
.tot-grand-val {
	font-size: 17px;
	font-weight: 600;
	color: var(--primary, #0070cc);
	white-space: nowrap;
}
.tot-change {
	color: #16a34a;
}
.hpp-summary {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 10px 14px;
	background: #f8fafc;
	border-radius: 12px;
}
.drawer-action-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
	font-size: 14px;
	font-weight: 600;
	border-radius: 10px;
}
.drawer-action-btn .ms {
	font-size: 18px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:active {
	background: #fef2f2;
}
@media (hover: hover) and (pointer: fine) {
	.danger-outline:hover {
		background: #fef2f2;
	}
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
</style>
