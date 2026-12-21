<template>
	<section class="reports-page">
		<PageHeader title="reports.outletsTitle">
			<template #actions>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					data-refresh-outlets
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadSummary"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div class="panel-card controls-card">
			<div class="controls-row">
				<div class="preset-group" role="group" :aria-label="t('reports.outletsTitle')">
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

				<div class="toggles-group">
					<label class="checkbox-control">
						<input
							v-model="includeTraining"
							type="checkbox"
							data-include-training
							@change="loadSummary"
						/>
						<span>{{ t("reports.includeTraining") }}</span>
					</label>
					<label class="checkbox-control">
						<input
							v-model="includeExpenses"
							type="checkbox"
							data-include-expenses
							@change="loadSummary"
						/>
						<span>{{ t("reports.includeExpenses") }}</span>
					</label>
				</div>
			</div>

			<form class="date-range-form" @submit.prevent="loadSummary">
				<div class="form-field">
					<label :for="`${uid}-date-from`" class="form-label">{{ t("reports.dateFrom") }}</label>
					<input
						:id="`${uid}-date-from`"
						v-model="dateFrom"
						type="date"
						class="form-input field-control"
						data-outlets-date-from
						@input="activePreset = 'custom'"
					/>
				</div>
				<div class="form-field">
					<label :for="`${uid}-date-to`" class="form-label">{{ t("reports.dateTo") }}</label>
					<input
						:id="`${uid}-date-to`"
						v-model="dateTo"
						type="date"
						class="form-input field-control"
						data-outlets-date-to
						@input="activePreset = 'custom'"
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
		</div>

		<div class="stats-grid">
			<StatCard
				data-outlets-stat-count
				icon="storefront"
				tone="primary"
				:label="t('reports.outletsStatCount')"
				:value="formatQuantity(totals.outlet_count)"
				:sub="t('reports.outletsActiveSub', { count: formatQuantity(totals.active_outlet_count) })"
			/>
			<StatCard
				data-outlets-stat-sales
				icon="payments"
				tone="success"
				:label="t('reports.outletsStatSales')"
				:value="formatRupiah(totals.net_sales_excl_tax)"
				:sub="t('reports.statOrdersSub', { count: formatQuantity(totals.order_count) })"
			/>
			<StatCard
				data-outlets-stat-gross
				icon="receipt_long"
				tone="primary"
				:label="t('reports.outletsStatGrossProfit')"
				:value="formatRupiah(totals.gross_profit)"
				:sub="t('reports.statMarginSub', { pct: formatMarginPct(totals.gross_margin_pct) })"
			/>
			<StatCard
				data-outlets-stat-net
				icon="account_balance_wallet"
				:tone="toFiniteNumber(totals.net_profit) < 0 ? 'danger' : 'success'"
				:label="t('reports.outletsStatNetProfit')"
				:value="formatRupiah(totals.net_profit)"
				:sub="summaryIncludesExpenses ? t('reports.statMarginSub', { pct: formatMarginPct(totals.net_margin_pct) }) : t('reports.outletsExpensesExcludedSub')"
			/>
			<StatCard
				data-outlets-stat-payables
				icon="warning"
				tone="warning"
				:label="t('reports.outletsStatPayables')"
				:value="formatRupiah(totals.outstanding_payables)"
				:sub="t('reports.outletsPayablesSub')"
			/>
			<StatCard
				data-outlets-stat-shifts
				icon="schedule"
				tone="primary"
				:label="t('reports.outletsStatOpenShifts')"
				:value="formatQuantity(totals.open_shift_count)"
			/>
		</div>

		<div class="panel-card table-card">
			<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
			<DataTable v-else :rows="outletRows" :columns="columns" row-key="outlet">
				<template #cell-outlet_name="{ row }">
					<div class="outlet-cell">
						<div class="outlet-title-row">
							<strong class="cell-primary">{{ row.outlet_name || row.outlet }}</strong>
							<StatusBadge
								v-if="Number(row.is_training) === 1"
								:label="t('reports.outletsTrainingBadge')"
								tone="warning"
							/>
							<StatusBadge
								v-if="!Number(row.is_active)"
								:label="t('common.inactive')"
								tone="gray"
							/>
							<StatusBadge
								v-if="auth.activeOutlet?.name === row.outlet"
								:label="t('reports.outletsActiveBadge')"
								tone="primary"
							/>
						</div>
						<span class="muted-sub tabular-nums">{{ row.outlet_code || row.outlet }}</span>
					</div>
				</template>
				<template #cell-order_count="{ row }">
					<span class="tabular-nums">{{ formatQuantity(row.order_count) }}</span>
				</template>
				<template #cell-net_sales_excl_tax="{ row }">
					<strong class="tabular-nums cell-primary">{{ formatRupiah(row.net_sales_excl_tax) }}</strong>
				</template>
				<template #cell-total_hpp="{ row }">
					<span class="tabular-nums">{{ formatRupiah(row.total_hpp) }}</span>
				</template>
				<template #cell-gross_profit="{ row }">
					<div class="metric-stack">
						<span class="tabular-nums">{{ formatRupiah(row.gross_profit) }}</span>
						<span class="muted-sub tabular-nums">{{ formatMarginPct(row.gross_margin_pct) }}</span>
					</div>
				</template>
				<template #cell-applied_expenses="{ row }">
					<div class="metric-stack">
						<span class="tabular-nums">{{ formatRupiah(row.applied_expenses) }}</span>
						<span
							v-if="!summaryIncludesExpenses && toFiniteNumber(row.total_expenses) > 0"
							class="muted-sub tabular-nums"
						>
							{{ t("reports.outletsActualExpenseHint", { amount: formatRupiah(row.total_expenses) }) }}
						</span>
					</div>
				</template>
				<template #cell-net_profit="{ row }">
					<div class="metric-stack">
						<strong
							class="tabular-nums"
							:class="toFiniteNumber(row.net_profit) < 0 ? 'amount-negative' : 'amount-positive'"
						>
							{{ formatRupiah(row.net_profit) }}
						</strong>
						<span class="muted-sub tabular-nums">{{ formatMarginPct(row.net_margin_pct) }}</span>
					</div>
				</template>
				<template #cell-outstanding_payables="{ row }">
					<span class="tabular-nums">{{ formatRupiah(row.outstanding_payables) }}</span>
				</template>
				<template #cell-open_shift_count="{ row }">
					<span class="tabular-nums">{{ formatQuantity(row.open_shift_count) }}</span>
				</template>
				<template #cell-actions="{ row }">
					<button
						type="button"
						class="btn btn-secondary action-btn row-btn"
						:data-switch-outlet="row.outlet"
						:disabled="Boolean(switchingOutlet) || !Number(row.is_active)"
						@click="handleSwitchOutlet(row)"
					>
						<span class="ms" aria-hidden="true">swap_horiz</span>
						<span>
							{{ switchingOutlet === row.outlet ? t("reports.switchingOutlet") : t("reports.switchOutletAction") }}
						</span>
					</button>
				</template>
				<template #empty>
					<EmptyState
						icon="storefront"
						:title="t('reports.outletsEmptyTitle')"
						:message="t('reports.outletsEmptyBody')"
					/>
				</template>
			</DataTable>
			<p class="table-footnote">{{ t("reports.outletsFootnote") }}</p>
		</div>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, useId } from "vue"
