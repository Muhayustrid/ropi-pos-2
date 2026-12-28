<template>
	<section class="inventory-page">
		<PageHeader title="inventory.stockTitle" />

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
					data-stat-tracked
					icon="inventory_2"
					tone="primary"
					:label="t('inventory.statTracked')"
					:value="formatQuantity(summary.tracked_count)"
				/>
				<StatCard
					data-stat-out
					icon="error_outline"
					tone="danger"
					:label="t('inventory.statOutOfStock')"
					:value="formatQuantity(summary.out_of_stock_count)"
				/>
				<StatCard
					data-stat-low
					icon="warning"
					tone="warning"
					:label="t('inventory.statLowStock')"
					:value="formatQuantity(summary.low_stock_count)"
				/>
				<StatCard
					data-stat-value
					icon="payments"
					tone="success"
					:label="t('inventory.statTotalValue')"
					:value="formatRupiah(summary.total_stock_value)"
				/>
			</div>

			<FilterBar
				v-model:search="balanceSearch"
				v-model:open="balanceFilterOpen"
				:placeholder="t('inventory.searchPlaceholder')"
				:filter-count="balanceFilterCount"
				@update:search="scheduleBalanceLoad"
				@apply="applyBalanceFilters"
				@reset="resetBalanceFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label :for="`${uid}-bal-cat`" class="form-label">
								{{ t("inventory.filterCategory") }}
							</label>
							<select
								:id="`${uid}-bal-cat`"
								v-model="selectedCategory"
								class="form-input form-select field-control"
								data-balance-category
							>
								<option value="">{{ t("inventory.allCategories") }}</option>
								<option
									v-for="cat in categories"
									:key="cat.name"
									:value="cat.name"
								>
									{{ formatOptionLabel(cat.category_name, cat.is_active) }}
								</option>
							</select>
						</div>
						<label class="checkbox-control">
							<input
								v-model="trackedOnly"
								type="checkbox"
								data-balance-tracked-only
							/>
							<span>{{ t("inventory.filterTrackedOnly") }}</span>
						</label>
						<div class="form-field">
							<label :for="`${uid}-bal-threshold`" class="form-label">
								{{ t("inventory.filterLowStockThreshold") }}
							</label>
							<IndonesianNumberInput
								:id="`${uid}-bal-threshold`"
								v-model="lowStockThreshold"
								class="field-control"
								data-balance-threshold
							/>
						</div>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="balanceLoading"
						@click="loadBalance"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div v-if="balanceLoading" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="!balanceRows.length" class="panel-card">
				<EmptyState
					icon="inventory_2"
					:title="t('inventory.emptyBalanceTitle')"
					:message="t('inventory.emptyBalanceBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in balanceRows"
					:key="row.name"
					class="panel-card stock-card"
					:data-stock-row="row.name"
					tabindex="0"
					role="button"
					@click="openBalanceDetail(row)"
					@keydown.enter.prevent="openBalanceDetail(row)"
					@keydown.space.prevent="openBalanceDetail(row)"
				>
					<div class="stock-main">
						<div class="stock-head">
							<strong class="cell-primary">{{ row.product_name }}</strong>
							<StatusBadge
								:label="stockStatusMeta(row).label"
								:tone="stockStatusMeta(row).tone"
							/>
						</div>
						<div class="stock-meta">
							<span v-if="row.sku" class="tabular-nums">{{ row.sku }}</span>
							<span v-if="row.category_name || row.category">
								{{ row.category_name || row.category }}
							</span>
							<span class="tabular-nums">HPP: {{ formatRupiah(row.hpp) }}</span>
							<span class="tabular-nums">
								{{ t("inventory.colStockValue") }}: {{ formatRupiah(row.stock_value) }}
							</span>
						</div>
					</div>
					<div class="stock-side">
						<span
							v-if="Number(row.has_components) === 1 && row.component_mode !== 'Batch'"
							class="comp-stock-tag tabular-nums"
						>
							{{
								t("inventory.followComponentsStock", {
									stock: formatQuantityWithUnit(row.available_from_components ?? 0, row.unit_name || row.unit),
								})
							}}
						</span>
						<span v-else class="stock-cell-inline tabular-nums cell-primary">
							<span>{{ formatQuantityWithUnit(row.current_stock, row.unit_name || row.unit) }}</span>
							<span v-if="row.component_mode === 'Batch'" class="batch-stock-pill">
								{{ t("inventory.batchBadge") }}
							</span>
						</span>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>
			</div>
		</template>

		<SlideOverDrawer
			v-if="detailTarget"
			data-stock-detail-drawer
			size="large"
			:title="detailTarget.product_name || t('inventory.balanceDetailHeading')"
			@close="closeBalanceDetail"
		>
			<div class="stock-detail-layout">
				<div class="info-card">
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colProduct") }}</span>
						<span class="info-val">{{ detailTarget.product_name }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colSku") }}</span>
						<span class="info-val tabular-nums">{{ detailTarget.sku || "-" }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colCategory") }}</span>
						<span class="info-val">{{ detailTarget.category_name || detailTarget.category || "-" }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colUnit") }}</span>
						<span class="info-val">{{ detailTarget.unit_name || detailTarget.unit || "-" }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colCurrentStock") }}</span>
						<span v-if="Number(detailTarget.has_components) === 1" class="info-val tabular-nums">
							{{
								t("inventory.followComponentsStock", {
									stock: formatQuantityWithUnit(
										detailTarget.available_from_components ?? 0,
										detailTarget.unit_name || detailTarget.unit,
									),
								})
							}}
						</span>
						<span v-else class="info-val tabular-nums">
							{{ formatQuantityWithUnit(detailTarget.current_stock, detailTarget.unit_name || detailTarget.unit) }}
						</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colHpp") }}</span>
						<span class="info-val tabular-nums">{{ formatRupiah(detailTarget.hpp) }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("inventory.colStockValue") }}</span>
						<span class="info-val tabular-nums">{{ formatRupiah(detailTarget.stock_value) }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("common.status") }}</span>
						<span class="info-val">
							<StatusBadge
								:label="stockStatusMeta(detailTarget).label"
								:tone="stockStatusMeta(detailTarget).tone"
							/>
						</span>
					</div>
				</div>

				<div class="drawer-section">
					<h3 class="section-heading">{{ t("inventory.hppSectionHeading") }}</h3>
					<div v-if="hppLoading" class="loading-box">{{ t("common.loading") }}</div>
					<NoticeBanner
						v-else-if="hppError"
						type="error"
						:inline="true"
						:dismissible="false"
						:message="hppError"
					/>
					<EmptyState
						v-else-if="!hppRows.length"
						icon="history"
						:title="t('inventory.hppEmptyTitle')"
						:message="t('inventory.hppEmptyBody')"
					/>
					<div v-else class="history-list">
						<div v-for="row in hppRows" :key="row.name" class="history-card">
							<div class="history-head">
								<StatusBadge
									:label="hppSourceMeta(row.source).label"
									:tone="hppSourceMeta(row.source).tone"
								/>
								<span class="history-time tabular-nums">
									{{ formatDateTime(row.changed_at) || "-" }}
								</span>
							</div>
							<div class="history-amounts tabular-nums">
								<span>{{ formatRupiah(row.old_hpp) }}</span>
								<span class="history-arrow" aria-hidden="true">→</span>
								<strong>{{ formatRupiah(row.new_hpp) }}</strong>
								<span
									class="qty-value"
									:class="qtyToneClass(Math.round(toFiniteNumber(row.new_hpp) - toFiniteNumber(row.old_hpp)))"
								>
									({{ formatSignedRupiah(toFiniteNumber(row.new_hpp) - toFiniteNumber(row.old_hpp)) }})
								</span>
							</div>
							<div class="history-meta">
								<span>{{ formatHppReference(row) }}</span>
								<span>{{ row.changed_by_name || row.changed_by || "-" }}</span>
							</div>
							<p v-if="row.notes" class="history-notes">{{ row.notes }}</p>
						</div>
					</div>
				</div>
			</div>

			<template #footer>
				<button
					type="button"
					class="btn btn-primary modal-ledger-btn"
					data-view-ledger
					@click="openLedgerForProduct(detailTarget)"
				>
					<span class="ms" aria-hidden="true">receipt_long</span>
					<span>{{ t("inventory.actionOpenLedger") }}</span>
				</button>
			</template>
		</SlideOverDrawer>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { useRouter } from "vue-router"
import { callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatQuantityWithUnit,
	formatSignedRupiah,
	hppSourceMeta,
	parseStrictNumber,
	qtyToneClass,
	toFiniteNumber,
	voucherTypeLabel,
} from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"

const DEFAULT_THRESHOLD = 5

const uid = useId()
const auth = useAuthStore()
const router = useRouter()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const notice = reactive({ type: "info", message: "" })
const categories = ref([])

const balanceRows = ref([])
const summary = ref(emptySummary())
const balanceLoading = ref(false)
const balanceFilterOpen = ref(false)
const balanceSearch = ref("")
const selectedCategory = ref("")
const trackedOnly = ref(true)
const lowStockThreshold = ref(DEFAULT_THRESHOLD)

const detailTarget = ref(null)
const hppRows = ref([])
const hppLoading = ref(false)
const hppError = ref("")

let balanceSeq = 0
let metaSeq = 0
let hppSeq = 0
let searchTimer = null

const balanceColumns = computed(() => [
	{ key: "product_name", label: t("inventory.colProduct") },
	{ key: "sku", label: t("inventory.colSku") },
	{ key: "category_name", label: t("inventory.colCategory") },
	{ key: "current_stock", label: t("inventory.colCurrentStock"), class: "text-right" },
	{ key: "hpp", label: t("inventory.colHpp"), class: "text-right" },
	{ key: "stock_value", label: t("inventory.colStockValue"), class: "text-right" },
	{ key: "status", label: t("common.status") },
])

const balanceFilterCount = computed(() => {
	let count = 0
	if (selectedCategory.value) count += 1
	if (!trackedOnly.value) count += 1
	if (toFiniteNumber(lowStockThreshold.value, DEFAULT_THRESHOLD) !== DEFAULT_THRESHOLD) {
		count += 1
	}
	return count
})

function emptySummary() {
	return {
		tracked_count: 0,
		out_of_stock_count: 0,
		low_stock_count: 0,
		total_stock_value: 0,
	}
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

function scheduleBalanceLoad() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		searchTimer = null
		loadBalance()
	}, 250)
}

