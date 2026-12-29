<template>
	<section class="report-page">
		<PageHeader title="reports.stockTitle" class="no-print">
			<template v-if="activeOutlet" #actions>
				<button
					type="button"
					class="btn btn-primary create-po-btn"
					data-create-po-cta
					@click="goToPurchaseOrders"
				>
					<span class="ms" aria-hidden="true">shopping_cart</span>
					<span>Buat PO</span>
				</button>
			</template>
		</PageHeader>

		<div class="print-only-header">
			<h1>{{ t("reports.stockTitle") }}</h1>
			<p class="print-meta">
				<strong>{{ report.outlet_name || auth.activeOutlet?.outlet_name || activeOutlet }}</strong>
				<span v-if="rangeBadge"> · Basis {{ lookbackDays }} hari ({{ rangeBadge }}) · Target {{ targetDays }} hari</span>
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
			<div class="tabs-bar no-print" role="tablist" aria-label="Filter tampilan prediksi stok">
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ 'is-active': activeTab === 'all' }"
					:aria-selected="String(activeTab === 'all')"
					data-stock-tab="all"
					@click="activeTab = 'all'"
				>
					<span>Semua Produk</span>
					<span class="tab-count tabular-nums">{{ report.items.length }}</span>
				</button>
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ 'is-active': activeTab === 'restock' }"
					:aria-selected="String(activeTab === 'restock')"
					data-stock-tab="restock"
					@click="activeTab = 'restock'"
				>
					<span>Perlu Restock</span>
					<span v-if="needsRestockCount > 0" class="tab-count is-alert tabular-nums">
						{{ needsRestockCount }}
					</span>
				</button>
			</div>

			<div class="no-print filter-stack">
				<ErpFilterPopover
					v-model:search="searchQuery"
					v-model:conditions="filterConditions"
					:fields="filterFields"
					placeholder="Cari nama barang atau SKU..."
					@update:search="scheduleLoad"
					@apply="handleFilterApply"
				/>
				<div class="horizon-row">
					<select
						v-model.number="lookbackDays"
						class="form-input form-select compact-select"
						aria-label="Basis penjualan"
						data-lookback-select
						@change="loadPrediction"
					>
						<option :value="7">Basis 7 Hari</option>
						<option :value="14">Basis 14 Hari</option>
						<option :value="30">Basis 30 Hari</option>
					</select>
					<select
						v-model.number="targetDays"
						class="form-input form-select compact-select"
						aria-label="Target stok"
						data-target-days
						@change="loadPrediction"
					>
						<option :value="7">Target 7 Hari</option>
						<option :value="14">Target 14 Hari</option>
						<option :value="30">Target 30 Hari</option>
					</select>
				</div>
			</div>

			<div class="kpi-grid-3">
				<ReportKpiCard
					data-pred-stat-today
					icon="warning"
					tone="red"
					label="Perlu Dipesan Hari Ini"
					:value="summary.order_today_count"
					:sub="`${summary.overdue_count} terlambat`"
				/>
				<ReportKpiCard
					data-pred-stat-3d
					icon="schedule"
					tone="amber"
					label="Pesan ≤ 3 Hari"
					:value="summary.order_within_3d_count"
					sub="segera siapkan PO"
				/>
				<ReportKpiCard
					data-pred-stat-7d
					icon="inventory_2"
					tone="blue"
					label="Habis ≤ 7 Hari"
					:value="summary.stockout_within_7d_count"
					:sub="`termasuk ${summary.out_count} sudah habis`"
				/>
			</div>

			<div class="charts-grid">
				<StockRunwayChart
					title="Prediksi habis"
					:items="filteredItems"
					:base-date="report.date_to"
					:lead-time-days="report.lead_time_days || 5"
				/>
				<ReportDonutChart
					title="Status barang"
					:badge="`Semua barang · ${filteredItems.length}`"
					badge-tone="blue"
					:items="statusDonutItems"
					value-format="count"
					count-suffix="barang"
					:ring-size="192"
					empty-title="Belum ada produk terlacak"
					empty-message="Aktifkan Lacak Stok pada produk untuk melihat distribusi status."
				/>
			</div>

			<div class="panel-card table-card">
				<div class="table-card-head">
					<h2 class="table-card-title">Daftar Barang</h2>
					<div class="table-head-right">
						<ReportActionMenu
							class="no-print"
							size="sm"
							variant="secondary"
							:items="actionMenuItems"
							:disabled="loading || printing"
						/>
						<span class="count-pill tabular-nums" data-pred-count-pill>
							{{ sortedItems.length }} barang
						</span>
					</div>
				</div>

				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<EmptyState
					v-else-if="!sortedItems.length"
					icon="inventory_2"
					:title="t('reports.predEmptyTitle')"
					:message="t('reports.predEmptyBody')"
				/>
				<div v-else class="pred-table-wrap">
					<table class="pred-table" data-pred-table>
						<thead>
							<tr>
								<th>
									<button type="button" class="sort-btn" @click="toggleSort('product_name')">
										Barang <span class="sort-ind">{{ sortIndicator("product_name") }}</span>
									</button>
								</th>
								<th class="text-right">
									<button type="button" class="sort-btn is-right" @click="toggleSort('current_stock')">
										Stok <span class="sort-ind">{{ sortIndicator("current_stock") }}</span>
									</button>
								</th>
								<th>
									<button type="button" class="sort-btn" @click="toggleSort('avg_daily_sales')">
										Laju/hari <span class="sort-ind">{{ sortIndicator("avg_daily_sales") }}</span>
									</button>
								</th>
								<th>Garis waktu</th>
								<th>
									<button type="button" class="sort-btn" @click="toggleSort('days_of_stock')">
										Habis <span class="sort-ind">{{ sortIndicator("days_of_stock") }}</span>
									</button>
								</th>
								<th>
									<button type="button" class="sort-btn" @click="toggleSort('days_to_order')">
										Pesan paling lambat <span class="sort-ind">{{ sortIndicator("days_to_order") }}</span>
									</button>
								</th>
								<th>
									<button type="button" class="sort-btn" @click="toggleSort('status')">
										Status <span class="sort-ind">{{ sortIndicator("status") }}</span>
									</button>
								</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="row in sortedItems" :key="row.name">
								<td>
									<div class="cell-stack">
										<strong class="cell-primary">{{ row.product_name }}</strong>
										<span class="cell-sub tabular-nums">
											{{ [row.sku, row.category_name].filter(Boolean).join(" · ") || "-" }}
										</span>
									</div>
								</td>
								<td class="text-right">
									<div class="cell-stack is-right tabular-nums">
										<strong class="cell-primary">
											{{ formatQuantityWithUnit(row.current_stock, row.unit_name) }}
										</strong>
										<span v-if="Number(row.incoming_qty || 0) > 0" class="cell-sub">
											+{{ formatQuantity(row.incoming_qty) }} dipesan
										</span>
									</div>
								</td>
								<td>
									<div class="velocity-cell">
										<div class="velocity-top tabular-nums">
											<strong>{{ formatAvgDaily(row.avg_daily_sales) }} {{ row.unit_name || "Pcs" }}</strong>
											<span
												v-if="row.avg_daily_sales > 0"
												class="trend-arrow"
												:class="`dir-${row.trend_direction || 'flat'}`"
											>
												{{ trendArrow(row.trend_direction) }}
											</span>
										</div>
										<span
											v-if="trendBadgeLabel(row)"
											class="trend-pill tabular-nums"
											:class="row.trend_direction === 'up' ? 'is-surge' : 'is-slow'"
										>
											{{ trendBadgeLabel(row) }}
										</span>
									</div>
								</td>
								<td>
									<div class="mini-timeline" :title="miniTimelineTitle(row)">
										<div class="mt-track">
											<div
												class="mt-fill"
												:class="miniToneClass(row)"
												:style="{ width: `${miniFillPct(row)}%` }"
											/>
											<span
												v-if="miniOrderDotPct(row) !== null"
												class="mt-dot is-order"
												:style="{ left: `${miniOrderDotPct(row)}%` }"
											/>
											<span
												v-if="miniOutDotPct(row) !== null"
												class="mt-dot is-out"
												:style="{ left: `${miniOutDotPct(row)}%` }"
											/>
										</div>
									</div>
								</td>
								<td>
									<div v-if="row.status === 'out'" class="cell-stack">
										<strong class="tone-danger">Habis</strong>
										<span class="cell-sub">0 hari lagi</span>
									</div>
									<div v-else-if="row.predicted_stockout_date" class="cell-stack tabular-nums">
										<strong class="cell-primary">{{ formatWeekdayShortDate(row.predicted_stockout_date) }}</strong>
										<span class="cell-sub">{{ Math.round(row.days_of_stock) }} hari lagi</span>
									</div>
									<span v-else class="cell-sub">Belum terjual</span>
								</td>
								<td>
									<div v-if="row.order_by_date" class="cell-stack tabular-nums">
										<strong :class="isOrderUrgent(row) ? 'tone-danger' : 'cell-primary'">
											{{ isOrderUrgent(row) ? "Hari ini" : formatWeekdayShortDate(row.order_by_date) }}
										</strong>
										<span v-if="row.recommended_restock_qty > 0" class="cell-sub">
											Saran +{{ formatQuantityWithUnit(row.recommended_restock_qty, row.unit_name) }}
										</span>
									</div>
									<span v-else class="cell-sub">-</span>
								</td>
								<td>
									<StatusBadge
										:label="predictionStatusMeta(row).label"
										:tone="predictionStatusMeta(row).tone"
									/>
								</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>
		</template>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { callMethod } from "@/api/client"