import { useRouter } from "vue-router"
import { callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"
import {
	computePresetDates,
	formatMarginPct,
	validateRequiredDateRange,
} from "@/utils/reportHelpers"

const uid = useId()
const auth = useAuthStore()
const router = useRouter()

const initialRange = computePresetDates("last30")
const activePreset = ref("last30")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const includeTraining = ref(false)
const includeExpenses = ref(true)

const loading = ref(false)
const switchingOutlet = ref("")
const summaryData = ref(emptySummaryPayload())
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0
let switchSeq = 0
let alive = true

const presetOptions = computed(() => [
	{ key: "today", label: t("reports.presetToday") },
	{ key: "last7", label: t("reports.presetLast7") },
	{ key: "last30", label: t("reports.presetLast30") },
	{ key: "month", label: t("reports.presetMonth") },
	{ key: "custom", label: t("reports.presetCustom") },
])

const summaryIncludesExpenses = computed(() => Boolean(Number(summaryData.value?.include_expenses)))
const totals = computed(() => ({ ...emptyTotals(), ...(summaryData.value?.totals || {}) }))
const outletRows = computed(() => summaryData.value?.outlets || [])

const columns = computed(() => [
	{ key: "outlet_name", label: t("reports.outletsColOutlet") },
	{ key: "order_count", label: t("reports.outletsColOrders"), class: "text-right" },
	{ key: "net_sales_excl_tax", label: t("reports.outletsColNetSales"), class: "text-right" },
	{ key: "total_hpp", label: t("reports.outletsColHpp"), class: "text-right" },
	{ key: "gross_profit", label: t("reports.outletsColGrossProfit"), class: "text-right" },
	{ key: "applied_expenses", label: t("reports.outletsColExpenses"), class: "text-right" },
	{ key: "net_profit", label: t("reports.outletsColNetProfit"), class: "text-right" },
	{ key: "outstanding_payables", label: t("reports.outletsColPayables"), class: "text-right" },
	{ key: "open_shift_count", label: t("reports.outletsColOpenShifts"), class: "text-right" },
	{ key: "actions", label: t("common.actions"), class: "text-right" },
])

function emptyTotals() {
	return {
		outlet_count: 0,
		active_outlet_count: 0,
		order_count: 0,
		net_sales_excl_tax: 0,
		total_hpp: 0,
		gross_profit: 0,
		applied_expenses: 0,
		total_expenses: 0,
		net_profit: 0,
		gross_margin_pct: 0,
		net_margin_pct: 0,
		outstanding_payables: 0,
		open_shift_count: 0,
	}
}

function emptySummaryPayload() {
	return {
		date_from: "",
		date_to: "",
		include_training: 0,
		include_expenses: 1,
		all_outlets: 0,
		totals: emptyTotals(),
		outlets: [],
	}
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
	loadSummary()
}

async function loadSummary() {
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
		const payload = await callMethod("ropi_pos_2.api.reports.get_multi_outlet_summary", {
			date_from: dateFrom.value,
			date_to: dateTo.value,
			include_training: includeTraining.value ? 1 : 0,
			include_expenses: includeExpenses.value ? 1 : 0,
		})
		if (!alive || seq !== loadSeq) {
			return
		}
		summaryData.value =
			payload && typeof payload === "object"
				? { ...emptySummaryPayload(), ...payload }
				: emptySummaryPayload()
	} catch (error) {
		if (!alive || seq !== loadSeq) {
			return
		}
		setNotice("error", error?.message || t("reports.outletsLoadFailed"))
	} finally {
		if (alive && seq === loadSeq) {
			loading.value = false
		}
	}
}