function applyBalanceFilters() {
	clearSearchTimer()
	balanceFilterOpen.value = false
	loadBalance()
}

function resetBalanceFilters() {
	clearSearchTimer()
	balanceSearch.value = ""
	selectedCategory.value = ""
	trackedOnly.value = true
	lowStockThreshold.value = DEFAULT_THRESHOLD
	balanceFilterOpen.value = false
	loadBalance()
}

function openLedgerForProduct(row) {
	if (!row?.name) {
		return
	}
	closeBalanceDetail()
	router?.push({ path: "/inventory/ledger", query: { product: row.name } })
}

async function loadMeta() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		categories.value = []
		return
	}
	const seq = ++metaSeq
	try {
		const catRows = await callMethod("ropi_pos_2.api.catalog.list_categories", {
			outlet,
			include_inactive: 1,
		})
		if (seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		categories.value = Array.isArray(catRows) ? catRows : []
	} catch (error) {
		if (seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	}
}

async function loadBalance() {
	const outlet = activeOutlet.value
	if (!outlet) {
		balanceSeq += 1
		balanceRows.value = []
		summary.value = emptySummary()
		balanceLoading.value = false
		return
	}
	const threshold = parseStrictNumber(lowStockThreshold.value, {
		allowZero: true,
		allowEmpty: true,
		defaultValue: DEFAULT_THRESHOLD,
	})
	if (threshold === null) {
		balanceSeq += 1
		balanceLoading.value = false
		setNotice("error", t("inventory.invalidThreshold"))
		return
	}
	const seq = ++balanceSeq
	balanceLoading.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const args = {
			outlet,
			tracked_only: trackedOnly.value ? 1 : 0,
			low_stock_threshold: threshold,
		}
		const trimmed = balanceSearch.value.trim()
		if (trimmed) {
			args.search = trimmed
		}
		if (selectedCategory.value) {
			args.category = selectedCategory.value
		}
		const result = await callMethod("ropi_pos_2.api.inventory.get_stock_balance", args)
		if (seq !== balanceSeq || activeOutlet.value !== outlet) {
			return
		}
		balanceRows.value = Array.isArray(result?.items) ? result.items : []
		summary.value = { ...emptySummary(), ...(result?.summary || {}) }
	} catch (error) {
		if (seq !== balanceSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("inventory.balanceLoadFailed"))
	} finally {
		if (seq === balanceSeq) {
			balanceLoading.value = false
		}
	}
}

