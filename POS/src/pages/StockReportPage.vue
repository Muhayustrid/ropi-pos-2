<template>
	<section class="stock-report-page">
		<PageHeader title="stockReport.title">
			<template #actions>
				<div class="period-tabs" role="tablist" :aria-label="t('stockReport.periodLabel')">
					<button
						type="button"
						role="tab"
						class="tab-btn"
						:class="{ active: periodDays === 7 }"
						:aria-selected="periodDays === 7"
						data-report-period="7"
						@click="setPeriod(7)"
					>
						{{ t("stockReport.period7") }}
					</button>
					<button
						type="button"
						role="tab"
						class="tab-btn"
						:class="{ active: periodDays === 30 }"
						:aria-selected="periodDays === 30"
						data-report-period="30"
						@click="setPeriod(30)"
					>
						{{ t("stockReport.period30") }}
					</button>
				</div>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadReport"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="errorMsg"
			type="error"
			:message="errorMsg"
			class="page-notice"
			@close="errorMsg = ''"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<div v-else-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

		<template v-else-if="report">
			<div class="kpi-grid-3" data-stock-report-kpis>
				<div class="panel-card kpi-card">
					<span class="ms kpi-ico is-in" aria-hidden="true">download</span>
					<strong class="kpi-val tabular-nums">
						{{ formatQuantity(report.summary.total_stock_in) }}
					</strong>
					<span class="kpi-label">{{ t("stockReport.cardIn") }}</span>
				</div>
				<div class="panel-card kpi-card">
					<span class="ms kpi-ico is-out" aria-hidden="true">upload</span>
					<strong class="kpi-val tabular-nums">
						{{ formatQuantity(report.summary.total_stock_out) }}
					</strong>
					<span class="kpi-label">{{ t("stockReport.cardOut") }}</span>
				</div>
				<div class="panel-card kpi-card">
					<span class="ms kpi-ico is-stock" aria-hidden="true">inventory_2</span>
					<strong class="kpi-val tabular-nums">
						{{ formatQuantity(report.summary.total_current_stock) }}
					</strong>
					<span class="kpi-label">{{ t("stockReport.cardAvailable") }}</span>
				</div>
			</div>

			<div class="value-grid-2">
				<div class="panel-card value-card">
					<span class="value-label">{{ t("stockReport.purchaseValueTitle") }}</span>
					<strong class="value-amount is-in tabular-nums">
						{{ formatRupiah(report.summary.total_stock_in_value) }}
					</strong>
					<span class="value-sub tabular-nums">
						{{ t("stockReport.avgCostLabel", { avg: formatRupiah(report.summary.avg_stock_in_cost) }) }}
					</span>
				</div>
				<div class="panel-card value-card">
					<span class="value-label">{{ t("stockReport.inventoryValueTitle") }}</span>
					<strong class="value-amount tabular-nums">
						{{ formatRupiah(report.summary.total_inventory_value) }}
					</strong>
					<span class="value-sub tabular-nums">
						{{
							t("stockReport.trackedProductsLabel", {
								count: formatCount(report.summary.tracked_product_count),
							})
						}}
					</span>
				</div>
			</div>

			<div class="panel-card chart-card">
				<div class="card-head">
					<h2 class="card-title">{{ t("stockReport.chartTitle") }}</h2>
					<div class="chart-legend">
						<span class="legend-item">
							<span class="dot is-in" aria-hidden="true" />
							<span>{{ t("stockReport.cardIn") }}</span>
						</span>
						<span class="legend-item">
							<span class="dot is-out" aria-hidden="true" />
							<span>{{ t("stockReport.cardOut") }}</span>
						</span>
					</div>
				</div>
				<div class="chart-scroll">
					<svg
						class="movement-svg"
						:class="{ 'is-dense': svgChart.bars.length > 10 }"
						:viewBox="`0 0 ${svgChart.width} ${svgChart.height}`"
						role="img"
						:aria-label="t('stockReport.chartTitle')"
						data-stock-movement-chart
					>
						<line
							:x1="12"
							:x2="svgChart.width - 12"
							:y1="svgChart.baseline"
							:y2="svgChart.baseline"
							stroke="#e2e8f0"
							stroke-width="1"
						/>
						<g v-for="bar in svgChart.bars" :key="bar.date">
							<rect
								:x="bar.xIn"
								:y="bar.yIn"
								:width="bar.barW"
								:height="bar.hIn"
								rx="3"
								fill="#16a34a"
							>
								<title>
									{{ bar.label }}: {{ t("stockReport.cardIn") }} {{ formatQuantity(bar.stockIn) }}
								</title>
							</rect>
							<rect
								:x="bar.xOut"
								:y="bar.yOut"
								:width="bar.barW"
								:height="bar.hOut"
								rx="3"
								fill="#dc2626"
							>
								<title>
									{{ bar.label }}: {{ t("stockReport.cardOut") }} {{ formatQuantity(bar.stockOut) }}
								</title>
							</rect>
							<text
								v-if="bar.showLabel"
								:x="bar.centerX"
								:y="svgChart.baseline + 18"
								text-anchor="middle"
								class="axis-label"
							>
								{{ bar.label }}
							</text>
						</g>
					</svg>
				</div>
			</div>

			<div
				v-if="report.stock_out_by_reason.length"
				class="panel-card detail-card"
				data-stock-out-reasons
			>
				<h2 class="card-title">{{ t("stockReport.reasonsTitle") }}</h2>
				<div class="alert-list">
					<div
						v-for="row in report.stock_out_by_reason"
						:key="row.reason"
						class="alert-row"
					>
						<span class="alert-name">{{ row.reason }}</span>
						<span class="alert-val is-danger tabular-nums">
							{{ formatQuantity(row.qty) }} ({{ formatCount(row.count) }}x)
						</span>
					</div>
				</div>
			</div>

			<div class="alerts-grid-2">
				<div class="panel-card detail-card" data-low-stock-card>
					<div class="card-head">
						<h2 class="card-title is-warning">
							{{
								t("stockReport.lowStockTitle", {
									count: formatCount(report.low_stock_products.length),
								})
							}}
						</h2>
						<router-link to="/inventory/in" class="quick-link">
							{{ t("stockReport.restockLink") }}
						</router-link>
					</div>
					<p v-if="!report.low_stock_products.length" class="empty-hint">
						{{ t("stockReport.noLowStock") }}
					</p>
					<div v-else class="alert-list">
						<div
							v-for="item in renderedLowStock"
							:key="item.product"
							class="alert-row"
						>
							<span class="alert-name">{{ item.product_name }}</span>
							<span class="alert-val is-warning tabular-nums">
								{{ formatQuantity(item.current_stock) }}{{ item.unit_name ? ` ${item.unit_name}` : "" }}
							</span>
						</div>
						<button
							v-if="remainingLowStock > 0"
							type="button"
							class="btn btn-secondary show-more-btn"
							@click="lowStockLimit += ALERT_BATCH"
						>
							{{ t("stockReport.showMore", { count: formatCount(remainingLowStock) }) }}
						</button>
					</div>
				</div>

				<div class="panel-card detail-card" data-out-of-stock-card>
					<div class="card-head">
						<h2 class="card-title is-danger">
							{{
								t("stockReport.outOfStockTitle", {
									count: formatCount(report.out_of_stock_products.length),
								})
							}}
						</h2>
						<router-link to="/inventory/in" class="quick-link">
							{{ t("stockReport.restockLink") }}
						</router-link>
					</div>
					<p v-if="!report.out_of_stock_products.length" class="empty-hint">
						{{ t("stockReport.noOutOfStock") }}
					</p>
					<div v-else class="alert-list">
						<div
							v-for="item in renderedOutOfStock"
							:key="item.product"
							class="alert-row"
						>
							<span class="alert-name">{{ item.product_name }}</span>
							<span class="alert-val is-danger tabular-nums">
								{{ formatQuantity(item.current_stock) }}{{ item.unit_name ? ` ${item.unit_name}` : "" }}
							</span>
						</div>
						<button
							v-if="remainingOutOfStock > 0"
							type="button"
							class="btn btn-secondary show-more-btn"
							@click="outOfStockLimit += ALERT_BATCH"
						>
							{{ t("stockReport.showMore", { count: formatCount(remainingOutOfStock) }) }}
						</button>
					</div>
				</div>
			</div>
		</template>
	</section>
