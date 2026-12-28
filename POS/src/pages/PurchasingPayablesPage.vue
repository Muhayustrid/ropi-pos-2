<template>
	<section class="purchasing-page">
		<PageHeader title="purchasing.payablesTitle" />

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
			<div class="stats-grid">
				<StatCard
					data-stat-billed
					icon="receipt_long"
					tone="primary"
					:label="t('purchasing.statBilled')"
					:value="formatRupiah(summary.total_billed)"
				/>
				<StatCard
					data-stat-paid
					icon="check_circle"
					tone="success"
					:label="t('purchasing.statPaid')"
					:value="formatRupiah(summary.total_paid)"
				/>
				<StatCard
					data-stat-outstanding
					icon="account_balance_wallet"
					tone="danger"
					:label="t('purchasing.statOutstanding')"
					:value="formatRupiah(summary.total_outstanding)"
				/>
				<StatCard
					data-stat-unpaid
					icon="pending_actions"
					tone="warning"
					:label="t('purchasing.statUnpaidCount')"
					:value="formatQuantity(summary.unpaid_count)"
				/>
			</div>

			<div class="page-tabs" role="tablist" :aria-label="t('purchasing.tabsLabel')">
				<button
					:id="`${uid}-tab-payables`"
					ref="payablesTabBtn"
					type="button"
					role="tab"
					data-tab="payables"
					class="tab-btn"
					:class="{ active: activeTab === 'payables' }"
					:aria-selected="String(activeTab === 'payables')"
					:tabindex="activeTab === 'payables' ? 0 : -1"
					:aria-controls="`${uid}-panel-payables`"
					@click="selectTab('payables')"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">account_balance_wallet</span>
					<span>{{ t("purchasing.tabPayables") }}</span>
				</button>
				<button
					:id="`${uid}-tab-payments`"
					ref="paymentsTabBtn"
					type="button"
					role="tab"
					data-tab="payments"
					class="tab-btn"
					:class="{ active: activeTab === 'payments' }"
					:aria-selected="String(activeTab === 'payments')"
					:tabindex="activeTab === 'payments' ? 0 : -1"
					:aria-controls="`${uid}-panel-payments`"
					@click="selectTab('payments')"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">payments</span>
					<span>{{ t("purchasing.tabPayments") }}</span>
				</button>
			</div>

			<div
				v-show="activeTab === 'payables'"
				:id="`${uid}-panel-payables`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-payables`"
			>
				<FilterBar
					v-model:open="payablesFilterOpen"
					:filter-count="payablesFilterCount"
					@apply="applyPayablesFilters"
					@reset="resetPayablesFilters"
				>
					<template #search>
						<div class="toolbar-select-wrap">
							<label :for="`${uid}-pay-sup`" class="sr-only">
								{{ t("purchasing.filterSupplier") }}
							</label>
							<select
								:id="`${uid}-pay-sup`"
								v-model="payablesSupplier"
								class="form-input form-select field-control"
								data-filter-payables-supplier
								@change="loadPayables"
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
									v-model="payablesPaymentStatus"
									class="form-input form-select field-control"
									data-filter-payables-status
								>
									<option value="">{{ t("purchasing.allPaymentStatuses") }}</option>
									<option value="Belum Dibayar">{{ t("purchasing.payUnpaid") }}</option>
									<option value="Sebagian">{{ t("purchasing.payPartial") }}</option>
									<option value="Lunas">{{ t("purchasing.payPaid") }}</option>
								</select>
							</div>
							<label class="checkbox-control">
								<input v-model="includePaid" type="checkbox" data-filter-include-paid />
								<span>{{ t("purchasing.filterIncludePaid") }}</span>
							</label>
						</div>
					</template>
					<template #actions>
						<button
							type="button"
							class="btn btn-secondary btn-icon control-btn"
							:aria-label="t('common.refresh')"
							:disabled="payablesLoading"
							@click="loadPayables"
						>
							<span class="ms" aria-hidden="true">refresh</span>
						</button>
					</template>
				</FilterBar>

				<div v-if="payablesLoading" class="panel-card loading-box">{{ t("common.loading") }}</div>
				<div v-else-if="!payableRows.length" class="panel-card">
					<EmptyState
						icon="check_circle"
						:title="t('purchasing.emptyPayablesTitle')"
						:message="t('purchasing.emptyPayablesBody')"
					/>
				</div>
				<div v-else class="card-list">
					<article
						v-for="row in payableRows"
						:key="row.row_key"
						class="panel-card pay-card"
					>
						<div class="pay-main">
							<div class="pay-head">
								<strong class="cell-primary tabular-nums">{{ row.doc_no || row.name }}</strong>
								<StatusBadge
									:label="payableDoctypeLabel(row.doctype)"
									:tone="row.doctype === 'POS 2 Purchase Receipt' ? 'gray' : 'primary'"
								/>
								<StatusBadge
									:label="paymentStatusMeta(row.payment_status).label"
									:tone="paymentStatusMeta(row.payment_status).tone"
								/>
							</div>
							<div class="pay-meta">
								<span>{{ row.supplier_name || row.supplier }}</span>
								<span class="tabular-nums">{{ formatPurchasingDate(row.doc_date) }}</span>
							</div>
							<div class="pay-chips tabular-nums">
								<span class="meta-pill">
									{{ t("purchasing.colGrandTotal") }}: {{ formatRupiah(row.grand_total) }}
								</span>
								<span class="meta-pill">
									{{ t("purchasing.colPaidAmount") }}: {{ formatRupiah(row.paid_amount) }}
								</span>
							</div>
						</div>
						<div class="pay-side">
							<div class="pay-amounts tabular-nums">
								<span class="pay-amt-label">{{ t("purchasing.colOutstanding") }}</span>
								<strong class="cell-primary">{{ formatRupiah(row.outstanding_amount) }}</strong>
							</div>
							<button
								v-if="Number(row.outstanding_amount) > 0"
								type="button"
								class="btn btn-primary action-btn row-btn"
								:data-pay-doc="row.row_key"
								@click="openPaymentDialog(row)"
							>
								<span class="ms" aria-hidden="true">payment</span>
								<span>{{ t("purchasing.recordPayment") }}</span>
							</button>
							<span v-else class="muted-dash">-</span>
						</div>
					</article>
				</div>
			</div>

			<div
				v-show="activeTab === 'payments'"
				:id="`${uid}-panel-payments`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-payments`"
			>
				<FilterBar
					v-model:open="paymentsFilterOpen"
					:filter-count="paymentsFilterCount"
					@apply="applyPaymentsFilters"
					@reset="resetPaymentsFilters"
				>
					<template #search>
						<div class="toolbar-select-wrap">
							<label :for="`${uid}-pmt-sup`" class="sr-only">
								{{ t("purchasing.filterSupplier") }}
							</label>
							<select
								:id="`${uid}-pmt-sup`"
								v-model="paymentsSupplier"
								class="form-input form-select field-control"
								data-filter-payments-supplier
								@change="loadPayments"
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
								<label :for="`${uid}-pmt-from`" class="form-label">
									{{ t("inventory.filterDateFrom") }}
								</label>
								<input
									:id="`${uid}-pmt-from`"
									v-model="paymentsDateFrom"
									type="date"
									class="form-input field-control"
									data-filter-payments-date-from
								/>
							</div>
							<div class="form-field">
								<label :for="`${uid}-pmt-to`" class="form-label">
									{{ t("inventory.filterDateTo") }}
								</label>
								<input
									:id="`${uid}-pmt-to`"
									v-model="paymentsDateTo"
									type="date"
									class="form-input field-control"
									data-filter-payments-date-to
								/>
							</div>
						</div>
					</template>
					<template #actions>
						<button
							type="button"
							class="btn btn-secondary btn-icon control-btn"
							:aria-label="t('common.refresh')"
							:disabled="paymentsLoading"
							@click="loadPayments"
						>
							<span class="ms" aria-hidden="true">refresh</span>
						</button>
					</template>
				</FilterBar>

				<div v-if="paymentsLoading" class="panel-card loading-box">{{ t("common.loading") }}</div>
				<div v-else-if="!paymentRows.length" class="panel-card">
					<EmptyState
						icon="payments"
						:title="t('purchasing.emptyPaymentsTitle')"
						:message="t('purchasing.emptyPaymentsBody')"
					/>
				</div>
				<div v-else class="card-list">
					<article v-for="row in paymentRows" :key="row.name" class="panel-card pay-card">
						<div class="pay-main">
							<div class="pay-head">
								<strong class="cell-primary tabular-nums">{{ row.payment_no || row.name }}</strong>
								<span v-if="row.payment_method_name" class="meta-pill">
									{{ row.payment_method_name }}
								</span>
							</div>
							<div class="pay-meta">
								<span>{{ row.supplier_name || row.supplier }}</span>
								<span class="tabular-nums">{{ formatPurchasingDate(row.payment_date) }}</span>
								<span class="tabular-nums">{{ formatPaymentTarget(row) }}</span>
								<span v-if="row.reference_no" class="tabular-nums">Ref: {{ row.reference_no }}</span>
							</div>
						</div>
						<div class="pay-side">
							<strong class="cell-primary tabular-nums">{{ formatRupiah(row.amount) }}</strong>
							<a
								v-if="safeProofUrl(row.proof_file)"
								:href="safeProofUrl(row.proof_file)"
								target="_blank"
								rel="noopener noreferrer"
								class="proof-link"
								data-proof-link
							>
								<span class="ms" aria-hidden="true">open_in_new</span>
								<span>{{ t("purchasing.viewProof") }}</span>
							</a>
						</div>
					</article>
				</div>
			</div>
		</template>

		<PaymentCreateDialog
			v-if="paymentTarget"
			:target="paymentTarget"
			:payment-methods="paymentMethods"
			:submitting="submitting"
			:uploading-proof="uploadingProof"
			:proof-url="proofUrl"
			:proof-file-name="proofFileName"
			:form-error="formError"
			@upload-proof="handleUploadProof"
			@clear-proof="clearProof"
			@clear-error="formError = ''"
			@submit="handleCreatePayment"
			@close="closePaymentDialog"
		/>
	</section>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import { callMethod, uploadFile } from "@/api/client"