import ReportActionMenu from "@/components/reports/ReportActionMenu.vue"
import ReportDonutChart from "@/components/reports/ReportDonutChart.vue"
import ReportKpiCard from "@/components/reports/ReportKpiCard.vue"
import StockRunwayChart from "@/components/reports/StockRunwayChart.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { formatQuantity, formatQuantityWithUnit } from "@/utils/inventoryHelpers"
import { printStockReport } from "@/utils/print/printService"
import { formatDateRangeBadge, formatWeekdayShortDate } from "@/utils/reportFormat"

const STATUS_RANK = { out: 0, critical: 1, reorder: 2, safe: 3, no_sales: 4 }
const MINI_HORIZON = 35

const router = useRouter()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("all")
const lookbackDays = ref(7)
const targetDays = ref(14)
const leadTimeDays = ref(5)
const searchQuery = ref("")
const filterConditions = ref([])
const categories = ref([])
const sortKey = ref("")
const sortDir = ref("asc")
const loading = ref(false)
const printing = ref(false)
const report = ref(emptyPrediction())
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0
let searchTimer = null

const summary = computed(() => report.value.summary || emptyPrediction().summary)
const rangeBadge = computed(() => formatDateRangeBadge(report.value.date_from, report.value.date_to))

const needsRestockCount = computed(() =>
	(report.value.items || []).filter(
		(item) => item.status === "out" || item.status === "critical" || item.status === "reorder" || Number(item.recommended_restock_qty || 0) > 0,
	).length,
)