</template>

<script setup>
import { computed, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"

const ALERT_BATCH = 20

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const periodDays = ref(7)
const report = ref(null)
const loading = ref(false)
const errorMsg = ref("")
const lowStockLimit = ref(ALERT_BATCH)
const outOfStockLimit = ref(ALERT_BATCH)

let loadSeq = 0

const renderedLowStock = computed(() =>
	(report.value?.low_stock_products || []).slice(0, lowStockLimit.value),
)
const remainingLowStock = computed(() =>
	Math.max(
		0,
		(report.value?.low_stock_products || []).length - renderedLowStock.value.length,
	),
)
const renderedOutOfStock = computed(() =>
	(report.value?.out_of_stock_products || []).slice(0, outOfStockLimit.value),
)
const remainingOutOfStock = computed(() =>
	Math.max(
		0,
		(report.value?.out_of_stock_products || []).length - renderedOutOfStock.value.length,
	),
)

const svgChart = computed(() => {
	const list = report.value?.daily_movements || []
	const count = Math.max(1, list.length)
	const groupW = count <= 10 ? 64 : 24
	const width = Math.max(320, count * groupW + 24)
	const height = 180
	const baseline = 148
	const plotH = 128
	const maxVal = Math.max(
		1,
		...list.flatMap((d) => [toFiniteNumber(d.stock_in, 0), toFiniteNumber(d.stock_out, 0)]),
	)
	const barW = Math.max(6, Math.floor((groupW - 10) / 2))
	const labelStride = count <= 10 ? 1 : 5
	const bars = list.map((d, idx) => {
		const stockIn = toFiniteNumber(d.stock_in, 0)
		const stockOut = toFiniteNumber(d.stock_out, 0)
		const xStart = 12 + idx * groupW + 4
		const hIn = Math.max(stockIn > 0 ? 4 : 0, Math.round((stockIn / maxVal) * plotH))
		const hOut = Math.max(stockOut > 0 ? 4 : 0, Math.round((stockOut / maxVal) * plotH))
		return {
			date: d.date,
			label: d.label,
			stockIn,
			stockOut,
			barW,
			xIn: xStart,
			yIn: baseline - hIn,
			hIn,
			xOut: xStart + barW + 2,
			yOut: baseline - hOut,
			hOut,
			centerX: xStart + barW + 1,
			showLabel: idx % labelStride === 0 || idx === list.length - 1,
		}
	})
	return { width, height, baseline, bars }
})

watch(activeOutlet, () => loadReport(), { immediate: true })

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
}