import PaymentCreateDialog from "@/components/purchasing/PaymentCreateDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import {
	formatPurchasingDate,
	payableDoctypeLabel,
	paymentStatusMeta,
	poStatusMeta,
	receiptDocStatusMeta,
	safeProofUrl,
} from "@/utils/purchasingHelpers"

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("payables")
const payablesTabBtn = ref(null)
const paymentsTabBtn = ref(null)
const suppliers = ref([])
const paymentMethods = ref([])
const notice = reactive({ type: "info", message: "" })

const payableItems = ref([])
const summary = ref(emptySummary())
const payablesLoading = ref(false)
const payablesFilterOpen = ref(false)
const payablesSupplier = ref("")
const payablesPaymentStatus = ref("")
const includePaid = ref(false)

const paymentRows = ref([])
const paymentsLoading = ref(false)
const paymentsFilterOpen = ref(false)
const paymentsSupplier = ref("")
const paymentsDateFrom = ref("")
const paymentsDateTo = ref("")
let paymentsLoaded = false

const paymentTarget = ref(null)
const submitting = ref(false)
const uploadingProof = ref(false)
const proofUrl = ref("")
const proofFileName = ref("")
const formError = ref("")

let payablesSeq = 0
let paymentsSeq = 0
let metaSeq = 0
let dialogSeq = 0
let proofSeq = 0
let submitSeq = 0

