<template>
	<section class="reports-page">
		<PageHeader title="reports.stockTitle" />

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
					data-stock-stat-sku
					icon="inventory_2"
					tone="primary"
					:label="t('reports.stockStatSkuTracked')"
					:value="`${formatQuantity(summary.sku_count)} / ${formatQuantity(summary.tracked_count)}`"
				/>
				<StatCard
					data-stock-stat-low
					icon="warning"
					tone="warning"
					:label="t('reports.stockStatLow')"
					:value="formatQuantity(summary.low_stock_count)"
					:sub="`<= ${formatQuantity(summary.low_stock_threshold)}`"
				/>
				<StatCard
					data-stock-stat-out
					icon="error_outline"
					tone="danger"
					:label="t('reports.stockStatOut')"
					:value="formatQuantity(summary.out_of_stock_count)"
				/>
				<StatCard
					data-stock-stat-value
					icon="payments"
					tone="success"
					:label="t('reports.stockStatValue')"
					:value="formatRupiah(summary.total_stock_value)"
					:sub="t('reports.stockMovementSub', { qtyIn: formatQuantity(summary.total_qty_in), qtyOut: formatQuantity(summary.total_qty_out) })"
				/>
			</div>

			<FilterBar
				v-model:open="filterOpen"
				:filter-count="activeFilterCount"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #search>
					<div class="period-pill" data-stock-period-summary>
						<span class="ms" aria-hidden="true">inventory</span>
						<span>{{ t("reports.stockSummaryLabel", { from: report.date_from || dateFrom, to: report.date_to || dateTo }) }}</span>
					</div>
				</template>

				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-date-from`" class="form-label">
								{{ t("reports.dateFrom") }}
							</label>
							<input
								:id="`${uid}-date-from`"
								v-model="dateFrom"
								type="date"
								class="form-input field-control"
								data-stock-date-from
							/>
						</div>
						<div class="form-field">
							<label :for="`${uid}-date-to`" class="form-label">
								{{ t("reports.dateTo") }}
							</label>
							<input
								:id="`${uid}-date-to`"
								v-model="dateTo"
								type="date"
								class="form-input field-control"
								data-stock-date-to
							/>
						</div>
						<div class="form-field filter-wide">
							<label :for="`${uid}-category`" class="form-label">
								{{ t("reports.stockFilterCategory") }}
							</label>
							<select
								:id="`${uid}-category`"
								v-model="selectedCategory"
								class="form-input form-select field-control"
								data-stock-category
							>
								<option value="">{{ t("reports.stockAllCategories") }}</option>
								<option v-for="cat in categories" :key="cat.name" :value="cat.name">
									{{ formatOptionLabel(cat.category_name, cat.is_active) }}
								</option>
							</select>
						</div>
						<div class="form-field filter-wide">
							<label class="checkbox-control">
								<input
									v-model="trackedOnly"
									type="checkbox"
									data-stock-tracked-only
								/>
								<span>{{ t("reports.stockTrackedOnly") }}</span>
							</label>
						</div>
					</div>
				</template>

				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						data-refresh-stock
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadStockReport"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div class="page-tabs" role="tablist" :aria-label="t('reports.stockTabsLabel')">
				<button
					:id="`${uid}-tab-items`"
					ref="itemsTabBtn"
					type="button"
					role="tab"
					data-tab="items"
					class="tab-btn"
					:class="{ active: activeTab === 'items' }"
					:aria-selected="String(activeTab === 'items')"
					:tabindex="activeTab === 'items' ? 0 : -1"
					:aria-controls="`${uid}-panel-items`"
					@click="activeTab = 'items'"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">inventory_2</span>
					<span>{{ t("reports.stockTabItems") }}</span>
					<span class="badge badge-gray tabular-nums">{{ items.length }}</span>
				</button>
				<button
					:id="`${uid}-tab-categories`"
					ref="categoriesTabBtn"
					type="button"
					role="tab"
					data-tab="categories"
					class="tab-btn"
					:class="{ active: activeTab === 'categories' }"
					:aria-selected="String(activeTab === 'categories')"
					:tabindex="activeTab === 'categories' ? 0 : -1"
					:aria-controls="`${uid}-panel-categories`"
					@click="activeTab = 'categories'"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">category</span>
					<span>{{ t("reports.stockTabCategories") }}</span>
					<span class="badge badge-gray tabular-nums">{{ categoryValuation.length }}</span>
				</button>
				<button
					:id="`${uid}-tab-hpp`"
					ref="hppTabBtn"
					type="button"
					role="tab"
					data-tab="hpp"
					class="tab-btn"
					:class="{ active: activeTab === 'hpp' }"
					:aria-selected="String(activeTab === 'hpp')"
					:tabindex="activeTab === 'hpp' ? 0 : -1"
					:aria-controls="`${uid}-panel-hpp`"
					@click="activeTab = 'hpp'"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">history</span>
					<span>{{ t("reports.stockTabHpp") }}</span>
					<span class="badge badge-gray tabular-nums">{{ hppChanges.length }}</span>
				</button>
			</div>

			<div
				v-show="activeTab === 'items'"
				:id="`${uid}-panel-items`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-items`"
				class="panel-card table-card"
			>
				<div class="table-hint">
					{{ t("reports.stockThresholdHint", { threshold: formatQuantity(summary.low_stock_threshold) }) }}
				</div>
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="items" :columns="itemColumns" row-key="name">
					<template #cell-product_name="{ row }">
						<div class="name-stack">
							<strong class="cell-primary">{{ row.product_name }}</strong>
							<span v-if="row.sku" class="muted-sub tabular-nums">{{ row.sku }}</span>
						</div>
					</template>
					<template #cell-category_name="{ row }">
						<span>{{ row.category_name || "-" }}</span>
					</template>
					<template #cell-unit_name="{ row }">
						<span>{{ row.unit_name || "-" }}</span>
					</template>
					<template #cell-current_stock="{ row }">
						<span class="tabular-nums cell-primary">{{ formatQuantity(row.current_stock) }}</span>
					</template>
					<template #cell-qty_in="{ row }">
						<span class="tabular-nums qty-positive">{{ formatQuantity(row.qty_in) }}</span>
					</template>
					<template #cell-qty_out="{ row }">
						<span class="tabular-nums qty-negative">{{ formatQuantity(row.qty_out) }}</span>
					</template>
					<template #cell-hpp="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.hpp) }}</span>
					</template>
					<template #cell-price="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.price) }}</span>
					</template>
					<template #cell-stock_value="{ row }">
						<strong class="tabular-nums cell-primary">{{ formatRupiah(row.stock_value) }}</strong>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="stockReportStatusMeta(row).label"
							:tone="stockReportStatusMeta(row).tone"
						/>
					</template>
					<template #empty>
						<EmptyState
							icon="inventory_2"
							:title="t('reports.stockItemsEmptyTitle')"
							:message="t('reports.stockItemsEmptyBody')"
						/>
					</template>
				</DataTable>
			</div>

			<div
				v-show="activeTab === 'categories'"
				:id="`${uid}-panel-categories`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-categories`"
				class="panel-card table-card"
			>
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="categoryValuation" :columns="categoryColumns" row-key="_key">
					<template #cell-category_name="{ row }">
						<strong class="cell-primary">{{ row.category_name || "-" }}</strong>
					</template>
					<template #cell-product_count="{ row }">
						<span class="tabular-nums">{{ formatQuantity(row.product_count) }}</span>
					</template>
					<template #cell-total_qty="{ row }">
						<span class="tabular-nums">{{ formatQuantity(row.total_qty) }}</span>
					</template>
					<template #cell-total_stock_value="{ row }">
						<strong class="tabular-nums cell-primary">{{ formatRupiah(row.total_stock_value) }}</strong>
					</template>
					<template #empty>
						<EmptyState
							icon="category"
							:title="t('reports.stockCategoriesEmptyTitle')"
							:message="t('reports.stockCategoriesEmptyBody')"
						/>
					</template>
				</DataTable>
			</div>

			<div
				v-show="activeTab === 'hpp'"
				:id="`${uid}-panel-hpp`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-hpp`"
				class="panel-card table-card"
			>
				<NoticeBanner
					v-if="hppChanges.length >= 200"
					type="info"
					:inline="true"
					:dismissible="false"
					:message="t('reports.hppCappedNotice')"
					class="inline-cap-notice"
					data-hpp-capped-notice
				/>
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="hppChanges" :columns="hppColumns" row-key="name">
					<template #cell-changed_at="{ row }">
						<span class="tabular-nums">{{ formatDateTime(row.changed_at) || "-" }}</span>
					</template>
					<template #cell-product_name="{ row }">
						<strong class="cell-primary">{{ row.product_name || row.product }}</strong>
					</template>
					<template #cell-old_hpp="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.old_hpp) }}</span>
					</template>
					<template #cell-new_hpp="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.new_hpp) }}</span>
					</template>
					<template #cell-delta="{ row }">
						<span
							class="tabular-nums cell-primary"
							:class="qtyToneClass(Math.round(toFiniteNumber(row.new_hpp) - toFiniteNumber(row.old_hpp)))"
						>
							{{ formatSignedRupiah(toFiniteNumber(row.new_hpp) - toFiniteNumber(row.old_hpp)) }}
						</span>
					</template>
					<template #cell-source="{ row }">
						<StatusBadge
							:label="hppSourceMeta(row.source).label"
							:tone="hppSourceMeta(row.source).tone"
						/>
					</template>
					<template #cell-reference="{ row }">
						<span class="tabular-nums">{{ formatReference(row) }}</span>
					</template>
					<template #cell-changed_by_name="{ row }">
						<span>{{ row.changed_by_name || row.changed_by || "-" }}</span>
					</template>
					<template #cell-notes="{ row }">
						<span>{{ row.notes || "-" }}</span>
					</template>
					<template #empty>
						<EmptyState
							icon="history"
							:title="t('reports.hppEmptyTitle')"
							:message="t('reports.hppEmptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatSignedRupiah,
	hppSourceMeta,
	qtyToneClass,
	toFiniteNumber,
} from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"
import {
	computePresetDates,
	stockReportStatusMeta,
	validateRequiredDateRange,
} from "@/utils/reportHelpers"

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const defaultRange = ref(computePresetDates("last30"))
const dateFrom = ref(defaultRange.value.dateFrom)
const dateTo = ref(defaultRange.value.dateTo)
const selectedCategory = ref("")
const trackedOnly = ref(true)
const filterOpen = ref(false)

