<template>
	<section class="reports-page">
		<PageHeader title="reports.salesTitle" class="no-print">
			<template #actions>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-export-xlsx
					:disabled="!activeOutlet || exportingXlsx || exportingCsv || loading"
					@click="handleExportXlsx"
				>
					<span class="ms" aria-hidden="true">download</span>
					<span>{{ exportingXlsx ? t("reports.exporting") : t("reports.exportXlsx") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-export-csv
					:disabled="!activeOutlet || exportingCsv || exportingXlsx || loading"
					@click="handleExportCsv"
				>
					<span class="ms" aria-hidden="true">download</span>
					<span>{{ exportingCsv ? t("reports.exporting") : t("reports.exportCsv") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-print-a4
					:disabled="!activeOutlet || loading"
					@click="handlePrintA4"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ t("reports.printA4") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					data-refresh-report
					:aria-label="t('common.refresh')"
					:disabled="!activeOutlet || loading"
					@click="loadReport"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</template>
		</PageHeader>

		<div class="print-only-header">
			<h1>{{ t("reports.salesTitle") }}</h1>
			<p class="print-meta">
				<strong>{{ report.outlet_name || auth.activeOutlet?.outlet_name || activeOutlet }}</strong>
				<span> · {{ t("reports.periodLabel", { from: report.date_from || dateFrom, to: report.date_to || dateTo }) }}</span>
				<span> · {{ report.include_expenses ? t("reports.expensesIncluded") : t("reports.expensesExcluded") }}</span>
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
			<div class="panel-card controls-card no-print">
				<div class="controls-row">
					<div class="preset-group" role="group" :aria-label="t('reports.salesTitle')">
						<button
							v-for="preset in presetOptions"
							:key="preset.key"
							type="button"
							class="preset-btn"
							:class="{ active: activePreset === preset.key }"
							:data-preset="preset.key"
							:aria-pressed="String(activePreset === preset.key)"
							@click="selectPreset(preset.key)"
						>
							{{ preset.label }}
						</button>
					</div>

					<label class="checkbox-control">
						<input
							v-model="includeExpenses"
							type="checkbox"
							data-include-expenses
							@change="handleIncludeExpensesChange"
						/>
						<span>{{ t("reports.includeExpenses") }}</span>
					</label>
				</div>

				<div class="controls-subrow">
					<form class="date-range-form" @submit.prevent="applyDateRange">
						<div class="form-field inline-field">
							<label :for="`${uid}-date-from`" class="form-label">{{ t("reports.dateFrom") }}</label>
							<input
								:id="`${uid}-date-from`"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-date-from
								@input="onDateInput"
							/>
						</div>
						<div class="form-field inline-field">
							<label :for="`${uid}-date-to`" class="form-label">{{ t("reports.dateTo") }}</label>
							<input
								:id="`${uid}-date-to`"
								v-model="dateTo"
								type="date"
								class="form-input field-control"
								data-date-to
								@input="onDateInput"
							/>
						</div>
						<button
							type="submit"
							class="btn btn-primary action-btn"
							data-apply-period
							:disabled="loading"
						>
							{{ t("common.apply") }}
						</button>
					</form>

					<div class="thermal-group">
						<div class="form-field inline-field">
							<label :for="`${uid}-thermal-date`" class="form-label">
								{{ t("reports.thermalDateLabel") }}
							</label>
							<input
								:id="`${uid}-thermal-date`"
								v-model="thermalDate"
								type="date"
								class="form-input field-control"
								data-thermal-date
							/>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-print-thermal
							:disabled="thermalPrinting"
							@click="handlePrintThermal"
						>
							<span class="ms" aria-hidden="true">print</span>
							<span>{{ thermalPrinting ? t("reports.thermalPrinting") : t("reports.printThermal") }}</span>
						</button>
					</div>
				</div>
			</div>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<template v-else>
				<div class="stats-grid">
					<StatCard
						data-stat-net-sales
						icon="payments"
						tone="primary"
						:label="t('reports.statNetSales')"
						:value="formatRupiah(pnl.net_sales_excl_tax)"
						:sub="ordersSubtext"
					/>
					<StatCard
						data-stat-hpp
						icon="inventory_2"
						tone="warning"
						:label="t('reports.statTotalHpp')"
						:value="formatRupiah(pnl.total_hpp)"
					/>
					<StatCard
						data-stat-gross-profit
						icon="receipt_long"
						tone="success"
						:label="t('reports.statGrossProfit')"
						:value="formatRupiah(pnl.gross_profit)"
						:sub="t('reports.statMarginSub', { pct: formatMarginPct(pnl.gross_margin_pct) })"
					/>
					<StatCard
						data-stat-expenses
						icon="local_offer"
						:tone="reportIncludesExpenses ? 'danger' : 'gray'"
						:label="t('reports.statExpenses')"
						:value="formatRupiah(pnl.applied_expenses)"
						:sub="expensesSubtext"
					/>
					<StatCard
						data-stat-net-profit
						icon="account_balance_wallet"
						:tone="toFiniteNumber(pnl.net_profit) < 0 ? 'danger' : 'success'"
						:label="t('reports.statNetProfit')"
						:value="formatRupiah(pnl.net_profit)"
						:sub="t('reports.statMarginSub', { pct: formatMarginPct(pnl.net_margin_pct) })"
					/>
					<StatCard
						data-stat-cashflow
						icon="swap_horiz"
						:tone="toFiniteNumber(cashflow.net_cashflow) < 0 ? 'danger' : 'primary'"
						:label="t('reports.statNetCashflow')"
						:value="formatRupiah(cashflow.net_cashflow)"
						:sub="t('reports.statCashInSub', { amount: formatRupiah(cashflow.cash_in_total) })"
					/>
				</div>

				<div class="panel-card chart-card">
					<div class="section-header">
						<h2 class="section-title">
							{{ reportIncludesExpenses ? t("reports.chartTitle") : t("reports.chartTitleNoExpenses") }}
						</h2>
						<div class="chart-legend" aria-hidden="true">
							<span class="legend-item">
								<span class="legend-swatch swatch-sales" />
								<span>{{ t("reports.chartLegendSales") }}</span>
							</span>
							<span v-if="reportIncludesExpenses" class="legend-item">
								<span class="legend-swatch swatch-expenses" />
								<span>{{ t("reports.chartLegendExpenses") }}</span>
							</span>
							<span class="legend-item">
								<span class="legend-swatch swatch-profit" />
								<span>{{ t("reports.chartLegendProfit") }}</span>
							</span>
							<span class="legend-item">
								<span class="legend-swatch swatch-loss" />
								<span>{{ t("reports.chartLegendLoss") }}</span>
							</span>
						</div>
					</div>

					<EmptyState
						v-if="!chart.hasData || !chart.hasNonZero"
						icon="history"
						:title="t('reports.chartEmptyTitle')"
						:message="t('reports.chartEmptyBody')"
					/>
					<div v-else class="chart-scroll">
						<svg
							class="daily-chart-svg"
							:viewBox="`0 0 ${chart.width} ${chart.height}`"
							:style="chart.width > 760 ? { minWidth: `${chart.width}px` } : undefined"
							role="img"
							:aria-label="chart.summaryText"
							preserveAspectRatio="xMidYMid meet"
							data-daily-chart
						>
							<title>{{ chart.summaryText }}</title>
							<g class="chart-grid">
								<template v-for="tick in chart.yTicks" :key="`tick-${tick.value}`">
									<line
										:x1="chart.paddingLeft"
										:x2="chart.width - chart.paddingRight"
										:y1="tick.y"
										:y2="tick.y"
										:class="tick.value === 0 ? 'axis-zero-line' : 'axis-grid-line'"
									/>
									<text
										:x="chart.paddingLeft - 8"
										:y="tick.y + 4"
										text-anchor="end"
										class="axis-label tabular-nums"
									>
										{{ tick.label }}
									</text>
								</template>
							</g>
							<g class="chart-bars">
								<g v-for="bar in chart.bars" :key="bar.key">
									<rect
										:x="bar.salesRect.x"
										:y="bar.salesRect.y"
										:width="bar.salesRect.width"
										:height="bar.salesRect.height"
										:fill="bar.salesRect.color"
										rx="1.5"
									>
										<title>{{ bar.tooltip }}</title>
									</rect>
									<rect
										v-if="bar.expenseRect"
										:x="bar.expenseRect.x"
										:y="bar.expenseRect.y"
										:width="bar.expenseRect.width"
										:height="bar.expenseRect.height"
										:fill="bar.expenseRect.color"
										rx="1.5"
									>
										<title>{{ bar.tooltip }}</title>
									</rect>
									<rect
										:x="bar.profitRect.x"
										:y="bar.profitRect.y"
										:width="bar.profitRect.width"
										:height="bar.profitRect.height"
										:fill="bar.profitRect.color"
										rx="1.5"
									>
										<title>{{ bar.tooltip }}</title>
									</rect>
								</g>
							</g>
							<g class="chart-x-labels">
								<text
									v-for="bar in chart.bars"
									v-show="bar.showLabel"
									:key="`lbl-${bar.key}`"
									:x="bar.labelX"
									:y="chart.height - 12"
									text-anchor="middle"
									class="axis-label tabular-nums"
								>
									{{ bar.shortDate }}
								</text>
							</g>
						</svg>
					</div>
				</div>

				<div class="page-tabs no-print" role="tablist" :aria-label="t('reports.salesTabsLabel')">
					<button
						:id="`${uid}-tab-pnl`"
						ref="pnlTabBtn"
						type="button"
						role="tab"
						data-tab="pnl"
						class="tab-btn"
						:class="{ active: activeTab === 'pnl' }"
						:aria-selected="String(activeTab === 'pnl')"
						:tabindex="activeTab === 'pnl' ? 0 : -1"
						:aria-controls="`${uid}-panel-pnl`"
						@click="activeTab = 'pnl'"
						@keydown="onTabKeydown"
					>
						<span class="ms" aria-hidden="true">receipt_long</span>
						<span>{{ t("reports.tabPnl") }}</span>
					</button>
					<button
						:id="`${uid}-tab-cashflow`"
						ref="cashflowTabBtn"
						type="button"
						role="tab"
						data-tab="cashflow"
						class="tab-btn"
						:class="{ active: activeTab === 'cashflow' }"
						:aria-selected="String(activeTab === 'cashflow')"
						:tabindex="activeTab === 'cashflow' ? 0 : -1"
						:aria-controls="`${uid}-panel-cashflow`"
						@click="activeTab = 'cashflow'"
						@keydown="onTabKeydown"
					>
						<span class="ms" aria-hidden="true">account_balance_wallet</span>
						<span>{{ t("reports.tabCashflow") }}</span>
					</button>
				</div>

				<div
					v-show="activeTab === 'pnl'"
					:id="`${uid}-panel-pnl`"
					role="tabpanel"
					:aria-labelledby="`${uid}-tab-pnl`"
					class="report-section-stack print-panel"
				>
					<div class="panel-card table-card">
						<div class="card-head">
							<h2 class="section-title">{{ t("reports.pnlHeading") }}</h2>
							<p class="section-note">{{ t("reports.pnlReconcileNote") }}</p>
						</div>
						<DataTable :rows="pnlRows" :columns="statementColumns" row-key="key" :mobile-cards="false">
							<template #cell-label="{ row }">
								<span :class="{ 'row-strong': row.highlight }">{{ row.label }}</span>
							</template>
							<template #cell-note="{ row }">
								<span class="muted-note">{{ row.note || "-" }}</span>
							</template>
							<template #cell-amount="{ row }">
								<span
									class="tabular-nums"
									:class="[row.highlight ? 'row-strong' : '', row.toneClass]"
								>
									{{ row.display }}
								</span>
							</template>
						</DataTable>
					</div>

					<div class="panel-card table-card">
						<div class="card-head">
							<h2 class="section-title">{{ t("reports.paymentHeading") }}</h2>
						</div>
						<DataTable :rows="paymentBreakdown" :columns="paymentColumns" row-key="_key">
							<template #cell-payment_method_name="{ row }">
								<strong class="cell-primary">{{ row.payment_method_name || "-" }}</strong>
							</template>
							<template #cell-payment_category="{ row }">
								<span>{{ row.payment_category || "-" }}</span>
							</template>
							<template #cell-order_count="{ row }">
								<span class="tabular-nums">{{ formatQuantity(row.order_count) }}</span>
							</template>
							<template #cell-return_count="{ row }">
								<span class="tabular-nums">{{ formatQuantity(row.return_count) }}</span>
							</template>
							<template #cell-gross_amount="{ row }">
								<span class="tabular-nums">{{ formatRupiah(row.gross_amount) }}</span>
							</template>
							<template #cell-return_amount="{ row }">
								<span class="tabular-nums">{{ formatRupiah(row.return_amount) }}</span>
							</template>
							<template #cell-net_amount="{ row }">
								<strong class="cell-primary tabular-nums">{{ formatRupiah(row.net_amount) }}</strong>
							</template>
							<template #empty>
								<EmptyState icon="payments" :message="t('reports.paymentEmpty')" />
							</template>
						</DataTable>
					</div>

					<div class="panel-card table-card">
						<div class="card-head">
							<h2 class="section-title">{{ t("reports.topItemsHeading") }}</h2>
							<p class="section-note">{{ t("reports.topItemsNote") }}</p>
						</div>
						<DataTable :rows="topItems" :columns="topItemColumns" row-key="_key">
							<template #cell-item_name="{ row }">
								<div class="name-with-badge">
									<strong class="cell-primary">{{ row.item_name || row.item_code || "-" }}</strong>
									<StatusBadge
										v-if="Number(row.is_package) === 1"
										:label="t('reports.packageBadge')"
										tone="primary"
									/>
								</div>
							</template>
							<template #cell-qty="{ row }">
								<span class="tabular-nums">{{ formatQuantity(row.qty) }}</span>
							</template>
							<template #cell-revenue="{ row }">
								<span class="tabular-nums">{{ formatRupiah(row.revenue) }}</span>
							</template>
							<template #cell-hpp="{ row }">
								<span class="tabular-nums">{{ formatRupiah(row.hpp) }}</span>
							</template>
							<template #cell-gross_profit="{ row }">
								<span class="tabular-nums cell-primary">{{ formatRupiah(row.gross_profit) }}</span>
							</template>
							<template #empty>
								<EmptyState icon="shopping_bag" :message="t('reports.topItemsEmpty')" />
							</template>
						</DataTable>
					</div>

					<div class="panel-card table-card">
						<div class="card-head">
							<h2 class="section-title">{{ t("reports.categoryHeading") }}</h2>
							<p class="section-note">{{ t("reports.categoryNote") }}</p>
						</div>
						<DataTable :rows="categoryBreakdown" :columns="categoryColumns" row-key="_key">
							<template #cell-category_name="{ row }">
								<strong class="cell-primary">{{ row.category_name || "-" }}</strong>
							</template>
							<template #cell-qty="{ row }">
								<span class="tabular-nums">{{ formatQuantity(row.qty) }}</span>
							</template>
							<template #cell-revenue="{ row }">
								<span class="tabular-nums">{{ formatRupiah(row.revenue) }}</span>
							</template>
							<template #cell-hpp="{ row }">
								<span class="tabular-nums">{{ formatRupiah(row.hpp) }}</span>
							</template>
							<template #cell-gross_profit="{ row }">
								<span class="tabular-nums cell-primary">{{ formatRupiah(row.gross_profit) }}</span>
							</template>
							<template #empty>
								<EmptyState icon="category" :message="t('reports.categoryEmpty')" />
							</template>
						</DataTable>
					</div>

					<div class="panel-card table-card">
						<div class="card-head">
							<h2 class="section-title">{{ t("reports.expenseBreakdownHeading") }}</h2>
							<p v-if="!reportIncludesExpenses" class="section-note">
								{{ t("reports.expenseExcludedNote") }}
							</p>
						</div>
						<DataTable :rows="expenseBreakdown" :columns="expenseColumns" row-key="category">
							<template #cell-category_name="{ row }">
								<strong class="cell-primary">{{ row.category_name || row.category || "-" }}</strong>
							</template>
							<template #cell-count="{ row }">
								<span class="tabular-nums">{{ formatQuantity(row.count) }}</span>
							</template>
							<template #cell-total_amount="{ row }">
								<span class="tabular-nums cell-primary">{{ formatRupiah(row.total_amount) }}</span>
							</template>
							<template #empty>
								<EmptyState icon="local_offer" :message="t('reports.expenseEmpty')" />
							</template>
						</DataTable>
					</div>
				</div>

				<div
					v-show="activeTab === 'cashflow'"
					:id="`${uid}-panel-cashflow`"
					role="tabpanel"
					:aria-labelledby="`${uid}-tab-cashflow`"
					class="report-section-stack print-panel"
				>
					<div class="panel-card table-card">
						<div class="card-head">
							<h2 class="section-title">{{ t("reports.cashflowHeading") }}</h2>
							<p class="section-note">{{ t("reports.payablesSnapshotNote") }}</p>
						</div>
						<DataTable :rows="cashflowRows" :columns="statementColumns" row-key="key" :mobile-cards="false">
							<template #cell-label="{ row }">
								<span :class="{ 'row-strong': row.highlight }">{{ row.label }}</span>
							</template>
							<template #cell-note="{ row }">
								<span class="muted-note">{{ row.note || "-" }}</span>
							</template>
							<template #cell-amount="{ row }">
								<span
									class="tabular-nums"
									:class="[row.highlight ? 'row-strong' : '', row.toneClass]"
								>
									{{ row.display }}
								</span>
							</template>
						</DataTable>
					</div>

					<div class="split-tables">
						<div class="panel-card table-card">
							<div class="card-head">
								<h2 class="section-title">{{ t("reports.cashInByMethodHeading") }}</h2>
							</div>
							<DataTable :rows="cashInByMethod" :columns="methodSummaryColumns" row-key="_key">
								<template #cell-payment_method_name="{ row }">
									<strong class="cell-primary">{{ row.payment_method_name || "-" }}</strong>
								</template>
								<template #cell-payment_category="{ row }">
									<span>{{ row.payment_category || "-" }}</span>
								</template>
								<template #cell-order_count="{ row }">
									<span class="tabular-nums">{{ formatQuantity(row.order_count) }}</span>
								</template>
								<template #cell-amount="{ row }">
									<span class="tabular-nums cell-primary">{{ formatRupiah(row.amount) }}</span>
								</template>
								<template #empty>
									<EmptyState icon="payments" :message="t('reports.noCashInMethods')" />
								</template>
							</DataTable>
						</div>

						<div class="panel-card table-card">
							<div class="card-head">
								<h2 class="section-title">{{ t("reports.returnsByMethodHeading") }}</h2>
							</div>
							<DataTable :rows="returnsByMethod" :columns="methodSummaryColumns" row-key="_key">
								<template #cell-payment_method_name="{ row }">
									<strong class="cell-primary">{{ row.payment_method_name || "-" }}</strong>
								</template>
								<template #cell-payment_category="{ row }">
									<span>{{ row.payment_category || "-" }}</span>
								</template>
								<template #cell-order_count="{ row }">
									<span class="tabular-nums">{{ formatQuantity(row.order_count) }}</span>
								</template>
								<template #cell-amount="{ row }">
									<span class="tabular-nums cell-primary">{{ formatRupiah(row.amount) }}</span>
								</template>
								<template #empty>
									<EmptyState icon="assignment_return" :message="t('reports.noReturnMethods')" />
								</template>
							</DataTable>
						</div>
					</div>
				</div>
			</template>
		</template>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { callMethod, downloadMethodFile } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, formatSignedRupiah, toFiniteNumber } from "@/utils/inventoryHelpers"
import { printDailyThermalSummary } from "@/utils/print/printService"
import {
	buildDailyChartGeometry,
	computePresetDates,
	formatMarginPct,
	isValidIsoDate,
	safeFilenameSegment,
	validateRequiredDateRange,
} from "@/utils/reportHelpers"

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const initialRange = computePresetDates("last30")
const activePreset = ref("last30")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const thermalDate = ref(initialRange.dateTo)
const includeExpenses = ref(true)

const activeTab = ref("pnl")
const pnlTabBtn = ref(null)
const cashflowTabBtn = ref(null)

const loading = ref(false)
const exportingXlsx = ref(false)
const exportingCsv = ref(false)
const thermalPrinting = ref(false)
const report = ref(emptyReport())
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0
let exportSeq = 0
let thermalSeq = 0
let alive = true

const presetOptions = computed(() => [
	{ key: "today", label: t("reports.presetToday") },
	{ key: "last7", label: t("reports.presetLast7") },
	{ key: "last30", label: t("reports.presetLast30") },
	{ key: "month", label: t("reports.presetMonth") },
	{ key: "custom", label: t("reports.presetCustom") },
])

const reportIncludesExpenses = computed(() => Boolean(Number(report.value?.include_expenses)))
const pnl = computed(() => ({ ...emptyPnl(), ...(report.value?.pnl || {}) }))
const cashflow = computed(() => ({ ...emptyCashflow(), ...(report.value?.cashflow || {}) }))

const ordersSubtext = computed(() => {
	const orders = toFiniteNumber(pnl.value.order_count, 0)
	const returns = toFiniteNumber(pnl.value.return_count, 0)
	const voids = toFiniteNumber(pnl.value.void_count, 0)
	if (returns > 0 || voids > 0) {
		return t("reports.statOrdersDetailSub", {
			orders: formatQuantity(orders),
			returns: formatQuantity(returns),
			voids: formatQuantity(voids),
		})
	}
	return t("reports.statOrdersSub", { count: formatQuantity(orders) })
})

const expensesSubtext = computed(() =>
	reportIncludesExpenses.value
		? t("reports.statExpensesIncludedSub")
		: t("reports.statExpensesExcludedSub", { amount: formatRupiah(pnl.value.total_expenses) }),
)

const chart = computed(() =>
	buildDailyChartGeometry(report.value?.daily_series || [], {
		includeExpenses: reportIncludesExpenses.value,
	}),
)

const statementColumns = computed(() => [
	{ key: "label", label: t("reports.colMetric") },
	{ key: "note", label: t("reports.colNote") },
	{ key: "amount", label: t("reports.colAmount"), class: "text-right", width: "180px" },
])

const paymentColumns = computed(() => [
	{ key: "payment_method_name", label: t("reports.colMethod") },
	{ key: "payment_category", label: t("reports.colPayCategory") },
	{ key: "order_count", label: t("reports.colOrderCount"), class: "text-right" },
	{ key: "return_count", label: t("reports.colReturnCount"), class: "text-right" },
	{ key: "gross_amount", label: t("reports.colGross"), class: "text-right" },
	{ key: "return_amount", label: t("reports.colReturnAmount"), class: "text-right" },
	{ key: "net_amount", label: t("reports.colNet"), class: "text-right" },
])

const topItemColumns = computed(() => [
	{ key: "item_name", label: t("reports.colItem") },
	{ key: "qty", label: t("reports.colQtyNet"), class: "text-right" },
	{ key: "revenue", label: t("reports.colItemRevenue"), class: "text-right" },
	{ key: "hpp", label: t("reports.colHpp"), class: "text-right" },
	{ key: "gross_profit", label: t("reports.statGrossProfit"), class: "text-right" },
])

const categoryColumns = computed(() => [
	{ key: "category_name", label: t("reports.colCategory") },
	{ key: "qty", label: t("reports.colQtyNet"), class: "text-right" },
	{ key: "revenue", label: t("reports.colItemRevenue"), class: "text-right" },
	{ key: "hpp", label: t("reports.colHpp"), class: "text-right" },
	{ key: "gross_profit", label: t("reports.statGrossProfit"), class: "text-right" },
])

const expenseColumns = computed(() => [
	{ key: "category_name", label: t("reports.colCategory") },
	{ key: "count", label: t("reports.colExpenseCount"), class: "text-right", width: "120px" },
	{ key: "total_amount", label: t("reports.colAmount"), class: "text-right", width: "180px" },
])

const methodSummaryColumns = computed(() => [
	{ key: "payment_method_name", label: t("reports.colMethod") },
	{ key: "payment_category", label: t("reports.colPayCategory") },
	{ key: "order_count", label: t("reports.colOrderCount"), class: "text-right" },
	{ key: "amount", label: t("reports.colAmount"), class: "text-right" },
])

const paymentBreakdown = computed(() =>
	(report.value?.payment_breakdown || []).map((row, idx) => ({
		...row,
		_key: `${row.payment_method_name || ""}-${row.payment_category || ""}-${idx}`,
	})),
)

const topItems = computed(() =>
	(report.value?.top_items || []).map((row, idx) => ({
		...row,
		_key: `${row.is_package ? "pkg" : "prd"}-${row.item_code || idx}-${idx}`,
	})),
)

const categoryBreakdown = computed(() =>
	(report.value?.category_breakdown || []).map((row, idx) => ({
		...row,
		_key: `${row.category || "none"}-${idx}`,
	})),
)

const expenseBreakdown = computed(() => pnl.value.expense_breakdown || [])

const cashInByMethod = computed(() =>
	(cashflow.value.cash_in_by_method || []).map((row, idx) => ({
		...row,
		_key: `in-${row.payment_method_name || ""}-${row.payment_category || ""}-${idx}`,
	})),
)

const returnsByMethod = computed(() =>
	(cashflow.value.returns_by_method || []).map((row, idx) => ({
		...row,
		_key: `ret-${row.payment_method_name || ""}-${row.payment_category || ""}-${idx}`,
	})),
)

const pnlRows = computed(() => {
	const data = pnl.value
	const grossProfitNum = toFiniteNumber(data.gross_profit, 0)
	const netProfitNum = toFiniteNumber(data.net_profit, 0)
	return [
		{
			key: "gross_sales",
			label: t("reports.metricGrossSales"),
			note: t("reports.statOrdersSub", { count: formatQuantity(data.order_count) }),
			display: formatRupiah(data.gross_sales),
			highlight: false,
			toneClass: "",
		},
		{
			key: "discounts",
			label: t("reports.metricDiscounts"),
			note: "",
			display: formatNegativeOrZero(data.total_discounts),
			highlight: false,
			toneClass: toFiniteNumber(data.total_discounts) > 0 ? "amount-negative" : "",
		},
		{
			key: "voids",
			label: t("reports.metricVoidsInfo"),
			note: t("reports.pnlNoteVoids", { count: formatQuantity(data.void_count) }),
			display: formatRupiah(data.total_voids),
			highlight: false,
			toneClass: "muted-note",
		},
		{
			key: "returns",
			label: t("reports.metricReturnsGross"),
			note: t("reports.pnlNoteReturns", { count: formatQuantity(data.return_count) }),
			display: formatNegativeOrZero(data.total_returns),
			highlight: false,
			toneClass: toFiniteNumber(data.total_returns) > 0 ? "amount-negative" : "",
		},
		{
			key: "net_sales_excl",
			label: t("reports.metricNetSalesExcl"),
			note: t("reports.pnlNoteExcl"),
			display: formatRupiah(data.net_sales_excl_tax),
			highlight: true,
			toneClass: "",
		},
		{
			key: "service_charge",
			label: t("reports.metricServiceCharge"),
			note: "",
			display: formatRupiah(data.total_service_charge),
			highlight: false,
			toneClass: "",
		},
		{
			key: "tax",
			label: t("reports.metricTax"),
			note: "",
			display: formatRupiah(data.total_tax),
			highlight: false,
			toneClass: "",
		},
		{
			key: "rounding",
			label: t("reports.metricRounding"),
			note: "",
			display: formatSignedRupiah(data.total_rounding),
			highlight: false,
			toneClass: "",
		},
		{
			key: "net_sales_incl",
			label: t("reports.metricNetSalesIncl"),
			note: t("reports.pnlNoteIncl"),
			display: formatRupiah(data.net_sales_incl_tax),
			highlight: true,
			toneClass: "",
		},
		{
			key: "total_hpp",
			label: t("reports.metricTotalHpp"),
			note: "",
			display: formatHppDeduction(data.total_hpp),
			highlight: false,
			toneClass:
				toFiniteNumber(data.total_hpp) > 0
					? "amount-negative"
					: toFiniteNumber(data.total_hpp) < 0
						? "amount-positive"
						: "",
		},
		{
			key: "gross_profit",
			label: t("reports.metricGrossProfit"),
			note: t("reports.statMarginSub", { pct: formatMarginPct(data.gross_margin_pct) }),
			display: formatRupiah(data.gross_profit),
			highlight: true,
			toneClass: grossProfitNum < 0 ? "amount-negative" : "amount-positive",
		},
		{
			key: "expenses",
			label: t("reports.metricExpenses"),
			note: expensesSubtext.value,
			display: formatNegativeOrZero(data.applied_expenses),
			highlight: false,
			toneClass: toFiniteNumber(data.applied_expenses) > 0 ? "amount-negative" : "muted-note",
		},
		{
			key: "net_profit",
			label: t("reports.metricNetProfit"),
			note: t("reports.statMarginSub", { pct: formatMarginPct(data.net_margin_pct) }),
			display: formatRupiah(data.net_profit),
			highlight: true,
			toneClass: netProfitNum < 0 ? "amount-negative" : "amount-positive",
		},
	]
})

const cashflowRows = computed(() => {
	const data = cashflow.value
	const netNum = toFiniteNumber(data.net_cashflow, 0)
	return [
		{
			key: "cash_in_total",
			label: t("reports.cashInTotal"),
			note: "",
			display: formatRupiah(data.cash_in_total),
			highlight: true,
			toneClass: "amount-positive",
		},
		{
			key: "cash_out_returns",
			label: t("reports.cashOutReturns"),
			note: "",
			display: formatNegativeOrZero(data.cash_out_returns),
			highlight: false,
			toneClass: toFiniteNumber(data.cash_out_returns) > 0 ? "amount-negative" : "",
		},
		{
			key: "cash_out_purchases",
			label: t("reports.cashOutPurchases"),
			note: "",
			display: formatNegativeOrZero(data.cash_out_purchases),
			highlight: false,
			toneClass: toFiniteNumber(data.cash_out_purchases) > 0 ? "amount-negative" : "",
		},
		{
			key: "cash_out_expenses",
			label: t("reports.cashOutExpenses"),
			note: "",
			display: formatNegativeOrZero(data.cash_out_expenses),
			highlight: false,
			toneClass: toFiniteNumber(data.cash_out_expenses) > 0 ? "amount-negative" : "",
		},
		{
			key: "cash_out_total",
			label: t("reports.cashOutTotal"),
			note: "",
			display: formatNegativeOrZero(data.cash_out_total),
			highlight: true,
			toneClass: toFiniteNumber(data.cash_out_total) > 0 ? "amount-negative" : "",
		},
		{
			key: "net_cashflow",
			label: t("reports.netCashflow"),
			note: "",
			display: formatRupiah(data.net_cashflow),
			highlight: true,
			toneClass: netNum < 0 ? "amount-negative" : "amount-positive",
		},
		{
			key: "outstanding_payables",
			label: t("reports.outstandingPayables"),
			note: t("reports.payablesSnapshotNote"),
			display: formatRupiah(data.total_outstanding_payables),
			highlight: true,
			toneClass: toFiniteNumber(data.total_outstanding_payables) > 0 ? "amount-warning" : "",
		},
	]
})

function emptyPnl() {
	return {
		order_count: 0,
		void_count: 0,
		return_count: 0,
		gross_sales: 0,
		total_discounts: 0,
		total_service_charge: 0,
		total_tax: 0,
		total_rounding: 0,
		total_voids: 0,
		total_returns: 0,
		net_sales_excl_tax: 0,
		net_sales_incl_tax: 0,
		total_hpp: 0,
		gross_profit: 0,
		total_expenses: 0,
		applied_expenses: 0,
		net_profit: 0,
		gross_margin_pct: 0,
		net_margin_pct: 0,
		expense_breakdown: [],
	}
}

function emptyCashflow() {
	return {
		cash_in_by_method: [],
		cash_in_total: 0,
		returns_by_method: [],
		cash_out_returns: 0,
		cash_out_purchases: 0,
		cash_out_expenses: 0,
		cash_out_total: 0,
		net_cashflow: 0,
		total_outstanding_payables: 0,
	}
}

function emptyReport() {
	return {
		outlet: "",
		outlet_name: "",
		date_from: "",
		date_to: "",
		include_expenses: 1,
		pnl: emptyPnl(),
		cashflow: emptyCashflow(),
		payment_breakdown: [],
		top_items: [],
		category_breakdown: [],
		daily_series: [],
	}
}

function formatNegativeOrZero(value) {
	const numeric = toFiniteNumber(value, 0)
	return numeric > 0 ? formatRupiah(-numeric) : formatRupiah(0)
}

function formatHppDeduction(value) {
	const numeric = toFiniteNumber(value, 0)
	return numeric === 0 ? formatRupiah(0) : formatSignedRupiah(-numeric)
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function selectPreset(preset) {
	activePreset.value = preset
	if (preset === "custom") {
		return
	}
	const range = computePresetDates(preset)
	if (!range) {
		return
	}
	dateFrom.value = range.dateFrom
	dateTo.value = range.dateTo
	thermalDate.value = range.dateTo
	loadReport()
}

function onDateInput() {
	activePreset.value = "custom"
}

function applyDateRange() {
	if (!validateRequiredDateRange(dateFrom.value, dateTo.value)) {
		thermalDate.value = dateTo.value
	}
	loadReport()
}

function handleIncludeExpensesChange() {
	loadReport()
}

function onTabKeydown(event) {
	const tabs = ["pnl", "cashflow"]
	const idx = tabs.indexOf(activeTab.value)
	let next = -1
	if (event.key === "ArrowRight") next = (idx + 1) % tabs.length
	else if (event.key === "ArrowLeft") next = (idx - 1 + tabs.length) % tabs.length
	else if (event.key === "Home") next = 0
	else if (event.key === "End") next = tabs.length - 1
	if (next < 0) return
	event.preventDefault()
	const targetTab = tabs[next]
	activeTab.value = targetTab
	const btn = targetTab === "pnl" ? pnlTabBtn.value : cashflowTabBtn.value
	btn?.focus()
}

async function loadReport() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		report.value = emptyReport()
		loading.value = false
		return
	}
	const rangeError = validateRequiredDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		loadSeq += 1
		loading.value = false
		setNotice("error", rangeError)
		return
	}
	const seq = ++loadSeq
	loading.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const payload = await callMethod("ropi_pos_2.api.reports.get_sales_report", {
			outlet,
			date_from: dateFrom.value,
			date_to: dateTo.value,
			include_expenses: includeExpenses.value ? 1 : 0,
		})
		if (!alive || seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		report.value = payload && typeof payload === "object" ? { ...emptyReport(), ...payload } : emptyReport()
	} catch (error) {
		if (!alive || seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("reports.salesLoadFailed"))
	} finally {
		if (alive && seq === loadSeq) {
			loading.value = false
		}
	}
}

async function handleExportXlsx() {
	const outlet = activeOutlet.value
	if (!outlet || exportingXlsx.value || exportingCsv.value) {
		return
	}
	const rangeError = validateRequiredDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		setNotice("error", rangeError)
		return
	}
	const seq = ++exportSeq
	exportingXlsx.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const safeOutlet = safeFilenameSegment(outlet)
		await downloadMethodFile(
			"ropi_pos_2.api.finance.export_report_xlsx",
			{
				outlet,
				date_from: dateFrom.value,
				date_to: dateTo.value,
				include_expenses: includeExpenses.value ? 1 : 0,
			},
			`laporan-${safeOutlet}-${dateFrom.value}-${dateTo.value}.xlsx`,
		)
	} catch (error) {
		if (!alive || seq !== exportSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("reports.exportXlsxFailed"))
	} finally {
		if (alive && seq === exportSeq) {
			exportingXlsx.value = false
		}
	}
}