const filterFields = computed(() => [
	{
		key: "category",
		label: t("reports.colCategory"),
		type: "select",
		options: categories.value.map((c) => ({ value: c.name, label: c.category_name })),
	},
	{
		key: "status",
		label: t("common.status"),
		type: "select",
		options: [
			{ value: "out", label: "Habis" },
			{ value: "critical", label: "Pesan Hari Ini" },
			{ value: "reorder", label: "Pesan Segera" },
			{ value: "safe", label: "Aman" },
			{ value: "no_sales", label: "Belum Terjual" },
		],
	},
])

const filteredItems = computed(() => {
	let items = report.value.items || []
	if (activeTab.value === "restock") {
		items = items.filter(
			(item) => item.status === "out" || item.status === "critical" || item.status === "reorder" || Number(item.recommended_restock_qty || 0) > 0,
		)
	}
	const statusCond = (filterConditions.value || []).find((c) => c.field === "status" && c.value)
	if (statusCond) {
		items = items.filter((item) => item.status === statusCond.value)
	}
	return items
})

const sortedItems = computed(() => {
	const list = [...filteredItems.value]
	if (!sortKey.value) return list
	const dir = sortDir.value === "desc" ? -1 : 1
	return list.sort((a, b) => {
		const k = sortKey.value
		if (k === "product_name") return String(a.product_name || "").localeCompare(String(b.product_name || "")) * dir
		if (k === "status") return ((STATUS_RANK[a.status] ?? 9) - (STATUS_RANK[b.status] ?? 9)) * dir
		const av = a[k] === null || a[k] === undefined ? 999999 : Number(a[k])
		const bv = b[k] === null || b[k] === undefined ? 999999 : Number(b[k])
		return (av - bv) * dir
	})
})

const statusDonutItems = computed(() => {
	const counts = { safe: 0, reorder: 0, urgent: 0, no_sales: 0 }
	for (const item of filteredItems.value) {
		if (item.status === "out" || item.status === "critical") counts.urgent += 1
		else if (item.status === "reorder") counts.reorder += 1
		else if (item.status === "safe") counts.safe += 1
		else counts.no_sales += 1
	}
	return [
		{ key: "safe", label: "Aman", value: counts.safe, color: "#059669" },
		{ key: "reorder", label: "Pesan Segera", value: counts.reorder, color: "#f59e0b" },
		{ key: "urgent", label: "Pesan Hari Ini / Habis", value: counts.urgent, color: "#dc2626" },
		{ key: "no_sales", label: "Belum Terjual", value: counts.no_sales, color: "#94a3b8" },
	].filter((d) => d.value > 0)
})