const activeTab = ref("items")
const itemsTabBtn = ref(null)
const categoriesTabBtn = ref(null)
const hppTabBtn = ref(null)

const loading = ref(false)
const categories = ref([])
const report = ref(emptyStockReport())
const notice = reactive({ type: "info", message: "" })

let loadSeq = 0
let metaSeq = 0
let alive = true

const summary = computed(() => ({ ...emptySummary(), ...(report.value?.summary || {}) }))
const items = computed(() => report.value?.items || [])
const categoryValuation = computed(() =>
	(report.value?.category_valuation || []).map((row, idx) => ({
		...row,
		_key: `${row.category || "none"}-${idx}`,
	})),
)
const hppChanges = computed(() => report.value?.hpp_changes || [])

const activeFilterCount = computed(() => {
	let count = 0
	if (selectedCategory.value) count += 1
	if (!trackedOnly.value) count += 1
	if (dateFrom.value !== defaultRange.value.dateFrom || dateTo.value !== defaultRange.value.dateTo) {
		count += 1
	}
	return count
})

const itemColumns = computed(() => [
	{ key: "product_name", label: t("reports.colProduct") },
	{ key: "category_name", label: t("reports.colCategory") },
	{ key: "unit_name", label: t("reports.colUnit") },
	{ key: "current_stock", label: t("reports.colCurrentStock"), class: "text-right" },
	{ key: "qty_in", label: t("reports.colQtyIn"), class: "text-right" },
	{ key: "qty_out", label: t("reports.colQtyOut"), class: "text-right" },
	{ key: "hpp", label: t("reports.colHpp"), class: "text-right" },
	{ key: "price", label: t("reports.colPrice"), class: "text-right" },
	{ key: "stock_value", label: t("reports.colStockValue"), class: "text-right" },
	{ key: "status", label: t("common.status") },
])

