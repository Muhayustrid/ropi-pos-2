<template>
	<section class="sales-page">
		<div class="sales-head">
			<h1 class="sales-title">{{ t("transactions.title") }}</h1>
			<div v-if="activeOutlet" class="sales-head-actions">
				<button
					type="button"
					class="btn btn-secondary btn-sm sales-head-btn"
					data-export-csv
					:disabled="exporting || loading"
					@click="handleExportCsv"
				>
					<span class="ms" aria-hidden="true">download</span>
					<span>{{ exporting ? t("transactions.exporting") : t("transactions.exportCsv") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary btn-icon sales-icon-btn"
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadOrders"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</div>
		</div>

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
			<PeriodBar
				v-model:preset="periodPreset"
				v-model:date-from="dateFrom"
				v-model:date-to="dateTo"
				:aria-label="t('transactions.title')"
				@change="loadOrders"
			/>

			<ErpFilterPopover
				v-model:search="searchQuery"
				v-model:conditions="filterConditions"
				:fields="filterFields"
				:placeholder="t('transactions.searchPlaceholder')"
				@search-input="scheduleLoad"
			/>

			<div class="kpi-grid">
				<div class="kpi-card" data-stat-orders>
					<div class="kpi-icon kpi-icon-teal" aria-hidden="true">
						<span class="ms">trending_up</span>
					</div>
					<div class="kpi-body">
						<span class="kpi-label">{{ t("transactions.statOrders") }}</span>
						<strong class="kpi-value tabular-nums">{{ formatQuantity(summary.count) }}</strong>
						<span class="kpi-sub">
							{{ t("transactions.statOrdersSub", { count: formatQuantity(summary.count) }) }}
						</span>
					</div>
				</div>

				<div class="kpi-card" data-stat-sales>
					<div class="kpi-icon kpi-icon-blue" aria-hidden="true">
						<span class="ms">payments</span>
					</div>
					<div class="kpi-body">
						<span class="kpi-label">{{ t("transactions.statSales") }}</span>
						<strong class="kpi-value tabular-nums">{{ formatRupiah(summary.totalSales) }}</strong>
						<span class="kpi-sub">{{ t("transactions.statSalesSub") }}</span>
					</div>
				</div>

				<div class="kpi-card" data-stat-voids>
					<div class="kpi-icon kpi-icon-amber" aria-hidden="true">
						<span class="ms">cancel</span>
					</div>
					<div class="kpi-body">
						<span class="kpi-label">{{ t("transactions.statVoids") }}</span>
						<strong class="kpi-value tabular-nums">{{ formatQuantity(summary.voidCount) }}</strong>
						<span class="kpi-sub">{{ t("transactions.statVoidsSub") }}</span>
					</div>
				</div>

				<div class="kpi-card" data-stat-returns>
					<div class="kpi-icon kpi-icon-rose" aria-hidden="true">
						<span class="ms">replay</span>
					</div>
					<div class="kpi-body">
						<span class="kpi-label">{{ t("transactions.statReturns") }}</span>
						<strong class="kpi-value tabular-nums">{{ formatQuantity(summary.returnCount) }}</strong>
						<span class="kpi-sub">{{ t("transactions.statReturnsSub") }}</span>
					</div>
				</div>
			</div>

			<NoticeBanner
				v-if="orders.length >= 200"
				type="info"
				:inline="true"
				:dismissible="false"
				:message="t('transactions.kpiLimitNotice')"
				class="page-notice"
				data-kpi-limit-notice
			/>

			<div class="status-tabs" role="tablist" :aria-label="t('transactions.filterStatus')">
				<button
					v-for="tab in statusTabs"
					:key="tab.key"
					type="button"
					role="tab"
					class="status-tab"
					:class="{ 'is-active': activeStatusTab === tab.key }"
					:data-status-tab="tab.key"
					:aria-selected="String(activeStatusTab === tab.key)"
					@click="activeStatusTab = tab.key"
				>
					<span>{{ tab.label }}</span>
					<span class="status-tab-count tabular-nums">{{ tab.count }}</span>
				</button>
			</div>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable
					v-else
					v-model:sort="tableSort"
					:rows="sortedOrders"
					:columns="columns"
					row-key="name"
					:clickable="true"
					:row-attributes="(row) => ({ 'data-order-row': row.name })"
					@row-click="openDetail"
				>
					<template #cell-order_no="{ row }">
						<strong class="cell-primary tabular-nums">{{ row.order_no || row.name }}</strong>
					</template>
					<template #cell-queue_number="{ row }">
						<span class="tabular-nums cell-muted">{{ formatQueueNo(row.queue_number) }}</span>
					</template>
					<template #cell-customer_display="{ row }">
						<span>
							{{ formatCustomerDisplay(row) }}
							<small v-if="row.table_label" class="cell-table-tag">· {{ row.table_label }}</small>
						</span>
					</template>
					<template #cell-order_datetime="{ row }">
						<span class="tabular-nums cell-date">{{ formatCompactDate(row.order_datetime) }}</span>
					</template>
					<template #cell-shift_label="{ row }">
						<span class="cell-shift">{{ row.shift_slot || row.shift_label || "-" }}</span>
					</template>
					<template #cell-grand_total="{ row }">
						<span class="tabular-nums cell-primary">{{ formatRupiah(row.grand_total) }}</span>
					</template>
					<template #cell-tender_amount="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.tender_amount) }}</span>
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
			@resume-draft="handleResumeDraftFromDetail"
			@delete-draft="handleDeleteDraftFromDetail"
		/>

		<OrderVoidDialog
			v-if="voidTarget"
			:order="voidTarget"
			:require-refund-code="requireRefundCode"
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
			:require-refund-code="requireRefundCode"
			:submitting="actionSubmitting"
			:form-error="actionError"
			@submit="handleReturnSubmit"
			@clear-error="actionError = ''"
			@close="closeReturnDialog"
		/>
	</section>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, reactive, ref, watch } from "vue"
import { routerKey } from "vue-router"
import { callMethod, downloadMethodFile } from "@/api/client"
import OrderDetailDialog from "@/components/transactions/OrderDetailDialog.vue"
import OrderReturnDialog from "@/components/transactions/OrderReturnDialog.vue"
import OrderVoidDialog from "@/components/transactions/OrderVoidDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { applyErpFilters } from "@/utils/erpFilters"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import { resolvePresetRange } from "@/utils/periodPresets"
import { formatCustomerDisplay, orderStatusMeta } from "@/utils/transactionHelpers"

const SEARCH_DEBOUNCE_MS = 300

const router = inject(routerKey, null)
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const canViewHpp = computed(() => auth.hasCapability("can_view_hpp"))
const requireRefundCode = computed(
	() => !auth.hasCapability("can_join_shift") && Number(auth.activeOutlet?.require_cashier_refund_code) === 1,
)

const initialRange = resolvePresetRange("30d")
const periodPreset = ref("30d")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)

