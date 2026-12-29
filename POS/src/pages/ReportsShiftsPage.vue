<template>
	<section class="report-page">
		<PageHeader title="shifts.historyTitle" class="no-print">
			<template v-if="activeOutlet" #actions>
				<button
					type="button"
					class="btn btn-primary report-print-btn"
					data-print-report
					:disabled="loading || printingReport"
					@click="handlePrintReport"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ printingReport ? t("reports.printing") : t("reports.printReport") }}</span>
				</button>
			</template>
		</PageHeader>

		<div class="print-only-header">
			<h1>{{ t("shifts.historyTitle") }}</h1>
			<p class="print-meta">
				<strong>{{ report.outlet_name || auth.activeOutlet?.outlet_name || activeOutlet }}</strong>
				<span v-if="rangeBadge"> · {{ rangeBadge }}</span>
			</p>
		</div>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice no-print"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div class="no-print">
				<PeriodBar
					v-model:preset="periodPreset"
					v-model:date-from="dateFrom"
					v-model:date-to="dateTo"
					:aria-label="t('shifts.historyTitle')"
					@change="loadReport"
				/>
			</div>

			<div class="no-print">
				<ErpFilterPopover
					v-model:search="searchQuery"
					v-model:conditions="filterConditions"
					:fields="filterFields"
					:placeholder="t('reports.shiftSearchPlaceholder')"
					@update:search="scheduleLoad"
					@apply="loadReport"
				/>
			</div>

			<div class="kpi-grid-4">
				<ReportKpiCard
					data-shift-kpi-count
					icon="schedule"
					tone="cyan"
					:label="t('reports.shiftCountLabel')"
					:value="summary.shift_count"
					:sub="t('reports.shiftCountSub', { closed: summary.closed_count, open: summary.open_count })"
				/>
				<ReportKpiCard
					data-shift-kpi-sales
					icon="payments"
					tone="blue"
					:label="t('reports.statNetSales')"
					:value="formatRupiah(summary.total_net_sales)"
					:sub="t('reports.shiftNetSalesSub', { orders: summary.total_orders })"
				/>
				<ReportKpiCard
					data-shift-kpi-opening
					icon="account_balance_wallet"
					tone="indigo"
					:label="t('reports.shiftOpeningCashLabel')"
					:value="formatRupiah(summary.total_opening_cash)"
					:sub="t('reports.shiftOpeningCashSub')"
				/>
				<ReportKpiCard
					data-shift-kpi-diff
					tone="amber"
					:label="t('reports.shiftDiffLabel')"
					:value="formatRupiah(summary.total_cash_difference)"
					:sub="t('reports.shiftDiffSub', { count: summary.diff_shift_count })"
					:value-class="diffToneClass(summary.total_cash_difference)"
				>
					<template #icon>
						<svg
							width="22"
							height="22"
							viewBox="0 0 24 24"
							fill="none"
							stroke="currentColor"
							stroke-width="2"
							stroke-linecap="round"
							stroke-linejoin="round"
							aria-hidden="true"
						>
							<line x1="12" y1="3" x2="12" y2="21" />
							<path d="M5 7h14" />
							<path d="M5 7l-2.5 6a3 3 0 0 0 5 0L5 7z" />
							<path d="M19 7l-2.5 6a3 3 0 0 0 5 0L19 7z" />
							<line x1="8" y1="21" x2="16" y2="21" />
						</svg>
					</template>
				</ReportKpiCard>
			</div>

			<div class="charts-grid">
				<ReportBarChart
					:title="t('reports.salesPerDay')"
					:badge="rangeBadge"
					:items="dailyChartItems"
				/>
				<ReportDonutChart
					:title="t('reports.receiptsPerMethod')"
					:items="paymentChartItems"
				/>
			</div>

			<div class="panel-card list-panel">
				<div class="table-card-head">
					<h2 class="table-card-title">{{ t("reports.shiftListHeading") }}</h2>
					<span class="count-pill tabular-nums" data-shift-count-pill>
						{{ t("reports.shiftCountBadge", { count: shifts.length }) }}
					</span>
				</div>

				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<div v-else-if="!shifts.length" class="empty-wrap">
					<EmptyState
						icon="history"
						:title="t('shifts.emptyTitle')"
						:message="t('shifts.emptyBody')"
					/>
				</div>
				<div v-else class="shift-list">
					<article
						v-for="row in shifts"
						:key="row.name"
						class="shift-card"
						:data-shift-row="row.name"
						tabindex="0"
						role="button"
						@click="openDetailDialog(row)"
						@keydown.enter.prevent="openDetailDialog(row)"
						@keydown.space.prevent="openDetailDialog(row)"
					>
						<div class="shift-main">
							<div class="shift-head">
								<strong class="cell-primary">{{ formatShiftHeading(row) }}</strong>
								<span v-if="row.shift_slot && row.shift_slot !== row.shift_label" class="slot-pill">
									{{ row.shift_slot }}
								</span>
								<StatusBadge
									:label="row.status === 'Open' ? t('shifts.statusOpen') : t('shifts.statusClosed')"
									:tone="row.status === 'Open' ? 'primary' : 'success'"
								/>
							</div>
							<div class="shift-meta">
								<span>{{ row.cashier_name || row.cashier }}</span>
								<span class="tabular-nums">
									{{ formatDateId(row.opened_at) || "-" }}
									({{ formatShiftTimeRange(row.opened_at, row.closed_at, row.status) }})
								</span>
							</div>
							<div class="shift-metrics tabular-nums">
								<span class="metric-chip">
									{{ t("reports.shiftColOpening") }}: {{ formatRupiah(row.opening_cash) }}
								</span>
								<span class="metric-chip">
									{{ t("reports.shiftColDiff") }}:
									<strong
										:class="row.status === 'Closed' ? diffToneClass(row.cash_difference) : ''"
									>
										{{ row.status === "Closed" ? formatRupiah(row.cash_difference) : "Rp 0" }}
									</strong>
								</span>
							</div>
						</div>
						<div class="shift-side">
							<strong class="shift-sales tabular-nums">
								{{ formatRupiah(row.total_net_sales) }}
							</strong>
							<span class="row-chevron" aria-hidden="true">
								<span class="ms">chevron_right</span>
							</span>
						</div>
					</article>
				</div>
			</div>
		</template>

		<FormPageSheet
			v-if="detailTarget"
			max-width="960px"
			data-shift-detail-dialog
			:busy="detailPrinting"
			:title="detailSheetTitle"
			@close="closeDetailDialog"
		>
			<template #actions>
				<ActionMenu
					v-if="detailData && detailData.status === 'Open'"
					:items="[{
						key: 'force-close',
						label: t('shifts.forceCloseAction'),
						icon: 'lock_clock',
						tone: 'danger',
						attrs: { 'data-force-close-detail': '' },
						onClick: () => openForceClose(detailData),
					}]"
					:disabled="detailPrinting"
				/>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-detail-print
					:disabled="!detailData || detailPrinting"
					@click="printDetail"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ detailPrinting ? t("shifts.printing") : t("shifts.printClosing") }}</span>
				</button>
			</template>

			<div v-if="detailLoading" class="loading-box">{{ t("common.loading") }}</div>
			<NoticeBanner
				v-else-if="detailError"
				type="error"
				:inline="true"
				:dismissible="false"
				:message="detailError"
			/>
			<div v-else-if="detailData" class="detail-stack">
				<NoticeBanner
					v-if="detailPrintError"
					type="error"
					:inline="true"
					:message="detailPrintError"
					@close="detailPrintError = ''"
				/>
				<ShiftSummaryMetrics
					:shift="detailData"
					:show-closing-result="detailData.status === 'Closed'"
				/>
				<div class="orders-section">
					<h3 class="section-heading">{{ t("shifts.ordersHeading") }}</h3>
					<p v-if="!(detailData.orders || []).length" class="muted-note">
						{{ t("shifts.ordersEmpty") }}
					</p>
					<div v-else class="detail-order-list">
						<div v-for="row in detailData.orders" :key="row.name" class="detail-order-row">
							<div class="detail-order-main">
								<div class="shift-head">
									<strong class="cell-primary tabular-nums">{{ row.order_no || row.name }}</strong>
									<StatusBadge
										:label="orderStatusLabel(row.status)"
										:tone="orderStatusTone(row.status)"
									/>
								</div>
								<div class="shift-meta tabular-nums">
									<span>{{ formatDateTime(row.order_datetime) || "-" }}</span>
									<span v-if="row.payment_method_name">{{ row.payment_method_name }}</span>
								</div>
							</div>
							<strong class="detail-order-total tabular-nums">
								{{ formatRupiah(row.grand_total) }}
							</strong>
						</div>
					</div>
				</div>
			</div>
		</FormPageSheet>

		<ShiftActionDialogs
			v-model:open="forceCloseOpen"
			mode="force-close"
			:outlet="activeOutlet"
			:shift="forceCloseShift"
			@completed="handleForceCloseCompleted"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ReportBarChart from "@/components/reports/ReportBarChart.vue"
