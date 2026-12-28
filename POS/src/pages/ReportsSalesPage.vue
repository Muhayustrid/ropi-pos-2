<template>
	<section class="report-page">
		<PageHeader title="reports.salesTitle" class="no-print">
			<template v-if="activeOutlet" #actions>
				<ReportActionMenu
					:items="actionMenuItems"
					:disabled="loading || exporting || thermalPrinting"
				/>
			</template>
		</PageHeader>

		<div class="print-only-header">
			<h1>{{ t("reports.salesTitle") }}</h1>
			<p class="print-meta">
				<strong>{{ report.outlet_name || auth.activeOutlet?.outlet_name || activeOutlet }}</strong>
				<span v-if="isoRangeBadge"> · {{ isoRangeBadge }}</span>
			</p>
		</div>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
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
					:aria-label="t('reports.salesTitle')"
					@change="handlePeriodChange"
				/>
			</div>

			<div class="kpi-grid-4">
				<ReportKpiCard
					data-stat-net-sales
					icon="payments"
					tone="cyan"
					label="Penjualan Bersih"
					:value="formatRupiah(pnl.net_sales_excl_tax)"
					sub="Setelah diskon & retur, sebelum pajak"
				/>
				<ReportKpiCard
					data-stat-order-count
					icon="receipt_long"
					tone="blue"
					label="Jumlah Faktur"
					:value="Number(pnl.order_count || 0).toLocaleString('id-ID')"
					:sub="isoRangeBadge"
				/>
				<ReportKpiCard
					data-stat-avg-order
					icon="monitoring"
					tone="indigo"
					label="Rata-rata / Faktur"
					:value="formatRupiah(avgOrderValue)"
					sub="Per faktur"
				/>
				<ReportKpiCard
					data-stat-returns
					icon="replay"
					tone="red"
					label="Return Penjualan"
					:value="formatRupiah(pnl.total_returns)"
					:sub="isoRangeBadge"
				/>
			</div>

			<ReportLineChart
				title="Tren Penjualan"
				:badge="isoRangeBadge"
				:items="trendItems"
			>
				<template #controls>
					<div class="granularity-group no-print" role="group" aria-label="Granularitas tren">
						<button
							v-for="opt in GRANULARITY_OPTIONS"
							:key="opt.key"
							type="button"
							class="gran-btn"
							:class="{ 'is-active': trendGranularity === opt.key }"
							:disabled="opt.key === 'hour' && !isSingleDay"
							:data-granularity="opt.key"
							@click="trendGranularity = opt.key"
						>
							{{ opt.label }}
						</button>
					</div>
				</template>
			</ReportLineChart>

			<ReportBarChart
				title="Jam Sibuk"
				:badge="peakHourBadge"
				:items="busyHourItems"
				value-format="count"
				count-suffix="faktur"
				:rotate-labels="false"
				empty-title="Belum ada data jam sibuk"
				empty-message="Distribusi faktur per jam akan tampil saat ada transaksi."
			/>

			<div class="payment-grid">
				<ReportDonutChart
					title="Metode Pembayaran"
					:items="paymentChartItems"
					:show-legend="false"
					:ring-size="200"
				/>

				<div class="panel-card payment-detail-card">
					<h2 class="card-heading">Rincian Metode Pembayaran</h2>
					<EmptyState
						v-if="!paymentRows.length"
						icon="payments"
						message="Belum ada penerimaan pada periode ini."
					/>
					<div v-else class="payment-table-wrap">
						<table class="clean-table" data-payment-table>
							<thead>
								<tr>
									<th>Metode</th>
									<th class="text-right">Transaksi</th>
									<th class="text-right">Jumlah</th>
								</tr>
							</thead>
							<tbody>
								<tr v-for="row in paymentRows" :key="row.key">
									<td>
										<span class="method-label">
											<span class="method-dot" :style="{ background: row.color }" aria-hidden="true" />
											<span>{{ row.label }}</span>
										</span>
									</td>
									<td class="text-right tabular-nums">{{ row.count.toLocaleString("id-ID") }}</td>
									<td class="text-right tabular-nums">{{ formatRupiah(row.amount) }}</td>
								</tr>
							</tbody>
							<tfoot>
								<tr class="total-row">
									<td colspan="2">Total</td>
									<td class="text-right tabular-nums">{{ formatRupiah(paymentTotal) }}</td>
								</tr>
							</tfoot>
						</table>
					</div>
				</div>
			</div>

			<div class="breakdown-grid">
				<div class="panel-card breakdown-card" data-category-sales-card>
					<h2 class="card-heading">Penjualan per Kategori</h2>
					<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
					<EmptyState
						v-else-if="!categoryGroups.length"
						icon="category"
						:message="t('reports.categoryEmpty')"
					/>
					<div v-else class="cat-list">
						<div v-for="cat in categoryGroups" :key="cat.category || cat.category_name" class="cat-block">
							<div class="cat-head-row">
								<strong class="cat-name">{{ cat.category_name }}</strong>
								<strong class="cat-amt tabular-nums">{{ formatRupiah(cat.revenue) }}</strong>
							</div>
							<div
								v-for="item in cat.items"
								:key="`${item.is_package}-${item.item_code}-${item.item_name}`"
								class="cat-item-wrap"
							>
								<div class="cat-item-row">
									<span class="cat-item-name">
										<span class="qty-prefix tabular-nums">{{ formatQuantity(item.qty) }}×</span>
										{{ item.item_name }}
									</span>
									<span class="cat-item-amt tabular-nums">{{ formatRupiah(item.revenue) }}</span>
								</div>
								<div
									v-for="comp in item.components || []"
									:key="`${item.item_code}-${comp.product}`"
									class="pkg-comp-row"
								>
									<span class="tabular-nums">{{ formatQuantity(comp.qty) }}× {{ comp.product_name }}</span>
								</div>
							</div>
						</div>

						<div class="breakdown-total-row">
							<strong>Total Kategori</strong>
							<strong class="tabular-nums">{{ formatRupiah(categoryTotal) }}</strong>
						</div>
					</div>
				</div>

				<div class="panel-card breakdown-card" data-item-sales-card>
					<h2 class="card-heading">Penjualan per Item</h2>
					<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
					<EmptyState
						v-else-if="!itemSalesRows.length"
						icon="inventory_2"
						:message="t('reports.topItemsEmpty')"
					/>
					<div v-else class="item-list">
						<div
							v-for="(item, idx) in itemSalesRows"
							:key="`${item.item_code || idx}-${idx}`"
							class="flat-item-row"
						>
							<span class="flat-item-name">
								<span class="qty-prefix tabular-nums">{{ formatQuantity(item.qty) }}×</span>
								{{ item.item_name }}
							</span>
							<span class="flat-item-amt tabular-nums">{{ formatRupiah(item.revenue) }}</span>
						</div>

						<div class="breakdown-total-row">
							<strong>Total Item</strong>
							<strong class="tabular-nums">{{ formatRupiah(itemSalesTotal) }}</strong>
						</div>

						<p class="breakdown-note">
							Nilai sudah bersih setelah refund. Kategori dan item adalah tampilan alternatif, jangan dijumlahkan dengan kartu refund.
						</p>
					</div>
				</div>
			</div>

			<div class="breakdown-grid">
				<div class="panel-card status-card" data-refund-card>
					<h2 class="card-heading">Refund</h2>
					<div v-if="!refundSummary.invoice_count" class="status-empty">
						Tidak ada refund pada periode ini.
					</div>
					<div v-else class="status-body">
						<div class="status-row">
							<span>Jumlah refund</span>
							<span class="tabular-nums">{{ refundSummary.invoice_count }} invoice</span>
						</div>
						<div v-for="(item, idx) in refundSummary.items" :key="`ref-${idx}`" class="status-row">
							<span>-{{ formatQuantity(item.qty) }}× {{ item.item_name }}</span>
							<span class="tabular-nums">-{{ formatRupiah(item.amount) }}</span>
						</div>
						<div class="status-total-row">
							<strong>Total refund</strong>
							<strong class="tabular-nums">{{ formatRupiah(refundSummary.total_amount) }}</strong>
						</div>
						<p class="breakdown-note">Refund sudah mengurangi nilai kategori dan item di atas.</p>
					</div>
				</div>

				<div class="panel-card status-card" data-canceled-card>
					<h2 class="card-heading">Canceled</h2>
					<div v-if="!voidSummary.invoice_count" class="status-empty">
						Tidak ada pembatalan pada periode ini.
					</div>
					<div v-else class="status-body">
						<div class="status-row">
							<span>Jumlah pembatalan</span>
							<span class="tabular-nums">{{ voidSummary.invoice_count }} invoice</span>
						</div>
						<div v-for="(item, idx) in voidSummary.items" :key="`void-${idx}`" class="status-row">
							<span>{{ formatQuantity(item.qty) }}× {{ item.item_name }}</span>
							<span class="tabular-nums">{{ formatRupiah(item.amount) }}</span>
						</div>
						<div class="status-total-row">
							<strong>Total pembatalan</strong>
							<strong class="tabular-nums">{{ formatRupiah(voidSummary.total_amount) }}</strong>
						</div>
					</div>
				</div>
			</div>
		</template>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod, downloadMethodFile } from "@/api/client"