const orders = ref([])
const paymentMethods = ref([])
const loading = ref(false)
const exporting = ref(false)
const searchQuery = ref("")
const filterConditions = ref([])
const activeStatusTab = ref("all")
const tableSort = ref(null)
const notice = reactive({ type: "info", message: "" })

const detailOpen = ref(false)
const detailOrderNo = ref("")
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")

const voidTarget = ref(null)
const returnTarget = ref(null)
const actionSubmitting = ref(false)
const actionError = ref("")

let listSeq = 0
let metaSeq = 0
let detailSeq = 0
let actionSeq = 0
let exportSeq = 0
let searchTimer = null

const filterFields = computed(() => [
	{
		key: "payment_method",
		label: t("transactions.filterPayment"),
		type: "select",
		getValue: (row) => row.payment_method || row.payment_method_name || "",
		options: paymentMethods.value.map((pm) => ({
			value: pm.name,
			label: formatOptionLabel(pm.method_name || pm.name, pm.is_active),
		})),
	},
	{
		key: "status",
		label: t("common.status"),
		type: "select",
		options: [
			{ value: "Paid", label: t("transactions.tabPaid") },
			{ value: "Draft", label: t("transactions.tabDraft") },
			{ value: "Voided", label: t("transactions.tabVoided") },
			{ value: "Returned", label: t("transactions.tabReturned") },
		],
	},
	{
		key: "shift_slot",
		label: t("transactions.filterShiftSlot"),
		type: "text",
		getValue: (row) => row.shift_slot || row.shift_label || "",
	},
	{ key: "grand_total", label: t("transactions.colTotal"), type: "number" },
	{
		key: "customer_display",
		label: t("transactions.colCustomer"),
		type: "text",
		getValue: (row) => formatCustomerDisplay(row),
	},
	{
		key: "cashier_name",
		label: t("transactions.colCashier"),
		type: "text",
		getValue: (row) => row.cashier_name || row.cashier || "",
	},
])