import ReportDonutChart from "@/components/reports/ReportDonutChart.vue"
import ReportKpiCard from "@/components/reports/ReportKpiCard.vue"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import ShiftSummaryMetrics from "@/components/shifts/ShiftSummaryMetrics.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ActionMenu from "@/components/ui/ActionMenu.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { resolvePresetRange } from "@/utils/periodPresets"
import { printShiftClosing, printShiftHistoryReport } from "@/utils/print/printService"
import { formatDateId, formatDateRangeBadge, formatShiftTimeRange } from "@/utils/reportFormat"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const initialRange = resolvePresetRange("30d")
const periodPreset = ref("30d")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const searchQuery = ref("")
const filterConditions = ref([])

const loading = ref(false)
const printingReport = ref(false)
const report = ref(emptyReport())
const notice = reactive({ type: "info", message: "" })

const detailTarget = ref(null)
const detailData = ref(null)
const detailLoading = ref(false)
const detailError = ref("")
const detailPrintError = ref("")
const detailPrinting = ref(false)
const forceCloseOpen = ref(false)
const forceCloseShift = ref(null)

let listSeq = 0
let detailSeq = 0
let searchTimer = null

const filterFields = computed(() => [
	{
		key: "status",
		label: t("shifts.filterStatusLabel"),
		type: "select",
		options: [
			{ value: "Open", label: t("shifts.statusOpen") },
			{ value: "Closed", label: t("shifts.statusClosed") },
		],
	},
	{
		key: "cashier",
		label: t("shifts.colCashier"),
		type: "text",
	},
])

