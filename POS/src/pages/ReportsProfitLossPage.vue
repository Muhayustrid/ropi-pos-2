<template>
	<section class="report-page">
		<PageHeader title="reports.profitLossTitle" class="no-print">
			<template v-if="activeOutlet" #actions>
				<ReportActionMenu
					:items="actionMenuItems"
					:disabled="loading || exporting || printing"
				/>
			</template>
		</PageHeader>

		<div class="print-only-header">
			<h1>{{ t("reports.profitLossTitle") }}</h1>
			<p class="print-meta">
				<strong>{{ report.outlet_name || auth.activeOutlet?.outlet_name || activeOutlet }}</strong>
				<span v-if="isoRangeBadge"> · {{ isoRangeBadge }}</span>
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
					:aria-label="t('reports.profitLossTitle')"
					@change="loadReport"
				/>
			</div>

			<div class="no-print">
				<ErpFilterPopover
					v-model:search="searchQuery"
					v-model:conditions="filterConditions"
					:fields="filterFields"
					:extra-active-count="includeExpenses ? 0 : 1"
					placeholder="Cari akun atau pos keuangan..."
					@apply="handleFilterApply"
					@reset="handleFilterReset"
				>
					<template #popover-extra>
						<label class="opex-filter-option">
							<input
								v-model="includeExpenses"
								type="checkbox"
								data-include-expenses
								@change="loadReport"
							/>
							<span>Sertakan Beban Operasional</span>
						</label>
					</template>
				</ErpFilterPopover>
			</div>

			<div class="kpi-grid-4">
				<ReportKpiCard
					data-pnl-kpi-revenue
					icon="payments"
					tone="cyan"
					label="Penjualan Bersih"
					:value="formatRupiah(pnl.net_sales_excl_tax)"
					:sub="`${Number(pnl.order_count || 0).toLocaleString('id-ID')} transaksi`"
				/>
				<ReportKpiCard
					data-pnl-kpi-hpp
					icon="shopping_cart"
					tone="amber"
					label="Harga Pokok (HPP)"
					:value="formatRupiah(pnl.total_hpp)"
					:sub="hppShareSub"
				/>
				<ReportKpiCard
					data-pnl-kpi-gross
					icon="trending_up"
					tone="blue"
					label="Laba Kotor"
					:value="formatRupiah(pnl.gross_profit)"
					:sub="`${formatPct(pnl.gross_margin_pct, 0)} margin kotor`"
				/>
				<ReportKpiCard
					data-pnl-kpi-net
					icon="account_balance_wallet"
					:tone="Number(pnl.net_profit || 0) < 0 ? 'red' : 'cyan'"
					label="Laba Bersih"
					:value="formatRupiah(pnl.net_profit)"
					:sub="`${formatPct(pnl.net_margin_pct, 0)} margin bersih`"
					:value-class="Number(pnl.net_profit || 0) < 0 ? 'val-negative' : ''"
				/>
			</div>

			<ReportGroupedBarChart
				:title="`Perbandingan Pendapatan vs Beban Operasional (${displayYear})`"
				:badge="isoRangeBadge"
				badge-tone="green"
				:items="comparisonChartItems"
				primary-label="Pendapatan"
				secondary-label="Beban & Biaya"
			/>

			<div class="panel-card table-card">
				<div class="table-card-head">
					<h2 class="table-card-title">Rincian Laporan Laba Rugi</h2>
					<span class="currency-note">Semua nilai dalam Rupiah (IDR)</span>
				</div>

				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<div v-else class="pnl-table-wrap">
					<table class="pnl-statement" data-pnl-statement>
						<thead>
							<tr>
								<th class="col-account">Akun / Pos Keuangan</th>
								<th class="col-cat">Kategori</th>
								<th
									v-for="col in visibleMonths"
									:key="col.month"
									class="text-right tabular-nums"
								>
									{{ col.label }}
								</th>
								<th class="text-right">Total</th>
								<th class="text-right">% Pendapatan</th>
							</tr>
						</thead>
						<tbody>
							<template v-for="section in visibleSections" :key="section.key">
								<tr class="pnl-section-row">
									<th :colspan="4 + visibleMonths.length">{{ section.title }}</th>
								</tr>
								<tr
									v-for="row in section.rows"
									:key="row.key"
									:class="{
										'pnl-subtotal-row': row.isSubtotal,
										'pnl-empty-row': row.isEmpty,
									}"
								>
									<td :class="row.isSubtotal ? 'label-accent' : 'label-indent'">
										{{ row.label }}
									</td>
									<td :class="row.isSubtotal ? 'cat-bold' : 'cat-muted'">
										{{ row.category }}
									</td>
									<td
										v-for="col in visibleMonths"
										:key="`${row.key}-${col.month}`"
										class="text-right tabular-nums"
									>
										<template v-if="!row.isEmpty">
											{{ formatStatementAmount(row.byMonth[col.month] ?? 0, row.negative) }}
										</template>
									</td>
									<td class="text-right tabular-nums" :class="{ 'amt-bold': row.isSubtotal }">
										<template v-if="!row.isEmpty">
											{{ formatStatementAmount(row.total, row.negative) }}
										</template>
									</td>
									<td
										class="text-right tabular-nums"
										:class="row.isSubtotal ? 'pct-accent' : 'pct-muted'"
									>
										<template v-if="!row.isEmpty">{{ shareOfRevenue(row.total) }}</template>
									</td>
								</tr>
							</template>

							<tr class="pnl-total-row">
								<td class="label-accent">Laba Bersih Operasional</td>
								<td class="label-accent col-cat">Hasil Akhir</td>
								<td
									v-for="col in visibleMonths"
									:key="`net-${col.month}`"
									class="text-right tabular-nums amt-bold"
									:class="Number(col.net_profit || 0) < 0 ? 'val-negative' : ''"
								>
									{{ formatRupiah(col.net_profit) }}
								</td>
								<td
									class="text-right tabular-nums amt-bold"
									:class="Number(pnl.net_profit || 0) < 0 ? 'val-negative' : ''"
								>
									{{ formatRupiah(pnl.net_profit) }}
								</td>
								<td class="text-right tabular-nums pct-accent">
									{{ formatPct(pnl.net_margin_pct, 0) }}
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
import { callMethod, downloadMethodFile } from "@/api/client"
import ReportActionMenu from "@/components/reports/ReportActionMenu.vue"
import ReportGroupedBarChart from "@/components/reports/ReportGroupedBarChart.vue"
import ReportKpiCard from "@/components/reports/ReportKpiCard.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { resolvePresetRange } from "@/utils/periodPresets"
import { printProfitLossReport } from "@/utils/print/printService"
import { formatIsoRangeBadge, formatPct } from "@/utils/reportFormat"

