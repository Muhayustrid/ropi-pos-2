<template>
	<section class="sales-page">
		<PageHeader title="transactions.title">
			<template v-if="activeOutlet" #actions>
				<button
					type="button"
					class="btn btn-secondary sales-head-btn"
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

			<NoticeBanner
				v-if="orders.length >= 200"
				type="info"
				:inline="true"
				:dismissible="false"
				:message="t('transactions.kpiLimitNotice')"
				class="page-notice"
				data-kpi-limit-notice
			/>

			<div
				ref="statusTabsRef"
				class="status-tabs"
				:class="{ 'has-indicator': tabsIndicator.visible.value }"
				role="tablist"
				:aria-label="t('transactions.filterStatus')"
			>
				<span
					v-show="tabsIndicator.visible.value"
					class="status-tabs-indicator"
					:class="{ 'is-ready': tabsIndicator.ready.value }"
					:style="tabsIndicator.style.value"
					aria-hidden="true"
				/>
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
					<span class="status-tab-count tabular-nums">{{ formatQuantity(tab.count) }}</span>
				</button>
			</div>

			<div class="panel-card list-card">
				<div class="summary-strip" data-sales-summary>
					<span class="summary-primary tabular-nums" data-stat-sales>
						{{ formatRupiah(summary.totalSales) }}
					</span>
					<span class="summary-sep" aria-hidden="true">·</span>
					<span class="summary-meta tabular-nums" data-stat-orders>
						{{ t("transactions.statOrdersSub", { count: formatQuantity(summary.count) }) }}
					</span>
					<template v-if="summary.voidCount > 0">
						<span class="summary-sep" aria-hidden="true">·</span>
						<span class="summary-flag is-void tabular-nums" data-stat-voids>
							{{ formatQuantity(summary.voidCount) }} {{ t("transactions.tabVoided") }}
						</span>
					</template>
					<template v-if="summary.returnCount > 0">
						<span class="summary-sep" aria-hidden="true">·</span>
						<span class="summary-flag is-return tabular-nums" data-stat-returns>
							{{ formatQuantity(summary.returnCount) }} {{ t("transactions.tabReturned") }}
						</span>
					</template>
				</div>

				<p v-if="loading" class="loading-box">{{ t("common.loading") }}</p>

				<EmptyState
					v-else-if="filteredOrders.length === 0"
					icon="receipt_long"
					:title="t('transactions.emptyTitle')"
					:message="t('transactions.emptyBody')"
				/>

				<template v-else>
					<ul class="order-list">
						<li v-for="row in renderedOrders" :key="row.name" class="order-list-item">
							<button
								type="button"
								class="order-row"
								:data-order-row="row.name"
								@click="openDetail(row)"
							>
								<span class="order-row-main">
									<span class="order-title-line">
										<strong class="order-no tabular-nums">
											{{ row.order_no || row.name }}
										</strong>
										<StatusBadge
											:label="orderStatusMeta(row.status).label"
											:tone="orderStatusMeta(row.status).tone"
										/>
										<span
											v-if="Number(row.queue_number) > 0"
											class="order-queue-chip tabular-nums"
										>
											#{{ formatQueueNo(row.queue_number) }}
										</span>
									</span>
									<span class="order-meta-line">
										{{ formatOrderMeta(row) }}
									</span>
								</span>

								<span class="order-row-right">
									<strong class="order-total tabular-nums">
										{{ formatRupiah(row.grand_total) }}
									</strong>
									<span
										v-if="canViewHpp && (hasMetric(row.total_hpp) || hasMetric(row.gross_profit))"
										class="order-hpp-line tabular-nums"
									>
										<template v-if="hasMetric(row.total_hpp)">
											{{ t("transactions.colHpp") }} {{ formatRupiah(row.total_hpp) }}
										</template>
										<template v-if="hasMetric(row.total_hpp) && hasMetric(row.gross_profit)">
											·
										</template>
										<template v-if="hasMetric(row.gross_profit)">
											{{ formatRupiah(row.gross_profit) }}
										</template>
									</span>
								</span>
								<span class="order-chevron ms" aria-hidden="true">chevron_right</span>
							</button>
						</li>
					</ul>

					<div v-if="remainingOrderCount > 0" class="show-more-wrap">
						<button
							type="button"
							class="btn btn-secondary show-more-btn"
							data-orders-show-more
							@click="visibleLimit += PAGE_STEP"
						>
							{{ t("transactions.showMore", { count: formatQuantity(remainingOrderCount) }) }}
						</button>
					</div>
				</template>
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
import EmptyState from "@/components/ui/EmptyState.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useSlidingIndicator } from "@/composables/useSlidingIndicator"
import { useAuthStore } from "@/stores/auth"
import { applyErpFilters } from "@/utils/erpFilters"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, validateDateRange } from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import { resolvePresetRange } from "@/utils/periodPresets"
import { formatCustomerDisplay, orderStatusMeta } from "@/utils/transactionHelpers"

const SEARCH_DEBOUNCE_MS = 300
const PAGE_STEP = 60