const shifts = computed(() => report.value.shifts || [])
const summary = computed(() => report.value.summary || emptyReport().summary)
const rangeBadge = computed(() =>
	formatDateRangeBadge(report.value.date_from || dateFrom.value, report.value.date_to || dateTo.value),
)

const dailyChartItems = computed(() =>
	(report.value.daily_sales || []).map((row) => ({
		key: row.date,
		date: row.date,
		value: Number(row.net_sales || 0),
	})),
)

const paymentChartItems = computed(() =>
	(report.value.payment_breakdown || []).map((row) => ({
		key: `${row.payment_method_name}-${row.payment_category}`,
		label: row.payment_method_name || row.payment_category || "-",
		value: Number(row.net_amount || 0),
	})),
)

function emptyReport() {
	return {
		outlet: "",
		outlet_name: "",
		date_from: "",
		date_to: "",
		summary: {
			shift_count: 0,
			open_count: 0,
			closed_count: 0,
			total_orders: 0,
			total_net_sales: 0,
			total_opening_cash: 0,
			total_cash_difference: 0,
			diff_shift_count: 0,
		},
		daily_sales: [],
		payment_breakdown: [],
		shifts: [],
	}
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function diffToneClass(value) {
	const num = Number(value) || 0
	if (num < 0) return "diff-short"
	if (num > 0) return "diff-over"
	return ""
}

function orderStatusLabel(status) {
	if (status === "Paid") return t("shifts.orderPaid")
	if (status === "Voided") return t("shifts.orderVoided")
	if (status === "Returned") return t("shifts.orderReturned")
	return status || "-"
}

function orderStatusTone(status) {
	if (status === "Paid") return "success"
	if (status === "Voided") return "warning"
	if (status === "Returned") return "danger"
	return "gray"
}

function scheduleLoad() {
	if (searchTimer) clearTimeout(searchTimer)
	searchTimer = setTimeout(() => {
		loadReport()
	}, 250)
}

function extractFilterArgs() {
	let status = ""
	let cashier = ""
	for (const cond of filterConditions.value || []) {
		if (!cond.value) continue
		if (cond.field === "status") status = cond.value
		if (cond.field === "cashier") cashier = cond.value
	}
	return { status, cashier }
}

async function loadReport() {
	const outlet = activeOutlet.value
	if (!outlet) {
		listSeq += 1
		report.value = emptyReport()
		loading.value = false
		return
	}
	const seq = ++listSeq
	loading.value = true
	try {
		const { status, cashier } = extractFilterArgs()
		const args = { outlet, limit: 200 }
		if (status) args.status = status
		if (cashier) args.cashier = cashier
		if (dateFrom.value) args.date_from = dateFrom.value
		if (dateTo.value) args.date_to = dateTo.value
		const cleanSearch = searchQuery.value.trim()
		if (cleanSearch) args.search = cleanSearch

		const data = await callMethod("ropi_pos_2.api.shifts.get_shift_report", args)
		if (seq !== listSeq || activeOutlet.value !== outlet) return
		report.value = {
			...emptyReport(),
			...(data || {}),
			summary: { ...emptyReport().summary, ...(data?.summary || {}) },
			daily_sales: Array.isArray(data?.daily_sales) ? data.daily_sales : [],
			payment_breakdown: Array.isArray(data?.payment_breakdown) ? data.payment_breakdown : [],
			shifts: Array.isArray(data?.shifts) ? data.shifts : [],
		}
	} catch (error) {
		if (seq !== listSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("shifts.loadError"))
	} finally {
		if (seq === listSeq) loading.value = false
	}
}

async function handlePrintReport() {
	if (!activeOutlet.value || printingReport.value) return
	printingReport.value = true
	try {
		const result = await printShiftHistoryReport(report.value, auth.activeOutlet, {
			dateFrom: report.value.date_from || dateFrom.value,
			dateTo: report.value.date_to || dateTo.value,
		})
		if (result?.ok) {
			setNotice("success", t("reports.printSuccess"))
		} else {
			setNotice("error", t("reports.printFailed", { reason: result?.error || "-" }))
		}
	} catch (error) {
		setNotice("error", t("reports.printFailed", { reason: error?.message || "-" }))
	} finally {
		printingReport.value = false
	}
}

async function openDetailDialog(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) return
	const seq = ++detailSeq
	detailTarget.value = row
	detailData.value = null
	detailError.value = ""
	detailPrintError.value = ""
	detailLoading.value = true
	try {
		const data = await callMethod("ropi_pos_2.api.shifts.get_shift_detail", {
			outlet,
			shift: row.name,
		})
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailData.value = data
	} catch (error) {
		if (seq !== detailSeq || activeOutlet.value !== outlet) return
		detailError.value = error?.message || t("shifts.detailError")
	} finally {
		if (seq === detailSeq) detailLoading.value = false
	}
}

