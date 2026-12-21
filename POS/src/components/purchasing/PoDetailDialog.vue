<template>
	<CashierDialog
		size="large"
		data-po-detail-dialog
		:title="t('purchasing.poDetailTitle', { no: target.po_no || target.name })"
		@close="emit('close')"
	>
		<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
		<NoticeBanner
			v-else-if="error"
			type="error"
			:inline="true"
			:dismissible="false"
			:message="error"
		/>
		<div v-else-if="po" class="detail-stack">
			<dl class="detail-meta-grid">
				<div>
					<dt>{{ t("purchasing.colSupplier") }}</dt>
					<dd class="supplier-meta">
						<span>{{ po.supplier_name || po.supplier }}</span>
						<StatusBadge
							v-if="Number(po.is_hq_order)"
							:label="t('purchasing.hqBadge')"
							tone="primary"
						/>
					</dd>
				</div>
				<div>
					<dt>{{ t("common.status") }}</dt>
					<dd>
						<StatusBadge :label="poStatusMeta(po.status).label" :tone="poStatusMeta(po.status).tone" />
					</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colReceiptStatus") }}</dt>
					<dd>
						<StatusBadge
							:label="receiptStatusMeta(po.receipt_status).label"
							:tone="receiptStatusMeta(po.receipt_status).tone"
						/>
					</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colPaymentStatus") }}</dt>
					<dd>
						<StatusBadge
							:label="paymentStatusMeta(po.payment_status).label"
							:tone="paymentStatusMeta(po.payment_status).tone"
						/>
					</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colOrderDate") }}</dt>
					<dd class="tabular-nums">{{ formatPurchasingDate(po.order_date) }}</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colExpectedDate") }}</dt>
					<dd class="tabular-nums">{{ po.expected_date ? formatPurchasingDate(po.expected_date) : "-" }}</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colGrandTotal") }}</dt>
					<dd class="tabular-nums cell-primary">{{ formatRupiah(po.grand_total) }}</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colPaidAmount") }}</dt>
					<dd class="tabular-nums">{{ formatRupiah(po.paid_amount) }}</dd>
				</div>
				<div>
					<dt>{{ t("purchasing.colOutstanding") }}</dt>
					<dd class="tabular-nums cell-primary">{{ formatRupiah(po.outstanding_amount) }}</dd>
				</div>
				<div v-if="po.notes" class="span-full">
					<dt>{{ t("purchasing.colNotes") }}</dt>
					<dd>{{ po.notes }}</dd>
				</div>
			</dl>

			<div
				v-if="Number(po.is_hq_order) === 1 || po.hq_sales_order"
				class="hq-panel"
				data-hq-panel
			>
				<div class="hq-panel-head">
					<h3 class="section-heading">{{ t("purchasing.hqPanelTitle") }}</h3>
					<StatusBadge
						:label="hqSyncStatusMeta(po.hq_sync_status).label"
						:tone="hqSyncStatusMeta(po.hq_sync_status).tone"
					/>
				</div>

				<NoticeBanner
					v-if="hqErrorBanner"
					type="error"
					:inline="true"
					:dismissible="false"
					data-hq-sync-error
					:message="hqErrorBanner"
				/>

				<dl class="hq-meta-grid">
					<div>
						<dt>{{ t("purchasing.hqSalesOrderLabel") }}</dt>
						<dd class="tabular-nums">{{ po.hq_sales_order || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.hqSoStatusLabel") }}</dt>
						<dd>{{ po.hq_so_status || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.hqDeliveryStatusLabel") }}</dt>
						<dd>{{ po.hq_delivery_status || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.hqInvoiceStatusLabel") }}</dt>
						<dd>{{ po.hq_invoice_status || "-" }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.hqLastSyncedLabel") }}</dt>
						<dd class="tabular-nums">{{ formatDateTime(po.hq_last_synced_at) || "-" }}</dd>
					</div>
				</dl>

				<div class="hq-actions">
					<button
						v-if="canSyncPoToHq(po)"
						type="button"
						class="btn btn-primary action-btn"
						data-detail-sync-hq
						:disabled="hqBusy"
						@click="emit('sync-hq', po)"
					>
						<span class="ms" aria-hidden="true">send</span>
						<span>
							{{
								hqBusy
									? t("purchasing.hqBusy")
									: isHqRetry(po)
										? t("purchasing.resendToHq")
										: t("purchasing.sendToHq")
							}}
						</span>
					</button>
					<button
						v-if="po.hq_sales_order"
						type="button"
						class="btn btn-secondary action-btn"
						data-detail-pull-hq
						:disabled="hqBusy"
						@click="emit('pull-hq', po)"
					>
						<span class="ms" aria-hidden="true">sync</span>
						<span>{{ hqBusy ? t("purchasing.hqBusy") : t("purchasing.pullHqStatus") }}</span>
					</button>
				</div>
			</div>

			<div class="section-box">
				<h3 class="section-heading">{{ t("purchasing.detailItemsHeading") }}</h3>
				<DataTable :rows="itemRows" :columns="itemColumns" row-key="name">
					<template #cell-item_name_snapshot="{ row }">
						<strong class="cell-primary">{{ row.item_name_snapshot }}</strong>
					</template>
					<template #cell-hq_item_code="{ row }">
						<span class="tabular-nums">{{ row.hq_item_code || "-" }}</span>
					</template>
					<template #cell-qty="{ row }">
						<span class="tabular-nums">{{ formatQuantity(row.qty) }}</span>
					</template>
					<template #cell-received_qty="{ row }">
						<span class="tabular-nums">{{ formatQuantity(row.received_qty) }}</span>
					</template>
					<template #cell-remaining="{ row }">
						<span class="tabular-nums">{{ formatQuantity(row.remaining) }}</span>
					</template>
					<template #cell-unit_cost="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.unit_cost) }}</span>
					</template>
					<template #cell-line_total="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.line_total) }}</span>
					</template>
				</DataTable>
			</div>

			<div class="section-box">
				<h3 class="section-heading">{{ t("purchasing.detailReceiptsHeading") }}</h3>
				<DataTable
					:rows="po.receipts || []"
					:columns="receiptColumns"
					row-key="name"
					:empty-text="t('purchasing.noReceiptsYet')"
				>
					<template #cell-receipt_no="{ row }">
						<span class="tabular-nums cell-primary">{{ row.receipt_no }}</span>
					</template>
					<template #cell-receipt_date="{ row }">
						<span class="tabular-nums">{{ formatPurchasingDate(row.receipt_date) }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="receiptDocStatusMeta(row.status).label"
							:tone="receiptDocStatusMeta(row.status).tone"
						/>
					</template>
					<template #cell-payment_status="{ row }">
						<StatusBadge
							:label="paymentStatusMeta(row.payment_status).label"
							:tone="paymentStatusMeta(row.payment_status).tone"
						/>
					</template>
					<template #cell-grand_total="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.grand_total) }}</span>
					</template>
				</DataTable>
			</div>

			<div class="section-box">
				<h3 class="section-heading">{{ t("purchasing.detailPaymentsHeading") }}</h3>
				<DataTable
					:rows="po.payments || []"
					:columns="paymentColumns"
					row-key="name"
					:empty-text="t('purchasing.noPaymentsYet')"
				>
					<template #cell-payment_no="{ row }">
						<span class="tabular-nums cell-primary">{{ row.payment_no }}</span>
					</template>
					<template #cell-payment_date="{ row }">
						<span class="tabular-nums">{{ formatPurchasingDate(row.payment_date) }}</span>
					</template>
					<template #cell-reference_no="{ row }">
						<span class="tabular-nums">{{ row.reference_no || "-" }}</span>
					</template>
					<template #cell-amount="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.amount) }}</span>
					</template>
				</DataTable>
			</div>
		</div>

		<template #footer>
			<button type="button" class="btn btn-secondary action-btn" @click="emit('close')">
				{{ t("common.close") }}
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, roundQty, toFiniteNumber } from "@/utils/inventoryHelpers"
import {
	canSyncPoToHq,
	formatPurchasingDate,
	hqSyncStatusMeta,
	isHqRetry,
	paymentStatusMeta,
	poStatusMeta,
	receiptDocStatusMeta,
	receiptStatusMeta,
} from "@/utils/purchasingHelpers"

const props = defineProps({
	target: { type: Object, required: true },
	po: { type: Object, default: null },
	loading: { type: Boolean, default: false },
	error: { type: String, default: "" },
	hqBusy: { type: Boolean, default: false },
	hqActionError: { type: String, default: "" },
})

const emit = defineEmits(["close", "sync-hq", "pull-hq"])

const hqErrorBanner = computed(() => props.hqActionError || props.po?.hq_sync_error || "")

const itemRows = computed(() =>
	(props.po?.items || []).map((line) => ({
		...line,
		remaining: Math.max(0, roundQty(toFiniteNumber(line.qty) - toFiniteNumber(line.received_qty))),
	})),
)

const itemColumns = computed(() => [
	{ key: "item_name_snapshot", label: t("purchasing.colProduct") },
	{ key: "hq_item_code", label: t("purchasing.colHqItemCode") },
	{ key: "qty", label: t("purchasing.colQtyOrdered"), class: "text-right" },
	{ key: "received_qty", label: t("purchasing.colQtyReceived"), class: "text-right" },
	{ key: "remaining", label: t("purchasing.colQtyRemaining"), class: "text-right" },
	{ key: "unit_cost", label: t("purchasing.colUnitCost"), class: "text-right" },
	{ key: "line_total", label: t("purchasing.colLineTotal"), class: "text-right" },
])

const receiptColumns = computed(() => [
	{ key: "receipt_no", label: t("purchasing.colReceiptNo") },
	{ key: "receipt_date", label: t("purchasing.colReceiptDate") },
	{ key: "status", label: t("common.status") },
	{ key: "payment_status", label: t("purchasing.colPaymentStatus") },
	{ key: "grand_total", label: t("purchasing.colGrandTotal"), class: "text-right" },
])

const paymentColumns = computed(() => [
	{ key: "payment_no", label: t("purchasing.colPaymentNo") },
	{ key: "payment_date", label: t("purchasing.colPaymentDate") },
	{ key: "payment_method_name", label: t("purchasing.colPaymentMethod") },
	{ key: "reference_no", label: t("purchasing.colReferenceNo") },
	{ key: "amount", label: t("purchasing.colAmount"), class: "text-right" },
])
</script>

<style scoped>
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.detail-meta-grid,
.hq-meta-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	margin: 0;
	padding: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
}
.detail-meta-grid dt,
.hq-meta-grid dt {
	font-size: 11.5px;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.03em;
	color: var(--v2-muted, #64748b);
	margin-bottom: 4px;
}
.detail-meta-grid dd,
.hq-meta-grid dd {
	margin: 0;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.supplier-meta {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.span-full {
	grid-column: 1 / -1;
}
.hq-panel {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding: 14px;
	border: 1px solid #bfdaf5;
	border-radius: 12px;
	background: #f5f9ff;
}
.hq-panel-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.hq-meta-grid {
	background: var(--v2-surface, #ffffff);
}
.hq-actions {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.section-box {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
}
.section-heading {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.02em;
	color: var(--v2-muted, #64748b);
	text-transform: uppercase;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.action-btn {
	min-height: 40px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.detail-meta-grid,
	.hq-meta-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn {
		min-height: 44px;
	}
}
</style>