import ReportActionMenu from "@/components/reports/ReportActionMenu.vue"
import ReportBarChart from "@/components/reports/ReportBarChart.vue"
import ReportDonutChart from "@/components/reports/ReportDonutChart.vue"
import ReportKpiCard from "@/components/reports/ReportKpiCard.vue"
import ReportLineChart from "@/components/reports/ReportLineChart.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity } from "@/utils/inventoryHelpers"
import { resolvePresetRange } from "@/utils/periodPresets"
import { printDailyThermalSummary } from "@/utils/print/printService"
import { formatIsoRangeBadge, formatShortDayMonth } from "@/utils/reportFormat"

const PAYMENT_PALETTE = ["#0070cc", "#059669", "#f59e0b", "#6366f1", "#ef4444", "#06b6d4", "#8b5cf6"]
const MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]
const GRANULARITY_OPTIONS = [
	{ key: "hour", label: "Jam" },
	{ key: "day", label: "Hari" },
	{ key: "week", label: "Minggu" },
	{ key: "month", label: "Bulan" },
]

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const initialRange = resolvePresetRange("today")
const periodPreset = ref("today")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const trendGranularity = ref("hour")

const loading = ref(false)
const exporting = ref(false)
const thermalPrinting = ref(false)
const report = ref({})
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0
let unmounted = false