const payableRows = computed(() =>
	payableItems.value.map((row) => ({ ...row, row_key: `${row.doctype}:${row.name}` })),
)

const payableColumns = computed(() => [
	{ key: "doc_no", label: t("purchasing.colDocNo") },
	{ key: "doctype", label: t("purchasing.colDocType") },
	{ key: "doc_date", label: t("purchasing.colDocDate") },
	{ key: "supplier_name", label: t("purchasing.colSupplier") },
	{ key: "status", label: t("common.status") },
	{ key: "payment_status", label: t("purchasing.colPaymentStatus") },
	{ key: "grand_total", label: t("purchasing.colGrandTotal"), class: "text-right" },
	{ key: "paid_amount", label: t("purchasing.colPaidAmount"), class: "text-right" },
	{ key: "outstanding_amount", label: t("purchasing.colOutstanding"), class: "text-right" },
	{ key: "actions", label: t("common.actions"), class: "text-right" },
])

const paymentColumns = computed(() => [
	{ key: "payment_no", label: t("purchasing.colPaymentNo") },
	{ key: "payment_date", label: t("purchasing.colPaymentDate") },
	{ key: "supplier_name", label: t("purchasing.colSupplier") },
	{ key: "target_doc", label: t("purchasing.colTargetDoc") },
	{ key: "payment_method_name", label: t("purchasing.colPaymentMethod") },
	{ key: "reference_no", label: t("purchasing.colReferenceNo") },
	{ key: "amount", label: t("purchasing.colAmount"), class: "text-right" },
	{ key: "proof_file", label: t("purchasing.colProof") },
])

