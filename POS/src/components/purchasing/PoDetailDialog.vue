<template>
	<FormPageSheet
		max-width="980px"
		data-po-detail-dialog
		:title="t('purchasing.poDetailTitle', { no: target.po_no || target.name })"
		:busy="actionBusy || hqBusy"
		@close="emit('close')"
	>
		<template #actions>
			<template v-if="po && (po.status === 'Draft' || po.status === 'Ordered')">
				<button
					v-if="po.status === 'Draft'"
					type="button"
					class="btn btn-secondary action-btn"
					data-detail-edit-po
					:disabled="actionBusy || hqBusy"
					@click="emit('edit', po)"
				>
					<span class="ms" aria-hidden="true">edit</span>
					<span>{{ t("purchasing.editDraftAction") }}</span>
				</button>
				<button
					v-if="po.status === 'Ordered' && hasRemainingItems"
					type="button"
					class="btn btn-primary action-btn"
					data-detail-confirm-receipt
					:disabled="actionBusy || hqBusy"
					@click="emit('confirm-receipt', po)"
				>
					<span class="ms" aria-hidden="true">task_alt</span>
					<span>{{ t("purchasing.confirmReceiptAction") }}</span>
				</button>
				<button
					v-if="po.status === 'Ordered' && po.receipt_status === 'Sebagian'"
					type="button"
					class="btn btn-outline action-btn"
					data-detail-close-shortage
					:disabled="actionBusy || hqBusy"
					@click="emit('close-shortage', po)"
				>
					<span class="ms" aria-hidden="true">fact_check</span>
					<span>{{ t("purchasing.closeShortageAction") }}</span>
				</button>
				<button
					v-if="canRevisePo(po)"
					type="button"
					class="btn btn-secondary action-btn"
					data-detail-revise-po
					:disabled="actionBusy || hqBusy"
					@click="emit('revise', po)"
				>
					<span class="ms" aria-hidden="true">edit</span>
					<span>{{ t("purchasing.revisePoAction") }}</span>
				</button>
				<button
					v-if="po.status === 'Draft'"
					type="button"
					class="btn btn-primary action-btn"
					data-detail-submit-po
					:disabled="actionBusy || hqBusy"
					@click="emit('submit-po', po)"
				>
					<span class="ms" aria-hidden="true">check_circle</span>
					<span>{{ t("purchasing.poSubmit") }}</span>
				</button>
				<button
					v-if="canDeletePo(po)"
					type="button"
					class="btn btn-outline action-btn danger-outline"
					data-detail-delete-po
					:disabled="actionBusy || hqBusy"
					@click="emit('delete-po', po)"
				>
					<span class="ms" aria-hidden="true">delete</span>
					<span>{{ t("purchasing.poDelete") }}</span>
				</button>
				<button
					v-if="canCancelPo(po)"
					type="button"
					class="btn btn-outline action-btn danger-outline"
					data-detail-cancel-po
					:disabled="actionBusy || hqBusy"
					@click="emit('cancel-po', po)"
				>
					<span class="ms" aria-hidden="true">cancel</span>
					<span>{{ t("purchasing.poCancel") }}</span>
				</button>
			</template>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				data-drawer-close
				:disabled="actionBusy || hqBusy"
				@click="emit('close')"
			>
				{{ t("common.close") }}
			</button>
		</template>

		<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
		<NoticeBanner
			v-else-if="error"
			type="error"
			:inline="true"
			:dismissible="false"
			:message="error"
		/>
		<div v-else-if="po" class="detail-stack">
			<div class="info-card">
				<div class="info-row">
					<span class="info-label">{{ t("purchasing.colSupplier") }}</span>
					<span class="info-val supplier-meta">
						<span>{{ po.supplier_name || po.supplier }}</span>
						<StatusBadge
							v-if="Number(po.is_hq_order)"
							:label="t('purchasing.hqBadge')"
							tone="primary"
						/>
					</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("common.status") }}</span>
					<span class="info-val">
						<StatusBadge :label="poStatusMeta(po.status).label" :tone="poStatusMeta(po.status).tone" />
					</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("purchasing.colReceiptStatus") }}</span>
					<span class="info-val">
						<StatusBadge
							:label="receiptStatusMeta(po.receipt_status).label"
							:tone="receiptStatusMeta(po.receipt_status).tone"
						/>
					</span>
				</div>
				<div v-if="auth.isSupplierPayablesEnabled || auth.isInventoryEnabled" class="info-row">
					<span class="info-label">{{ t("purchasing.colPaymentStatus") }}</span>
					<span class="info-val">
						<StatusBadge
							:label="paymentStatusMeta(po.payment_status).label"
							:tone="paymentStatusMeta(po.payment_status).tone"
						/>
					</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("purchasing.colOrderDate") }}</span>
					<span class="info-val tabular-nums">{{ formatPurchasingDate(po.order_date) }}</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("purchasing.colExpectedDate") }}</span>
					<span class="info-val tabular-nums">
						{{ po.expected_date ? formatPurchasingDate(po.expected_date) : "-" }}
					</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("purchasing.colGrandTotal") }}</span>
					<span class="info-val tabular-nums">{{ formatRupiah(po.grand_total) }}</span>
				</div>
				<div v-if="auth.isInventoryEnabled" class="info-row">
					<span class="info-label">{{ t("purchasing.colPaidAmount") }}</span>
					<span class="info-val tabular-nums">{{ formatRupiah(po.paid_amount) }}</span>
				</div>
				<div v-if="auth.isInventoryEnabled" class="info-row">
					<span class="info-label">{{ t("purchasing.colOutstanding") }}</span>
					<span class="info-val tabular-nums">{{ formatRupiah(po.outstanding_amount) }}</span>
				</div>
				<div v-if="po.notes" class="info-row">
					<span class="info-label">{{ t("purchasing.colNotes") }}</span>
					<span class="info-val">{{ po.notes }}</span>
				</div>
			</div>

			<NoticeBanner
				v-if="Number(po.shortage_closed) === 1"
				type="warning"
				:inline="true"
				:dismissible="false"
				data-po-shortage-banner
				:message="t('purchasing.shortageClosedBanner', { reason: po.shortage_close_reason || '-' })"
			/>

			<div
				v-if="showHqPanel"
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

				<NoticeBanner
					v-if="po.status === 'Ordered' && isHqPoLocked(po)"
					type="warning"
					:inline="true"
					:dismissible="false"
					data-hq-locked-hint
					:message="t('purchasing.hqLockedHint')"
				/>

				<dl class="hq-meta-grid">
					<div v-if="po.hq_warehouse">
						<dt>{{ t("purchasing.hqWarehouseLabel") }}</dt>
						<dd>{{ po.hq_warehouse }}</dd>
					</div>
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

				<div v-if="showSyncHqButton || po.hq_sales_order" class="hq-actions">
					<button
						v-if="showSyncHqButton"
						type="button"
						class="btn btn-primary action-btn"
						data-detail-sync-hq
						:disabled="hqBusy || actionBusy"
						@click="emit('sync-hq', po)"
					>
						<span class="ms" aria-hidden="true">send</span>
						<span>
							{{ hqBusy ? t("purchasing.hqBusy") : t("purchasing.resendToHq") }}
						</span>
					</button>
					<button
						v-if="po.hq_sales_order"
						type="button"
						class="btn btn-secondary action-btn"
						data-detail-pull-hq
						:disabled="hqBusy || actionBusy"
						@click="emit('pull-hq', po)"
					>
						<span class="ms" aria-hidden="true">sync</span>
						<span>{{ hqBusy ? t("purchasing.hqBusy") : t("purchasing.pullHqStatus") }}</span>
					</button>
				</div>
			</div>

			<div class="section-box">
				<h3 class="section-heading">{{ t("purchasing.detailItemsHeading") }}</h3>
				<div class="detail-list">
					<div v-for="row in itemRows" :key="row.name" class="detail-item-card">
						<div class="detail-item-head">
							<strong class="cell-primary">{{ row.item_name_snapshot }}</strong>
							<strong class="tabular-nums">{{ formatRupiah(row.line_total) }}</strong>
						</div>
						<div class="detail-item-meta tabular-nums">
							<span>{{ t("purchasing.colQtyOrdered") }}: {{ formatQuantity(row.qty) }}</span>
							<span>{{ t("purchasing.colQtyReceived") }}: {{ formatQuantity(row.received_qty) }}</span>
							<span>{{ t("purchasing.colQtyRemaining") }}: {{ formatQuantity(row.remaining) }}</span>
							<span>{{ t("purchasing.colUnitCost") }}: {{ formatRupiah(row.unit_cost) }}</span>
						</div>
						<div v-if="row.hq_item_code" class="detail-item-sub tabular-nums">
							{{ t("purchasing.colHqItemCode") }}: {{ row.hq_item_code }}
						</div>
					</div>
				</div>
			</div>

			<div class="section-box" data-po-detail-receipts>
				<h3 class="section-heading">
					{{
						auth.isInventoryEnabled
							? t("purchasing.detailReceiptsHeading")
							: t("purchasing.detailProofReceiptsHeading")
					}}
				</h3>
				<p v-if="!(po.receipts || []).length" class="empty-inline">{{ t("purchasing.noReceiptsYet") }}</p>
				<div v-else class="detail-list">
					<div v-for="row in po.receipts" :key="row.name" class="detail-item-card">
						<div class="detail-item-head">
							<strong class="tabular-nums cell-primary">{{ row.receipt_no }}</strong>
							<strong v-if="auth.isInventoryEnabled" class="tabular-nums">
								{{ formatRupiah(row.grand_total) }}
							</strong>
							<span v-else class="tabular-nums detail-item-sub">
								{{ formatPurchasingDate(row.receipt_date) }}
							</span>
						</div>
						<div class="detail-item-meta tabular-nums">
							<span v-if="auth.isInventoryEnabled">{{ formatPurchasingDate(row.receipt_date) }}</span>
							<span v-if="row.created_by_name">{{ row.created_by_name }}</span>
							<StatusBadge
								v-if="auth.isInventoryEnabled"
								:label="receiptDocStatusMeta(row.status).label"
								:tone="receiptDocStatusMeta(row.status).tone"
							/>
							<StatusBadge
								v-if="auth.isInventoryEnabled"
								:label="paymentStatusMeta(row.payment_status).label"
								:tone="paymentStatusMeta(row.payment_status).tone"
							/>
							<a
								v-if="safeProofUrl(row.proof_file)"
								:href="safeProofUrl(row.proof_file)"
								target="_blank"
								rel="noopener noreferrer"
								class="proof-link"
								data-receipt-proof-link
							>
								<span class="ms" aria-hidden="true">open_in_new</span>
								<span>{{ t("purchasing.viewProof") }}</span>
							</a>
						</div>
						<div v-if="row.notes" class="detail-item-sub">{{ row.notes }}</div>
					</div>
				</div>
			</div>

			<div v-if="auth.isInventoryEnabled" class="section-box" data-po-detail-payments>
				<h3 class="section-heading">{{ t("purchasing.detailPaymentsHeading") }}</h3>
				<p v-if="!(po.payments || []).length" class="empty-inline">{{ t("purchasing.noPaymentsYet") }}</p>
				<div v-else class="detail-list">
					<div v-for="row in po.payments" :key="row.name" class="detail-item-card">
						<div class="detail-item-head">
							<strong class="tabular-nums cell-primary">{{ row.payment_no }}</strong>
							<strong class="tabular-nums">{{ formatRupiah(row.amount) }}</strong>
						</div>
						<div class="detail-item-meta tabular-nums">
							<span>{{ formatPurchasingDate(row.payment_date) }}</span>
							<span>{{ row.payment_method_name }}</span>
							<span v-if="row.reference_no">{{ row.reference_no }}</span>
						</div>
					</div>
				</div>
			</div>
		</div>
	</FormPageSheet>