function emptyPrediction() {
	return {
		outlet: "",
		outlet_name: "",
		date_from: "",
		date_to: "",
		generated_at: "",
		lookback_days: 7,
		target_days: 14,
		lead_time_days: 5,
		summary: {
			total_products: 0,
			out_count: 0,
			critical_count: 0,
			reorder_count: 0,
			safe_count: 0,
			no_sales_count: 0,
			order_today_count: 0,
			overdue_count: 0,
			order_within_3d_count: 0,
			stockout_within_7d_count: 0,
			total_recommended_qty: 0,
			total_estimated_restock_cost: 0,
		},
		items: [],
	}
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function formatAvgDaily(value) {
	const num = Number(value) || 0
	return num.toLocaleString("id-ID", { maximumFractionDigits: 1 })
}

function trendArrow(dir) {
	if (dir === "up") return "↑"
	if (dir === "down") return "↓"
	return "→"
}

function trendBadgeLabel(row) {
	if (row.trend_ratio === null || row.trend_ratio === undefined) return ""
	const ratioText = Number(row.trend_ratio).toLocaleString("id-ID", {
		minimumFractionDigits: 1,
		maximumFractionDigits: 1,
	})
	if (row.trend_ratio >= 1.1) return `Lonjakan ${ratioText}×`
	if (row.trend_ratio <= 0.9) return `Sepi ${ratioText}×`
	return ""
}

function isOrderUrgent(row) {
	return row.status === "out" || (row.days_to_order !== null && row.days_to_order !== undefined && Number(row.days_to_order) <= 0)
}

function predictionStatusMeta(row) {
	if (row.status === "out") return { label: "Habis", tone: "danger" }
	if (row.status === "critical") return { label: "Pesan Hari Ini", tone: "danger" }
	if (row.status === "reorder") return { label: "Pesan Segera", tone: "warning" }
	if (row.status === "safe") return { label: "Aman", tone: "success" }
	return { label: "Belum Terjual", tone: "gray" }
}

function miniFillPct(row) {
	if (row.status === "out") return 8
	if (row.days_of_stock === null || row.days_of_stock === undefined) return 100
	return Math.max(8, Math.min(100, (Number(row.days_of_stock) / MINI_HORIZON) * 100))
}

function miniOrderDotPct(row) {
	if (row.days_to_order === null || row.days_to_order === undefined) return null
	const d = Number(row.days_to_order)
	if (d <= 0 || d > MINI_HORIZON) return null
	return (d / MINI_HORIZON) * 100
}

function miniOutDotPct(row) {
	if (row.days_of_stock === null || row.days_of_stock === undefined) return null
	const d = Number(row.days_of_stock)
	if (d <= 0 || d > MINI_HORIZON) return null
	return (d / MINI_HORIZON) * 100
}

function miniToneClass(row) {
	if (row.status === "out" || row.status === "critical") return "tone-danger"
	if (row.status === "reorder") return "tone-warning"
	return "tone-primary"
}

function miniTimelineTitle(row) {
	if (row.status === "out") return "Stok sudah habis"
	if (row.days_of_stock === null || row.days_of_stock === undefined) return "Belum ada penjualan"
	return `Estimasi bertahan ${row.days_of_stock} hari`
}

function toggleSort(key) {
	if (sortKey.value === key) {
		sortDir.value = sortDir.value === "asc" ? "desc" : "asc"
	} else {
		sortKey.value = key
		sortDir.value = "asc"
	}
}

function sortIndicator(key) {
	if (sortKey.value !== key) return "⇅"
	return sortDir.value === "asc" ? "↑" : "↓"
}

function goToPurchaseOrders() {
	router.push("/purchasing/orders")
}

function handleFilterApply() {
	loadPrediction()
}

function scheduleLoad() {
	if (searchTimer) clearTimeout(searchTimer)
	searchTimer = setTimeout(() => {
		loadPrediction()
	}, 250)
}

async function loadCategories() {
	const outlet = activeOutlet.value
	if (!outlet) {
		categories.value = []
		return
	}
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_categories", {
			outlet,
			include_inactive: 0,
		})
		if (activeOutlet.value === outlet) {
			categories.value = Array.isArray(rows) ? rows : []
		}
	} catch {
		categories.value = []
	}
}