const pnl = computed(() => report.value.pnl || {})
const effectiveFrom = computed(() => report.value.date_from || dateFrom.value)
const effectiveTo = computed(() => report.value.date_to || dateTo.value)
const isoRangeBadge = computed(() => formatIsoRangeBadge(effectiveFrom.value, effectiveTo.value))
const isSingleDay = computed(() => Boolean(effectiveFrom.value && effectiveFrom.value === effectiveTo.value))

const avgOrderValue = computed(() => {
	const orders = Number(pnl.value.order_count || 0)
	if (orders <= 0) return 0
	return Math.round(Number(pnl.value.net_sales_excl_tax || 0) / orders)
})

const hourlySeries = computed(() => {
	const raw = report.value.hourly_series
	if (Array.isArray(raw) && raw.length) return raw
	return Array.from({ length: 24 }, (_, hr) => ({
		hour: hr,
		label: `${String(hr).padStart(2, "0")}:00`,
		order_count: 0,
		net_sales_excl_tax: 0,
	}))
})

const trendItems = computed(() => {
	if (trendGranularity.value === "hour" && isSingleDay.value) {
		return hourlySeries.value.map((row) => ({
			key: `hr-${row.hour}`,
			label: row.label,
			value: Number(row.net_sales_excl_tax || 0),
			sub: `${row.order_count || 0} faktur`,
		}))
	}
	const daily = report.value.daily_series || []
	if (trendGranularity.value === "week") {
		const buckets = []
		for (let i = 0; i < daily.length; i += 7) {
			const chunk = daily.slice(i, i + 7)
			const val = chunk.reduce((acc, r) => acc + Number(r.net_sales_excl_tax || 0), 0)
			const ord = chunk.reduce((acc, r) => acc + Number(r.order_count || 0), 0)
			const first = chunk[0]?.date || ""
			const last = chunk[chunk.length - 1]?.date || ""
			const label = first === last ? formatShortDayMonth(first) : `${formatShortDayMonth(first)}–${formatShortDayMonth(last)}`
			buckets.push({ key: `wk-${i}`, label, value: val, sub: `${ord} faktur` })
		}
		return buckets
	}
	if (trendGranularity.value === "month") {
		const byMonth = new Map()
		for (const row of daily) {
			const mk = String(row.date || "").slice(0, 7)
			if (!mk) continue
			const prev = byMonth.get(mk) || { value: 0, orders: 0 }
			prev.value += Number(row.net_sales_excl_tax || 0)
			prev.orders += Number(row.order_count || 0)
			byMonth.set(mk, prev)
		}
		return [...byMonth.entries()].map(([mk, data]) => {
			const [y, m] = mk.split("-")
			const label = `${MONTHS_ID[Number(m) - 1] || m} ${y}`
			return { key: mk, label, value: data.value, sub: `${data.orders} faktur` }
		})
	}
	return daily.map((row) => ({
		key: row.date,
		label: formatShortDayMonth(row.date),
		value: Number(row.net_sales_excl_tax || 0),
		sub: `${row.order_count || 0} faktur`,
	}))
})

