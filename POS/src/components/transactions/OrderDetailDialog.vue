<template>
	<CashierDialog
		size="large"
		data-order-detail-dialog
		:busy="busy || Boolean(printingKind)"
		:title="t('transactions.detailTitle', { no: titleNo })"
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
		<div v-else-if="detail" class="detail-stack">
			<NoticeBanner
				v-if="printError"
				type="error"
				:inline="true"
				:message="printError"
				@close="printError = ''"
			/>

			<div class="detail-badges">
				<StatusBadge
					:label="orderStatusMeta(detail.status).label"
					:tone="orderStatusMeta(detail.status).tone"
				/>
				<StatusBadge
					v-if="Number(detail.is_training_order) === 1"
					:label="t('transactions.trainingBadge')"
					tone="warning"
				/>
			</div>

			<dl class="meta-grid">
				<div>
					<dt>{{ t("transactions.colDateTime") }}</dt>
					<dd class="tabular-nums">{{ formatDateTime(detail.order_datetime) || "-" }}</dd>
				</div>
				<div>
					<dt>{{ t("transactions.metaCashier") }}</dt>
					<dd>{{ detail.cashier_name || detail.cashier || "-" }}</dd>
				</div>
				<div>
					<dt>{{ t("transactions.colPayment") }}</dt>
					<dd>{{ detail.payment_method_name || detail.payment_category || "-" }}</dd>
				</div>
				<div v-if="Number(detail.queue_number) > 0">
					<dt>{{ t("transactions.metaQueue") }}</dt>
					<dd class="tabular-nums">#{{ detail.queue_number }}</dd>
				</div>
				<div v-if="detail.shift">
					<dt>{{ t("transactions.metaShift") }}</dt>
					<dd class="tabular-nums">{{ detail.shift }}</dd>
				</div>
				<div v-if="detail.customer_name">
					<dt>{{ t("transactions.metaCustomer") }}</dt>
					<dd>{{ detail.customer_name }}</dd>
				</div>
				<div v-if="detail.buyer_name">
					<dt>{{ t("transactions.metaBuyer") }}</dt>
					<dd>{{ detail.buyer_name }}</dd>
				</div>
				<div v-if="Number(detail.is_return) === 1 && (detail.return_against_order_no || detail.return_against)">
					<dt>{{ t("transactions.metaReturnAgainst") }}</dt>
					<dd class="tabular-nums">{{ detail.return_against_order_no || detail.return_against }}</dd>
				</div>
				<div v-if="detail.status === 'Voided'">
					<dt>{{ t("transactions.metaVoidedBy") }}</dt>
					<dd>{{ detail.voided_by_name || detail.voided_by || "-" }}</dd>
				</div>
				<div v-if="detail.status === 'Voided' && detail.void_reason" class="meta-wide">
					<dt>{{ t("transactions.metaVoidReason") }}</dt>
					<dd>{{ detail.void_reason }}</dd>
				</div>
				<div v-if="Number(detail.is_return) === 1 && detail.return_reason" class="meta-wide">
					<dt>{{ t("transactions.metaReturnReason") }}</dt>
					<dd>{{ detail.return_reason }}</dd>
				</div>
				<div v-if="Number(detail.is_return) === 1">
					<dt>{{ t("transactions.metaRestoreStock") }}</dt>
					<dd>
						{{
							Number(detail.restore_stock_on_return) === 1
								? t("transactions.restoreStockYes")
								: t("transactions.restoreStockNo")
						}}
					</dd>
				</div>
				<div v-if="detail.order_note" class="meta-wide">
					<dt>{{ t("transactions.orderNoteLabel") }}</dt>
					<dd>{{ detail.order_note }}</dd>
				</div>
			</dl>

			<div class="detail-section">
				<h3 class="section-heading">{{ t("transactions.itemsHeading") }}</h3>
				<div class="table-wrap">
					<table class="data-table detail-table">
						<thead>
							<tr>
								<th>{{ t("transactions.colItem") }}</th>
								<th class="text-right">{{ t("transactions.colQty") }}</th>
								<th class="text-right">{{ t("transactions.colUnitPrice") }}</th>
								<th class="text-right">{{ t("transactions.colLineTotal") }}</th>
								<th v-if="showItemHpp" class="text-right">{{ t("transactions.colHpp") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="item in detail.items || []" :key="item.name || item.item_name_snapshot">
								<td>
									<div class="item-name">{{ item.item_name_snapshot || item.product || item.package || "-" }}</div>
									<ul v-if="selectionsFor(item).length" class="selection-list">
										<li v-for="(sel, idx) in selectionsFor(item)" :key="idx">
											+ {{ sel.product_name || sel.product }}
											<span v-if="Number(sel.extra_price) > 0" class="tabular-nums">
												(+{{ formatRupiah(sel.extra_price) }})
											</span>
										</li>
									</ul>
									<p v-if="item.item_note" class="item-note">{{ item.item_note }}</p>
									<span v-if="Number(item.returned_qty) > 0" class="badge badge-warning returned-chip">
										{{ t("transactions.returnedQtyBadge", { qty: formatQuantity(item.returned_qty) }) }}
									</span>
								</td>
								<td class="text-right tabular-nums">{{ formatQuantity(item.qty) }}</td>
								<td class="text-right tabular-nums">{{ formatRupiah(item.unit_price) }}</td>
								<td class="text-right tabular-nums">{{ formatRupiah(item.line_total) }}</td>
								<td v-if="showItemHpp" class="text-right tabular-nums">
									{{ hasNumber(item.total_hpp) ? formatRupiah(item.total_hpp) : "-" }}
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>

			<div class="totals-card">
				<div class="totals-row">
					<span>{{ t("transactions.subtotal") }}</span>
					<span class="tabular-nums">{{ formatRupiah(detail.subtotal) }}</span>
				</div>
				<div v-if="Number(detail.discount_amount) !== 0" class="totals-row">
					<span>
						{{ t("transactions.discount") }}
						<template v-if="detail.discount_label">({{ detail.discount_label }})</template>
					</span>
					<span class="tabular-nums">{{ formatDiscountDisplay(detail) }}</span>
				</div>
				<div v-if="Number(detail.service_charge_amount) !== 0" class="totals-row">
					<span>{{ t("transactions.serviceCharge") }}</span>
					<span class="tabular-nums">{{ formatRupiah(detail.service_charge_amount) }}</span>
				</div>
				<div v-if="Number(detail.tax_amount) !== 0" class="totals-row">
					<span>{{ t("transactions.tax") }}</span>
					<span class="tabular-nums">{{ formatRupiah(detail.tax_amount) }}</span>
				</div>
				<div v-if="Number(detail.rounding_adjustment) !== 0" class="totals-row">
					<span>{{ t("transactions.rounding") }}</span>
					<span class="tabular-nums">{{ formatSignedRupiah(detail.rounding_adjustment) }}</span>
				</div>
				<div class="totals-row totals-grand">
					<span>{{ t("transactions.grandTotal") }}</span>
					<span class="tabular-nums">{{ formatRupiah(detail.grand_total) }}</span>
				</div>
				<template v-if="!Number(detail.is_return) && detail.payment_category === 'Tunai'">
					<div class="totals-row">
						<span>{{ t("transactions.tendered") }}</span>
						<span class="tabular-nums">{{ formatRupiah(detail.tender_amount) }}</span>
					</div>
					<div class="totals-row">
						<span>{{ t("transactions.change") }}</span>
						<span class="tabular-nums">{{ formatRupiah(detail.change_amount) }}</span>
					</div>
				</template>
			</div>

			<div v-if="showOrderHpp" class="totals-card hpp-card" data-detail-hpp>
				<h3 class="section-heading">{{ t("transactions.hppHeading") }}</h3>
				<div class="totals-row">
					<span>{{ t("transactions.colHpp") }}</span>
					<span class="tabular-nums">{{ formatRupiah(detail.total_hpp) }}</span>
				</div>
				<div class="totals-row totals-grand">
					<span>{{ t("transactions.colGrossProfit") }}</span>
					<span class="tabular-nums">{{ formatRupiah(detail.gross_profit) }}</span>
				</div>
			</div>

			<div v-if="detail.returns?.length" class="detail-section" data-detail-returns>
				<h3 class="section-heading">{{ t("transactions.returnsHeading") }}</h3>
				<div class="table-wrap">
					<table class="data-table detail-table">
						<thead>
							<tr>
								<th>{{ t("transactions.colOrderNo") }}</th>
								<th>{{ t("transactions.colDateTime") }}</th>
								<th>{{ t("transactions.colPayment") }}</th>
								<th>{{ t("transactions.metaReturnReason") }}</th>
								<th class="text-right">{{ t("transactions.colTotal") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="ret in detail.returns" :key="ret.name">
								<td class="tabular-nums"><strong>{{ ret.order_no || ret.name }}</strong></td>
								<td class="tabular-nums">{{ formatDateTime(ret.order_datetime) || "-" }}</td>
								<td>{{ ret.payment_method_name || ret.payment_category || "-" }}</td>
								<td>{{ ret.return_reason || "-" }}</td>
								<td class="text-right tabular-nums">{{ formatRupiah(ret.grand_total) }}</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>
		</div>

		<template #footer>
			<div class="footer-group">
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="Boolean(printingKind)"
					@click="handleClose"
				>
					{{ t("common.close") }}
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-detail-print-receipt
					:disabled="!detail || Boolean(printingKind)"
					@click="handlePrint('receipt')"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>
						{{ printingKind === "receipt" ? t("transactions.printing") : t("transactions.printReceipt") }}
					</span>
				</button>
				<button
					v-if="detail && Number(detail.is_return) !== 1"
					type="button"
					class="btn btn-secondary action-btn"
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
					v-if="detail?.can_void"
					type="button"
					class="btn btn-outline action-btn danger-outline"
					data-detail-void
					:disabled="busy || Boolean(printingKind)"
					@click="emit('request-void', detail)"
				>
					<span class="ms" aria-hidden="true">cancel</span>
					<span>{{ t("transactions.actionVoid") }}</span>
				</button>
				<button
					v-if="detail?.can_return"
					type="button"
					class="btn btn-primary action-btn"
					data-detail-return
					:disabled="busy || Boolean(printingKind)"
					@click="emit('request-return', detail)"
				>
					<span class="ms" aria-hidden="true">assignment_return</span>
					<span>{{ t("transactions.actionReturn") }}</span>
				</button>
			</div>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, watch } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, formatSignedRupiah } from "@/utils/inventoryHelpers"
import { printCustomerReceipt, printKitchenSlip } from "@/utils/print/printService"
import { orderStatusMeta, parsePackageSelections } from "@/utils/transactionHelpers"

const props = defineProps({
	orderNo: { type: String, default: "" },
	detail: { type: Object, default: null },
	loading: { type: Boolean, default: false },
	error: { type: String, default: "" },
	outlet: { type: Object, default: null },
	canViewHpp: { type: Boolean, default: false },
	busy: { type: Boolean, default: false },
})

const emit = defineEmits(["close", "request-void", "request-return"])

const printingKind = ref("")
const printError = ref("")
let printSeq = 0
let unmounted = false

const titleNo = computed(() => props.detail?.order_no || props.detail?.name || props.orderNo || "-")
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
	return parsePackageSelections(item).filter((sel) => sel?.product_name || sel?.product)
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
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.detail-badges {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.meta-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	padding: 14px;
	background: var(--v2-bg, #f8fafc);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	margin: 0;
}
.meta-grid dt {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	margin-bottom: 2px;
}
.meta-grid dd {
	margin: 0;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	word-break: break-word;
}
.meta-wide {
	grid-column: 1 / -1;
}
.section-heading {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	margin: 0 0 8px;
}
.table-wrap {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	overflow-x: auto;
}
.detail-table {
	width: 100%;
	border-collapse: collapse;
}
.item-name {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.selection-list {
	list-style: none;
	margin: 4px 0 0;
	padding-left: 10px;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.item-note {
	margin: 4px 0 0;
	font-size: 12.5px;
	font-style: italic;
	color: var(--v2-muted, #64748b);
}
.returned-chip {
	margin-top: 6px;
}
.totals-card {
	display: flex;
	flex-direction: column;
	gap: 8px;
	padding: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
}
.hpp-card {
	background: var(--v2-bg, #f8fafc);
}
.totals-row {
	display: flex;
	justify-content: space-between;
	align-items: center;
	gap: 12px;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.totals-grand {
	padding-top: 8px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	font-size: 15px;
	font-weight: 700;
}
.loading-box {
	padding: 28px;
	text-align: center;
	color: var(--v2-muted, #64748b);
}
.footer-group {
	display: flex;
	align-items: center;
	justify-content: flex-end;
	gap: 8px;
	flex-wrap: wrap;
	width: 100%;
}
.action-btn {
	min-height: 40px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.meta-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.action-btn {
		min-height: 44px;
	}
}
</style>
