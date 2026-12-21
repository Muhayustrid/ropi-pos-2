<template>
	<section class="transactions-page">
		<PageHeader title="transactions.title" />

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
					data-stat-orders
					icon="receipt_long"
					tone="primary"
					:label="t('transactions.statOrders')"
					:value="formatQuantity(summary.count)"
				/>
				<StatCard
					data-stat-sales
					icon="payments"
					tone="success"
					:label="t('transactions.statSales')"
					:value="formatRupiah(summary.totalSales)"
				/>
				<StatCard
					data-stat-voids
					icon="cancel"
					tone="danger"
					:label="t('transactions.statVoids')"
					:value="formatQuantity(summary.voidCount)"
				/>
				<StatCard
					data-stat-returns
					icon="assignment_return"
					tone="warning"
					:label="t('transactions.statReturns')"
					:value="formatQuantity(summary.returnCount)"
				/>
			</div>

			<NoticeBanner
				v-if="orders.length >= 100"
				type="info"
				:inline="true"
				:dismissible="false"
				:message="t('transactions.kpiLimitNotice')"
				class="page-notice"
				data-kpi-limit-notice
			/>

			<FilterBar
				v-model:search="searchQuery"
				v-model:open="filterOpen"
				:placeholder="t('transactions.searchPlaceholder')"
				:filter-count="activeFilterCount"
				@update:search="scheduleLoad"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-date-from`" class="form-label">
								{{ t("transactions.filterDateFrom") }}
							</label>
							<input
								:id="`${uid}-date-from`"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-filter-date-from
							/>
						</div>
						<div class="form-field">
							<label :for="`${uid}-date-to`" class="form-label">
								{{ t("transactions.filterDateTo") }}
							</label>
							<input
								:id="`${uid}-date-to`"
								v-model="dateTo"
								type="date"
								class="form-input field-control"
								data-filter-date-to
							/>
						</div>
						<div class="form-field">
							<label :for="`${uid}-status`" class="form-label">
								{{ t("transactions.filterStatus") }}
							</label>
							<select
								:id="`${uid}-status`"
								v-model="statusFilter"
								class="form-input form-select field-control"
								data-filter-status
							>
								<option value="">{{ t("transactions.allStatuses") }}</option>
								<option value="Paid">{{ t("transactions.statusPaid") }}</option>
								<option value="Voided">{{ t("transactions.statusVoided") }}</option>
								<option value="Returned">{{ t("transactions.statusReturned") }}</option>
							</select>
						</div>
						<div class="form-field">
							<label :for="`${uid}-payment`" class="form-label">
								{{ t("transactions.filterPayment") }}
							</label>
							<select
								:id="`${uid}-payment`"
								v-model="paymentFilter"
								class="form-input form-select field-control"
								data-filter-payment
							>
								<option value="">{{ t("transactions.allPayments") }}</option>
								<option v-for="pm in paymentMethods" :key="pm.name" :value="pm.name">
									{{ formatOptionLabel(pm.method_name || pm.name, pm.is_active) }}
								</option>
							</select>
						</div>
					</div>
				</template>

				<template #actions>
					<button
						type="button"
						class="btn btn-secondary action-btn"
						data-export-csv
						:disabled="exporting || loading"
						@click="handleExportCsv"
					>
						<span class="ms" aria-hidden="true">download</span>
						<span>{{ exporting ? t("transactions.exporting") : t("transactions.exportCsv") }}</span>
					</button>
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

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="orders" :columns="columns" row-key="name">
					<template #cell-order_no="{ row }">
						<strong class="cell-primary tabular-nums">{{ row.order_no || row.name }}</strong>
					</template>
					<template #cell-order_datetime="{ row }">
						<span class="tabular-nums">{{ formatDateTime(row.order_datetime) || "-" }}</span>
					</template>
					<template #cell-customer_display="{ row }">
						<span>{{ formatCustomerDisplay(row) }}</span>
					</template>
					<template #cell-payment_method_name="{ row }">
						<span>{{ row.payment_method_name || row.payment_category || "-" }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="orderStatusMeta(row.status).label"
							:tone="orderStatusMeta(row.status).tone"
						/>
					</template>
					<template #cell-grand_total="{ row }">
						<span class="tabular-nums cell-primary">{{ formatRupiah(row.grand_total) }}</span>
					</template>
					<template v-if="canViewHpp" #cell-total_hpp="{ row }">
						<span class="tabular-nums">
							{{ hasMetric(row.total_hpp) ? formatRupiah(row.total_hpp) : "-" }}
						</span>
					</template>
					<template v-if="canViewHpp" #cell-gross_profit="{ row }">
						<span class="tabular-nums">
							{{ hasMetric(row.gross_profit) ? formatRupiah(row.gross_profit) : "-" }}
						</span>
					</template>
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary action-btn row-btn"
								:data-order-detail="row.name"
								:aria-label="`${t('transactions.actionDetail')} ${row.order_no || row.name}`"
								@click="openDetail(row)"
							>
								<span class="ms" aria-hidden="true">visibility</span>
								<span>{{ t("transactions.actionDetail") }}</span>
							</button>
							<button
								v-if="canShowRowVoid(row)"
								type="button"
								class="btn btn-outline action-btn row-btn danger-outline"
								:data-order-void="row.name"
								:disabled="rowActionBusy || actionSubmitting"
								:aria-label="`${t('transactions.actionVoid')} ${row.order_no || row.name}`"
								@click="openVoidFromRow(row)"
							>
								<span class="ms" aria-hidden="true">cancel</span>
								<span>{{ t("transactions.actionVoid") }}</span>
							</button>
							<button
								v-if="canShowRowReturn(row)"
								type="button"
								class="btn btn-secondary action-btn row-btn"
								:data-order-return="row.name"
								:disabled="rowActionBusy || actionSubmitting"
								:aria-label="`${t('transactions.actionReturn')} ${row.order_no || row.name}`"
								@click="openReturnFromRow(row)"
							>
								<span class="ms" aria-hidden="true">assignment_return</span>
								<span>{{ t("transactions.actionReturn") }}</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="receipt_long"
							:title="t('transactions.emptyTitle')"
							:message="t('transactions.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<OrderDetailDialog
			v-if="detailOpen"
			:order-no="detailOrderNo"
			:detail="detailData"
			:loading="detailLoading"
			:error="detailError"
			:outlet="auth.activeOutlet"
			:can-view-hpp="canViewHpp"
			:busy="actionSubmitting"
			@close="closeDetail"
			@request-void="openVoidFromDetail"
			@request-return="openReturnFromDetail"
		/>

		<OrderVoidDialog
			v-if="voidTarget"
			:order="voidTarget"
			:submitting="actionSubmitting"
			:form-error="actionError"
			@submit="handleVoidSubmit"
			@clear-error="actionError = ''"
			@close="closeVoidDialog"
		/>

		<OrderReturnDialog
			v-if="returnTarget"
			:order="returnTarget"
			:payment-methods="paymentMethods"
			:can-override-payment-method="canViewHpp"
			:submitting="actionSubmitting"
			:form-error="actionError"
			@submit="handleReturnSubmit"
			@clear-error="actionError = ''"
			@close="closeReturnDialog"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { callMethod, downloadMethodFile } from "@/api/client"
import OrderDetailDialog from "@/components/transactions/OrderDetailDialog.vue"
import OrderReturnDialog from "@/components/transactions/OrderReturnDialog.vue"
import OrderVoidDialog from "@/components/transactions/OrderVoidDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import { formatCustomerDisplay, orderStatusMeta } from "@/utils/transactionHelpers"

const MANAGER_ADMIN_ROLES = ["POS 2 Manager", "POS 2 Admin"]
const SEARCH_DEBOUNCE_MS = 300

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const canViewHpp = computed(() => auth.canAccess(MANAGER_ADMIN_ROLES))

const orders = ref([])
const paymentMethods = ref([])
const loading = ref(false)
const exporting = ref(false)
const filterOpen = ref(false)
const searchQuery = ref("")
const dateFrom = ref("")
const dateTo = ref("")
const statusFilter = ref("")
const paymentFilter = ref("")
const notice = reactive({ type: "info", message: "" })

const detailOpen = ref(false)
const detailOrderNo = ref("")
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")

const voidTarget = ref(null)
const returnTarget = ref(null)
const rowActionBusy = ref(false)
const actionSubmitting = ref(false)
const actionError = ref("")

let listSeq = 0
let metaSeq = 0
let detailSeq = 0
let rowActionSeq = 0
let actionSeq = 0
let exportSeq = 0
let searchTimer = null

const summary = computed(() => {
	let totalSales = 0
	let voidCount = 0
	let returnCount = 0
	for (const row of orders.value) {
		if (row.status === "Voided") {
			voidCount += 1
		} else if (row.status === "Returned" || Number(row.is_return) === 1) {
			returnCount += 1
			totalSales += Number(row.grand_total || 0)
		} else {
			totalSales += Number(row.grand_total || 0)
		}
	}
	return {
		count: orders.value.length,
		totalSales,
		voidCount,
		returnCount,
	}
})

const activeFilterCount = computed(
	() => [dateFrom.value, dateTo.value, statusFilter.value, paymentFilter.value].filter(Boolean).length,
)

const columns = computed(() => {
	const cols = [
		{ key: "order_no", label: t("transactions.colOrderNo") },
		{ key: "order_datetime", label: t("transactions.colDateTime") },
		{ key: "customer_display", label: t("transactions.colCustomer") },
		{ key: "payment_method_name", label: t("transactions.colPayment") },
		{ key: "status", label: t("common.status") },
		{ key: "grand_total", label: t("transactions.colTotal"), class: "text-right" },
	]
	if (canViewHpp.value) {
		cols.push(
			{ key: "total_hpp", label: t("transactions.colHpp"), class: "text-right" },
			{ key: "gross_profit", label: t("transactions.colGrossProfit"), class: "text-right" },
		)
	}
	cols.push({ key: "actions", label: t("common.actions"), class: "text-right" })
	return cols
})

function hasMetric(value) {
	return value !== undefined && value !== null && value !== "" && Number.isFinite(Number(value))
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function clearSearchTimer() {
	if (searchTimer !== null) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
}

function canShowRowVoid(row) {
	return (
		row.status === "Paid" &&
		!Number(row.is_return) &&
		!row.has_returns &&
		row.shift_status !== "Closed" &&
		(canViewHpp.value || Number(auth.activeOutlet?.allow_cashier_void) === 1)
	)
}

function canShowRowReturn(row) {
	return row.status === "Paid" && !Number(row.is_return)
}

function buildFilterParams(outlet) {
	return {
		outlet,
		search: searchQuery.value.trim(),
		status: statusFilter.value,
		payment_method: paymentFilter.value,
		date_from: dateFrom.value,
		date_to: dateTo.value,
	}
}

function scheduleLoad() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		searchTimer = null
		loadOrders()
	}, SEARCH_DEBOUNCE_MS)
}

function applyFilters() {
	clearSearchTimer()
	filterOpen.value = false
	loadOrders()
}

function resetFilters() {
	clearSearchTimer()
	searchQuery.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	statusFilter.value = ""
	paymentFilter.value = ""
	filterOpen.value = false
	loadOrders()
}

async function loadPaymentMethods() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		paymentMethods.value = []
		return
	}
	const seq = ++metaSeq
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_payment_methods", {
			outlet,
			include_inactive: 1,
		})
		if (seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		paymentMethods.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		paymentMethods.value = []
		setNotice("warning", error?.message || t("transactions.methodsLoadFailed"))
	}
}

async function loadOrders({ preserveNotice = false } = {}) {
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
		if (!preserveNotice) {
			setNotice("error", rangeError)
		}
		return
	}
	const seq = ++listSeq
	loading.value = true
	if (!preserveNotice && notice.type === "error") {
		clearNotice()
	}
	try {
		const params = buildFilterParams(outlet)
		const args = { outlet, limit: 100 }
		for (const key of ["search", "status", "payment_method", "date_from", "date_to"]) {
			if (params[key]) {
				args[key] = params[key]
			}
		}
		const rows = await callMethod("ropi_pos_2.api.orders.list_orders", args)
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		orders.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) {
			return
		}
		if (!preserveNotice) {
			setNotice("error", error?.message || t("transactions.loadFailed"))
		}
	} finally {
		if (seq === listSeq) {
			loading.value = false
		}
	}
}

async function handleExportCsv() {
	const outlet = activeOutlet.value
	if (!outlet || exporting.value) {
		return
	}
	const rangeError = validateDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		setNotice("error", rangeError)
		return
	}
	const seq = ++exportSeq
	exporting.value = true
	try {
		const safeOutlet =
			outlet.toLowerCase().replace(/[^a-z0-9-]+/g, "-").replace(/^-+|-+$/g, "") || "outlet"
		await downloadMethodFile(
			"ropi_pos_2.api.orders.export_orders_csv",
			buildFilterParams(outlet),
			`transaksi-${safeOutlet}.csv`,
		)
	} catch (error) {
		if (seq !== exportSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("transactions.exportFailed"))
	} finally {
		if (seq === exportSeq) {
			exporting.value = false
		}
	}
}

async function fetchDetail(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) {
		return null
	}
	const seq = ++detailSeq
	detailLoading.value = true
	detailError.value = ""
	detailData.value = null
	try {
		const payload = await callMethod("ropi_pos_2.api.orders.get_order_detail", {
			outlet,
			order: row.name,
		})
		if (seq !== detailSeq || activeOutlet.value !== outlet) {
			return null
		}
		return payload
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) {
			return null
		}
		detailError.value = error?.message || t("transactions.detailLoadFailed")
		return null
	} finally {
		if (seq === detailSeq) {
			detailLoading.value = false
		}
	}
}

async function openDetail(row) {
	detailOpen.value = true
	detailOrderNo.value = row.order_no || row.name
	const payload = await fetchDetail(row)
	if (payload) {
		detailData.value = payload
	}
}

function closeDetail({ force = false } = {}) {
	if (!force && actionSubmitting.value) {
		return
	}
	detailSeq += 1
	detailOpen.value = false
	detailOrderNo.value = ""
	detailData.value = null
	detailLoading.value = false
	detailError.value = ""
}

async function fetchRowDetail(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name || rowActionBusy.value || actionSubmitting.value) {
		return null
	}
	const seq = ++rowActionSeq
	rowActionBusy.value = true
	try {
		const data = await callMethod("ropi_pos_2.api.orders.get_order_detail", {
			outlet,
			order: row.name,
		})
		if (seq !== rowActionSeq || activeOutlet.value !== outlet) {
			return null
		}
		return { data, error: "" }
	} catch (error) {
		if (seq !== rowActionSeq || activeOutlet.value !== outlet) {
			return null
		}
		return { data: null, error: error?.message || t("transactions.detailLoadFailed") }
	} finally {
		if (seq === rowActionSeq) {
			rowActionBusy.value = false
		}
	}
}

async function openVoidFromRow(row) {
	const result = await fetchRowDetail(row)
	if (!result) {
		return
	}
	if (result.error) {
		setNotice("error", result.error)
		return
	}
	if (!result.data?.can_void) {
		setNotice("warning", t("transactions.voidNotAllowed"))
		return
	}
	actionSeq += 1
	actionError.value = ""
	voidTarget.value = result.data
}

function openVoidFromDetail(detail) {
	if (!detail?.can_void) {
		return
	}
	closeDetail({ force: true })
	actionSeq += 1
	actionError.value = ""
	voidTarget.value = detail
}

function closeVoidDialog({ force = false } = {}) {
	if (!force && actionSubmitting.value) {
		return
	}
	actionSeq += 1
	voidTarget.value = null
	actionError.value = ""
	actionSubmitting.value = false
}

async function openReturnFromRow(row) {
	const result = await fetchRowDetail(row)
	if (!result) {
		return
	}
	if (result.error) {
		setNotice("error", result.error)
		return
	}
	if (!result.data?.can_return) {
		setNotice("warning", t("transactions.returnNotAllowed"))
		return
	}
	actionSeq += 1
	actionError.value = ""
	returnTarget.value = result.data
}

function openReturnFromDetail(detail) {
	if (!detail?.can_return) {
		return
	}
	closeDetail({ force: true })
	actionSeq += 1
	actionError.value = ""
	returnTarget.value = detail
}

function closeReturnDialog({ force = false } = {}) {
	if (!force && actionSubmitting.value) {
		return
	}
	actionSeq += 1
	returnTarget.value = null
	actionError.value = ""
	actionSubmitting.value = false
}

async function refreshShiftIfOpen(outlet) {
	if (activeOutlet.value === outlet && auth.activeShift) {
		try {
			await auth.loadContext(outlet)
		} catch {
			// Order mutation already committed; ignore passive shift refresh failure.
		}
	}
}

async function handleVoidSubmit(voidReason) {
	const target = voidTarget.value
	const outlet = activeOutlet.value
	if (!target || !outlet || actionSubmitting.value) {
		return
	}
	const seq = ++actionSeq
	actionSubmitting.value = true
	actionError.value = ""
	try {
		const result = await callMethod("ropi_pos_2.api.orders.void_order", {
			outlet,
			order: target.name,
			void_reason: voidReason,
		})
		if (seq !== actionSeq || activeOutlet.value !== outlet) {
			return
		}
		const no = result?.order_no || target.order_no || target.name
		closeVoidDialog({ force: true })
		setNotice("success", t("transactions.voidSuccess", { no }))
		await Promise.all([
			loadOrders({ preserveNotice: true }),
			refreshShiftIfOpen(outlet),
		])
	} catch (error) {
		if (seq !== actionSeq || activeOutlet.value !== outlet) {
			return
		}
		actionError.value = error?.message || t("transactions.voidFailed")
	} finally {
		if (seq === actionSeq) {
			actionSubmitting.value = false
		}
	}
}

async function handleReturnSubmit(payload) {
	const target = returnTarget.value
	const outlet = activeOutlet.value
	if (!target || !outlet || actionSubmitting.value) {
		return
	}
	const seq = ++actionSeq
	actionSubmitting.value = true
	actionError.value = ""
	try {
		const args = {
			outlet,
			order: target.name,
			items: payload.items,
			return_reason: payload.return_reason,
			restore_stock_on_return: payload.restore_stock_on_return,
		}
		if (payload.payment_method) {
			args.payment_method = payload.payment_method
		}
		const result = await callMethod("ropi_pos_2.api.orders.create_return", args)
		if (seq !== actionSeq || activeOutlet.value !== outlet) {
			return
		}
		closeReturnDialog({ force: true })
		setNotice(
			"success",
			t("transactions.returnSuccess", {
				retNo: result?.order_no || result?.name || "",
				origNo: target.order_no || target.name,
			}),
		)
		await Promise.all([
			loadOrders({ preserveNotice: true }),
			refreshShiftIfOpen(outlet),
		])
	} catch (error) {
		if (seq !== actionSeq || activeOutlet.value !== outlet) {
			return
		}
		actionError.value = error?.message || t("transactions.returnFailed")
	} finally {
		if (seq === actionSeq) {
			actionSubmitting.value = false
		}
	}
}

function resetOutletState() {
	clearSearchTimer()
	listSeq += 1
	metaSeq += 1
	rowActionSeq += 1
	exportSeq += 1
	orders.value = []
	paymentMethods.value = []
	loading.value = false
	rowActionBusy.value = false
	exporting.value = false
	filterOpen.value = false
	searchQuery.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	statusFilter.value = ""
	paymentFilter.value = ""
	closeDetail({ force: true })
	closeVoidDialog({ force: true })
	closeReturnDialog({ force: true })
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadPaymentMethods()
		loadOrders()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
})
</script>

<style scoped>
.transactions-page {
	width: 100%;
	max-width: 1280px;
	margin: 0 auto;
}
.page-notice {
	margin-bottom: 14px;
}
.stats-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 14px;
	margin-bottom: 16px;
}
.stats-grid :deep(.stat-value) {
	font-variant-numeric: tabular-nums;
	font-size: 22px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.filter-fields {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.row-actions {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	gap: 6px;
	flex-wrap: wrap;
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
	padding: 0 10px;
	font-size: 13px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
}
@media (max-width: 1023px) {
	.stats-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 767px) {
	.stats-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.filter-fields {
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
</style>