async function handleSwitchOutlet(row) {
	if (!row?.outlet || switchingOutlet.value) {
		return
	}
	const seq = ++switchSeq
	switchingOutlet.value = row.outlet
	clearNotice()
	try {
		const switched = await auth.switchOutlet(row.outlet)
		if (!alive || seq !== switchSeq) {
			return
		}
		if (!switched) {
			setNotice(
				"error",
				t("reports.switchOutletFailed", { name: row.outlet_name || row.outlet }),
			)
			return
		}
		await router.push("/")
	} catch (error) {
		if (!alive || seq !== switchSeq) {
			return
		}
		setNotice(
			"error",
			error?.message ||
				t("reports.switchOutletFailed", { name: row.outlet_name || row.outlet }),
		)
	} finally {
		if (alive && seq === switchSeq) {
			switchingOutlet.value = ""
		}
	}
}

onMounted(() => {
	loadSummary()
})

onBeforeUnmount(() => {
	alive = false
	loadSeq += 1
	switchSeq += 1
})
</script>

<style scoped>
.reports-page {
	width: 100%;
	max-width: 1280px;
	margin: 0 auto;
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
.controls-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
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
.toggles-group {
	display: flex;
	align-items: center;
	gap: 14px;
	flex-wrap: wrap;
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
.date-range-form {
	display: flex;
	align-items: flex-end;
	gap: 10px;
	flex-wrap: wrap;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 4px;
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
.outlet-cell,
.metric-stack {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.metric-stack {
	align-items: flex-end;
}
.outlet-title-row {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.cell-primary {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.muted-sub {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.amount-positive {
	color: #047857;
}
.amount-negative {
	color: #b91c1c;
}
.table-footnote {
	margin: 0;
	padding: 12px 20px;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	border-top: 1px solid var(--v2-border, #e8eef6);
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
.row-btn {
	padding: 0 10px;
	font-size: 13px;
	white-space: nowrap;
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
	.action-btn,
	.control-btn,
	.field-control,
	.preset-btn,
	.checkbox-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