const categoryColumns = computed(() => [
	{ key: "category_name", label: t("reports.colCategory") },
	{ key: "product_count", label: t("reports.colProductCount"), class: "text-right" },
	{ key: "total_qty", label: t("reports.colTotalQty"), class: "text-right" },
	{ key: "total_stock_value", label: t("reports.colStockValue"), class: "text-right" },
])

const hppColumns = computed(() => [
	{ key: "changed_at", label: t("reports.colChangedAt") },
	{ key: "product_name", label: t("reports.colProduct") },
	{ key: "old_hpp", label: t("reports.colOldHpp"), class: "text-right" },
	{ key: "new_hpp", label: t("reports.colNewHpp"), class: "text-right" },
	{ key: "delta", label: t("reports.colHppDelta"), class: "text-right" },
	{ key: "source", label: t("reports.colSource") },
	{ key: "reference", label: t("reports.colReference") },
	{ key: "changed_by_name", label: t("reports.colChangedBy") },
	{ key: "notes", label: t("reports.colNotes") },
])

function emptySummary() {
	return {
		sku_count: 0,
		tracked_count: 0,
		low_stock_count: 0,
		out_of_stock_count: 0,
		low_stock_threshold: 5,
		total_qty_on_hand: 0,
		total_qty_in: 0,
		total_qty_out: 0,
		total_stock_value: 0,
	}
}

