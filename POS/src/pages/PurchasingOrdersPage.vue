<template>
	<section class="purchasing-page">
		<PageHeader title="purchasing.ordersTitle">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-create-po
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("purchasing.createPo") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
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
						<label :for="`${uid}-status`" class="sr-only">
							{{ t("purchasing.filterStatus") }}
						</label>
						<select
							:id="`${uid}-status`"
							v-model="statusFilter"
							class="form-input form-select field-control"
							data-filter-po-status
							@change="loadOrders"
						>
							<option value="">{{ t("purchasing.allStatuses") }}</option>
							<option value="Draft">{{ t("purchasing.statusDraft") }}</option>
							<option value="Ordered">{{ t("purchasing.statusOrdered") }}</option>
							<option value="Completed">{{ t("purchasing.statusCompleted") }}</option>
							<option value="Cancelled">{{ t("purchasing.statusCancelled") }}</option>
						</select>
					</div>
				</template>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-supplier`" class="form-label">
								{{ t("purchasing.filterSupplier") }}
							</label>
							<select
								:id="`${uid}-supplier`"
								v-model="supplierFilter"
								class="form-input form-select field-control"
								data-filter-po-supplier
							>
								<option value="">{{ t("purchasing.allSuppliers") }}</option>
								<option v-for="sup in suppliers" :key="sup.name" :value="sup.name">
									{{ formatOptionLabel(sup.supplier_name, sup.is_active) }}
								</option>
							</select>
						</div>
						<div v-if="auth.isInventoryEnabled" class="form-field">
							<label :for="`${uid}-pay-status`" class="form-label">
								{{ t("purchasing.filterPaymentStatus") }}
							</label>
							<select
								:id="`${uid}-pay-status`"
								v-model="paymentStatusFilter"
								class="form-input form-select field-control"
								data-filter-po-payment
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
								data-filter-po-date-from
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
								data-filter-po-date-to
							/>
						</div>
						<label class="checkbox-control">
							<input v-model="hqOnly" type="checkbox" data-filter-po-hq-only />
							<span>{{ t("purchasing.filterHqOnly") }}</span>
						</label>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadOrders"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<p class="count-caption tabular-nums" data-po-count>
				{{ t("purchasing.ordersCount", { count: formatCount(orders.length) }) }}
			</p>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<div v-else-if="!orders.length" class="panel-card">
				<EmptyState
					icon="shopping_cart"
					:title="t('purchasing.emptyOrdersTitle')"
					:message="t('purchasing.emptyOrdersBody')"
				/>
			</div>

			<div v-else class="po-list">
				<article
					v-for="row in renderedOrders"
					:key="row.name"
					class="panel-card po-card"
					:data-po-row="row.name"
					tabindex="0"
					role="button"
					@click="openDetailDialog(row)"
					@keydown.enter.prevent="openDetailDialog(row)"
					@keydown.space.prevent="openDetailDialog(row)"
				>
					<div class="po-main">
						<div class="po-head">
							<strong class="po-no tabular-nums">{{ row.po_no || row.name }}</strong>
							<StatusBadge
								:label="poStatusMeta(row.status).label"
								:tone="poStatusMeta(row.status).tone"
							/>
							<StatusBadge
								v-if="Number(row.is_hq_order)"
								data-po-hq-badge
								:label="t('purchasing.hqBadge')"
								tone="primary"
							/>
						</div>

						<div class="po-meta">
							<span class="po-supplier">{{ row.supplier_name || row.supplier }}</span>
							<span class="tabular-nums">{{ formatPurchasingDate(row.order_date) }}</span>
						</div>

						<div v-if="auth.isInventoryEnabled" class="po-chips">
							<span class="meta-pill">
								{{ t("purchasing.receiptShort") }}: {{ receiptStatusMeta(row.receipt_status).label }}
							</span>
							<span class="meta-pill">
								{{ t("purchasing.paymentShort") }}: {{ paymentStatusMeta(row.payment_status).label }}
							</span>
							<span v-if="row.hq_delivery_status" class="meta-pill is-hq">
								HQ: {{ row.hq_delivery_status }}
							</span>
						</div>
					</div>

					<div class="po-side">
						<div class="po-amounts">
							<strong class="po-total tabular-nums">{{ formatRupiah(row.grand_total) }}</strong>
							<span
								v-if="auth.isInventoryEnabled && Number(row.outstanding_amount) > 0"
								class="po-outstanding tabular-nums"
							>
								{{ t("purchasing.outstandingShort", { amount: formatRupiah(row.outstanding_amount) }) }}
							</span>
						</div>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>

				<button
					v-if="remainingOrderCount > 0"
					type="button"
					class="btn btn-secondary show-more-btn"
					data-po-show-more
					@click="renderLimit += PAGE_BATCH"
				>
					{{ t("purchasing.showMore", { count: formatCount(remainingOrderCount) }) }}
				</button>
			</div>
		</template>

		<PoFormDialog
			v-if="formOpen"
			:initial-po="editingPo"
			:revise-mode="revisingPo"
			:suppliers="suppliers"
			:products="products"
			:submitting="submitting"
			:submitting-mode="submittingMode"
			:form-error="formError"
			:form-success="formSuccess"
			:suppliers-load-error="suppliersLoadError"
			:products-load-error="productsLoadError"
			@clear-error="formError = ''"
			@clear-success="formSuccess = ''"
			@submit="handleSavePo"
			@order="handleOrderSavedPo"
			@delete-po="requestDelete"
			@close="closeFormDialog"
		/>

		<PoDetailDialog
			v-if="detailTarget"
			:target="detailTarget"
			:po="detailData"
			:loading="detailLoading"
			:error="detailError"
			:action-busy="Boolean(actionBusyName)"
			:hq-busy="Boolean(hqBusyName)"
			:hq-action-error="hqActionError"
			@close="closeDetailDialog"
			@edit="openEditFromDetail"
			@revise="openReviseFromDetail"
			@submit-po="submitDraftPo"
			@delete-po="requestDelete"
			@cancel-po="requestCancel"
			@sync-hq="runSyncToHq"
			@pull-hq="runPullHqStatus"
			@confirm-receipt="openConfirmReceiptDialog"
			@close-shortage="openCloseShortageDialog"
		/>

		<PoConfirmReceiptDialog
			v-if="confirmReceiptPo"
			:po="confirmReceiptPo"
			:submitting="confirmReceiptSubmitting"
			:uploading-proof="confirmProofUploading"
			:proof-url="confirmProofUrl"
			:proof-file-name="confirmProofFileName"
			:form-error="confirmReceiptError"
			@upload-proof="handleConfirmProofUpload"
			@clear-proof="clearConfirmProof"
			@clear-error="confirmReceiptError = ''"
			@submit="handleConfirmReceiptSubmit"
			@close="closeConfirmReceiptDialog"
		/>

		<CashierDialog
			v-if="shortageCloseTarget"
			size="compact"
			:busy="shortageClosing"
			:title="t('purchasing.closeShortageTitle', { no: shortageCloseTarget.po_no || shortageCloseTarget.name })"
			@close="closeShortageDialog"
		>
			<div class="dialog-stack">
				<NoticeBanner
					type="warning"
					:inline="true"
					:dismissible="false"
					:message="t('purchasing.closeShortageHint')"
				/>
				<NoticeBanner
					v-if="shortageCloseError"
					type="error"
					:inline="true"
					:message="shortageCloseError"
					@close="shortageCloseError = ''"
				/>
				<div class="form-field">
					<label :for="`${uid}-shortage-reason`" class="form-label">
						{{ t("purchasing.closeShortageReasonLabel") }} <span class="required">*</span>
					</label>
					<textarea
						:id="`${uid}-shortage-reason`"
						v-model="shortageCloseReason"
						rows="3"
						maxlength="240"
						class="form-input form-textarea"
						data-shortage-reason
						:placeholder="t('purchasing.closeShortageReasonPlaceholder')"
					/>
				</div>
			</div>
			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="shortageClosing"
					@click="closeShortageDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-confirm-close-shortage
					:disabled="shortageClosing"
					@click="confirmCloseShortage"
				>
					{{ shortageClosing ? t("purchasing.savingPo") : t("purchasing.closeShortageConfirm") }}
				</button>
			</template>
		</CashierDialog>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('purchasing.poDeleteTitle')"
			:message="deleteConfirmMessage"
			:confirm-label="t('purchasing.poDeleteConfirm')"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="closeDeleteDialog"
		/>

		<ConfirmDialog
			v-if="pendingCancel"
			tone="danger"
			:title="t('purchasing.poCancelTitle')"
			:message="cancelConfirmMessage"
			:confirm-label="t('purchasing.poCancelConfirm')"
			:loading="cancelling"
			@confirm="confirmCancel"
			@close="closeCancelDialog"
		/>
	</section>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import { callMethod, uploadFile } from "@/api/client"
import PoConfirmReceiptDialog from "@/components/purchasing/PoConfirmReceiptDialog.vue"
import PoDetailDialog from "@/components/purchasing/PoDetailDialog.vue"
import PoFormDialog from "@/components/purchasing/PoFormDialog.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import {
	formatPurchasingDate,
	paymentStatusMeta,
	poStatusMeta,
	receiptStatusMeta,
	safeProofUrl,
} from "@/utils/purchasingHelpers"

const PAGE_BATCH = 60

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const orders = ref([])
const suppliers = ref([])
const products = ref([])
const suppliersLoadError = ref("")
const productsLoadError = ref("")
const loading = ref(false)
const filterOpen = ref(false)
const statusFilter = ref("")
const supplierFilter = ref("")
const paymentStatusFilter = ref("")
const dateFrom = ref("")
const dateTo = ref("")
const hqOnly = ref(false)
const renderLimit = ref(PAGE_BATCH)
const notice = reactive({ type: "info", message: "" })

const formOpen = ref(false)
const editingPo = ref(null)
const revisingPo = ref(false)
const submitting = ref(false)
const submittingMode = ref("")
const formError = ref("")
const formSuccess = ref("")

const detailTarget = ref(null)
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")
const hqActionError = ref("")

const actionBusyName = ref("")
const hqBusyName = ref("")
const pendingCancel = ref(null)
const cancelling = ref(false)
const pendingDelete = ref(null)
const deleting = ref(false)

const confirmReceiptPo = ref(null)
const confirmReceiptSubmitting = ref(false)
const confirmReceiptError = ref("")
const confirmProofUploading = ref(false)
const confirmProofUrl = ref("")
const confirmProofFileName = ref("")

const shortageCloseTarget = ref(null)
const shortageCloseReason = ref("")
const shortageCloseError = ref("")
const shortageClosing = ref(false)

let listSeq = 0
let metaSeq = 0
let submitSeq = 0
let detailSeq = 0
let actionSeq = 0
let hqSeq = 0
let cancelSeq = 0
let deleteSeq = 0
let confirmProofSeq = 0

const renderedOrders = computed(() => orders.value.slice(0, renderLimit.value))
const remainingOrderCount = computed(() =>
	Math.max(0, orders.value.length - renderedOrders.value.length),
)

const activeFilterCount = computed(() => {
	let count = [supplierFilter.value, paymentStatusFilter.value, dateFrom.value, dateTo.value].filter(Boolean).length
	if (hqOnly.value) count += 1
	return count
})

const cancelConfirmMessage = computed(() => {
	const target = pendingCancel.value
	if (!target) return ""
	const no = target.po_no || target.name
	if (Number(target.is_hq_order) === 1 && target.hq_sales_order) {
		return t("purchasing.poCancelHqMessage", { no, so: target.hq_sales_order })
	}
	return t("purchasing.poCancelMessage", { no })
})

const deleteConfirmMessage = computed(() => {
	const target = pendingDelete.value
	if (!target) return ""
	return t("purchasing.poDeleteMessage", { no: target.po_no || target.name })
})

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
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
	loadOrders()
}

function resetFilters() {
	statusFilter.value = ""
	supplierFilter.value = ""
	paymentStatusFilter.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	hqOnly.value = false
	filterOpen.value = false
	loadOrders()
}

async function loadMeta() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		suppliers.value = []
		products.value = []
		suppliersLoadError.value = ""
		productsLoadError.value = ""
		return
	}
	const seq = ++metaSeq
	suppliersLoadError.value = ""
	productsLoadError.value = ""
	const [supRes, prodRes] = await Promise.allSettled([
		callMethod("ropi_pos_2.api.purchasing.list_suppliers", { outlet, include_inactive: 1 }),
		callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 0 }),
	])
	if (seq !== metaSeq || activeOutlet.value !== outlet) return
	if (supRes.status === "fulfilled") {
		suppliers.value = Array.isArray(supRes.value) ? supRes.value : []
	} else {
		suppliers.value = []
		suppliersLoadError.value = supRes.reason?.message || t("purchasing.suppliersLoadFailed")
	}
	if (prodRes.status === "fulfilled") {
		products.value = Array.isArray(prodRes.value) ? prodRes.value : []
	} else {
		products.value = []
		productsLoadError.value = prodRes.reason?.message || t("purchasing.productsLoadFailed")
	}
}

async function loadOrders() {
	const outlet = activeOutlet.value
	if (!outlet) {
		listSeq += 1
		orders.value = []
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
	renderLimit.value = PAGE_BATCH
	if (notice.type === "error") clearNotice()
	try {
		const args = { outlet }
		if (statusFilter.value) args.status = statusFilter.value
		if (supplierFilter.value) args.supplier = supplierFilter.value
		if (paymentStatusFilter.value) args.payment_status = paymentStatusFilter.value
		if (dateFrom.value) args.date_from = dateFrom.value
		if (dateTo.value) args.date_to = dateTo.value
		if (hqOnly.value) args.hq_only = 1
		const rows = await callMethod("ropi_pos_2.api.purchasing.list_purchase_orders", args)
		if (seq !== listSeq || activeOutlet.value !== outlet) return
		orders.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("purchasing.poLoadFailed"))
	} finally {
		if (seq === listSeq) loading.value = false
	}
}

function mergePoUpdate(updatedPo) {
	if (!updatedPo?.name) return
	const idx = orders.value.findIndex((row) => row.name === updatedPo.name)
	if (idx >= 0) {
		const { items: _items, receipts: _receipts, payments: _payments, ...header } = updatedPo
		orders.value.splice(idx, 1, { ...orders.value[idx], ...header })
	}
	if (detailData.value?.name === updatedPo.name) {
		detailData.value = updatedPo
	}
}

function openCreateDialog() {
	submitSeq += 1
	editingPo.value = null
	revisingPo.value = false
	formError.value = ""
	formSuccess.value = ""
	submitting.value = false
	submittingMode.value = ""
	formOpen.value = true
}

function openEditFromDetail(po) {
	if (!po?.name || po.status !== "Draft") return
	submitSeq += 1
	closeDetailDialog()
	editingPo.value = po
	revisingPo.value = false
	formError.value = ""
	formSuccess.value = ""
	submitting.value = false
	submittingMode.value = ""
	formOpen.value = true
}

function openReviseFromDetail(po) {
	if (!po?.name || po.status !== "Ordered") return
	submitSeq += 1
	closeDetailDialog()
	editingPo.value = po
	revisingPo.value = true
	formError.value = ""
	formSuccess.value = ""
	submitting.value = false
	submittingMode.value = ""
	formOpen.value = true
}

function closeFormDialog({ force = false } = {}) {
	if (!force && submitting.value) return
	submitSeq += 1
	submitting.value = false
	submittingMode.value = ""
	formError.value = ""
	formSuccess.value = ""
	editingPo.value = null
	revisingPo.value = false
	formOpen.value = false
}

async function handleSavePo(data) {
	if (submitting.value) return
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const isRevise = revisingPo.value
	const seq = ++submitSeq
	submitting.value = true
	submittingMode.value = isRevise ? "revise" : "draft"
	formError.value = ""
	formSuccess.value = ""
	try {
		if (isRevise) {
			const result = await callMethod("ropi_pos_2.api.purchasing.revise_purchase_order", {
				outlet,
				data,
			})
			if (seq !== submitSeq || activeOutlet.value !== outlet) return
			closeFormDialog({ force: true })
			const poNo = result?.po_no || data.name || ""
			if (result?.hq_sales_order) {
				setNotice("success", t("purchasing.poRevisedWithSo", { no: poNo, so: result.hq_sales_order }))
			} else {
				setNotice("success", t("purchasing.poRevised", { no: poNo }))
			}
			await loadOrders()
			return
		}
		const result = await callMethod("ropi_pos_2.api.purchasing.save_purchase_order", {
			outlet,
			data,
		})
		if (seq !== submitSeq || activeOutlet.value !== outlet) return
		editingPo.value = result
		formSuccess.value = t("purchasing.poDraftSavedHint", {
			no: result?.po_no || result?.name || "",
		})
		await loadOrders()
	} catch (error) {
		if (seq !== submitSeq || activeOutlet.value !== outlet) return
		formError.value = error?.message || t("purchasing.poSaveFailed")
	} finally {
		if (seq === submitSeq) {
			submitting.value = false
			submittingMode.value = ""
		}
	}
}

function notifyOrderedResult(result, fallbackNo, fallbackKey) {
	const no = result?.po_no || fallbackNo
	if (Number(result?.is_hq_order) === 1 && result?.hq_sync_status === "Synced" && result?.hq_sales_order) {
		setNotice("success", t("purchasing.poOrderedWithSo", { no, so: result.hq_sales_order }))
		return
	}
	if (Number(result?.is_hq_order) === 1 && result?.hq_sync_status === "Failed") {
		setNotice(
			"warning",
			t("purchasing.poOrderedSyncFailed", { no, error: result.hq_sync_error || "-" }),
		)
		return
	}
	setNotice("success", t(fallbackKey, { no }))
}

async function handleOrderSavedPo(poName) {
	if (submitting.value || !poName) return
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const seq = ++submitSeq
	submitting.value = true
	submittingMode.value = "order"
	formError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.submit_purchase_order", {
			outlet,
			name: poName,
		})
		if (seq !== submitSeq || activeOutlet.value !== outlet) return
		closeFormDialog({ force: true })
		notifyOrderedResult(result, poName, "purchasing.poOrdered")
		await loadOrders()
	} catch (error) {
		if (seq !== submitSeq || activeOutlet.value !== outlet) return
		formError.value = error?.message || t("purchasing.poActionFailed")
	} finally {
		if (seq === submitSeq) {
			submitting.value = false
			submittingMode.value = ""
		}
	}
}

async function openDetailDialog(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) return
	const seq = ++detailSeq
	detailTarget.value = row
	detailData.value = null
	detailError.value = ""
	hqActionError.value = ""
	detailLoading.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.get_purchase_order", {
			outlet,
			name: row.name,
		})
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailData.value = result
		if (shouldAutoPullHqStatus(result)) {
			void silentAutoPullHqStatus(outlet, result, seq)
		}
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailError.value = error?.message || t("purchasing.poDetailLoadFailed")
	} finally {
		if (seq === detailSeq) detailLoading.value = false
	}
}

function shouldAutoPullHqStatus(po) {
	if (
		!po ||
		po.status !== "Ordered" ||
		!Number(po.is_hq_order) ||
		!po.hq_sales_order ||
		po.hq_sync_status !== "Synced"
	) {
		return false
	}
	const rawTs = po.hq_last_synced_at
	if (!rawTs) return true
	const parsed = Date.parse(String(rawTs).replace(" ", "T"))
	if (!Number.isFinite(parsed)) return true
	return Date.now() - parsed > 30_000
}

async function silentAutoPullHqStatus(outlet, po, openSeq) {
	try {
		const res = await callMethod("ropi_pos_2.api.purchasing.pull_hq_po_status", {
			outlet,
			name: po.name,
		})
		if (openSeq !== detailSeq || activeOutlet.value !== outlet) return
		if (res?.po) mergePoUpdate(res.po)
	} catch {
		// Silent background refresh; manual button remains available for explicit feedback.
	}
}

function openConfirmReceiptDialog(po) {
	if (!po?.name) return
	confirmProofSeq += 1
	confirmReceiptPo.value = po
	confirmReceiptError.value = ""
	confirmProofUploading.value = false
	confirmProofUrl.value = ""
	confirmProofFileName.value = ""
	confirmReceiptSubmitting.value = false
}

function closeConfirmReceiptDialog({ force = false } = {}) {
	if (!force && (confirmReceiptSubmitting.value || confirmProofUploading.value)) return
	confirmProofSeq += 1
	confirmReceiptPo.value = null
	confirmReceiptError.value = ""
	confirmProofUploading.value = false
	confirmProofUrl.value = ""
	confirmProofFileName.value = ""
	confirmReceiptSubmitting.value = false
}

function clearConfirmProof() {
	confirmProofSeq += 1
	confirmProofUploading.value = false
	confirmProofUrl.value = ""
	confirmProofFileName.value = ""
}

async function handleConfirmProofUpload(file) {
	const outlet = activeOutlet.value
	const target = confirmReceiptPo.value
	if (!outlet || !target?.supplier || confirmReceiptSubmitting.value) return
	const seq = ++confirmProofSeq
	confirmProofUploading.value = true
	confirmReceiptError.value = ""
	try {
		const result = await uploadFile("ropi_pos_2.api.catalog.upload_media", file, {
			outlet,
			purpose: "proof",
			attached_to_doctype: "POS 2 Supplier",
			attached_to_name: target.supplier,
		})
		if (seq !== confirmProofSeq || activeOutlet.value !== outlet) return
		const safeUrl = safeProofUrl(result?.file_url)
		if (!safeUrl) {
			confirmReceiptError.value = t("purchasing.proofNoUrl")
			return
		}
		confirmProofUrl.value = safeUrl
		confirmProofFileName.value = result?.file_name || file.name || safeUrl
	} catch (error) {
		if (seq !== confirmProofSeq || activeOutlet.value !== outlet) return
		confirmReceiptError.value = error?.message || t("purchasing.proofUploadFailed")
	} finally {
		if (seq === confirmProofSeq) confirmProofUploading.value = false
	}
}

async function handleConfirmReceiptSubmit(data) {
	const outlet = activeOutlet.value
	const target = confirmReceiptPo.value
	if (!outlet || !target?.name || confirmReceiptSubmitting.value || confirmProofUploading.value) return
	confirmReceiptSubmitting.value = true
	confirmReceiptError.value = ""
	try {
		const rcpt = await callMethod("ropi_pos_2.api.purchasing.create_purchase_receipt", {
			outlet,
			data,
		})
		closeConfirmReceiptDialog({ force: true })
		setNotice("success", t("purchasing.confirmReceiptSuccess", { no: rcpt?.receipt_no || rcpt?.name || "" }))
		const refreshed = await callMethod("ropi_pos_2.api.purchasing.get_purchase_order", {
			outlet,
			name: target.name,
		})
		if (refreshed) mergePoUpdate(refreshed)
		await loadOrders()
	} catch (error) {
		confirmReceiptError.value = error?.message || t("purchasing.receiptSaveFailed")
	} finally {
		confirmReceiptSubmitting.value = false
	}
}

function openCloseShortageDialog(po) {
	if (!po?.name) return
	shortageCloseTarget.value = po
	shortageCloseReason.value = ""
	shortageCloseError.value = ""
	shortageClosing.value = false
}

function closeShortageDialog({ force = false } = {}) {
	if (!force && shortageClosing.value) return
	shortageCloseTarget.value = null
	shortageCloseReason.value = ""
	shortageCloseError.value = ""
	shortageClosing.value = false
}

async function confirmCloseShortage() {
	const outlet = activeOutlet.value
	const target = shortageCloseTarget.value
	if (!outlet || !target?.name || shortageClosing.value) return
	const reason = shortageCloseReason.value.trim()
	if (!reason) {
		shortageCloseError.value = t("purchasing.closeShortageReasonRequired")
		return
	}
	shortageClosing.value = true
	shortageCloseError.value = ""
	try {
		const updated = await callMethod("ropi_pos_2.api.purchasing.close_po_with_shortage", {
			outlet,
			name: target.name,
			reason,
		})
		closeShortageDialog({ force: true })
		mergePoUpdate(updated)
		setNotice("success", t("purchasing.closeShortageSuccess", { no: updated?.po_no || target.po_no || target.name }))
		await loadOrders()
	} catch (error) {
		shortageCloseError.value = error?.message || t("purchasing.poActionFailed")
	} finally {
		shortageClosing.value = false
	}
}

function closeDetailDialog() {
	detailSeq += 1
	detailTarget.value = null
	detailData.value = null
	detailError.value = ""
	hqActionError.value = ""
	detailLoading.value = false
}

async function submitDraftPo(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name || actionBusyName.value || hqBusyName.value) return
	const seq = ++actionSeq
	actionBusyName.value = row.name
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.submit_purchase_order", {
			outlet,
			name: row.name,
		})
		if (seq !== actionSeq || activeOutlet.value !== outlet) return
		mergePoUpdate(result)
		notifyOrderedResult(result, row.po_no || row.name, "purchasing.poSubmitted")
		await loadOrders()
	} catch (error) {
		if (seq !== actionSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("purchasing.poActionFailed"))
	} finally {
		if (seq === actionSeq) actionBusyName.value = ""
	}
}

function requestDelete(row) {
	deleteSeq += 1
	pendingDelete.value = row
}

function closeDeleteDialog({ force = false } = {}) {
	if (!force && deleting.value) return
	deleteSeq += 1
	deleting.value = false
	pendingDelete.value = null
}

async function confirmDelete() {
	const target = pendingDelete.value
	const outlet = activeOutlet.value
	if (!target || !outlet || deleting.value) return
	const seq = ++deleteSeq
	deleting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.delete_purchase_order", {
			outlet,
			name: target.name,
		})
		if (seq !== deleteSeq || activeOutlet.value !== outlet) return
		closeDeleteDialog({ force: true })
		if (detailTarget.value?.name === target.name) closeDetailDialog()
		if (editingPo.value?.name === target.name) closeFormDialog({ force: true })
		orders.value = orders.value.filter((row) => row.name !== target.name)
		setNotice("success", t("purchasing.poDeleted", { no: result?.po_no || target.po_no || target.name }))
		await loadOrders()
	} catch (error) {
		if (seq !== deleteSeq || activeOutlet.value !== outlet) return
		closeDeleteDialog({ force: true })
		setNotice("error", error?.message || t("purchasing.poActionFailed"))
	} finally {
		if (seq === deleteSeq) deleting.value = false
	}
}

function requestCancel(row) {
	cancelSeq += 1
	pendingCancel.value = row
}

function closeCancelDialog({ force = false } = {}) {
	if (!force && cancelling.value) return
	cancelSeq += 1
	cancelling.value = false
	pendingCancel.value = null
}

async function confirmCancel() {
	const target = pendingCancel.value
	const outlet = activeOutlet.value
	if (!target || !outlet || cancelling.value) return
	const seq = ++cancelSeq
	cancelling.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.cancel_purchase_order", {
			outlet,
			name: target.name,
		})
		if (seq !== cancelSeq || activeOutlet.value !== outlet) return
		closeCancelDialog({ force: true })
		mergePoUpdate(result)
		setNotice("success", t("purchasing.poCancelled", { no: result?.po_no || target.po_no || target.name }))
		await loadOrders()
	} catch (error) {
		if (seq !== cancelSeq || activeOutlet.value !== outlet) return
		closeCancelDialog({ force: true })
		setNotice("error", error?.message || t("purchasing.poActionFailed"))
	} finally {
		if (seq === cancelSeq) cancelling.value = false
	}
}

async function runSyncToHq(po) {
	const outlet = activeOutlet.value
	if (!outlet || !po?.name || hqBusyName.value) return
	const seq = ++hqSeq
	hqBusyName.value = po.name
	if (detailTarget.value?.name === po.name) hqActionError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.sync_po_to_hq", {
			outlet,
			name: po.name,
		})
		if (seq !== hqSeq || activeOutlet.value !== outlet) return
		if (result?.po) mergePoUpdate(result.po)
		const poNo = result?.po?.po_no || po.po_no || po.name
		if (result?.synced) {
			const soNo = result?.po?.hq_sales_order || "-"
			const key = result.already_existed ? "purchasing.hqSyncAlreadyExisted" : "purchasing.hqSyncSuccess"
			setNotice("success", t(key, { no: poNo, so: soNo }))
		} else {
			const msg = result?.error || result?.po?.hq_sync_error || t("purchasing.poActionFailed")
			if (detailTarget.value?.name === po.name) hqActionError.value = msg
			setNotice("error", t("purchasing.hqSyncFailed", { no: poNo, error: msg }))
		}
	} catch (error) {
		if (seq !== hqSeq || activeOutlet.value !== outlet) return
		const msg = error?.message || t("purchasing.poActionFailed")
		if (detailTarget.value?.name === po.name) hqActionError.value = msg
		setNotice("error", t("purchasing.hqSyncFailed", { no: po.po_no || po.name, error: msg }))
	} finally {
		if (seq === hqSeq) hqBusyName.value = ""
	}
}

async function runPullHqStatus(po) {
	const outlet = activeOutlet.value
	if (!outlet || !po?.name || hqBusyName.value) return
	const seq = ++hqSeq
	hqBusyName.value = po.name
	if (detailTarget.value?.name === po.name) hqActionError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.pull_hq_po_status", {
			outlet,
			name: po.name,
		})
		if (seq !== hqSeq || activeOutlet.value !== outlet) return
		if (result?.po) mergePoUpdate(result.po)
		const poNo = result?.po?.po_no || po.po_no || po.name
		if (result?.synced) {
			setNotice("success", t("purchasing.hqPullSuccess", { no: poNo }))
		} else {
			const msg = result?.error || result?.po?.hq_sync_error || t("purchasing.poActionFailed")
			if (detailTarget.value?.name === po.name) hqActionError.value = msg
			setNotice("error", t("purchasing.hqPullFailed", { no: poNo, error: msg }))
		}
	} catch (error) {
		if (seq !== hqSeq || activeOutlet.value !== outlet) return
		const msg = error?.message || t("purchasing.poActionFailed")
		if (detailTarget.value?.name === po.name) hqActionError.value = msg
		setNotice("error", t("purchasing.hqPullFailed", { no: po.po_no || po.name, error: msg }))
	} finally {
		if (seq === hqSeq) hqBusyName.value = ""
	}
}

function resetOutletState() {
	listSeq += 1
	metaSeq += 1
	actionSeq += 1
	hqSeq += 1
	orders.value = []
	suppliers.value = []
	products.value = []
	suppliersLoadError.value = ""
	productsLoadError.value = ""
	supplierFilter.value = ""
	loading.value = false
	filterOpen.value = false
	actionBusyName.value = ""
	hqBusyName.value = ""
	closeFormDialog({ force: true })
	closeDetailDialog()
	closeDeleteDialog({ force: true })
	closeCancelDialog({ force: true })
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadMeta()
		loadOrders()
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
.count-caption {
	margin: 0;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.po-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.po-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.po-card:active {
	background: #f8fafc;
}
.po-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.po-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
	min-width: 0;
}
.po-no {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.po-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
	font-size: 13px;
	color: #475569;
}
.po-supplier {
	font-weight: 500;
	color: #334155;
	overflow-wrap: anywhere;
}
.po-chips {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	margin-top: 2px;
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
.meta-pill.is-hq {
	background: #eaf2fb;
	color: #0369a1;
}
.po-side {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-shrink: 0;
}
.po-amounts {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.po-total {
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
.po-outstanding {
	font-size: 12px;
	font-weight: 600;
	color: #b45309;
	white-space: nowrap;
}
.row-chevron {
	width: 22px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #64748b;
}
.row-chevron .ms {
	font-size: 20px;
}
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}
.filter-fields {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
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
	user-select: none;
	-webkit-user-select: none;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.action-btn,
.control-btn,
.field-control {
	min-height: 40px;
}
.control-btn {
	min-width: 40px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.dialog-stack {
	display: flex;
	flex-direction: column;
	gap: 12px;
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
@media (hover: hover) and (pointer: fine) {
	.po-card:hover {
		border-color: #bfdbfe;
		background: #fbfdff;
	}
}
@media (pointer: coarse) {
	.field-control,
	.form-textarea {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.action-btn,
	.control-btn,
	.field-control,
	.checkbox-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media (max-width: 540px) {
	.po-card {
		flex-direction: column;
		align-items: stretch;
		gap: 10px;
		padding: 12px 14px;
	}
	.po-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
	.po-amounts {
		align-items: flex-start;
	}
}
</style>