const busyHourItems = computed(() =>
	hourlySeries.value.map((row) => ({
		key: `bh-${row.hour}`,
		shortLabel: row.label,
		value: Number(row.order_count || 0),
		sub: formatRupiah(row.net_sales_excl_tax || 0),
	})),
)

const peakHourBadge = computed(() => {
	let peak = null
	for (const row of hourlySeries.value) {
		const cnt = Number(row.order_count || 0)
		if (cnt > 0 && (!peak || cnt > peak.order_count)) {
			peak = { label: row.label, order_count: cnt }
		}
	}
	return peak ? `Puncak ${peak.label} · ${peak.order_count.toLocaleString("id-ID")} faktur` : "Belum ada transaksi"
})

const paymentRows = computed(() =>
	(report.value.payment_breakdown || [])
		.map((row, idx) => ({
			key: `${row.payment_method_name}-${row.payment_category}-${idx}`,
			label: row.payment_method_name || row.payment_category || "-",
			count: Number(row.order_count || 0),
			amount: Number(row.net_amount || 0),
			color: PAYMENT_PALETTE[idx % PAYMENT_PALETTE.length],
		}))
		.filter((row) => row.count > 0 || row.amount !== 0),
)

const paymentChartItems = computed(() =>
	paymentRows.value
		.filter((row) => row.amount > 0)
		.map((row) => ({ key: row.key, label: row.label, value: row.amount, color: row.color })),
)

const paymentTotal = computed(() =>
	paymentRows.value.reduce((acc, row) => acc + row.amount, 0),
)

const categoryGroups = computed(() => {
	if (Array.isArray(report.value.category_items) && report.value.category_items.length) {
		return report.value.category_items
	}
	return (report.value.category_breakdown || []).map((cat) => ({
		category: cat.category,
		category_name: cat.category_name,
		qty: cat.qty,
		revenue: cat.revenue,
		items: [],
	}))
})

const categoryTotal = computed(() =>
	categoryGroups.value.reduce((acc, cat) => acc + Number(cat.revenue || 0), 0),
)

const itemSalesRows = computed(() => {
	if (Array.isArray(report.value.item_sales) && report.value.item_sales.length) {
		return report.value.item_sales
	}
	return report.value.top_items || []
})

const itemSalesTotal = computed(() =>
	itemSalesRows.value.reduce((acc, item) => acc + Number(item.revenue || 0), 0),
)

const refundSummary = computed(() => {
	const raw = report.value.refund_summary
	if (raw) return raw
	return {
		invoice_count: Number(pnl.value.return_count || 0),
		total_amount: Number(pnl.value.total_returns || 0),
		items: [],
	}
})

const voidSummary = computed(() => {
	const raw = report.value.void_summary
	if (raw) return raw
	return {
		invoice_count: Number(pnl.value.void_count || 0),
		total_amount: Number(pnl.value.total_voids || 0),
		items: [],
	}
})

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function handlePeriodChange() {
	trendGranularity.value = dateFrom.value && dateFrom.value === dateTo.value ? "hour" : "day"
	loadReport()
}