const erpFilteredOrders = computed(() =>
	applyErpFilters(orders.value, filterConditions.value, filterFields.value),
)

const summary = computed(() => {
	let totalSales = 0
	let paidCount = 0
	let draftCount = 0
	let voidCount = 0
	let returnCount = 0
	for (const row of erpFilteredOrders.value) {
		if (row.status === "Draft") {
			draftCount += 1
		} else if (row.status === "Voided") {
			voidCount += 1
		} else if (row.status === "Returned" || Number(row.is_return) === 1) {
			returnCount += 1
			totalSales += Number(row.grand_total || 0)
		} else {
			paidCount += 1
			totalSales += Number(row.grand_total || 0)
		}
	}
	return {
		count: erpFilteredOrders.value.length,
		paidCount,
		draftCount,
		totalSales,
		voidCount,
		returnCount,
	}
})

const statusTabs = computed(() => [
	{ key: "all", label: t("transactions.tabAll"), count: summary.value.count },
	{ key: "Paid", label: t("transactions.tabPaid"), count: summary.value.paidCount },
	{ key: "Draft", label: t("transactions.tabDraft"), count: summary.value.draftCount },
	{ key: "Voided", label: t("transactions.tabVoided"), count: summary.value.voidCount },
	{ key: "Returned", label: t("transactions.tabReturned"), count: summary.value.returnCount },
])

const filteredOrders = computed(() => {
	const base = erpFilteredOrders.value
	const tab = activeStatusTab.value
	if (tab === "all") {
		return base
	}
	if (tab === "Returned") {
		return base.filter((row) => row.status === "Returned" || Number(row.is_return) === 1)
	}
	return base.filter((row) => row.status === tab)
})

const sortedOrders = computed(() => {
	const rows = [...filteredOrders.value]
	const sort = tableSort.value
	if (!sort?.key) {
		return rows
	}
	const dir = sort.direction === "desc" ? -1 : 1
	rows.sort((a, b) => compareRows(a, b, sort.key) * dir)
	return rows
})

const columns = computed(() => {
	const cols = [
		{ key: "order_no", label: t("transactions.colOrderNo"), sortable: true },
		{ key: "queue_number", label: t("transactions.colQueueNo") },
		{ key: "customer_display", label: t("transactions.colCustomer"), sortable: true },
		{ key: "order_datetime", label: t("transactions.colDateTime"), sortable: true },
		{ key: "shift_label", label: t("transactions.colShift") },
		{ key: "grand_total", label: t("transactions.colTotal"), class: "text-right", sortable: true },
		{ key: "tender_amount", label: t("transactions.colPaid"), class: "text-right" },
		{ key: "payment_method_name", label: t("transactions.colPayment") },
		{ key: "status", label: t("common.status") },
	]
	if (canViewHpp.value) {
		cols.push(
			{ key: "total_hpp", label: t("transactions.colHpp"), class: "text-right" },
			{ key: "gross_profit", label: t("transactions.colGrossProfit"), class: "text-right" },
		)
	}
	return cols
})

function compareRows(a, b, key) {
	if (key === "grand_total") {
		return Number(a.grand_total || 0) - Number(b.grand_total || 0)
	}
	if (key === "customer_display") {
		return formatCustomerDisplay(a).localeCompare(formatCustomerDisplay(b), "id")
	}
	return String(a[key] || "").localeCompare(String(b[key] || ""), "id")
}