const MONTHS_ID = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Agu", "Sep", "Okt", "Nov", "Des"]

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const initialRange = resolvePresetRange("today")
const periodPreset = ref("today")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const includeExpenses = ref(true)
const searchQuery = ref("")
const filterConditions = ref([])

const loading = ref(false)
const exporting = ref(false)
const printing = ref(false)
const report = ref({})
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0
let unmounted = false

const pnl = computed(() => report.value.pnl || {})
const expenseBreakdown = computed(() => pnl.value.expense_breakdown || [])
const effectiveFrom = computed(() => report.value.date_from || dateFrom.value)
const effectiveTo = computed(() => report.value.date_to || dateTo.value)
const isoRangeBadge = computed(() => formatIsoRangeBadge(effectiveFrom.value, effectiveTo.value))

const displayYear = computed(() => {
	const raw = effectiveTo.value || effectiveFrom.value || ""
	const m = raw.match(/^(\d{4})/)
	return m ? m[1] : String(new Date().getFullYear())
})

const filterFields = computed(() => [
	{
		key: "section",
		label: "Bagian Laporan",
		type: "select",
		options: [
			{ value: "revenue", label: "1. Pendapatan" },
			{ value: "hpp", label: "2. HPP" },
			{ value: "opex", label: "3. Beban Operasional" },
		],
	},
])

const hppShareSub = computed(() => {
	const rev = Number(pnl.value.net_sales_excl_tax || 0)
	const hpp = Number(pnl.value.total_hpp || 0)
	const pct = rev > 0 ? (hpp / rev) * 100 : 0
	return `${formatPct(pct, 0)} dari penjualan`
})

const monthlySeries = computed(() => {
	if (Array.isArray(pnl.value.monthly_series) && pnl.value.monthly_series.length) {
		return pnl.value.monthly_series
	}
	const refDate = effectiveTo.value || effectiveFrom.value || "2026-12-01"
	const mk = refDate.slice(0, 7)
	const [y, m] = mk.split("-")
	const label = `${MONTHS_ID[Number(m) - 1] || m} ${y}`
	const expByCat = {}
	for (const exp of expenseBreakdown.value) {
		const id = exp.category || exp.category_name
		expByCat[id] = Number(exp.total_amount ?? exp.amount ?? 0)
	}
	const hpp = Number(pnl.value.total_hpp || 0)
	const applied = Number(pnl.value.applied_expenses || 0)
	return [
		{
			month: mk,
			label,
			gross_sales: Number(pnl.value.gross_sales || 0),
			total_discounts: Number(pnl.value.total_discounts || 0),
			total_returns: Number(pnl.value.total_returns || 0),
			net_sales_excl_tax: Number(pnl.value.net_sales_excl_tax || 0),
			total_hpp: hpp,
			gross_profit: Number(pnl.value.gross_profit || 0),
			applied_expenses: applied,
			total_cost_and_expenses: hpp + applied,
			net_profit: Number(pnl.value.net_profit || 0),
			expense_by_category: expByCat,
		},
	]
})

