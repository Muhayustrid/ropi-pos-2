<template>
	<section class="purchasing-page">
		<PageHeader title="purchasing.receiptsTitle">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-create-receipt
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("purchasing.createReceipt") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<FilterBar
				v-model:open="filterOpen"
				:filter-count="activeFilterCount"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #search>
					<div class="toolbar-select-wrap">
						<label :for="`${uid}-supplier`" class="sr-only">
							{{ t("purchasing.filterSupplier") }}
						</label>
						<select
							:id="`${uid}-supplier`"
							v-model="supplierFilter"
							class="form-input form-select field-control"
							data-filter-receipt-supplier
							@change="loadReceipts"
						>
							<option value="">{{ t("purchasing.allSuppliers") }}</option>
							<option v-for="sup in suppliers" :key="sup.name" :value="sup.name">
								{{ formatOptionLabel(sup.supplier_name, sup.is_active) }}
							</option>
						</select>
					</div>
				</template>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-pay-status`" class="form-label">
								{{ t("purchasing.filterPaymentStatus") }}
							</label>
							<select
								:id="`${uid}-pay-status`"
								v-model="paymentStatusFilter"
								class="form-input form-select field-control"
								data-filter-receipt-payment
							>
								<option value="">{{ t("purchasing.allPaymentStatuses") }}</option>
								<option value="Belum Dibayar">{{ t("purchasing.payUnpaid") }}</option>
								<option value="Sebagian">{{ t("purchasing.payPartial") }}</option>
								<option value="Lunas">{{ t("purchasing.payPaid") }}</option>
							</select>
						</div>
						<div class="form-field">
							<label :for="`${uid}-from`" class="form-label">
								{{ t("inventory.filterDateFrom") }}
							</label>
							<input
								:id="`${uid}-from`"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-filter-receipt-date-from
							/>
						</div>
						<div class="form-field">
							<label :for="`${uid}-to`" class="form-label">
								{{ t("inventory.filterDateTo") }}
							</label>
							<input
								:id="`${uid}-to`"
								v-model="dateTo"
								type="date"
								class="form-input field-control"
								data-filter-receipt-date-to
							/>
						</div>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadReceipts"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="!receipts.length" class="panel-card">
				<EmptyState
					icon="inventory_2"
					:title="t('purchasing.emptyReceiptsTitle')"
					:message="t('purchasing.emptyReceiptsBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in receipts"
					:key="row.name"
					class="panel-card receipt-card"
					:data-receipt-row="row.name"
					tabindex="0"
					role="button"
					@click="openDetailDialog(row)"
					@keydown.enter.prevent="openDetailDialog(row)"
					@keydown.space.prevent="openDetailDialog(row)"
				>
					<div class="receipt-main">
						<div class="receipt-head">
							<strong class="cell-primary tabular-nums">{{ row.receipt_no || row.name }}</strong>
							<StatusBadge
								:label="receiptDocStatusMeta(row.status).label"
								:tone="receiptDocStatusMeta(row.status).tone"
							/>
							<StatusBadge
								:label="paymentStatusMeta(effectiveReceiptPaymentStatus(row)).label"
								:tone="paymentStatusMeta(effectiveReceiptPaymentStatus(row)).tone"
							/>
						</div>
						<div class="receipt-meta">
							<span>{{ row.supplier_name || row.supplier }}</span>
							<span class="tabular-nums">{{ formatPurchasingDate(row.receipt_date) }}</span>
							<span v-if="row.purchase_order" class="meta-pill tabular-nums">
								PO: {{ row.po_no || row.purchase_order }}
							</span>
							<StatusBadge v-else :label="t('purchasing.standaloneBadge')" tone="gray" />
						</div>
					</div>
					<div class="receipt-side" @click.stop>
						<div class="receipt-amounts tabular-nums">
							<strong class="cell-primary">{{ formatRupiah(row.grand_total) }}</strong>
							<span
								v-if="!row.purchase_order && Number(row.outstanding_amount) > 0"
								class="receipt-outstanding"
							>
								{{ t("purchasing.outstandingShort", { amount: formatRupiah(row.outstanding_amount) }) }}
							</span>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn row-btn"
							:data-receipt-detail="row.name"
							@click.stop="openDetailDialog(row)"
						>
							<span class="ms" aria-hidden="true">visibility</span>
							<span>{{ t("inventory.actionDetail") }}</span>
						</button>
					</div>
				</article>
			</div>
		</template>

		<ReceiptCreateDialog
			v-if="createOpen"
			:open-pos="openPos"
			:open-pos-load-error="openPosLoadError"
			:selected-po-detail="selectedPoDetail"
			:po-detail-loading="poDetailLoading"
			:po-detail-error="poDetailError"
			:suppliers="suppliers"
			:products="products"
			:submitting="submitting"
			:uploading-proof="uploadingProof"
			:proof-url="proofUrl"
			:proof-file-name="proofFileName"
			:form-error="formError"
			@select-po="handleSelectPo"
			@upload-proof="handleUploadProof"
			@clear-proof="clearProof"
			@clear-error="formError = ''"
			@submit="handleCreateReceipt"
			@close="closeCreateDialog"
		/>

		<FormPageSheet
			v-if="detailTarget"
			data-receipt-detail-dialog
			:title="t('purchasing.receiptDetailTitle', { no: detailTarget.receipt_no || detailTarget.name })"
			@close="closeDetailDialog"
		>
			<div v-if="detailLoading" class="loading-box">{{ t("common.loading") }}</div>
			<NoticeBanner
				v-else-if="detailError"
				type="error"
				:inline="true"
				:dismissible="false"
				:message="detailError"
			/>
			<div v-else-if="detailData" class="detail-stack">
				<dl class="detail-meta-grid">
					<div>
						<dt>{{ t("purchasing.colSupplier") }}</dt>
						<dd>{{ detailData.supplier_name || detailData.supplier }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.colSourcePo") }}</dt>
						<dd class="tabular-nums">{{ detailData.po_no || detailData.purchase_order || t("purchasing.standaloneBadge") }}</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.colReceiptDate") }}</dt>
						<dd class="tabular-nums">{{ formatPurchasingDate(detailData.receipt_date) }}</dd>
					</div>
					<div>
						<dt>{{ t("common.status") }}</dt>
						<dd>
							<StatusBadge
								:label="receiptDocStatusMeta(detailData.status).label"
								:tone="receiptDocStatusMeta(detailData.status).tone"
							/>
						</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.colPaymentStatus") }}</dt>
						<dd>
							<StatusBadge
								:label="paymentStatusMeta(effectiveReceiptPaymentStatus(detailData)).label"
								:tone="paymentStatusMeta(effectiveReceiptPaymentStatus(detailData)).tone"
							/>
						</dd>
					</div>
					<div>
						<dt>{{ t("purchasing.colGrandTotal") }}</dt>
						<dd class="tabular-nums cell-primary">{{ formatRupiah(detailData.grand_total) }}</dd>
					</div>
					<div v-if="safeProofUrl(detailData.proof_file)">
						<dt>{{ t("purchasing.colProof") }}</dt>
						<dd>
							<a
								:href="safeProofUrl(detailData.proof_file)"
								target="_blank"
								rel="noopener noreferrer"
								class="proof-link"
								data-receipt-detail-proof-link
							>
								<span class="ms" aria-hidden="true">open_in_new</span>
								<span>{{ t("purchasing.viewProof") }}</span>
							</a>
						</dd>
					</div>
					<div v-if="detailData.notes" class="span-full">
						<dt>{{ t("purchasing.colNotes") }}</dt>
						<dd>{{ detailData.notes }}</dd>
					</div>
				</dl>

				<div class="section-box">
					<h3 class="section-heading">{{ t("purchasing.itemsHeading") }}</h3>
					<DataTable :rows="detailData.items || []" :columns="detailItemColumns" row-key="name">
						<template #cell-product_name="{ row }">
							<strong class="cell-primary">{{ row.product_name || row.product }}</strong>
						</template>
						<template #cell-qty="{ row }">
							<div class="qty-detail-cell tabular-nums">
								<span>{{ formatQuantity(row.qty) }}{{ row.purchase_uom ? ` ${row.purchase_uom}` : "" }}</span>
								<small v-if="Number(row.conversion_factor) > 1" class="conv-subtext">
									→ +{{ formatQuantity(row.stock_qty) }} {{ row.unit_name || "" }}
								</small>
							</div>
						</template>
						<template #cell-unit_cost="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.unit_cost) }}</span>
						</template>
						<template #cell-line_total="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.line_total) }}</span>
						</template>
					</DataTable>
				</div>
			</div>
		</FormPageSheet>
	</section>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import { callMethod, uploadFile } from "@/api/client"
import ReceiptCreateDialog from "@/components/purchasing/ReceiptCreateDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import {
	formatPurchasingDate,
	paymentStatusMeta,
	receiptDocStatusMeta,
	safeProofUrl,
} from "@/utils/purchasingHelpers"

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const receipts = ref([])
const suppliers = ref([])
const products = ref([])
const openPos = ref([])
const openPosLoadError = ref("")
const loading = ref(false)
const filterOpen = ref(false)
const supplierFilter = ref("")
const paymentStatusFilter = ref("")
const dateFrom = ref("")
const dateTo = ref("")
const notice = reactive({ type: "info", message: "" })

const createOpen = ref(false)
const submitting = ref(false)
const uploadingProof = ref(false)
const proofUrl = ref("")
const proofFileName = ref("")
const formError = ref("")
const selectedPoDetail = ref(null)
const poDetailLoading = ref(false)
const poDetailError = ref("")

const detailTarget = ref(null)
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")

let listSeq = 0
let metaSeq = 0
let openPosSeq = 0
let poDetailSeq = 0
let detailSeq = 0
let submitSeq = 0
let proofSeq = 0

const columns = computed(() => [
	{ key: "receipt_no", label: t("purchasing.colReceiptNo") },
	{ key: "receipt_date", label: t("purchasing.colReceiptDate") },
	{ key: "supplier_name", label: t("purchasing.colSupplier") },
	{ key: "purchase_order", label: t("purchasing.colSourcePo") },
	{ key: "grand_total", label: t("purchasing.colGrandTotal"), class: "text-right" },
	{ key: "outstanding_amount", label: t("purchasing.colOutstanding"), class: "text-right" },
	{ key: "payment_status", label: t("purchasing.colPaymentStatus") },
	{ key: "status", label: t("common.status") },
	{ key: "actions", label: t("common.actions"), class: "text-right" },
])

const detailItemColumns = computed(() => [
	{ key: "product_name", label: t("purchasing.colProduct") },
	{ key: "qty", label: t("purchasing.qtyLabel"), class: "text-right" },
	{ key: "unit_cost", label: t("purchasing.colUnitCost"), class: "text-right" },
	{ key: "line_total", label: t("purchasing.colLineTotal"), class: "text-right" },
])

const activeFilterCount = computed(() =>
	[paymentStatusFilter.value, dateFrom.value, dateTo.value].filter(Boolean).length,
)

function effectiveReceiptPaymentStatus(row) {
	if (!row) return ""
	if (row.purchase_order && row.po_payment_status) {
		return row.po_payment_status
	}
	return row.payment_status
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function applyFilters() {
	filterOpen.value = false
	loadReceipts()
}

function resetFilters() {
	supplierFilter.value = ""
	paymentStatusFilter.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	filterOpen.value = false
	loadReceipts()
}

async function loadMeta() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		suppliers.value = []
		products.value = []
		return
	}
	const seq = ++metaSeq
	const [supRes, prodRes] = await Promise.allSettled([
		callMethod("ropi_pos_2.api.purchasing.list_suppliers", { outlet, include_inactive: 1 }),
		callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 0 }),
	])
	if (seq !== metaSeq || activeOutlet.value !== outlet) return
	const errors = []
	if (supRes.status === "fulfilled") {
		suppliers.value = Array.isArray(supRes.value) ? supRes.value : []
	} else {
		suppliers.value = []
		errors.push(supRes.reason?.message || t("purchasing.suppliersLoadFailed"))
	}
	if (prodRes.status === "fulfilled") {
		products.value = Array.isArray(prodRes.value) ? prodRes.value : []
	} else {
		products.value = []
		errors.push(prodRes.reason?.message || t("purchasing.productsLoadFailed"))
	}
	if (errors.length) {
		setNotice("error", errors.join(" "))
	}
}

async function loadOpenPos() {
	const outlet = activeOutlet.value
	if (!outlet) {
		openPosSeq += 1
		openPos.value = []
		openPosLoadError.value = ""
		return
	}
	const seq = ++openPosSeq
	openPosLoadError.value = ""
	try {
		const rows = await callMethod("ropi_pos_2.api.purchasing.list_purchase_orders", {
			outlet,
			status: "Ordered",
			limit: 200,
		})
		if (seq !== openPosSeq || activeOutlet.value !== outlet) return
		openPos.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== openPosSeq || activeOutlet.value !== outlet) return
		openPos.value = []
		openPosLoadError.value = error?.message || t("purchasing.openPosLoadFailed")
	}
}

async function loadReceipts() {
	const outlet = activeOutlet.value
	if (!outlet) {
		listSeq += 1
		receipts.value = []
		loading.value = false
		return
	}
	const rangeError = validateDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		listSeq += 1
		loading.value = false
		setNotice("error", rangeError)
		return
	}
	const seq = ++listSeq
	loading.value = true
	if (notice.type === "error") clearNotice()
	try {
		const args = { outlet }
		if (supplierFilter.value) args.supplier = supplierFilter.value
		if (paymentStatusFilter.value) args.payment_status = paymentStatusFilter.value
		if (dateFrom.value) args.date_from = dateFrom.value
		if (dateTo.value) args.date_to = dateTo.value
		const rows = await callMethod("ropi_pos_2.api.purchasing.list_purchase_receipts", args)
		if (seq !== listSeq || activeOutlet.value !== outlet) return
		receipts.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("purchasing.receiptLoadFailed"))
	} finally {
		if (seq === listSeq) loading.value = false
	}
}

function openCreateDialog() {
	submitSeq += 1
	poDetailSeq += 1
	submitting.value = false
	formError.value = ""
	selectedPoDetail.value = null
	poDetailError.value = ""
	poDetailLoading.value = false
	createOpen.value = true
	loadOpenPos()
}

function closeCreateDialog({ force = false } = {}) {
	if (!force && (submitting.value || uploadingProof.value)) return
	submitSeq += 1
	poDetailSeq += 1
	proofSeq += 1
	submitting.value = false
	uploadingProof.value = false
	proofUrl.value = ""
	proofFileName.value = ""
	formError.value = ""
	selectedPoDetail.value = null
	poDetailError.value = ""
	poDetailLoading.value = false
	createOpen.value = false
}

function clearProof() {
	proofSeq += 1
	uploadingProof.value = false
	proofUrl.value = ""
	proofFileName.value = ""
}

async function handleUploadProof({ file, supplier }) {
	const outlet = activeOutlet.value
	if (!outlet || !supplier || submitting.value) return
	const seq = ++proofSeq
	uploadingProof.value = true
	formError.value = ""
	try {
		const result = await uploadFile("ropi_pos_2.api.catalog.upload_media", file, {
			outlet,
			purpose: "proof",
			attached_to_doctype: "POS 2 Supplier",
			attached_to_name: supplier,
		})
		if (seq !== proofSeq || activeOutlet.value !== outlet) return
		const safeUrl = safeProofUrl(result?.file_url)
		if (!safeUrl) {
			formError.value = t("purchasing.proofNoUrl")
			return
		}
		proofUrl.value = safeUrl
		proofFileName.value = result?.file_name || file.name || safeUrl
	} catch (error) {
		if (seq !== proofSeq || activeOutlet.value !== outlet) return
		formError.value = error?.message || t("purchasing.proofUploadFailed")
	} finally {
		if (seq === proofSeq) uploadingProof.value = false
	}
}

async function handleSelectPo(poName) {
	const outlet = activeOutlet.value
	poDetailSeq += 1
	selectedPoDetail.value = null
	poDetailError.value = ""
	if (!outlet || !poName) {
		poDetailLoading.value = false
		return
	}
	const seq = poDetailSeq
	poDetailLoading.value = true
	try {
		const detail = await callMethod("ropi_pos_2.api.purchasing.get_purchase_order", {
			outlet,
			name: poName,
		})
		if (seq !== poDetailSeq || activeOutlet.value !== outlet) return
		selectedPoDetail.value = detail
	} catch (error) {
		if (seq !== poDetailSeq || activeOutlet.value !== outlet) return
		poDetailError.value = error?.message || t("purchasing.poDetailLoadFailed")
	} finally {
		if (seq === poDetailSeq) poDetailLoading.value = false
	}
}

async function handleCreateReceipt(data) {
	if (submitting.value) return
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const seq = ++submitSeq
	submitting.value = true
	formError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.create_purchase_receipt", {
			outlet,
			data,
		})
		if (seq !== submitSeq || activeOutlet.value !== outlet) return
		closeCreateDialog({ force: true })
		setNotice("success", t("purchasing.receiptCreated", { no: result?.receipt_no || result?.name || "" }))
		await Promise.all([loadReceipts(), loadMeta(), loadOpenPos()])
	} catch (error) {
		if (seq !== submitSeq || activeOutlet.value !== outlet) return
		formError.value = error?.message || t("purchasing.receiptSaveFailed")
	} finally {
		if (seq === submitSeq) submitting.value = false
	}
}

async function openDetailDialog(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) return
	const seq = ++detailSeq
	detailTarget.value = row
	detailData.value = null
	detailError.value = ""
	detailLoading.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.get_purchase_receipt", {
			outlet,
			name: row.name,
		})
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailData.value = result
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailError.value = error?.message || t("purchasing.receiptDetailLoadFailed")
	} finally {
		if (seq === detailSeq) detailLoading.value = false
	}
}

function closeDetailDialog() {
	detailSeq += 1
	detailTarget.value = null
	detailData.value = null
	detailError.value = ""
	detailLoading.value = false
}

function resetOutletState() {
	listSeq += 1
	metaSeq += 1
	openPosSeq += 1
	receipts.value = []
	suppliers.value = []
	products.value = []
	openPos.value = []
	openPosLoadError.value = ""
	supplierFilter.value = ""
	loading.value = false
	filterOpen.value = false
	closeCreateDialog({ force: true })
	closeDetailDialog()
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadMeta()
		loadOpenPos()
		loadReceipts()
	},
	{ immediate: true },
)
</script>

<style scoped>
.purchasing-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.page-notice {
	margin: 0;
}
.toolbar-select-wrap {
	flex: 1 1 200px;
	min-width: 0;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.receipt-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.receipt-card:active {
	background: #f8fafc;
}
.receipt-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.receipt-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.receipt-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.receipt-meta {
	display: flex;
	align-items: center;
	gap: 4px 10px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.meta-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
	font-size: 11.5px;
	font-weight: 600;
}
.receipt-side {
	display: inline-flex;
	align-items: center;
	gap: 10px;
	flex-shrink: 0;
}
.receipt-amounts {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.receipt-outstanding {
	font-size: 12px;
	font-weight: 600;
	color: #b45309;
	white-space: nowrap;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.filter-fields,
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.detail-meta-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
	margin: 0;
	padding: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
}
.detail-meta-grid dt {
	font-size: 11.5px;
	font-weight: 600;
	text-transform: uppercase;
	letter-spacing: 0.03em;
	color: var(--v2-muted, #64748b);
	margin-bottom: 4px;
}
.detail-meta-grid dd {
	margin: 0;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.span-full {
	grid-column: 1 / -1;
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
.action-btn,
.control-btn,
.field-control {
	min-height: 40px;
}
.control-btn {
	min-width: 40px;
	justify-content: center;
}
.row-btn {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	padding: 0 10px;
	font-size: 12.5px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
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
.qty-detail-cell {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.conv-subtext {
	font-size: 11.5px;
	font-weight: 600;
	color: #0e7490;
}
@media (hover: hover) and (pointer: fine) {
	.receipt-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
}
@media (max-width: 767px) {
	.detail-meta-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.field-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media (max-width: 560px) {
	.receipt-card {
		flex-direction: column;
		align-items: stretch;
		gap: 10px;
	}
	.receipt-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
	.receipt-amounts {
		align-items: flex-start;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
