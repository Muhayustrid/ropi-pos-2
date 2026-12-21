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

			<div
				class="inventory-tabs"
				role="tablist"
				:aria-label="t('inventory.tabsLabel')"
			>
				<button
					:id="`${uid}-tab-balance`"
					ref="balanceTabBtn"
					type="button"
					role="tab"
					data-tab="balance"
					class="tab-btn"
					:class="{ active: activeTab === 'balance' }"
					:aria-selected="String(activeTab === 'balance')"
					:tabindex="activeTab === 'balance' ? 0 : -1"
					:aria-controls="`${uid}-panel-balance`"
					@click="selectTab('balance')"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">inventory</span>
					<span>{{ t("inventory.tabBalance") }}</span>
				</button>
				<button
					:id="`${uid}-tab-ledger`"
					ref="ledgerTabBtn"
					type="button"
					role="tab"
					data-tab="ledger"
					class="tab-btn"
					:class="{ active: activeTab === 'ledger' }"
					:aria-selected="String(activeTab === 'ledger')"
					:tabindex="activeTab === 'ledger' ? 0 : -1"
					:aria-controls="`${uid}-panel-ledger`"
					@click="selectTab('ledger')"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">receipt_long</span>
					<span>{{ t("inventory.tabLedger") }}</span>
				</button>
			</div>

			<div
				v-show="activeTab === 'balance'"
				:id="`${uid}-panel-balance`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-balance`"
			>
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

				<div class="panel-card table-card">
					<div v-if="balanceLoading" class="loading-box">{{ t("common.loading") }}</div>
					<DataTable v-else :rows="balanceRows" :columns="balanceColumns" row-key="name">
						<template #cell-product_name="{ row }">
							<strong class="cell-primary">{{ row.product_name }}</strong>
						</template>
						<template #cell-sku="{ row }">
							<span class="tabular-nums">{{ row.sku || "-" }}</span>
						</template>
						<template #cell-category_name="{ row }">
							<span>{{ row.category_name || row.category || "-" }}</span>
						</template>
						<template #cell-unit_name="{ row }">
							<span>{{ row.unit_name || row.unit || "-" }}</span>
						</template>
						<template #cell-current_stock="{ row }">
							<span class="tabular-nums">{{ formatQuantity(row.current_stock) }}</span>
						</template>
						<template #cell-hpp="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.hpp) }}</span>
						</template>
						<template #cell-stock_value="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.stock_value) }}</span>
						</template>
						<template #cell-status="{ row }">
							<StatusBadge
								:label="stockStatusMeta(row).label"
								:tone="stockStatusMeta(row).tone"
							/>
						</template>
						<template #cell-actions="{ row }">
							<div class="row-actions">
								<button
									type="button"
									class="btn btn-secondary action-btn row-btn"
									:data-view-ledger="row.name"
									@click="openLedgerForProduct(row)"
								>
									<span class="ms" aria-hidden="true">receipt_long</span>
									<span>{{ t("inventory.actionViewLedger") }}</span>
								</button>
								<button
									type="button"
									class="btn btn-secondary action-btn row-btn"
									:data-view-hpp="row.name"
									@click="openHppDialog(row)"
								>
									<span class="ms" aria-hidden="true">history</span>
									<span>{{ t("inventory.actionHppHistory") }}</span>
								</button>
							</div>
						</template>
						<template #empty>
							<EmptyState
								icon="inventory_2"
								:title="t('inventory.emptyBalanceTitle')"
								:message="t('inventory.emptyBalanceBody')"
							/>
						</template>
					</DataTable>
				</div>
			</div>

			<div
				v-show="activeTab === 'ledger'"
				:id="`${uid}-panel-ledger`"
				role="tabpanel"
				:aria-labelledby="`${uid}-tab-ledger`"
			>
				<FilterBar
					v-model:open="ledgerFilterOpen"
					:filter-count="ledgerFilterCount"
					@apply="applyLedgerFilters"
					@reset="resetLedgerFilters"
				>
					<template #search>
						<div class="toolbar-select-wrap">
							<label :for="`${uid}-led-prod`" class="sr-only">
								{{ t("inventory.filterProduct") }}
							</label>
							<select
								:id="`${uid}-led-prod`"
								v-model="ledgerProduct"
								class="form-input form-select field-control"
								data-ledger-product
								@change="handleLedgerProductChange"
							>
								<option value="">{{ t("inventory.allProducts") }}</option>
								<option
									v-if="showLedgerFallbackOption"
									:value="ledgerFallbackProduct.name"
								>
									{{ ledgerFallbackProduct.product_name }}
								</option>
								<option
									v-for="prod in products"
									:key="prod.name"
									:value="prod.name"
								>
									{{ formatOptionLabel(prod.product_name, prod.is_active) }}
								</option>
							</select>
						</div>
					</template>
					<template #filters>
						<div class="filter-fields">
							<div class="form-field">
								<label :for="`${uid}-led-type`" class="form-label">
									{{ t("inventory.filterVoucherType") }}
								</label>
								<select
									:id="`${uid}-led-type`"
									v-model="ledgerVoucherType"
									class="form-input form-select field-control"
									data-ledger-voucher-type
								>
									<option value="">{{ t("inventory.allVoucherTypes") }}</option>
									<option value="POS 2 Order">{{ t("inventory.voucherOrder") }}</option>
									<option value="POS 2 Purchase Receipt">{{ t("inventory.voucherReceipt") }}</option>
									<option value="POS 2 Stock Entry">{{ t("inventory.voucherStockEntry") }}</option>
								</select>
							</div>
							<div class="form-field">
								<label :for="`${uid}-led-from`" class="form-label">
									{{ t("inventory.filterDateFrom") }}
								</label>
								<input
									:id="`${uid}-led-from`"
									v-model="ledgerDateFrom"
									type="date"
									class="form-input field-control"
									data-ledger-date-from
								/>
							</div>
							<div class="form-field">
								<label :for="`${uid}-led-to`" class="form-label">
									{{ t("inventory.filterDateTo") }}
								</label>
								<input
									:id="`${uid}-led-to`"
									v-model="ledgerDateTo"
									type="date"
									class="form-input field-control"
									data-ledger-date-to
								/>
							</div>
							<div class="form-field">
								<label :for="`${uid}-led-limit`" class="form-label">
									{{ t("inventory.filterLimit") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-led-limit`"
									v-model="ledgerLimit"
									class="field-control"
									data-ledger-limit
								/>
							</div>
						</div>
					</template>
					<template #actions>
						<button
							type="button"
							class="btn btn-secondary btn-icon control-btn"
							:aria-label="t('common.refresh')"
							:disabled="ledgerLoading"
							@click="loadLedger"
						>
							<span class="ms" aria-hidden="true">refresh</span>
						</button>
					</template>
				</FilterBar>

				<div class="panel-card table-card">
					<div v-if="ledgerLoading" class="loading-box">{{ t("common.loading") }}</div>
					<DataTable v-else :rows="ledgerRows" :columns="ledgerColumns" row-key="name">
						<template #cell-posting_datetime="{ row }">
							<span class="tabular-nums">{{ formatDateTime(row.posting_datetime) || "-" }}</span>
						</template>
						<template #cell-product_name="{ row }">
							<strong class="cell-primary">{{ row.product_name || row.product }}</strong>
						</template>
						<template #cell-voucher_type="{ row }">
							<span>{{ voucherTypeLabel(row.voucher_type) }}</span>
						</template>
						<template #cell-voucher_no="{ row }">
							<span class="tabular-nums">{{ row.voucher_no || "-" }}</span>
						</template>
						<template #cell-qty_change="{ row }">
							<span class="tabular-nums qty-value" :class="qtyToneClass(row.qty_change)">
								{{ formatSignedQuantity(row.qty_change) }}
							</span>
						</template>
						<template #cell-balance_after="{ row }">
							<span class="tabular-nums">{{ formatQuantity(row.balance_after) }}</span>
						</template>
						<template #cell-unit_cost="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.unit_cost) }}</span>
						</template>
						<template #cell-hpp_after="{ row }">
							<span class="tabular-nums">{{ formatRupiah(row.hpp_after) }}</span>
						</template>
						<template #cell-notes="{ row }">
							<span>{{ row.notes || "-" }}</span>
						</template>
						<template #cell-created_by_name="{ row }">
							<span>{{ row.created_by_name || row.created_by || "-" }}</span>
						</template>
						<template #empty>
							<EmptyState
								icon="receipt_long"
								:title="t('inventory.emptyLedgerTitle')"
								:message="t('inventory.emptyLedgerBody')"
							/>
						</template>
					</DataTable>
				</div>
			</div>
		</template>

		<CashierDialog
			v-if="hppTarget"
			size="large"
			data-hpp-dialog
			:title="t('inventory.hppDialogTitle', { name: hppTarget.product_name || hppTarget.name })"
			@close="closeHppDialog"
		>
			<div v-if="hppLoading" class="loading-box">{{ t("common.loading") }}</div>
			<NoticeBanner
				v-else-if="hppError"
				type="error"
				:inline="true"
				:dismissible="false"
				:message="hppError"
			/>
			<DataTable v-else :rows="hppRows" :columns="hppColumns" row-key="name">
				<template #cell-changed_at="{ row }">
					<span class="tabular-nums">{{ formatDateTime(row.changed_at) || "-" }}</span>
				</template>
				<template #cell-source="{ row }">
					<StatusBadge
						:label="hppSourceMeta(row.source).label"
						:tone="hppSourceMeta(row.source).tone"
					/>
				</template>
				<template #cell-old_hpp="{ row }">
					<span class="tabular-nums">{{ formatRupiah(row.old_hpp) }}</span>
				</template>
				<template #cell-new_hpp="{ row }">
					<span class="tabular-nums">{{ formatRupiah(row.new_hpp) }}</span>
				</template>
				<template #cell-diff="{ row }">
					<span
						class="tabular-nums qty-value"
						:class="qtyToneClass(Math.round(toFiniteNumber(row.new_hpp) - toFiniteNumber(row.old_hpp)))"
					>
						{{ formatSignedRupiah(toFiniteNumber(row.new_hpp) - toFiniteNumber(row.old_hpp)) }}
					</span>
				</template>
				<template #cell-reference="{ row }">
					<span class="tabular-nums">{{ formatHppReference(row) }}</span>
				</template>
				<template #cell-notes="{ row }">
					<span>{{ row.notes || "-" }}</span>
				</template>
				<template #cell-changed_by_name="{ row }">
					<span>{{ row.changed_by_name || row.changed_by || "-" }}</span>
				</template>
				<template #empty>
					<EmptyState
						icon="history"
						:title="t('inventory.hppEmptyTitle')"
						:message="t('inventory.hppEmptyBody')"
					/>
				</template>
			</DataTable>

			<template #footer>
				<button type="button" class="btn btn-secondary action-btn" @click="closeHppDialog">
					{{ t("common.close") }}
				</button>
			</template>
		</CashierDialog>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatCard from "@/components/ui/StatCard.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatSignedQuantity,
	formatSignedRupiah,
	hppSourceMeta,
	parseCleanPositiveInt,
	parseStrictNumber,
	qtyToneClass,
	toFiniteNumber,
	validateDateRange,
	voucherTypeLabel,
} from "@/utils/inventoryHelpers"
import { formatOptionLabel } from "@/utils/masterHelpers"

const DEFAULT_THRESHOLD = 5
const DEFAULT_LEDGER_LIMIT = 100

const uid = useId()
const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("balance")
const balanceTabBtn = ref(null)
const ledgerTabBtn = ref(null)
const notice = reactive({ type: "info", message: "" })
const categories = ref([])
const products = ref([])

const balanceRows = ref([])
const summary = ref(emptySummary())
const balanceLoading = ref(false)
const balanceFilterOpen = ref(false)
const balanceSearch = ref("")
const selectedCategory = ref("")
const trackedOnly = ref(true)
const lowStockThreshold = ref(DEFAULT_THRESHOLD)

const ledgerRows = ref([])
const ledgerLoading = ref(false)
const ledgerFilterOpen = ref(false)
const ledgerProduct = ref("")
const ledgerFallbackProduct = ref(null)
const ledgerVoucherType = ref("")
const ledgerDateFrom = ref("")
const ledgerDateTo = ref("")
const ledgerLimit = ref(DEFAULT_LEDGER_LIMIT)
let ledgerLoaded = false

const hppTarget = ref(null)
const hppRows = ref([])
const hppLoading = ref(false)
const hppError = ref("")

let balanceSeq = 0
let ledgerSeq = 0
let metaSeq = 0
let hppSeq = 0
let searchTimer = null

const balanceColumns = computed(() => [
	{ key: "product_name", label: t("inventory.colProduct") },
	{ key: "sku", label: t("inventory.colSku") },
	{ key: "category_name", label: t("inventory.colCategory") },
	{ key: "unit_name", label: t("inventory.colUnit") },
	{ key: "current_stock", label: t("inventory.colCurrentStock"), class: "text-right" },
	{ key: "hpp", label: t("inventory.colHpp"), class: "text-right" },
	{ key: "stock_value", label: t("inventory.colStockValue"), class: "text-right" },
	{ key: "status", label: t("common.status") },
	{ key: "actions", label: t("common.actions"), class: "text-right" },
])

const ledgerColumns = computed(() => [
	{ key: "posting_datetime", label: t("inventory.colPostingTime") },
	{ key: "product_name", label: t("inventory.colProduct") },
	{ key: "voucher_type", label: t("inventory.colVoucherType") },
	{ key: "voucher_no", label: t("inventory.colVoucherNo") },
	{ key: "qty_change", label: t("inventory.colQtyChange"), class: "text-right" },
	{ key: "balance_after", label: t("inventory.colBalanceAfter"), class: "text-right" },
	{ key: "unit_cost", label: t("inventory.colUnitCost"), class: "text-right" },
	{ key: "hpp_after", label: t("inventory.colHppAfter"), class: "text-right" },
	{ key: "notes", label: t("inventory.colNotes") },
	{ key: "created_by_name", label: t("inventory.colUser") },
])

const hppColumns = computed(() => [
	{ key: "changed_at", label: t("inventory.colChangedAt") },
	{ key: "source", label: t("inventory.colSource") },
	{ key: "old_hpp", label: t("inventory.colOldHpp"), class: "text-right" },
	{ key: "new_hpp", label: t("inventory.colNewHpp"), class: "text-right" },
	{ key: "diff", label: t("inventory.colDiff"), class: "text-right" },
	{ key: "reference", label: t("inventory.colReference") },
	{ key: "notes", label: t("inventory.colNotes") },
	{ key: "changed_by_name", label: t("inventory.colUser") },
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

const ledgerFilterCount = computed(() => {
	let count = [ledgerVoucherType.value, ledgerDateFrom.value, ledgerDateTo.value].filter(Boolean).length
	if (toFiniteNumber(ledgerLimit.value, DEFAULT_LEDGER_LIMIT) !== DEFAULT_LEDGER_LIMIT) {
		count += 1
	}
	return count
})

const showLedgerFallbackOption = computed(() =>
	Boolean(
		ledgerProduct.value &&
			ledgerFallbackProduct.value?.name === ledgerProduct.value &&
			!products.value.some((prod) => prod.name === ledgerProduct.value),
	),
)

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

function selectTab(tab) {
	activeTab.value = tab
	if (tab === "ledger") {
		clearSearchTimer()
		if (!ledgerLoaded) {
			loadLedger()
		}
	}
}

function onTabKeydown(event) {
	const tabs = ["balance", "ledger"]
	const currentIndex = tabs.indexOf(activeTab.value)
	let nextIndex = -1
	if (event.key === "ArrowRight") {
		nextIndex = (currentIndex + 1) % tabs.length
	} else if (event.key === "ArrowLeft") {
		nextIndex = (currentIndex - 1 + tabs.length) % tabs.length
	} else if (event.key === "Home") {
		nextIndex = 0
	} else if (event.key === "End") {
		nextIndex = tabs.length - 1
	}
	if (nextIndex < 0) {
		return
	}
	event.preventDefault()
	const targetTab = tabs[nextIndex]
	selectTab(targetTab)
	const targetBtn = targetTab === "balance" ? balanceTabBtn.value : ledgerTabBtn.value
	targetBtn?.focus()
}

function handleLedgerProductChange() {
	if (!ledgerProduct.value || products.value.some((prod) => prod.name === ledgerProduct.value)) {
		ledgerFallbackProduct.value = null
	}
	loadLedger()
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

function applyLedgerFilters() {
	ledgerFilterOpen.value = false
	loadLedger()
}

function resetLedgerFilters() {
	ledgerProduct.value = ""
	ledgerFallbackProduct.value = null
	ledgerVoucherType.value = ""
	ledgerDateFrom.value = ""
	ledgerDateTo.value = ""
	ledgerLimit.value = DEFAULT_LEDGER_LIMIT
	ledgerFilterOpen.value = false
	loadLedger()
}

function openLedgerForProduct(row) {
	clearSearchTimer()
	ledgerProduct.value = row.name
	ledgerFallbackProduct.value = {
		name: row.name,
		product_name: row.product_name || row.name,
	}
	if (validateDateRange(ledgerDateFrom.value, ledgerDateTo.value)) {
		ledgerDateFrom.value = ""
		ledgerDateTo.value = ""
	}
	if (
		parseCleanPositiveInt(ledgerLimit.value, {
			min: 1,
			max: 500,
			defaultValue: DEFAULT_LEDGER_LIMIT,
		}) === null
	) {
		ledgerLimit.value = DEFAULT_LEDGER_LIMIT
	}
	activeTab.value = "ledger"
	clearNotice()
	loadLedger()
}

async function loadMeta() {
	const outlet = activeOutlet.value
	if (!outlet) {
		metaSeq += 1
		categories.value = []
		products.value = []
		return
	}
	const seq = ++metaSeq
	try {
		const [catRows, productRows] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_categories", { outlet, include_inactive: 1 }),
			callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 1 }),
		])
		if (seq !== metaSeq || activeOutlet.value !== outlet) {
			return
		}
		categories.value = Array.isArray(catRows) ? catRows : []
		products.value = Array.isArray(productRows) ? productRows : []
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

async function loadLedger() {
	const outlet = activeOutlet.value
	if (!outlet) {
		ledgerSeq += 1
		ledgerRows.value = []
		ledgerLoading.value = false
		return
	}
	const rangeError = validateDateRange(ledgerDateFrom.value, ledgerDateTo.value)
	if (rangeError) {
		ledgerSeq += 1
		ledgerLoading.value = false
		setNotice("error", rangeError)
		return
	}
	const limit = parseCleanPositiveInt(ledgerLimit.value, {
		min: 1,
		max: 500,
		defaultValue: DEFAULT_LEDGER_LIMIT,
	})
	if (limit === null) {
		ledgerSeq += 1
		ledgerLoading.value = false
		setNotice("error", t("inventory.invalidLimit"))
		return
	}
	const seq = ++ledgerSeq
	ledgerLoading.value = true
	if (notice.type === "error") {
		clearNotice()
	}
	try {
		const args = { outlet, limit }
		if (ledgerProduct.value) {
			args.product = ledgerProduct.value
		}
		if (ledgerVoucherType.value) {
			args.voucher_type = ledgerVoucherType.value
		}
		if (ledgerDateFrom.value) {
			args.date_from = ledgerDateFrom.value
		}
		if (ledgerDateTo.value) {
			args.date_to = ledgerDateTo.value
		}
		const rows = await callMethod("ropi_pos_2.api.inventory.get_stock_ledger", args)
		if (seq !== ledgerSeq || activeOutlet.value !== outlet) {
			return
		}
		ledgerRows.value = Array.isArray(rows) ? rows : []
		ledgerLoaded = true
	} catch (error) {
		if (seq !== ledgerSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("inventory.ledgerLoadFailed"))
	} finally {
		if (seq === ledgerSeq) {
			ledgerLoading.value = false
		}
	}
}

async function openHppDialog(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) {
		return
	}
	const seq = ++hppSeq
	hppTarget.value = row
	hppRows.value = []
	hppError.value = ""
	hppLoading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.inventory.get_hpp_history", {
			outlet,
			product: row.name,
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

function closeHppDialog() {
	hppSeq += 1
	hppTarget.value = null
	hppRows.value = []
	hppError.value = ""
	hppLoading.value = false
}

function stockStatusMeta(row) {
	if (!Number(row?.track_stock)) {
		return { label: t("inventory.statusUntracked"), tone: "gray" }
	}
	if (row.is_out_of_stock) {
		return { label: t("inventory.statusOut"), tone: "danger" }
	}
	if (row.is_low_stock) {
		return { label: t("inventory.statusLow"), tone: "warning" }
	}
	return { label: t("inventory.statusSafe"), tone: "success" }
}

function formatHppReference(row) {
	const parts = [row?.reference_doctype, row?.reference_name].filter(Boolean)
	return parts.length ? parts.join(" · ") : "-"
}

function resetOutletState() {
	clearSearchTimer()
	balanceSeq += 1
	ledgerSeq += 1
	metaSeq += 1
	balanceRows.value = []
	summary.value = emptySummary()
	balanceLoading.value = false
	ledgerRows.value = []
	ledgerLoading.value = false
	ledgerLoaded = false
	categories.value = []
	products.value = []
	selectedCategory.value = ""
	ledgerProduct.value = ""
	ledgerFallbackProduct.value = null
	balanceFilterOpen.value = false
	ledgerFilterOpen.value = false
	closeHppDialog()
	clearNotice()
}

watch(
	activeOutlet,
	() => {
		resetOutletState()
		loadMeta()
		loadBalance()
		if (activeTab.value === "ledger") {
			loadLedger()
		}
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
})
</script>

<style scoped>
.inventory-page {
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
	font-size: 22px;
}
.inventory-tabs {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px;
	margin-bottom: 16px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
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
.toolbar-select-wrap {
	flex: 1 1 220px;
	min-width: 180px;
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
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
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
	min-height: 40px;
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
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.row-actions {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	flex-wrap: wrap;
	gap: 6px;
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
	display: inline-flex;
	align-items: center;
	gap: 5px;
	padding: 0 10px;
	font-size: 12.5px;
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
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.sr-only {
	position: absolute;
	width: 1px;
	height: 1px;
	padding: 0;
	margin: -1px;
	overflow: hidden;
	clip: rect(0, 0, 0, 0);
	white-space: nowrap;
	border: 0;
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
	.tab-btn,
	.checkbox-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