const router = inject(routerKey, null)
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const canViewHpp = computed(() => auth.hasCapability("can_view_hpp"))
const requireRefundCode = computed(
	() =>
		!auth.hasCapability("can_join_shift") &&
		Number(auth.activeOutlet?.require_cashier_refund_code) === 1,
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
const statusTabsRef = ref(null)
const visibleLimit = ref(PAGE_STEP)
const notice = reactive({ type: "info", message: "" })

const tabsIndicator = useSlidingIndicator(
	statusTabsRef,
	".status-tab.is-active",
	[activeStatusTab, () => orders.value.length],
)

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

const renderedOrders = computed(() => filteredOrders.value.slice(0, visibleLimit.value))
const remainingOrderCount = computed(() =>
	Math.max(0, filteredOrders.value.length - renderedOrders.value.length),
)

const compactDateFmt = new Intl.DateTimeFormat("id-ID", {
	day: "2-digit",
	month: "short",
	year: "numeric",
})

function formatQueueNo(value) {
	const num = Number(value || 0)
	return num > 0 ? String(num).padStart(3, "0") : "-"
}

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

function formatOrderMeta(row) {
	const parts = []
	const dateStr = formatCompactDate(row.order_datetime)
	if (dateStr && dateStr !== "-") parts.push(dateStr)
	const cust = formatCustomerDisplay(row)
	if (cust) parts.push(cust)
	if (row.table_label) parts.push(row.table_label)
	const pay =
		row.status === "Draft"
			? row.payment_method_name
			: row.payment_method_name || row.payment_category
	if (pay) parts.push(pay)
	const shiftSlot = row.shift_slot || row.shift_label
	if (shiftSlot) parts.push(shiftSlot)
	return parts.join(" · ") || "-"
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
		visibleLimit.value = PAGE_STEP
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

watch(activeStatusTab, () => {
	visibleLimit.value = PAGE_STEP
})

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
		visibleLimit.value = PAGE_STEP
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
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.sales-head-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 40px;
	padding: 0 12px;
}
.sales-icon-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 40px;
	height: 40px;
	min-width: 40px;
	min-height: 40px;
	padding: 0;
}
.status-tabs {
	display: flex;
	align-items: center;
	gap: 2px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	overflow-x: auto;
	overscroll-behavior-x: contain;
	-webkit-overflow-scrolling: touch;
	scrollbar-width: none;
}
.status-tabs::-webkit-scrollbar {
	display: none;
}
.status-tab {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 5px;
	min-height: 40px;
	padding: 8px 10px;
	border: none;
	border-bottom: 2px solid transparent;
	margin-bottom: -1px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	white-space: nowrap;
	flex-shrink: 0;
	transition: color 120ms ease-out;
}
.status-tab.is-active {
	color: var(--v2-ink, #0f172a);
	font-weight: 600;
	border-bottom-color: var(--primary, #0070cc);
}
.status-tab-count {
	font-size: 12px;
	color: #475569;
	font-weight: 600;
}
.status-tab.is-active .status-tab-count {
	color: var(--primary, #0070cc);
}
@media (max-width: 520px) {
	.status-tab {
		flex: 1 0 auto;
		min-height: 42px;
		padding: 8px 5px;
		font-size: 12px;
		gap: 3px;
	}
	.status-tab-count {
		font-size: 11px;
	}
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	overflow: hidden;
}
.summary-strip {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
	gap: 8px;
	padding: 12px 16px;
	border-bottom: 1px solid #f1f5f9;
	background: #f8fafc;
	font-size: 13px;
}
.summary-primary {
	font-size: 15px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.summary-meta,
.summary-sep {
	color: var(--v2-muted, #64748b);
}
.summary-flag {
	font-weight: 600;
}
.summary-flag.is-void {
	color: #b45309;
}
.summary-flag.is-return {
	color: #b91c1c;
}
.loading-box {
	margin: 0;
	padding: 28px 16px;
	text-align: center;
	font-size: 13.5px;
	color: var(--v2-muted, #64748b);
}
.order-list {
	list-style: none;
	margin: 0;
	padding: 0;
}
.order-list-item {
	border-bottom: 1px solid #f1f5f9;
}
.order-list-item:last-child {
	border-bottom: 0;
}
.order-row {
	width: 100%;
	padding: 14px 16px;
	border: 0;
	background: transparent;
	font: inherit;
	color: inherit;
	text-align: left;
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	cursor: pointer;
	transition: background-color 120ms ease-out;
}
.order-row:active {
	background: #f1f5f9;
}
.order-row-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1 1 auto;
}
.order-title-line {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	min-width: 0;
}
.order-no {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.order-queue-chip {
	font-size: 11.5px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.order-meta-line {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	line-height: 1.4;
	overflow-wrap: anywhere;
}
.order-row-right {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
	flex-shrink: 0;
}
.order-total {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
.order-hpp-line {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	white-space: nowrap;
}
.order-chevron {
	font-size: 18px;
	color: #94a3b8;
	flex-shrink: 0;
	margin-top: 2px;
}
.show-more-wrap {
	display: flex;
	justify-content: center;
	padding: 12px 16px;
	border-top: 1px solid #f1f5f9;
}
.show-more-btn {
	min-height: 44px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.page-notice {
	margin: 0;
}

@media (hover: hover) and (pointer: fine) {
	.status-tab:hover {
		color: var(--v2-ink, #0f172a);
	}
	.order-row:hover {
		background: #f8fafc;
	}
}

@media (max-width: 767px) {
	.sales-head-btn,
	.sales-icon-btn {
		min-height: 44px;
	}
	.sales-icon-btn {
		width: 44px;
		min-width: 44px;
		height: 44px;
	}
	.status-tab {
		min-height: 44px;
	}
	.summary-strip,
	.order-row {
		padding-left: 12px;
		padding-right: 12px;
	}
}
</style>