const payablesFilterCount = computed(() => {
	let count = payablesPaymentStatus.value ? 1 : 0
	if (includePaid.value) count += 1
	return count
})

const paymentsFilterCount = computed(() =>
	[paymentsDateFrom.value, paymentsDateTo.value].filter(Boolean).length,
)

function emptySummary() {
	return { total_billed: 0, total_paid: 0, total_outstanding: 0, unpaid_count: 0 }
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function formatPaymentTarget(row) {
	const parts = [row.po_no || row.purchase_order, row.receipt_no || row.purchase_receipt].filter(Boolean)
	return parts.length ? parts.join(" · ") : "-"
}

function selectTab(tab) {
	payablesFilterOpen.value = false
	paymentsFilterOpen.value = false
	activeTab.value = tab
	if (tab === "payments" && !paymentsLoaded) {
		loadPayments()
	}
}

function onTabKeydown(event) {
	const tabs = ["payables", "payments"]
	const idx = tabs.indexOf(activeTab.value)
	let next = -1
	if (event.key === "ArrowRight") next = (idx + 1) % tabs.length
	else if (event.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length
	else if (event.key === "Home") next = 0
	else if (event.key === "End") next = tabs.length - 1
	if (next < 0) return
	event.preventDefault()
	const targetTab = tabs[next]
	selectTab(targetTab)
	const btn = targetTab === "payables" ? payablesTabBtn.value : paymentsTabBtn.value
	btn?.focus()
}

function applyPayablesFilters() {
	payablesFilterOpen.value = false
	loadPayables()
}

function resetPayablesFilters() {
	payablesSupplier.value = ""
	payablesPaymentStatus.value = ""
	includePaid.value = false
	payablesFilterOpen.value = false
	loadPayables()
}

function applyPaymentsFilters() {
	paymentsFilterOpen.value = false
	loadPayments()
}

function resetPaymentsFilters() {
	paymentsSupplier.value = ""
	paymentsDateFrom.value = ""
	paymentsDateTo.value = ""
	paymentsFilterOpen.value = false
	loadPayments()
}

async function loadMeta() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		suppliers.value = []
		paymentMethods.value = []
		return
	}
	const seq = ++metaSeq
	const [supRes, methodRes] = await Promise.allSettled([
		callMethod("ropi_pos_2.api.purchasing.list_suppliers", { outlet, include_inactive: 1 }),
		callMethod("ropi_pos_2.api.catalog.list_payment_methods", { outlet, include_inactive: 0 }),
	])
	if (seq !== metaSeq || activeOutlet.value !== outlet) return
	if (supRes.status === "fulfilled") {
		suppliers.value = Array.isArray(supRes.value) ? supRes.value : []
	} else {
		suppliers.value = []
		setNotice("error", supRes.reason?.message || t("purchasing.suppliersLoadFailed"))
	}
	if (methodRes.status === "fulfilled") {
		paymentMethods.value = Array.isArray(methodRes.value) ? methodRes.value : []
	} else {
		paymentMethods.value = []
		if (supRes.status === "fulfilled") {
			setNotice("warning", methodRes.reason?.message || t("purchasing.methodsLoadFailed"))
		}
	}
}