async function loadPrediction() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		report.value = emptyPrediction()
		loading.value = false
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const catCond = (filterConditions.value || []).find((c) => c.field === "category" && c.value)
		const args = {
			outlet,
			lookback_days: lookbackDays.value,
			target_days: targetDays.value,
			lead_time_days: leadTimeDays.value,
		}
		if (catCond?.value) args.category = catCond.value
		const cleanSearch = searchQuery.value.trim()
		if (cleanSearch) args.search = cleanSearch

		const data = await callMethod("ropi_pos_2.api.reports.get_stock_prediction", args)
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		report.value = {
			...emptyPrediction(),
			...(data || {}),
			summary: { ...emptyPrediction().summary, ...(data?.summary || {}) },
			items: Array.isArray(data?.items) ? data.items : [],
		}
	} catch (error) {
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("reports.stockLoadFailed"))
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function handlePrint() {
	if (!activeOutlet.value || printing.value) return
	printing.value = true
	try {
		const result = await printStockReport(
			{ ...report.value, items: sortedItems.value },
			auth.activeOutlet,
			{ lookbackDays: lookbackDays.value },
		)
		if (result?.ok) {
			setNotice("success", t("reports.printSuccess"))
		} else {
			setNotice("error", t("reports.printFailed", { reason: result?.error || "-" }))
		}
	} catch (error) {
		setNotice("error", t("reports.printFailed", { reason: error?.message || "-" }))
	} finally {
		printing.value = false
	}
}

const actionMenuItems = computed(() => [
	{
		key: "print",
		label: printing.value ? t("reports.printing") : t("reports.printReport"),
		icon: "print",
		disabled: loading.value || printing.value,
		attrs: { "data-print-report": "" },
		onClick: handlePrint,
	},
	{
		key: "csv",
		label: "Export CSV",
		icon: "download",
		dividerBefore: true,
		disabled: loading.value || !sortedItems.value.length,
		attrs: { "data-export-prediction": "" },
		onClick: exportCsv,
	},
])