const visibleMonths = computed(() => monthlySeries.value.slice(-6))

const comparisonChartItems = computed(() =>
	monthlySeries.value.map((m) => ({
		key: m.month,
		label: m.label,
		primary: Number(m.net_sales_excl_tax || 0),
		secondary: Number(m.total_cost_and_expenses ?? Number(m.total_hpp || 0) + Number(m.applied_expenses || 0)),
		net: Number(m.net_profit || 0),
	})),
)

function buildMonthMap(getter) {
	const map = {}
	for (const m of visibleMonths.value) {
		map[m.month] = Number(getter(m) || 0)
	}
	return map
}

const allSections = computed(() => {
	const revRows = [
		{
			key: "gross_sales",
			label: "Penjualan Kotor",
			category: "Pendapatan",
			total: Number(pnl.value.gross_sales || 0),
			byMonth: buildMonthMap((m) => m.gross_sales),
		},
	]
	if (Number(pnl.value.total_discounts || 0) > 0) {
		revRows.push({
			key: "discounts",
			label: "Diskon Penjualan",
			category: "Pengurang Pendapatan",
			negative: true,
			total: Number(pnl.value.total_discounts || 0),
			byMonth: buildMonthMap((m) => m.total_discounts),
		})
	}
	if (Number(pnl.value.total_returns || 0) > 0) {
		revRows.push({
			key: "returns",
			label: "Retur Penjualan",
			category: "Pengurang Pendapatan",
			negative: true,
			total: Number(pnl.value.total_returns || 0),
			byMonth: buildMonthMap((m) => m.total_returns),
		})
	}
	revRows.push({
		key: "net_sales",
		label: "Penjualan Bersih",
		category: "Subtotal",
		isSubtotal: true,
		total: Number(pnl.value.net_sales_excl_tax || 0),
		byMonth: buildMonthMap((m) => m.net_sales_excl_tax),
	})

	const hppRows = [
		{
			key: "total_hpp",
			label: "Harga Pokok Penjualan (HPP)",
			category: "Cost of Goods Sold",
			total: Number(pnl.value.total_hpp || 0),
			byMonth: buildMonthMap((m) => m.total_hpp),
		},
		{
			key: "gross_profit",
			label: "Laba Kotor",
			category: "Subtotal",
			isSubtotal: true,
			total: Number(pnl.value.gross_profit || 0),
			byMonth: buildMonthMap((m) => m.gross_profit),
		},
	]

	const opexRows = []
	if (!includeExpenses.value) {
		opexRows.push({
			key: "opex-excluded",
			label: t("reports.statExpensesExcludedSub", {
				amount: formatRupiah(pnl.value.raw_total_expenses || 0),
			}),
			category: "Dinonaktifkan",
			isEmpty: true,
			total: 0,
			byMonth: {},
		})
	} else if (expenseBreakdown.value.length) {
		for (const exp of expenseBreakdown.value) {
			const catKey = exp.category || exp.category_name
			const amount = Number(exp.total_amount ?? exp.amount ?? 0)
			opexRows.push({
				key: `exp-${catKey}`,
				label: exp.category_name || catKey,
				category: "Beban Operasional",
				total: amount,
				byMonth: buildMonthMap((m) => m.expense_by_category?.[catKey] || 0),
			})
		}
		opexRows.push({
			key: "opex-subtotal",
			label: "Total Beban Operasional",
			category: "Subtotal",
			isSubtotal: true,
			total: Number(pnl.value.applied_expenses || 0),
			byMonth: buildMonthMap((m) => m.applied_expenses),
		})
	} else {
		opexRows.push({
			key: "opex-empty",
			label: "Belum ada beban operasional pada periode ini",
			category: "-",
			isEmpty: true,
			total: 0,
			byMonth: {},
		})
	}

	return [
		{ key: "revenue", title: "1. Pendapatan", rows: revRows },
		{ key: "hpp", title: "2. HPP", rows: hppRows },
		{ key: "opex", title: "3. Beban Operasional", rows: opexRows },
	]
})

const visibleSections = computed(() => {
	const needle = searchQuery.value.trim().toLowerCase()
	const secCond = (filterConditions.value || []).find((c) => c.field === "section" && c.value)
	return allSections.value
		.filter((sec) => !secCond || sec.key === secCond.value)
		.map((sec) => {
			if (!needle) return sec
			const matched = sec.rows.filter(
				(row) =>
					row.label.toLowerCase().includes(needle) ||
					row.category.toLowerCase().includes(needle) ||
					sec.title.toLowerCase().includes(needle),
			)
			return { ...sec, rows: matched }
		})
		.filter((sec) => sec.rows.length > 0)
})