function closeDetailDialog() {
	if (detailPrinting.value) return
	detailSeq += 1
	detailTarget.value = null
	detailData.value = null
	detailError.value = ""
	detailPrintError.value = ""
}

async function printDetail() {
	if (!detailData.value || detailPrinting.value) return
	detailPrinting.value = true
	detailPrintError.value = ""
	try {
		const result = await printShiftClosing(detailData.value, detailData.value.outlet_info)
		if (result?.ok) {
			setNotice("success", t("reports.printSuccess"))
		} else {
			detailPrintError.value = result?.error || t("shifts.printFailed")
		}
	} catch (error) {
		detailPrintError.value = error?.message || t("shifts.printFailed")
	} finally {
		detailPrinting.value = false
	}
}

function openForceClose(row) {
	closeDetailDialog()
	forceCloseShift.value = row
	forceCloseOpen.value = true
}

function formatShiftHeading(row) {
	const label = String(row?.shift_label || row?.shift_slot || "").trim()
	if (!label) {
		return t("shifts.unnamedLabel")
	}
	return /^shift\b/i.test(label) ? label : `Shift ${label}`
}

const detailSheetTitle = computed(() => {
	if (!detailTarget.value) return ""
	const label = String(detailTarget.value.shift_label || detailTarget.value.shift_slot || "").trim()
	if (!label) return t("shifts.detailTitlePlain")
	return t("shifts.detailTitle", { name: label })
})