function csvCell(val) {
	const str = String(val ?? "")
	return /[",\n\r]/.test(str) ? `"${str.replaceAll('"', '""')}"` : str
}

function exportCsv() {
	if (!sortedItems.value.length) return
	const headers = [
		"Produk",
		"SKU",
		"Kategori",
		"Satuan",
		"Stok Saat Ini",
		"Dipesan (PO)",
		`Terjual (${lookbackDays.value} Hr)`,
		"Laju / Hari",
		"Estimasi Habis (Hr)",
		"Tanggal Habis",
		"Pesan Paling Lambat",
		"Saran Restock",
		"Status",
	]
	const rows = sortedItems.value.map((r) => [
		r.product_name,
		r.sku,
		r.category_name,
		r.unit_name || "",
		r.current_stock,
		r.incoming_qty || 0,
		r.sold_qty,
		r.avg_daily_sales,
		r.days_of_stock ?? "",
		r.predicted_stockout_date || "",
		r.order_by_date || "",
		r.recommended_restock_qty,
		predictionStatusMeta(r).label,
	])
	const csv = `\uFEFF${[headers, ...rows].map((line) => line.map(csvCell).join(",")).join("\n")}`
	const blob = new Blob([csv], { type: "text/csv;charset=utf-8;" })
	const url = URL.createObjectURL(blob)
	const link = document.createElement("a")
	link.href = url
	link.download = `prediksi-stok-${activeOutlet.value}-${lookbackDays.value}d.csv`
	link.click()
	URL.revokeObjectURL(url)
}

onBeforeUnmount(() => {
	if (searchTimer) clearTimeout(searchTimer)
})

watch(
	activeOutlet,
	() => {
		clearNotice()
		loadCategories()
		loadPrediction()
	},
	{ immediate: true },
)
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
.page-notice {
	margin: 0;
}
.create-po-btn {
	min-height: 40px;
	padding: 0 14px;
	border-radius: 10px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-weight: 600;
}
.create-po-btn .ms {
	font-size: 18px;
}
.print-only-header {
	display: none;
}

.tabs-bar {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	align-self: flex-start;
}
.tab-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.tab-btn.is-active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.tab-count {
	font-size: 11.5px;
	font-weight: 700;
	color: #475569;
	padding: 1px 6px;
	border-radius: 999px;
	background: rgba(255, 255, 255, 0.72);
}
.tab-btn.is-active .tab-count {
	background: #eef2f6;
	color: #0f172a;
}
.tab-count.is-alert {
	background: #fee2e2;
	color: #b91c1c;
}
.filter-stack {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.horizon-row {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 8px;
}
.compact-select {
	min-height: 40px;
	padding: 0 34px 0 12px;
	border-radius: 10px;
	font-size: 13px;
	font-weight: 600;
	background-color: #ffffff;
}
.kpi-grid-3 {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 10px;
}
.charts-grid {
	display: grid;
	grid-template-columns: minmax(0, 1.55fr) minmax(280px, 1fr);
	gap: 12px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.table-card {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.table-card-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.table-card-title {
	margin: 0;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.table-head-right {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.count-pill {
	padding: 4px 10px;
	border-radius: 999px;
	background: #eaf2fb;
	color: #0070cc;
	font-size: 12px;
	font-weight: 600;
}
.pred-table-wrap {
	width: 100%;
	overflow-x: auto;
	-webkit-overflow-scrolling: touch;
}
.pred-table {
	width: 100%;
	border-collapse: collapse;
	font-size: 13px;
}
.pred-table thead th {
	background: #f8fafc;
	color: #475569;
	font-size: 12px;
	font-weight: 600;
	padding: 4px 12px;
	text-align: left;
	border-bottom: 1px solid #edf2f7;
	white-space: nowrap;
}
.pred-table tbody td {
	padding: 12px;
	border-bottom: 1px solid #f1f5f9;
	vertical-align: middle;
}
.text-right {
	text-align: right;
}
.sort-btn {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	min-height: 36px;
	border: none;
	background: transparent;
	color: inherit;
	font: inherit;
	cursor: pointer;
	padding: 4px 0;
}
.sort-btn.is-right {
	margin-left: auto;
}
.sort-ind {
	font-size: 11px;
	opacity: 0.6;
}
.cell-stack {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.cell-stack.is-right {
	align-items: flex-end;
}
.cell-primary {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.cell-sub {
	font-size: 12px;
	color: #475569;
}
.velocity-cell {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 4px;
}
.velocity-top {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.trend-arrow {
	width: 20px;
	height: 20px;
	border-radius: 999px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	font-size: 12px;
	font-weight: 800;
}
.trend-arrow.dir-up {
	background: #dcfce7;
	color: #15803d;
}
.trend-arrow.dir-down {
	background: #e0f2fe;
	color: #0369a1;
}
.trend-arrow.dir-flat {
	color: #475569;
}
.trend-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 700;
}
.trend-pill.is-surge {
	background: #fef3c7;
	color: #b45309;
}
.trend-pill.is-slow {
	background: #e0f2fe;
	color: #0369a1;
}
.mini-timeline {
	width: 88px;
	padding: 6px 0;
}
.mt-track {
	position: relative;
	height: 6px;
	border-radius: 999px;
	background: #e2e8f0;
}
.mt-fill {
	height: 100%;
	border-radius: 999px;
}
.mt-fill.tone-primary {
	background: #cbd5e1;
}
.mt-fill.tone-warning {
	background: #f59e0b;
}
.mt-fill.tone-danger {
	background: #dc2626;
}
.mt-dot {
	position: absolute;
	top: -2px;
	width: 10px;
	height: 10px;
	border-radius: 999px;
	transform: translateX(-50%);
	border: 2px solid #ffffff;
}
.mt-dot.is-order {
	background: #0070cc;
}
.mt-dot.is-out {
	background: #dc2626;
}
.tone-danger {
	color: #dc2626;
	font-weight: 700;
}
.loading-box {
	padding: 28px 16px;
	text-align: center;
	color: #475569;
	font-size: 13.5px;
}
@media (hover: hover) and (pointer: fine) {
	.pred-table tbody tr:hover {
		background: #f8fafc;
	}
}
@media (max-width: 1024px) {
	.charts-grid {
		grid-template-columns: 1fr;
	}
}
@media (max-width: 640px) {
	.tabs-bar {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.tab-btn {
		min-height: 40px;
	}
	.create-po-btn,
	.compact-select {
		min-height: 44px;
	}
	.kpi-grid-3 {
		grid-template-columns: 1fr;
	}
	.panel-card {
		padding: 14px;
	}
}
@media (pointer: coarse) {
	.compact-select {
		font-size: 16px;
	}
	.sort-btn {
		min-height: 44px;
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
}
</style>