async function loadPayables({ preserveNotice = false } = {}) {
	const outlet = activeOutlet.value
	if (!outlet) {
		payablesSeq += 1
		payableItems.value = []
		summary.value = emptySummary()
		payablesLoading.value = false
		return
	}
	const effectiveIncludePaid = includePaid.value || payablesPaymentStatus.value === "Lunas"
	const seq = ++payablesSeq
	payablesLoading.value = true
	if (!preserveNotice && notice.type === "error") clearNotice()
	try {
		const args = { outlet, include_paid: effectiveIncludePaid ? 1 : 0 }
		if (payablesSupplier.value) args.supplier = payablesSupplier.value
		if (payablesPaymentStatus.value) args.payment_status = payablesPaymentStatus.value
		const result = await callMethod("ropi_pos_2.api.purchasing.list_payables", args)
		if (seq !== payablesSeq || activeOutlet.value !== outlet) return
		payableItems.value = Array.isArray(result?.items) ? result.items : []
		summary.value = { ...emptySummary(), ...(result?.summary || {}) }
	} catch (error) {
		if (seq !== payablesSeq || activeOutlet.value !== outlet) return
		if (!preserveNotice) {
			setNotice("error", error?.message || t("purchasing.payablesLoadFailed"))
		}
	} finally {
		if (seq === payablesSeq) payablesLoading.value = false
	}
}

async function loadPayments({ preserveNotice = false } = {}) {
	const outlet = activeOutlet.value
	if (!outlet) {
		paymentsSeq += 1
		paymentRows.value = []
		paymentsLoading.value = false
		return
	}
	const rangeError = validateDateRange(paymentsDateFrom.value, paymentsDateTo.value)
	if (rangeError) {
		paymentsSeq += 1
		paymentsLoading.value = false
		if (!preserveNotice) {
			setNotice("error", rangeError)
		}
		return
	}
	const seq = ++paymentsSeq
	paymentsLoading.value = true
	if (!preserveNotice && notice.type === "error") clearNotice()
	try {
		const args = { outlet }
		if (paymentsSupplier.value) args.supplier = paymentsSupplier.value
		if (paymentsDateFrom.value) args.date_from = paymentsDateFrom.value
		if (paymentsDateTo.value) args.date_to = paymentsDateTo.value
		const rows = await callMethod("ropi_pos_2.api.purchasing.list_purchase_payments", args)
		if (seq !== paymentsSeq || activeOutlet.value !== outlet) return
		paymentRows.value = Array.isArray(rows) ? rows : []
		paymentsLoaded = true
	} catch (error) {
		if (seq !== paymentsSeq || activeOutlet.value !== outlet) return
		if (!preserveNotice) {
			setNotice("error", error?.message || t("purchasing.paymentsLoadFailed"))
		}
	} finally {
		if (seq === paymentsSeq) paymentsLoading.value = false
	}
}

function openPaymentDialog(row) {
	dialogSeq += 1
	proofSeq += 1
	submitSeq += 1
	paymentTarget.value = row
	proofUrl.value = ""
	proofFileName.value = ""
	formError.value = ""
	uploadingProof.value = false
	submitting.value = false
}

function closePaymentDialog({ force = false } = {}) {
	if (!force && (submitting.value || uploadingProof.value)) return
	dialogSeq += 1
	proofSeq += 1
	submitSeq += 1
	paymentTarget.value = null
	proofUrl.value = ""
	proofFileName.value = ""
	formError.value = ""
	uploadingProof.value = false
	submitting.value = false
}

function clearProof() {
	proofSeq += 1
	uploadingProof.value = false
	proofUrl.value = ""
	proofFileName.value = ""
}