function handleForceCloseCompleted(closed) {
	const target = closed || forceCloseShift.value
	const name = formatShiftHeading(target)
	const cashier = target?.cashier_name || target?.cashier || ""
	setNotice(
		"success",
		cashier
			? t("shifts.forceCloseSuccess", { name, cashier })
			: t("shifts.forceCloseSuccessShort", { name }),
	)
	loadReport()
}

watch(
	activeOutlet,
	() => {
		clearNotice()
		report.value = emptyReport()
		closeDetailDialog()
		forceCloseOpen.value = false
		forceCloseShift.value = null
		loadReport()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	if (searchTimer) clearTimeout(searchTimer)
})
</script>

<style scoped>
.report-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.print-only-header {
	display: none;
}
.page-notice {
	margin: 0;
}
.report-print-btn {
	min-height: 40px;
	padding: 0 14px;
	border-radius: 10px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13px;
	font-weight: 600;
	white-space: nowrap;
}
.report-print-btn .ms {
	font-size: 18px;
}
.kpi-grid-4 {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 10px;
}
.charts-grid {
	display: grid;
	grid-template-columns: minmax(0, 1.85fr) minmax(280px, 1fr);
	gap: 12px;
	align-items: stretch;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.list-panel {
	padding: 0;
	overflow: hidden;
}
.table-card-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding: 14px 16px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
}
.table-card-title {
	margin: 0;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.count-pill {
	padding: 3px 10px;
	border-radius: 999px;
	background: #eaf2fb;
	color: #0070cc;
	font-size: 12px;
	font-weight: 700;
}
.empty-wrap {
	padding: 12px;
}
.shift-list {
	display: flex;
	flex-direction: column;
}
.shift-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 16px;
	border-bottom: 1px solid #f1f5f9;
	cursor: pointer;
	touch-action: manipulation;
	transition: background-color 120ms ease-out;
}
.shift-card:last-child {
	border-bottom: 0;
}
.shift-card:active {
	background: #f8fafc;
}
.shift-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
}
.shift-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.shift-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.slot-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
	font-size: 11.5px;
	font-weight: 600;
}
.shift-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.shift-metrics {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.metric-chip {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	color: #334155;
	font-size: 11.5px;
	font-weight: 500;
}
.shift-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.shift-sales {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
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
.cell-primary {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.diff-short {
	color: #dc2626;
	font-weight: 700;
}
.diff-over {
	color: #15803d;
	font-weight: 700;
}
.loading-box {
	padding: 36px 20px;
	text-align: center;
	color: #475569;
}
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.orders-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.section-heading {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.detail-order-list {
	display: flex;
	flex-direction: column;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	overflow: hidden;
}
.detail-order-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding: 11px 14px;
	border-bottom: 1px solid #f1f5f9;
}
.detail-order-row:last-child {
	border-bottom: 0;
}
.detail-order-main {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
	flex: 1;
}
.detail-order-total {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
	flex-shrink: 0;
}
.muted-note {
	margin: 0;
	font-size: 13px;
	color: #475569;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 40px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (hover: hover) and (pointer: fine) {
	.shift-card:hover {
		background: #fafcff;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (max-width: 1024px) {
	.kpi-grid-4 {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.charts-grid {
		grid-template-columns: 1fr;
	}
}
@media (max-width: 640px) {
	.report-print-btn,
	.action-btn {
		min-height: 44px;
	}
}
@media (max-width: 520px) {
	.shift-card {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
	}
	.shift-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
@media (max-width: 350px) {
	.kpi-grid-4 {
		grid-template-columns: 1fr;
	}
}
@media print {
	.no-print {
		display: none !important;
	}
	.print-only-header {
		display: block;
		margin-bottom: 12px;
	}
	.print-only-header h1 {
		margin: 0 0 4px;
		font-size: 18px;
	}
	.print-meta {
		margin: 0;
		font-size: 12px;
		color: #475569;
	}
}
</style>