</template>

<script setup>
import { computed } from "vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, roundQty, toFiniteNumber } from "@/utils/inventoryHelpers"
import {
	canCancelPo,
	canDeletePo,
	canRevisePo,
	canSyncPoToHq,
	formatPurchasingDate,
	hqSyncStatusMeta,
	isHqPoLocked,
	isOutletHqBridgeActive,
	paymentStatusMeta,
	poStatusMeta,
	receiptDocStatusMeta,
	receiptStatusMeta,
	safeProofUrl,
} from "@/utils/purchasingHelpers"

const props = defineProps({
	target: { type: Object, required: true },
	po: { type: Object, default: null },
	loading: { type: Boolean, default: false },
	error: { type: String, default: "" },
	actionBusy: { type: Boolean, default: false },
	hqBusy: { type: Boolean, default: false },
	hqActionError: { type: String, default: "" },
})

const emit = defineEmits([
	"close",
	"edit",
	"revise",
	"submit-po",
	"delete-po",
	"cancel-po",
	"sync-hq",
	"pull-hq",
	"confirm-receipt",
	"close-shortage",
])

const auth = useAuthStore()
const isHqBridgeActive = computed(() => isOutletHqBridgeActive(auth.activeOutlet))
const showHqPanel = computed(() => {
	const po = props.po
	if (!po || po.status === "Draft") return false
	if (po.hq_sales_order) return true
	return isHqBridgeActive.value && Number(po.is_hq_order) === 1
})
const showSyncHqButton = computed(() => canSyncPoToHq(props.po, isHqBridgeActive.value))
const hqErrorBanner = computed(() => props.hqActionError || props.po?.hq_sync_error || "")