async function openBalanceDetail(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) {
		return
	}
	const seq = ++hppSeq
	detailTarget.value = row
	hppRows.value = []
	hppError.value = ""
	hppLoading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.inventory.get_hpp_history", {
			outlet,
			product: row.name,
			limit: 100,
		})
		if (seq !== hppSeq || activeOutlet.value !== outlet) {
			return
		}
		hppRows.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== hppSeq || activeOutlet.value !== outlet) {
			return
		}
		hppError.value = error?.message || t("inventory.hppLoadFailed")
	} finally {
		if (seq === hppSeq) {
			hppLoading.value = false
		}
	}
}

function closeBalanceDetail() {
	hppSeq += 1
	detailTarget.value = null
	hppRows.value = []
	hppError.value = ""
	hppLoading.value = false
}

function stockStatusMeta(row) {
	if (!Number(row?.track_stock)) {
		return { label: t("inventory.statusUntracked"), tone: "neutral" }
	}
	if (row?.is_out_of_stock) {
		return { label: t("inventory.statusOut"), tone: "danger" }
	}
	if (row?.is_low_stock) {
		return { label: t("inventory.statusLow"), tone: "warning" }
	}
	return { label: t("inventory.statusSafe"), tone: "success" }
}

function formatHppReference(row) {
	const refType = row?.reference_doctype ? voucherTypeLabel(row.reference_doctype) : ""
	const refName = row?.reference_name || ""
	if (refType && refName) {
		return `${refType} • ${refName}`
	}
	return refName || refType || "-"
}