const actionMenuItems = computed(() => [
	{
		key: "print-a4",
		label: t("reports.printReport"),
		icon: "print",
		disabled: loading.value,
		attrs: { "data-print-a4": "" },
		onClick: handlePrintA4,
	},
	{
		key: "print-thermal",
		label: thermalPrinting.value ? t("reports.thermalPrinting") : "Cetak Rekap Thermal",
		icon: "receipt_long",
		disabled: loading.value || thermalPrinting.value,
		attrs: { "data-print-thermal": "" },
		onClick: handlePrintThermal,
	},
	{
		key: "xlsx",
		label: "Export Excel (.xlsx)",
		icon: "download",
		dividerBefore: true,
		disabled: loading.value || exporting.value,
		attrs: { "data-export-xlsx": "" },
		onClick: handleExportXlsx,
	},
	{
		key: "csv",
		label: "Export CSV",
		icon: "download",
		disabled: loading.value || exporting.value,
		attrs: { "data-export-csv": "" },
		onClick: handleExportCsv,
	},
])

async function loadReport() {
	const outlet = activeOutlet.value
	if (!outlet || !dateFrom.value || !dateTo.value) {
		loadSeq += 1
		report.value = {}
		loading.value = false
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const data = await callMethod("ropi_pos_2.api.reports.get_sales_report", {
			outlet,
			date_from: dateFrom.value,
			date_to: dateTo.value,
			include_expenses: 1,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		report.value = data || {}
		if (trendGranularity.value === "hour" && !isSingleDay.value) {
			trendGranularity.value = "day"
		}
	} catch (error) {
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("reports.salesLoadFailed"))
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function handleExportXlsx() {
	if (!activeOutlet.value || exporting.value) return
	exporting.value = true
	try {
		await downloadMethodFile(
			"ropi_pos_2.api.finance.export_report_xlsx",
			{
				outlet: activeOutlet.value,
				date_from: dateFrom.value,
				date_to: dateTo.value,
				include_expenses: 1,
			},
			`laporan-penjualan-${activeOutlet.value}-${dateFrom.value}-${dateTo.value}.xlsx`,
		)
	} catch (error) {
		setNotice("error", error?.message || t("reports.exportXlsxFailed"))
	} finally {
		exporting.value = false
	}
}

async function handleExportCsv() {
	if (!activeOutlet.value || exporting.value) return
	exporting.value = true
	try {
		await downloadMethodFile(
			"ropi_pos_2.api.reports.export_sales_csv",
			{
				outlet: activeOutlet.value,
				date_from: dateFrom.value,
				date_to: dateTo.value,
				include_expenses: 1,
			},
			`laporan-penjualan-${activeOutlet.value}-${dateFrom.value}-${dateTo.value}.csv`,
		)
	} catch (error) {
		setNotice("error", error?.message || t("reports.exportCsvFailed"))
	} finally {
		exporting.value = false
	}
}

async function handlePrintThermal() {
	if (!activeOutlet.value || thermalPrinting.value) return
	const outlet = activeOutlet.value
	const targetDate = dateTo.value || dateFrom.value
	if (!targetDate) return
	thermalPrinting.value = true
	try {
		const payload = await callMethod("ropi_pos_2.api.reports.get_daily_thermal_summary", {
			outlet,
			date: targetDate,
		})
		if (unmounted || activeOutlet.value !== outlet) return
		const result = await printDailyThermalSummary(payload, auth.activeOutlet)
		if (result?.ok) {
			setNotice("success", t("reports.thermalSuccess", { date: targetDate }))
		} else {
			setNotice("error", t("reports.thermalFailed", { reason: result?.error || "-" }))
		}
	} catch (error) {
		if (!unmounted) {
			setNotice("error", t("reports.thermalFailed", { reason: error?.message || "-" }))
		}
	} finally {
		thermalPrinting.value = false
	}
}

function handlePrintA4() {
	if (typeof window !== "undefined" && typeof window.print === "function") {
		window.print()
	}
}

onBeforeUnmount(() => {
	unmounted = true
})

watch(
	activeOutlet,
	() => {
		clearNotice()
		loadReport()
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
.print-only-header {
	display: none;
}

.kpi-grid-4 {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 10px;
}

.granularity-group {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
}
.gran-btn {
	min-height: 32px;
	padding: 0 11px;
	border-radius: 7px;
	border: 0;
	background: transparent;
	color: #475569;
	font-size: 12.5px;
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
.gran-btn.is-active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.gran-btn:disabled {
	opacity: 0.42;
	cursor: not-allowed;
}

.payment-grid {
	display: grid;
	grid-template-columns: minmax(260px, 1fr) minmax(0, 1.55fr);
	gap: 12px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
	min-width: 0;
}
.card-heading {
	margin: 0 0 12px;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.payment-table-wrap {
	width: 100%;
	overflow-x: auto;
}
.clean-table {
	width: 100%;
	border-collapse: collapse;
	font-size: 13.5px;
}
.clean-table thead th {
	background: #f8fafc;
	color: #475569;
	font-size: 12px;
	font-weight: 600;
	padding: 9px 10px;
	text-align: left;
	border-bottom: 1px solid #edf2f7;
}
.clean-table thead th.text-right {
	text-align: right;
}
.clean-table tbody td {
	padding: 11px 10px;
	border-bottom: 1px solid #f1f5f9;
	color: var(--v2-ink, #0f172a);
}
.clean-table tfoot .total-row td {
	padding: 12px 10px;
	font-weight: 800;
	color: var(--v2-ink, #0f172a);
	border-top: 1px solid #e2e8f0;
}
.text-right {
	text-align: right;
}
.method-label {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-weight: 600;
}
.method-dot {
	width: 9px;
	height: 9px;
	border-radius: 999px;
	flex-shrink: 0;
}

.breakdown-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
	align-items: start;
}
.cat-list,
.item-list {
	display: flex;
	flex-direction: column;
}
.cat-block {
	padding: 12px 0;
	border-bottom: 1px solid #edf2f7;
}
.cat-block:first-child {
	padding-top: 2px;
}
.cat-head-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	margin-bottom: 6px;
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.cat-name,
.cat-item-name,
.flat-item-name {
	min-width: 0;
	overflow-wrap: anywhere;
}
.cat-amt,
.cat-item-amt,
.flat-item-amt {
	flex-shrink: 0;
	white-space: nowrap;
}
.cat-item-wrap {
	display: flex;
	flex-direction: column;
	gap: 3px;
	margin-bottom: 6px;
}
.cat-item-wrap:last-child {
	margin-bottom: 0;
}
.cat-item-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	font-size: 13px;
	color: #334155;
}
.qty-prefix {
	font-weight: 600;
	color: #475569;
	margin-right: 4px;
}
.pkg-comp-row {
	padding-left: 14px;
	font-size: 12px;
	color: #475569;
	line-height: 1.4;
}
.flat-item-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	padding: 8px 0;
	border-bottom: 1px solid #f1f5f9;
	font-size: 13px;
	color: #1e293b;
}
.breakdown-total-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	padding-top: 12px;
	margin-top: 4px;
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.breakdown-note {
	margin: 12px 0 0;
	font-size: 12px;
	line-height: 1.5;
	color: #475569;
}

.status-card {
	min-height: 120px;
	display: flex;
	flex-direction: column;
}
.status-empty {
	flex: 1;
	display: flex;
	align-items: center;
	justify-content: center;
	text-align: center;
	color: #475569;
	font-size: 13.5px;
	padding: 16px 8px;
}
.status-body {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.status-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	font-size: 13px;
	color: #334155;
	padding-bottom: 8px;
	border-bottom: 1px solid #f1f5f9;
}
.status-total-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 10px;
	padding-top: 4px;
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.loading-box {
	padding: 28px 16px;
	text-align: center;
	color: #475569;
	font-size: 13.5px;
}
@media (hover: hover) and (pointer: fine) {
	.gran-btn:hover:not(:disabled):not(.is-active) {
		background: rgba(255, 255, 255, 0.55);
		color: #0f172a;
	}
}
@media (max-width: 1024px) {
	.kpi-grid-4 {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.payment-grid,
	.breakdown-grid {
		grid-template-columns: 1fr;
	}
}
@media (max-width: 640px) {
	.panel-card {
		padding: 14px;
	}
	.gran-btn {
		min-height: 36px;
		padding: 0 9px;
		font-size: 12px;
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