function emptyStockReport() {
	return {
		outlet: "",
		outlet_name: "",
		date_from: "",
		date_to: "",
		category: null,
		tracked_only: 1,
		summary: emptySummary(),
		items: [],
		category_valuation: [],
		hpp_changes: [],
	}
}

function formatReference(row) {
	if (row?.reference_name) {
		return row.reference_doctype ? `${row.reference_doctype}: ${row.reference_name}` : row.reference_name
	}
	return "-"
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function onTabKeydown(event) {
	const tabs = ["items", "categories", "hpp"]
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
	const btn =
		targetTab === "items"
			? itemsTabBtn.value
			: targetTab === "categories"
				? categoriesTabBtn.value
				: hppTabBtn.value
	btn?.focus()
}

function applyFilters() {
	const rangeError = validateRequiredDateRange(dateFrom.value, dateTo.value)
	if (rangeError) {
		loadSeq += 1
		loading.value = false
		setNotice("error", rangeError)
		return
	}
	filterOpen.value = false
	loadStockReport()
}

function resetFilters() {
	const freshRange = computePresetDates("last30")
	defaultRange.value = freshRange
	dateFrom.value = freshRange.dateFrom
	dateTo.value = freshRange.dateTo
	selectedCategory.value = ""
	trackedOnly.value = true
	filterOpen.value = false
	loadStockReport()
}

async function loadCategories() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		categories.value = []
		return
	}
	const seq = ++metaSeq
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_categories", {
			outlet,
			include_inactive: 1,
		})
		if (!alive || seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		categories.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (!alive || seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		categories.value = []
		setNotice("warning", error?.message || t("reports.categoriesLoadFailed"))
	}
}

async function loadStockReport() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		report.value = emptyStockReport()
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
		const args = {
			outlet,
			date_from: dateFrom.value,
			date_to: dateTo.value,
			tracked_only: trackedOnly.value ? 1 : 0,
		}
		if (selectedCategory.value) {
			args.category = selectedCategory.value
		}
		const payload = await callMethod("ropi_pos_2.api.reports.get_stock_report", args)
		if (!alive || seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		report.value = payload && typeof payload === "object" ? { ...emptyStockReport(), ...payload } : emptyStockReport()
	} catch (error) {
		if (!alive || seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("reports.stockLoadFailed"))
	} finally {
		if (alive && seq === loadSeq) {
			loading.value = false
		}
	}
}

function resetOutletState() {
	loadSeq += 1
	metaSeq += 1
	loading.value = false
	filterOpen.value = false
	selectedCategory.value = ""
	categories.value = []
	report.value = emptyStockReport()
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadCategories()
		loadStockReport()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	alive = false
	loadSeq += 1
	metaSeq += 1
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
.stats-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 14px;
	margin-bottom: 16px;
}
.stats-grid :deep(.stat-value) {
	font-variant-numeric: tabular-nums;
	font-size: 21px;
}
.period-pill {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	padding: 0 12px;
	border-radius: 10px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e2e8f0);
	color: var(--v2-ink, #0f172a);
	font-size: 13px;
	font-weight: 600;
	flex: 1 1 auto;
}
.filter-fields {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.filter-wide {
	grid-column: 1 / -1;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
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
.page-tabs {
	display: inline-flex;
	align-items: center;
	flex-wrap: wrap;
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
.table-hint {
	padding: 12px 20px;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	border-bottom: 1px solid var(--v2-border, #e8eef6);
}
.inline-cap-notice {
	margin: 12px 16px 0;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.name-stack {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.muted-sub {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.qty-positive {
	color: #047857;
}
.qty-negative {
	color: #b91c1c;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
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
}
@media (max-width: 767px) {
	.stats-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.filter-fields {
		grid-template-columns: minmax(0, 1fr);
	}
	.control-btn,
	.field-control,
	.checkbox-control,
	.tab-btn,
	.period-pill {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