async function handleUploadProof(file) {
	const outlet = activeOutlet.value
	const target = paymentTarget.value
	if (!outlet || !target?.supplier || submitting.value) return
	const reqDialogSeq = dialogSeq
	const seq = ++proofSeq
	uploadingProof.value = true
	formError.value = ""
	try {
		const result = await uploadFile("ropi_pos_2.api.catalog.upload_media", file, {
			outlet,
			purpose: "proof",
			attached_to_doctype: "POS 2 Supplier",
			attached_to_name: target.supplier,
		})
		if (seq !== proofSeq || reqDialogSeq !== dialogSeq || activeOutlet.value !== outlet) return
		const safeUrl = safeProofUrl(result?.file_url)
		if (!safeUrl) {
			formError.value = t("purchasing.proofNoUrl")
			return
		}
		proofUrl.value = safeUrl
		proofFileName.value = result?.file_name || file.name || safeUrl
	} catch (error) {
		if (seq !== proofSeq || reqDialogSeq !== dialogSeq || activeOutlet.value !== outlet) return
		formError.value = error?.message || t("purchasing.proofUploadFailed")
	} finally {
		if (seq === proofSeq && reqDialogSeq === dialogSeq) uploadingProof.value = false
	}
}

async function handleCreatePayment(data) {
	if (submitting.value || uploadingProof.value) return
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const reqDialogSeq = dialogSeq
	const seq = ++submitSeq
	submitting.value = true
	formError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.create_purchase_payment", {
			outlet,
			data,
		})
		if (seq !== submitSeq || reqDialogSeq !== dialogSeq || activeOutlet.value !== outlet) return
		closePaymentDialog({ force: true })
		setNotice("success", t("purchasing.paymentCreated", { no: result?.payment_no || result?.name || "" }))
		await Promise.all([
			loadPayables({ preserveNotice: true }),
			loadPayments({ preserveNotice: true }),
		])
	} catch (error) {
		if (seq !== submitSeq || reqDialogSeq !== dialogSeq || activeOutlet.value !== outlet) return
		formError.value = error?.message || t("purchasing.paymentSaveFailed")
	} finally {
		if (seq === submitSeq && reqDialogSeq === dialogSeq) submitting.value = false
	}
}

function resetOutletState() {
	payablesSeq += 1
	paymentsSeq += 1
	metaSeq += 1
	payableItems.value = []
	summary.value = emptySummary()
	payablesLoading.value = false
	payablesSupplier.value = ""
	paymentRows.value = []
	paymentsLoading.value = false
	paymentsSupplier.value = ""
	paymentsLoaded = false
	suppliers.value = []
	paymentMethods.value = []
	payablesFilterOpen.value = false
	paymentsFilterOpen.value = false
	closePaymentDialog({ force: true })
	clearNotice()
}

watch(payablesPaymentStatus, (status) => {
	if (status === "Lunas" && !includePaid.value) {
		includePaid.value = true
	}
})

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadMeta()
		loadPayables()
		if (activeTab.value === "payments") {
			loadPayments()
		}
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
.stats-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 10px;
}
.stats-grid :deep(.stat-value) {
	font-variant-numeric: tabular-nums;
	font-size: clamp(16px, 4.2vw, 20px);
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	align-self: flex-start;
}
.tab-btn {
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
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
.pay-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 14px;
}
.pay-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.pay-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.pay-meta {
	display: flex;
	align-items: center;
	gap: 4px 10px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.pay-chips {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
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
.pay-side {
	display: inline-flex;
	align-items: center;
	gap: 10px;
	flex-shrink: 0;
}
.pay-amounts {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.pay-amt-label {
	font-size: 11px;
	color: #475569;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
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
	font-size: 13px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.cell-primary {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.muted-dash {
	color: #475569;
}
.proof-link {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	min-height: 40px;
	color: var(--primary, #0070cc);
	font-size: 13px;
	font-weight: 600;
	text-decoration: none;
}
.proof-link .ms {
	font-size: 18px;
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
}
.row-btn {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	padding: 0 12px;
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
@media (hover: hover) and (pointer: fine) {
	.proof-link:hover {
		text-decoration: underline;
	}
}
@media (max-width: 1023px) {
	.stats-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 640px) {
	.page-tabs {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.tab-btn {
		min-height: 40px;
	}
	.action-btn,
	.control-btn,
	.field-control,
	.checkbox-control,
	.proof-link {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media (max-width: 560px) {
	.pay-card {
		flex-direction: column;
		align-items: stretch;
		gap: 10px;
	}
	.pay-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
	.pay-amounts {
		align-items: flex-start;
	}
}
@media (max-width: 350px) {
	.stats-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