function setPeriod(days) {
	if (periodDays.value === days) return
	periodDays.value = days
	loadReport()
}

async function loadReport() {
	const outlet = activeOutlet.value
	if (!outlet) {
		report.value = null
		return
	}
	const seq = ++loadSeq
	loading.value = true
	errorMsg.value = ""
	lowStockLimit.value = ALERT_BATCH
	outOfStockLimit.value = ALERT_BATCH
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.get_stock_report", {
			outlet,
			days: periodDays.value,
		})
		if (seq !== loadSeq) return
		report.value = res || null
	} catch (err) {
		if (seq !== loadSeq) return
		errorMsg.value = err?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}
</script>

<style scoped>
.stock-report-page {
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
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px;
}
.period-tabs {
	display: inline-flex;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	padding: 3px;
	border-radius: 10px;
	gap: 3px;
}
.tab-btn {
	border: none;
	background: transparent;
	min-height: 36px;
	padding: 0 12px;
	border-radius: 7px;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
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
.control-btn {
	min-height: 42px;
	min-width: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.kpi-grid-3 {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 10px;
}
.kpi-card {
	padding: 14px 10px;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 4px;
	text-align: center;
	min-width: 0;
}
.kpi-ico {
	font-size: 21px;
}
.kpi-ico.is-in {
	color: #16a34a;
}
.kpi-ico.is-out {
	color: #dc2626;
}
.kpi-ico.is-stock {
	color: var(--primary, #0070cc);
}
.kpi-val {
	font-size: clamp(16px, 4.2vw, 22px);
	color: var(--v2-ink, #0f172a);
	line-height: 1.2;
	overflow-wrap: anywhere;
}
.kpi-label {
	font-size: 12px;
	font-weight: 500;
	color: #475569;
}
.value-grid-2,
.alerts-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.value-card,
.chart-card,
.detail-card {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.value-label {
	font-size: 13px;
	color: #475569;
	font-weight: 600;
}
.value-amount {
	font-size: clamp(17px, 4.5vw, 21px);
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.value-amount.is-in {
	color: #15803d;
}
.value-sub {
	font-size: 12.5px;
	color: #475569;
}
.card-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.card-title {
	margin: 0;
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.card-title.is-warning {
	color: #b45309;
}
.card-title.is-danger {
	color: #b91c1c;
}
.chart-legend {
	display: flex;
	gap: 12px;
	font-size: 12px;
	color: #475569;
}
.legend-item {
	display: inline-flex;
	align-items: center;
	gap: 5px;
}
.dot {
	width: 9px;
	height: 9px;
	border-radius: 50%;
}
.dot.is-in {
	background: #16a34a;
}
.dot.is-out {
	background: #dc2626;
}
.chart-scroll {
	overflow-x: auto;
	-webkit-overflow-scrolling: touch;
}
.movement-svg {
	width: 100%;
	min-height: 170px;
	max-height: 240px;
	display: block;
}
.movement-svg.is-dense {
	min-width: 560px;
}
.axis-label {
	font-size: 10px;
	fill: #475569;
}
.alert-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.alert-row {
	display: flex;
	justify-content: space-between;
	align-items: flex-start;
	gap: 12px;
	padding-bottom: 8px;
	border-bottom: 1px solid #f1f5f9;
	font-size: 13.5px;
}
.alert-row:last-child {
	border-bottom: none;
	padding-bottom: 0;
}
.alert-name {
	color: var(--v2-ink, #0f172a);
	min-width: 0;
	flex: 1;
	overflow-wrap: anywhere;
	line-height: 1.35;
}
.alert-val {
	font-weight: 700;
	flex-shrink: 0;
	white-space: nowrap;
}
.alert-val.is-warning {
	color: #b45309;
}
.alert-val.is-danger {
	color: #b91c1c;
}
.quick-link {
	display: inline-flex;
	align-items: center;
	min-height: 36px;
	font-size: 12.5px;
	font-weight: 600;
	color: var(--primary, #0070cc);
	text-decoration: none;
	touch-action: manipulation;
}
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
	margin-top: 4px;
}
.empty-hint {
	margin: 0;
	font-size: 13px;
	color: #475569;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
}
@media (hover: hover) and (pointer: fine) {
	.tab-btn:hover:not(.active) {
		background: #f1f5f9;
		color: var(--v2-ink, #0f172a);
	}
	.quick-link:hover {
		text-decoration: underline;
	}
}
@media (max-width: 720px) {
	.value-grid-2,
	.alerts-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 640px) {
	.tab-btn {
		min-height: 40px;
	}
	.control-btn {
		min-height: 44px;
		min-width: 44px;
	}
	.kpi-grid-3 {
		gap: 8px;
	}
	.kpi-card {
		padding: 12px 6px;
	}
}
</style>