const itemRows = computed(() =>
	(props.po?.items || []).map((line) => ({
		...line,
		remaining: Math.max(0, roundQty(toFiniteNumber(line.qty) - toFiniteNumber(line.received_qty))),
	})),
)
const hasRemainingItems = computed(() => itemRows.value.some((line) => line.remaining > 0))
</script>

<style scoped>
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 16px;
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
	color: #475569;
	flex-shrink: 0;
}
.info-val {
	color: #0f172a;
	font-weight: 600;
	text-align: right;
	word-break: break-word;
}
.supplier-meta {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	justify-content: flex-end;
}
.hq-panel {
	border: 1px solid #bfdbfe;
	border-radius: 12px;
	padding: 14px;
	background: #f0f9ff;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.hq-panel-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.hq-meta-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 10px;
	margin: 0;
}
.hq-meta-grid dt {
	font-size: 11.5px;
	color: #475569;
	margin-bottom: 2px;
}
.hq-meta-grid dd {
	margin: 0;
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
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
}
.section-heading {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.02em;
	color: #475569;
	text-transform: uppercase;
}
.detail-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.detail-item-card {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 12px 14px;
	background: #ffffff;
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.detail-item-head,
.detail-item-meta {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
}
.detail-item-meta {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.detail-item-sub {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.empty-inline {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.drawer-footer-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	width: 100%;
}
.drawer-footer-actions .action-btn {
	flex: 1 1 auto;
	justify-content: center;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.action-btn {
	min-height: 40px;
	max-width: 100%;
	white-space: normal;
	text-align: center;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
@media (hover: hover) and (pointer: fine) {
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.hq-meta-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn {
		min-height: 44px;
	}
}
</style>