async function handleExportCsv() {
	const outlet = activeOutlet.value
	if (!outlet || exportingCsv.value || exportingXlsx.value) {
		return
	}
	const rangeError = validateRequiredDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		setNotice("error", rangeError)
		return
	}
	const seq = ++exportSeq
	exportingCsv.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const safeOutlet = safeFilenameSegment(outlet)
		await downloadMethodFile(
			"ropi_pos_2.api.reports.export_sales_csv",
			{
				outlet,
				date_from: dateFrom.value,
				date_to: dateTo.value,
				include_expenses: includeExpenses.value ? 1 : 0,
			},
			`laporan-penjualan-${safeOutlet}-${dateFrom.value}-${dateTo.value}.csv`,
		)
	} catch (error) {
		if (!alive || seq !== exportSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("reports.exportCsvFailed"))
	} finally {
		if (alive && seq === exportSeq) {
			exportingCsv.value = false
		}
	}
}

async function handlePrintThermal() {
	const outlet = activeOutlet.value
	if (!outlet || thermalPrinting.value) {
		return
	}
	if (!isValidIsoDate(thermalDate.value)) {
		setNotice("error", t("reports.thermalInvalidDate"))
		return
	}
	const seq = ++thermalSeq
	thermalPrinting.value = true
	try {
		const summary = await callMethod("ropi_pos_2.api.reports.get_daily_thermal_summary", {
			outlet,
			date: thermalDate.value,
		})
		if (!alive || seq !== thermalSeq || activeOutlet.value !== outlet) {
			return
		}
		await printDailyThermalSummary(summary, auth.activeOutlet)
		if (!alive || seq !== thermalSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("success", t("reports.thermalSuccess", { date: thermalDate.value }))
	} catch (error) {
		if (!alive || seq !== thermalSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", t("reports.thermalFailed", { reason: error?.message || "-" }))
	} finally {
		if (alive && seq === thermalSeq) {
			thermalPrinting.value = false
		}
	}
}

function handlePrintA4() {
	if (typeof window !== "undefined" && typeof window.print === "function") {
		window.print()
	}
}

function resetOutletState() {
	loadSeq += 1
	exportSeq += 1
	thermalSeq += 1
	loading.value = false
	exportingXlsx.value = false
	exportingCsv.value = false
	thermalPrinting.value = false
	report.value = emptyReport()
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadReport()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	alive = false
	loadSeq += 1
	exportSeq += 1
	thermalSeq += 1
})
</script>

<style scoped>
.reports-page {
	width: 100%;
	max-width: 1280px;
	margin: 0 auto;
}
.print-only-header {
	display: none;
}
.page-notice {
	margin-bottom: 14px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px;
}
.controls-card {
	margin-bottom: 16px;
	padding: 16px;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.controls-row,
.controls-subrow {
	display: flex;
	align-items: flex-end;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.controls-row {
	align-items: center;
}
.preset-group {
	display: inline-flex;
	flex-wrap: wrap;
	gap: 6px;
}
.preset-btn {
	min-height: 40px;
	padding: 0 12px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e2e8f0);
	background: var(--v2-surface, #ffffff);
	color: var(--v2-ink, #0f172a);
	font: inherit;
	font-size: 13px;
	font-weight: 600;
	cursor: pointer;
}
.preset-btn.active {
	background: var(--primary-light, #eaf2fb);
	border-color: var(--primary, #0070cc);
	color: var(--primary, #0070cc);
}
.preset-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 1px;
}
.date-range-form,
.thermal-group {
	display: flex;
	align-items: flex-end;
	gap: 10px;
	flex-wrap: wrap;
}
.inline-field {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13.5px;
	font-weight: 600;
	cursor: pointer;
}
.stats-grid {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 14px;
	margin-bottom: 16px;
}
.stats-grid :deep(.stat-value) {
	font-variant-numeric: tabular-nums;
	font-size: 21px;
}
.chart-card {
	margin-bottom: 16px;
}
.section-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
	margin-bottom: 14px;
}
.section-title {
	margin: 0;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-note {
	margin: 4px 0 0;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.chart-legend {
	display: flex;
	align-items: center;
	gap: 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.legend-item {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.legend-swatch {
	width: 10px;
	height: 10px;
	border-radius: 3px;
}
.swatch-sales {
	background: #0070cc;
}
.swatch-expenses {
	background: #d97706;
}
.swatch-profit {
	background: #059669;
}
.swatch-loss {
	background: #dc2626;
}
.chart-scroll {
	width: 100%;
	overflow-x: auto;
}
.daily-chart-svg {
	display: block;
	width: 100%;
	min-width: 480px;
	height: auto;
}
.axis-grid-line {
	stroke: #e2e8f0;
	stroke-width: 1;
	stroke-dasharray: 3 3;
}
.axis-zero-line {
	stroke: #64748b;
	stroke-width: 1.25;
}
.axis-label {
	fill: #64748b;
	font-size: 11px;
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px;
	margin-bottom: 14px;
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
}
.tab-btn {
	min-height: 40px;
	padding: 0 14px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
}
.tab-btn.active {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 1px;
}
.report-section-stack {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.split-tables {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 16px;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.card-head {
	padding: 16px 20px 12px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.cell-primary,
.row-strong {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.name-with-badge {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.muted-note {
	color: var(--v2-muted, #64748b);
	font-size: 12.5px;
}
.amount-positive {
	color: #047857;
}
.amount-negative {
	color: #b91c1c;
}
.amount-warning {
	color: #b45309;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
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
@media (max-width: 1023px) {
	.stats-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.split-tables {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 767px) {
	.stats-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.field-control,
	.preset-btn,
	.checkbox-control,
	.tab-btn {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media print {
	.no-print {
		display: none !important;
	}
	.print-only-header {
		display: block;
		margin-bottom: 12px;
		padding-bottom: 8px;
		border-bottom: 1px solid #cbd5e1;
	}
	.print-only-header h1 {
		margin: 0 0 4px;
		font-size: 18px;
		color: #0f172a;
	}
	.print-meta {
		margin: 0;
		font-size: 12px;
		color: #334155;
	}
	.print-panel {
		display: flex !important;
		margin-top: 12px;
	}
	.panel-card {
		border: 1px solid #cbd5e1;
		border-radius: 6px;
	}
	.table-card {
		overflow: visible;
		break-inside: auto;
	}
	.stats-grid {
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 8px;
		break-inside: avoid;
	}
	.chart-card {
		break-inside: avoid;
	}
	.daily-chart-svg {
		min-width: 0 !important;
		width: 100% !important;
	}
	:deep(.pn-mobile-sort) {
		display: none !important;
	}
	:deep(.pn-table-cards) {
		overflow: visible !important;
		padding: 0 !important;
		background: transparent !important;
	}
	:deep(.pn-table-cards table) {
		display: table !important;
		width: 100% !important;
		min-width: 0 !important;
	}
	:deep(.pn-table-cards thead) {
		display: table-header-group !important;
	}
	:deep(.pn-table-cards tbody) {
		display: table-row-group !important;
		width: auto !important;
		min-width: 0 !important;
	}
	:deep(.pn-table-cards tr) {
		display: table-row !important;
		margin: 0 !important;
		padding: 0 !important;
		border: 0 !important;
		border-radius: 0 !important;
		background: transparent !important;
		break-inside: avoid;
	}
	:deep(.pn-table-cards td),
	:deep(.pn-table-cards td:first-child:not(.col-index)),
	:deep(.pn-table-cards td.col-index + td) {
		display: table-cell !important;
		width: auto !important;
		margin: 0 !important;
		padding: 6px 8px !important;
		border: 0 !important;
		border-bottom: 1px solid #e2e8f0 !important;
		font-size: inherit !important;
		font-weight: inherit !important;
		text-align: left;
	}
	:deep(.pn-table-cards td.text-right) {
		text-align: right !important;
	}
	:deep(.pn-table-cards td::before),
	:deep(.pn-table-cards td:first-child:not(.col-index)::before),
	:deep(.pn-table-cards td.col-index + td::before) {
		display: none !important;
		content: none !important;
	}
	:deep(.pn-table-cards td:empty) {
		display: table-cell !important;
	}
	:deep(.data-table tr) {
		break-inside: avoid;
	}
}
</style>