function formatQueueNo(value) {
	const num = Number(value || 0)
	return num > 0 ? String(num).padStart(3, "0") : "-"
}

const compactDateFmt = new Intl.DateTimeFormat("id-ID", {
	day: "2-digit",
	month: "short",
	year: "numeric",
})

function formatCompactDate(raw) {
	if (!raw) {
		return "-"
	}
	const parsed = new Date(String(raw).trim().replace(" ", "T"))
	if (Number.isNaN(parsed.getTime())) {
		return formatDateTime(raw) || "-"
	}
	return compactDateFmt.format(parsed)
}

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

function buildFilterParams(outlet, { includeStatus = false } = {}) {
	return {
		outlet,
		search: searchQuery.value.trim(),
		status: includeStatus && activeStatusTab.value !== "all" ? activeStatusTab.value : "",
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
		const params = buildFilterParams(outlet, { includeStatus: false })
		const args = { outlet, limit: 200 }
		for (const key of ["search", "date_from", "date_to"]) {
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
			buildFilterParams(outlet, { includeStatus: true }),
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

async function handleDeleteDraftFromDetail(order) {
	if (!order?.name || actionSubmitting.value) {
		return
	}
	actionSubmitting.value = true
	try {
		await callMethod("ropi_pos_2.api.cashier.delete_draft_order", {
			outlet: activeOutlet.value,
			order: order.name,
		})
		closeDetail()
		setNotice("success", t("cashier.draftDeletedNotice"))
		await loadOrders({ preserveNotice: true })
	} catch (error) {
		detailError.value = error?.message || t("cashier.draftLoadFailed")
	} finally {
		actionSubmitting.value = false
	}
}

function handleResumeDraftFromDetail(order) {
	closeDetail()
	if (router && order?.name) {
		router.push({ path: "/cashier", query: { draft: order.name } })
	}
}

function closeDetail() {
	detailSeq += 1
	detailOpen.value = false
	detailOrderNo.value = ""
	detailData.value = null
	detailError.value = ""
	detailLoading.value = false
}

function openVoidFromDetail(detail) {
	closeDetail()
	actionError.value = ""
	voidTarget.value = detail
}

function openReturnFromDetail(detail) {
	closeDetail()
	actionError.value = ""
	returnTarget.value = detail
}

function closeVoidDialog() {
	if (!actionSubmitting.value) {
		voidTarget.value = null
		actionError.value = ""
	}
}

function closeReturnDialog() {
	if (!actionSubmitting.value) {
		returnTarget.value = null
		actionError.value = ""
	}
}

async function handleVoidSubmit(payload) {
	const outlet = activeOutlet.value
	const target = voidTarget.value
	if (!outlet || !target || actionSubmitting.value) {
		return
	}
	const reason = typeof payload === "string" ? payload : payload?.reason || ""
	const refundCode = typeof payload === "string" ? "" : payload?.refundCode || ""
	const seq = ++actionSeq
	actionSubmitting.value = true
	actionError.value = ""
	try {
		const args = {
			outlet,
			order: target.name,
			void_reason: reason,
		}
		if (refundCode) {
			args.refund_code = refundCode
		}
		const updated = await callMethod("ropi_pos_2.api.orders.void_order", args)
		if (seq !== actionSeq || activeOutlet.value !== outlet) {
			return
		}
		voidTarget.value = null
		setNotice(
			"success",
			t("transactions.voidSuccess", { no: updated?.order_no || target.order_no || target.name }),
		)
		await loadOrders({ preserveNotice: true })
		if (auth.activeShift) {
			auth.loadContext(outlet).catch(() => {})
		}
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
	const outlet = activeOutlet.value
	const target = returnTarget.value
	if (!outlet || !target || actionSubmitting.value) {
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
		if (payload.refund_code) {
			args.refund_code = payload.refund_code
		}
		const created = await callMethod("ropi_pos_2.api.orders.create_return", args)
		if (seq !== actionSeq || activeOutlet.value !== outlet) {
			return
		}
		returnTarget.value = null
		setNotice(
			"success",
			t("transactions.returnSuccess", { no: created?.order_no || created?.name || "-" }),
		)
		await loadOrders({ preserveNotice: true })
		if (auth.activeShift) {
			auth.loadContext(outlet).catch(() => {})
		}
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

watch(
	activeOutlet,
	(outlet) => {
		clearSearchTimer()
		listSeq += 1
		metaSeq += 1
		detailSeq += 1
		actionSeq += 1
		exportSeq += 1
		orders.value = []
		paymentMethods.value = []
		searchQuery.value = ""
		filterConditions.value = []
		activeStatusTab.value = "all"
		const nextRange = resolvePresetRange("30d")
		periodPreset.value = "30d"
		dateFrom.value = nextRange.dateFrom
		dateTo.value = nextRange.dateTo
		detailOpen.value = false
		detailData.value = null
		detailError.value = ""
		detailLoading.value = false
		voidTarget.value = null
		returnTarget.value = null
		actionSubmitting.value = false
		actionError.value = ""
		exporting.value = false
		clearNotice()
		if (outlet) {
			loadPaymentMethods()
			loadOrders()
		}
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
	listSeq += 1
	metaSeq += 1
	detailSeq += 1
	actionSeq += 1
	exportSeq += 1
})
</script>

<style scoped>
.sales-page {
	display: flex;
	flex-direction: column;
	gap: 14px;
	max-width: 1440px;
}
.sales-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.sales-title {
	margin: 0;
	font-size: 20px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	letter-spacing: -0.01em;
}
.sales-head-actions {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.sales-head-btn {
	min-height: 36px;
	padding: 0 12px;
}
.sales-icon-btn {
	min-width: 36px;
	min-height: 36px;
}
.kpi-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 12px;
}
.kpi-card {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 14px 16px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
}
.kpi-icon {
	width: 38px;
	height: 38px;
	border-radius: 10px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.kpi-icon .ms {
	font-size: 20px;
}
.kpi-icon-teal {
	background: #ecfdf5;
	color: #059669;
}
.kpi-icon-blue {
	background: #eff6ff;
	color: #0070cc;
}
.kpi-icon-amber {
	background: #fffbeb;
	color: #d97706;
}
.kpi-icon-rose {
	background: #fef2f2;
	color: #dc2626;
}
.kpi-body {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.kpi-label {
	font-size: 11px;
	font-weight: 700;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--v2-muted, #64748b);
}
.kpi-value {
	font-size: 18px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.25;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.kpi-sub {
	font-size: 11.5px;
	color: #94a3b8;
}
.status-tabs {
	display: flex;
	align-items: center;
	gap: 6px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	padding: 0 2px;
	overflow-x: auto;
}
.status-tab {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 10px 12px;
	border: none;
	border-bottom: 2px solid transparent;
	margin-bottom: -1px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 13.5px;
	font-weight: 500;
	cursor: pointer;
	white-space: nowrap;
}
.status-tab:hover {
	color: var(--v2-ink, #0f172a);
}
.status-tab.is-active {
	color: var(--v2-ink, #0f172a);
	font-weight: 700;
	border-bottom-color: var(--primary, #0070cc);
}
.status-tab-count {
	font-size: 12px;
	color: #94a3b8;
	font-weight: 600;
}
.status-tab.is-active .status-tab-count {
	color: var(--primary, #0070cc);
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
}
.cell-primary {
	color: var(--v2-ink, #0f172a);
	font-weight: 600;
}
.cell-muted {
	color: var(--v2-muted, #64748b);
}
.cell-date {
	white-space: nowrap;
	color: var(--v2-muted, #64748b);
}
.cell-shift {
	color: var(--v2-muted, #64748b);
	font-size: 12.5px;
	white-space: nowrap;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.page-notice {
	margin: 0;
}
@media (max-width: 1023px) {
	.kpi-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 639px) {
	.kpi-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