function shareOfRevenue(amount) {
	const rev = Number(pnl.value.net_sales_excl_tax || 0)
	if (rev <= 0) return "0%"
	return formatPct((Number(amount || 0) / rev) * 100, 0)
}

function formatStatementAmount(amount, isNegative = false) {
	const formatted = formatRupiah(Math.abs(Number(amount || 0)))
	if (isNegative && Number(amount || 0) > 0) return `- ${formatted}`
	return Number(amount || 0) < 0 ? `-${formatted}` : formatted
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function handleFilterApply() {
	// Client-side section filter applies reactively.
}

function handleFilterReset() {
	if (!includeExpenses.value) {
		includeExpenses.value = true
		loadReport()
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
			include_expenses: includeExpenses.value ? 1 : 0,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		report.value = data || {}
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
				include_expenses: includeExpenses.value ? 1 : 0,
			},
			`laba-rugi-${activeOutlet.value}-${dateFrom.value}-${dateTo.value}.xlsx`,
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
				include_expenses: includeExpenses.value ? 1 : 0,
			},
			`laba-rugi-${activeOutlet.value}-${dateFrom.value}-${dateTo.value}.csv`,
		)
	} catch (error) {
		setNotice("error", error?.message || t("reports.exportCsvFailed"))
	} finally {
		exporting.value = false
	}
}

async function handlePrint() {
	if (!activeOutlet.value || printing.value) return
	printing.value = true
	try {
		const result = await printProfitLossReport(report.value, auth.activeOutlet, {
			dateFrom: effectiveFrom.value,
			dateTo: effectiveTo.value,
			includeExpenses: includeExpenses.value,
		})
		if (unmounted) return
		if (result?.ok) {
			setNotice("success", t("reports.printSuccess"))
		} else {
			setNotice("error", t("reports.printFailed", { reason: result?.error || "-" }))
		}
	} catch (error) {
		if (!unmounted) {
			setNotice("error", t("reports.printFailed", { reason: error?.message || "-" }))
		}
	} finally {
		printing.value = false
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
.opex-filter-option {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	font-weight: 600;
	color: #334155;
	cursor: pointer;
	user-select: none;
}
.opex-filter-option input {
	width: 18px;
	height: 18px;
	accent-color: #0070cc;
}

.kpi-grid-4 {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 10px;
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
.currency-note {
	font-size: 12px;
	color: #475569;
	font-weight: 500;
}
.pnl-table-wrap {
	width: 100%;
	overflow-x: auto;
	-webkit-overflow-scrolling: touch;
}
.pnl-statement {
	width: 100%;
	border-collapse: collapse;
	font-size: 13.5px;
}
.pnl-statement thead th {
	background: #f8fafc;
	color: #475569;
	font-size: 12px;
	font-weight: 600;
	padding: 10px 12px;
	text-align: left;
	border-bottom: 1px solid #e2e8f0;
	white-space: nowrap;
}
.pnl-statement thead th.text-right {
	text-align: right;
}
.pnl-statement td {
	padding: 10px 12px;
	border-bottom: 1px solid #f1f5f9;
	color: var(--v2-ink, #0f172a);
}
.pnl-section-row th {
	text-align: left;
	padding: 11px 12px 9px;
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	background: #f8fafc;
	border-bottom: 1px solid #edf2f7;
}
.label-indent {
	padding-left: 18px !important;
	color: #1e293b;
}
.label-accent {
	padding-left: 18px !important;
	color: #0070cc !important;
	font-weight: 700;
}
.cat-muted {
	color: #475569;
}
.cat-bold {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.pct-muted {
	color: #475569;
}
.pct-accent {
	color: #0070cc !important;
	font-weight: 700;
}
.amt-bold {
	font-weight: 800;
}
.pnl-subtotal-row td {
	background: #fafcff;
	border-top: 1px solid #e2e8f0;
	border-bottom: 1px solid #e2e8f0;
}
.pnl-empty-row td {
	color: #475569;
	font-style: italic;
}
.pnl-total-row td {
	background: #eef6ff;
	border-top: 2px solid #bfdbfe;
	padding: 13px 12px;
	font-size: 14px;
}
.pnl-total-row .label-accent {
	padding-left: 12px !important;
}
.text-right {
	text-align: right;
}
.val-negative {
	color: #dc2626 !important;
}
.loading-box {
	padding: 28px 16px;
	text-align: center;
	color: #475569;
	font-size: 13.5px;
}

@media (max-width: 1024px) {
	.kpi-grid-4 {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 640px) {
	.panel-card {
		padding: 14px;
	}
	.pnl-statement {
		font-size: 12.5px;
	}
	.pnl-statement thead th,
	.pnl-statement td {
		padding: 9px 8px;
	}
	.col-cat,
	.cat-muted,
	.cat-bold {
		display: none;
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
}
</style>