watch(
	activeOutlet,
	() => {
		clearSearchTimer()
		balanceSeq += 1
		metaSeq += 1
		hppSeq += 1
		balanceLoading.value = false
		balanceFilterOpen.value = false
		balanceSearch.value = ""
		selectedCategory.value = ""
		trackedOnly.value = true
		lowStockThreshold.value = DEFAULT_THRESHOLD
		closeBalanceDetail()
		clearNotice()
		loadMeta()
		loadBalance()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
	balanceSeq += 1
	metaSeq += 1
	hppSeq += 1
})
</script>

<style scoped>
.inventory-page {
	display: flex;
	flex-direction: column;
	gap: 12px;
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
}
.page-notice {
	margin: 0;
}
.stats-grid {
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
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.stock-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.stock-card:active {
	background: #f8fafc;
}
.stock-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.stock-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.stock-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.stock-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
}
.stock-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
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
.filter-fields {
	display: flex;
	flex-direction: column;
	gap: 12px;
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
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.control-btn {
	min-width: 40px;
	min-height: 40px;
	justify-content: center;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.loading-box {
	padding: 32px 16px;
	text-align: center;
	color: var(--v2-muted, #64748b);
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.qty-value {
	font-weight: 600;
}
.qty-positive {
	color: #15803d;
}
.qty-negative {
	color: #b91c1c;
}
.qty-zero {
	color: var(--v2-muted, #64748b);
}
.info-card {
	background: #f8fafc;
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.info-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.info-label {
	color: #64748b;
	flex-shrink: 0;
}
.comp-stock-tag {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #ecfeff;
	color: #0e7490;
	font-size: 12px;
	font-weight: 600;
	white-space: nowrap;
}
.stock-cell-inline {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.batch-stock-pill {
	display: inline-flex;
	align-items: center;
	padding: 1px 6px;
	border-radius: 999px;
	background: #fef3c7;
	color: #92400e;
	font-size: 11px;
	font-weight: 600;
}
.info-val {
	color: #0f172a;
	font-weight: 600;
	text-align: right;
	word-break: break-word;
}
.drawer-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.section-heading {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.history-list {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.history-card {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 12px 14px;
	background: #ffffff;
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.history-head,
.history-meta {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.history-amounts {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.history-arrow {
	color: #94a3b8;
}
.history-notes {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
}
.stock-detail-layout {
	display: flex;
	flex-direction: column;
	gap: 18px;
	width: 100%;
}
.modal-ledger-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
	font-size: 14px;
	font-weight: 600;
	border-radius: 10px;
	gap: 6px;
}
.modal-ledger-btn .ms {
	font-size: 18px;
}
@media (hover: hover) and (pointer: fine) {
	.stock-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
}
@media (max-width: 1023px) {
	.stats-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
@media (max-width: 767px) {
	.control-btn,
	.checkbox-control,
	.field-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media (max-width: 520px) {
	.stock-card {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
	}
	.stock-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
@media (max-width: 350px) {
	.stats-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
