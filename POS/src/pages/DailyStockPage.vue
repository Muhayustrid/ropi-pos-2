<template>
	<section class="daily-stock-page">
		<PageHeader title="dailyStock.title" subtitle="dailyStock.subtitle">
			<template v-if="canToggleTracking && activeOutlet" #actions>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-open-manage-tracking
					@click="openManageSheet"
				>
					<span class="ms" aria-hidden="true">tune</span>
					<span>{{ t("dailyStock.manageProducts") }}</span>
				</button>
			</template>
		</PageHeader>

		<div v-if="notice.message" class="notice-row">
			<NoticeBanner
				:type="notice.type"
				:inline="true"
				:message="notice.message"
				class="page-notice"
				@close="clearNotice"
			/>
			<button
				v-if="notice.showHistoryLink && activeTab !== 'history'"
				type="button"
				class="btn btn-secondary notice-history-btn"
				data-notice-view-history
				@click="viewLatestHistory"
			>
				<span class="ms" aria-hidden="true">history</span>
				<span>{{ t("dailyStock.viewHistoryAction") }}</span>
			</button>
		</div>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div class="view-tabs" role="tablist" :aria-label="t('dailyStock.title')">
				<button
					type="button"
					role="tab"
					class="view-tab"
					:class="{ active: activeTab === 'input' }"
					:aria-selected="String(activeTab === 'input')"
					data-tab-input
					@click="switchTab('input')"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("dailyStock.tabInput") }}</span>
				</button>
				<button
					type="button"
					role="tab"
					class="view-tab"
					:class="{ active: activeTab === 'history' }"
					:aria-selected="String(activeTab === 'history')"
					data-tab-history
					@click="switchTab('history')"
				>
					<span class="ms" aria-hidden="true">history</span>
					<span>{{ t("dailyStock.tabHistory") }}</span>
				</button>
			</div>

			<template v-if="activeTab === 'input'">
				<div class="panel-card list-card">
					<div class="list-toolbar">
						<div class="search-wrap">
							<span class="ms search-ico" aria-hidden="true">search</span>
							<input
								v-model="searchQuery"
								type="search"
								class="form-input search-input"
								data-daily-stock-search
								:placeholder="t('dailyStock.searchPlaceholder')"
							/>
						</div>
						<div class="toolbar-tail">
							<select
								v-if="categories.length > 0"
								v-model="selectedCategory"
								class="form-input form-select cat-select"
								data-daily-stock-category
								:aria-label="t('dailyStock.allCategories')"
							>
								<option value="">{{ t("dailyStock.allCategories") }}</option>
								<option v-for="cat in categories" :key="cat.name" :value="cat.name">
									{{ cat.category_name }}
								</option>
							</select>
							<button
								type="button"
								class="btn btn-secondary btn-icon control-btn"
								:aria-label="t('common.refresh')"
								:disabled="loading"
								@click="loadDailyStock"
							>
								<span class="ms" aria-hidden="true">refresh</span>
							</button>
						</div>
					</div>

					<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>

					<EmptyState
						v-else-if="trackedItems.length === 0"
						icon="inventory_2"
						:title="t('dailyStock.emptyTrackedTitle')"
						:message="
							canToggleTracking
								? t('dailyStock.emptyTrackedBody')
								: t('dailyStock.emptyTrackedCashierBody')
						"
					>
						<template v-if="canToggleTracking && items.length > 0" #action>
							<button
								type="button"
								class="btn btn-primary"
								data-empty-manage-tracking
								@click="openManageSheet"
							>
								{{ t("dailyStock.manageProducts") }}
							</button>
						</template>
					</EmptyState>

					<EmptyState
						v-else-if="visibleTrackedItems.length === 0"
						icon="search"
						:title="t('dailyStock.emptySearchTitle')"
						:message="t('dailyStock.emptySearchBody')"
					/>

					<div v-else class="stock-list" :class="{ 'has-save-bar': dirtyCount > 0 }">
						<div
							v-for="(item, idx) in visibleTrackedItems"
							:key="item.name"
							class="stock-item-row"
							:class="{ 'is-dirty': Boolean(rowPreview(item)) }"
							:data-daily-stock-row="item.name"
						>
							<div class="prod-info">
								<strong class="prod-name">{{ item.product_name }}</strong>
								<div class="prod-sub">
									<span
										class="current-stock-pill tabular-nums"
										:class="stockToneClass(item.current_stock)"
										:data-current-stock="item.name"
									>
										{{
											t("dailyStock.currentStock", {
												qty: formatQuantityWithUnit(item.current_stock, item.unit_name),
											})
										}}
									</span>
									<span v-if="item.category_name" class="prod-cat">
										{{ item.category_name }}
									</span>
									<span
										v-if="rowPreview(item)"
										class="result-pill tabular-nums"
										:data-stock-preview="item.name"
									>
										→ {{ formatQuantityWithUnit(rowPreview(item).next, item.unit_name) }}
									</span>
								</div>
							</div>

							<div class="qty-lane">
								<div class="stepper">
									<button
										type="button"
										class="stepper-btn"
										:data-step-dec="item.name"
										:aria-label="t('dailyStock.decrementAria', { name: item.product_name })"
										:disabled="!draftQty(item.name)"
										@click="stepDraft(item.name, -1)"
									>
										<span class="ms" aria-hidden="true">remove</span>
									</button>
									<IndonesianNumberInput
										:model-value="drafts[item.name] ?? ''"
										class="stepper-input tabular-nums"
										:data-stock-input="item.name"
										:aria-label="item.product_name"
										:placeholder="t('dailyStock.qtyPlaceholder')"
										@update:model-value="setDraft(item.name, $event)"
										@keydown.enter.prevent="focusNextInput(idx)"
									/>
									<button
										type="button"
										class="stepper-btn"
										:data-step-inc="item.name"
										:aria-label="t('dailyStock.incrementAria', { name: item.product_name })"
										@click="stepDraft(item.name, 1)"
									>
										<span class="ms" aria-hidden="true">add</span>
									</button>
								</div>
								<div class="quick-chips">
									<button
										v-for="step in QUICK_ADD_STEPS"
										:key="step"
										type="button"
										class="quick-chip"
										:data-quick-add="`${item.name}:${step}`"
										@click="stepDraft(item.name, step)"
									>
										+{{ step }}
									</button>
								</div>
							</div>
						</div>
					</div>
				</div>

				<div v-if="dirtyCount > 0" class="sticky-save-bar" data-sticky-save-bar>
					<div class="save-bar-left">
						<span class="save-summary tabular-nums" data-save-summary>
							{{
								t("dailyStock.summarySelected", {
									count: dirtyCount,
									total: formatQuantity(totalAddedQty),
								})
							}}
						</span>
						<input
							v-model="notes"
							type="text"
							class="form-input save-notes-input"
							data-daily-stock-notes
							:aria-label="t('dailyStock.notesLabel')"
							:placeholder="t('dailyStock.notesPlaceholder')"
						/>
					</div>
					<div class="save-bar-actions">
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-daily-stock-reset
							:disabled="saving"
							@click="clearDrafts"
						>
							{{ t("dailyStock.resetDraft") }}
						</button>
						<button
							type="button"
							class="btn btn-primary action-btn"
							data-daily-stock-save
							:disabled="saving"
							@click="submitDailyStock"
						>
							<span class="ms" aria-hidden="true">save</span>
							<span>{{ saving ? t("common.saving") : t("dailyStock.saveBtn") }}</span>
						</button>
					</div>
				</div>
			</template>

			<template v-else>
				<PeriodBar
					v-model:preset="historyPreset"
					v-model:date-from="historyDateFrom"
					v-model:date-to="historyDateTo"
					:aria-label="t('dailyStock.tabHistory')"
					@change="loadHistory"
				/>

				<div class="history-kpi-grid">
					<div class="history-kpi-card" data-history-stat-count>
						<div class="history-kpi-icon is-blue" aria-hidden="true">
							<span class="ms">history</span>
						</div>
						<div class="history-kpi-body">
							<span class="history-kpi-label">{{ t("dailyStock.statEntriesLabel") }}</span>
							<strong class="history-kpi-value tabular-nums">
								{{
									t("dailyStock.statEntriesValue", {
										count: formatQuantity(historySummary.entryCount),
									})
								}}
							</strong>
							<span class="history-kpi-sub tabular-nums">
								{{
									t("dailyStock.statEntriesSub", {
										items: formatQuantity(historySummary.itemLines),
									})
								}}
							</span>
						</div>
					</div>

					<div class="history-kpi-card" data-history-stat-qty>
						<div class="history-kpi-icon is-green" aria-hidden="true">
							<span class="ms">inventory_2</span>
						</div>
						<div class="history-kpi-body">
							<span class="history-kpi-label">{{ t("dailyStock.statQtyLabel") }}</span>
							<strong class="history-kpi-value is-pos tabular-nums">
								+{{ formatQuantity(historySummary.totalInQty) }}
							</strong>
							<span class="history-kpi-sub">{{ t("dailyStock.statQtySub") }}</span>
						</div>
					</div>
				</div>

				<div class="panel-card history-card">
					<div class="history-toolbar">
						<div class="search-wrap history-search-wrap">
							<span class="ms search-ico" aria-hidden="true">search</span>
							<input
								v-model="historySearch"
								type="search"
								class="form-input search-input"
								data-history-search
								:placeholder="t('dailyStock.historySearchPlaceholder')"
								@keyup.enter="loadHistory"
							/>
						</div>
						<button
							type="button"
							class="btn btn-secondary btn-icon control-btn"
							data-history-refresh
							:aria-label="t('common.refresh')"
							:disabled="historyLoading"
							@click="loadHistory"
						>
							<span class="ms" aria-hidden="true">refresh</span>
						</button>
					</div>

					<div v-if="historyLoading" class="loading-box">{{ t("common.loading") }}</div>

					<DataTable
						v-else
						:rows="historyEntries"
						:columns="historyColumns"
						row-key="name"
						:clickable="true"
						:row-attributes="(row) => ({ 'data-history-entry': row.name })"
						@row-click="openHistoryDetail"
					>
						<template #cell-posting_datetime="{ row }">
							<strong class="cell-time tabular-nums">
								{{ formatDateTime(row.posting_datetime) || "-" }}
							</strong>
						</template>

						<template #cell-products="{ row }">
							<div class="cell-products">
								<div class="cell-products-line">
									<span class="cell-products-text">{{ formatEntryProducts(row).primary }}</span>
									<span
										v-if="formatEntryProducts(row).moreCount > 0"
										class="more-chip tabular-nums"
									>
										{{
											t("dailyStock.historyMoreProducts", {
												count: formatEntryProducts(row).moreCount,
											})
										}}
									</span>
								</div>
								<span v-if="row.notes" class="cell-note">{{ row.notes }}</span>
							</div>
						</template>

						<template #cell-total_qty="{ row }">
							<div class="cell-qty-wrap">
								<strong
									class="cell-qty-val tabular-nums"
									:class="formatEntryQtySummary(row).tone"
								>
									{{ formatEntryQtySummary(row).text }}
								</strong>
								<span class="cell-qty-sub tabular-nums">
									{{
										t("dailyStock.historyItemCount", {
											count: row.item_count || (row.items?.length ?? 0),
										})
									}}
								</span>
							</div>
						</template>

						<template #cell-entry_type="{ row }">
							<StatusBadge
								:label="
									row.entry_type === 'Stock In'
										? t('dailyStock.badgeStockIn')
										: t('dailyStock.badgeAdjustment')
								"
								:tone="row.entry_type === 'Stock In' ? 'success' : 'info'"
							/>
						</template>

						<template #cell-created_by_name="{ row }">
							<span class="cell-user">{{ row.created_by_name || row.created_by || "-" }}</span>
						</template>

						<template #empty>
							<EmptyState
								icon="history"
								:title="t('dailyStock.historyEmptyTitle')"
								:message="t('dailyStock.historyEmptyBody')"
							/>
						</template>
					</DataTable>
				</div>
			</template>
		</template>

		<SlideOverDrawer
			v-if="manageOpen"
			size="medium"
			:title="t('dailyStock.manageTitle')"
			@close="manageOpen = false"
		>
			<div class="manage-sheet-body" data-manage-tracking-sheet>
				<p class="manage-hint">{{ t("dailyStock.manageHint") }}</p>
				<div class="search-wrap manage-search">
					<span class="ms search-ico" aria-hidden="true">search</span>
					<input
						v-model="manageSearch"
						type="search"
						class="form-input search-input"
						data-manage-search
						:placeholder="t('dailyStock.searchPlaceholder')"
					/>
				</div>
				<div class="manage-list">
					<div
						v-for="item in manageFilteredItems"
						:key="item.name"
						class="manage-row"
						:data-manage-row="item.name"
					>
						<div class="manage-row-info">
							<strong>{{ item.product_name }}</strong>
							<span v-if="item.category_name" class="prod-cat">{{ item.category_name }}</span>
						</div>
						<button
							type="button"
							class="track-toggle-btn"
							:class="Number(item.track_stock) ? 'is-on' : 'is-off'"
							:data-toggle-track="item.name"
							:disabled="togglingProduct === item.name"
							:aria-pressed="String(Boolean(Number(item.track_stock)))"
							@click="handleToggleTracking(item)"
						>
							<span class="track-dot" aria-hidden="true" />
							<span>
								{{
									Number(item.track_stock)
										? t("dailyStock.toggleOn")
										: t("dailyStock.toggleOff")
								}}
							</span>
						</button>
					</div>
				</div>
			</div>
		</SlideOverDrawer>

		<DailyStockHistoryDrawer
			:entry="selectedHistoryEntry"
			:qty-summary="selectedHistoryEntry ? formatEntryQtySummary(selectedHistoryEntry).text : ''"
			@close="selectedHistoryEntry = null"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import DailyStockHistoryDrawer from "@/components/inventory/DailyStockHistoryDrawer.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, t } from "@/utils/i18n"
import {
	formatQuantity,
	formatQuantityWithUnit,
	formatSignedQuantity,
	parseStrictNumber,
	toFiniteNumber,
} from "@/utils/inventoryHelpers"
import { resolvePresetRange } from "@/utils/periodPresets"
import { todayIsoDate } from "@/utils/purchasingHelpers"

const QUICK_ADD_STEPS = [5, 10]
const DEFAULT_HISTORY_PRESET = "7d"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const initialHistoryRange = resolvePresetRange(DEFAULT_HISTORY_PRESET)

const activeTab = ref("input")
const items = ref([])
const categories = ref([])
const canToggleTracking = ref(false)
const loading = ref(false)
const saving = ref(false)
const togglingProduct = ref("")

const searchQuery = ref("")
const selectedCategory = ref("")
const notes = ref("")
const drafts = ref({})
const notice = reactive({ type: "info", message: "", showHistoryLink: false })

const historyEntries = ref([])
const historyLoading = ref(false)
const historyLoaded = ref(false)
const historySearch = ref("")
const historyPreset = ref(DEFAULT_HISTORY_PRESET)
const historyDateFrom = ref(initialHistoryRange.dateFrom)
const historyDateTo = ref(initialHistoryRange.dateTo)
const selectedHistoryEntry = ref(null)

const manageOpen = ref(false)
const manageSearch = ref("")

let loadSeq = 0
let historySeq = 0
let historySearchTimer = null

const historyColumns = computed(() => [
	{ key: "posting_datetime", label: t("dailyStock.historyColTime"), width: "170px" },
	{ key: "products", label: t("dailyStock.historyColProducts") },
	{ key: "total_qty", label: t("dailyStock.historyColQty"), class: "col-num", width: "136px" },
	{ key: "entry_type", label: t("dailyStock.historyColType"), width: "132px" },
	{ key: "created_by_name", label: t("dailyStock.historyColUser"), width: "150px" },
])

const historySummary = computed(() => {
	let itemLines = 0
	let totalInQty = 0
	for (const entry of historyEntries.value) {
		const lines = Array.isArray(entry.items) ? entry.items : []
		itemLines += lines.length || Number(entry.item_count || 0)
		for (const line of lines) {
			const qty = toFiniteNumber(line?.qty, 0)
			if (qty > 0) totalInQty += qty
		}
	}
	return {
		entryCount: historyEntries.value.length,
		itemLines,
		totalInQty: roundQty(totalInQty),
	}
})

const trackedItems = computed(() =>
	items.value.filter((item) => Number(item.track_stock) === 1),
)

const visibleTrackedItems = computed(() => {
	const q = searchQuery.value.trim().toLowerCase()
	return trackedItems.value.filter((item) => {
		if (selectedCategory.value && item.category !== selectedCategory.value) return false
		if (!q) return true
		return (
			String(item.product_name || "").toLowerCase().includes(q) ||
			String(item.sku || "").toLowerCase().includes(q) ||
			String(item.barcode || "").toLowerCase().includes(q)
		)
	})
})

const manageFilteredItems = computed(() => {
	const q = manageSearch.value.trim().toLowerCase()
	if (!q) return items.value
	return items.value.filter(
		(item) =>
			String(item.product_name || "").toLowerCase().includes(q) ||
			String(item.category_name || "").toLowerCase().includes(q),
	)
})

const pendingChanges = computed(() => {
	const changes = []
	for (const item of trackedItems.value) {
		const preview = rowPreview(item)
		if (preview) {
			changes.push({
				product: item.name,
				product_name: item.product_name,
				qty: preview.qty,
				next: preview.next,
			})
		}
	}
	return changes
})

const dirtyCount = computed(() => pendingChanges.value.length)
const totalAddedQty = computed(() =>
	roundQty(pendingChanges.value.reduce((sum, row) => sum + row.qty, 0)),
)

function draftQty(productName) {
	const parsed = parseStrictNumber(drafts.value[productName])
	return parsed !== null && parsed > 0 ? parsed : 0
}

function rowPreview(item) {
	const qty = draftQty(item.name)
	if (qty <= 0) return null
	const current = toFiniteNumber(item.current_stock, 0)
	return { qty, next: roundQty(current + qty) }
}

function setDraft(productName, value) {
	if (value === "" || value === null || value === undefined) {
		const next = { ...drafts.value }
		delete next[productName]
		drafts.value = next
		return
	}
	drafts.value = { ...drafts.value, [productName]: value }
}

function stepDraft(productName, delta) {
	const nextVal = roundQty(draftQty(productName) + delta)
	setDraft(productName, nextVal > 0 ? nextVal : "")
}

function clearDrafts() {
	drafts.value = {}
	notes.value = ""
}

function clearNotice() {
	notice.type = "info"
	notice.message = ""
	notice.showHistoryLink = false
}

function openManageSheet() {
	manageSearch.value = ""
	manageOpen.value = true
}

function switchTab(nextTab) {
	if (activeTab.value === nextTab) return
	activeTab.value = nextTab
	selectedHistoryEntry.value = null
	if (nextTab === "history" && !historyLoaded.value) {
		loadHistory()
	}
}

function viewLatestHistory() {
	// Ensure a newly saved entry is visible even if the user previously picked a past range.
	if (historyDateTo.value && historyDateTo.value < todayIsoDate()) {
		const range = resolvePresetRange(DEFAULT_HISTORY_PRESET)
		historyPreset.value = DEFAULT_HISTORY_PRESET
		historyDateFrom.value = range.dateFrom
		historyDateTo.value = range.dateTo
		historyLoaded.value = false
	}
	activeTab.value = "history"
	selectedHistoryEntry.value = null
	loadHistory()
}

function openHistoryDetail(entry) {
	selectedHistoryEntry.value = entry || null
}

function formatEntryProducts(entry) {
	const lines = Array.isArray(entry?.items) ? entry.items : []
	const names = lines.map((line) => line?.product_name || line?.product).filter(Boolean)
	return {
		primary: names.slice(0, 2).join(", ") || "-",
		moreCount: Math.max(0, names.length - 2),
	}
}

function formatEntryQtySummary(entry) {
	const lines = Array.isArray(entry?.items) ? entry.items : []
	const net = roundQty(lines.reduce((sum, line) => sum + toFiniteNumber(line?.qty, 0), 0))
	const units = [...new Set(lines.map((line) => String(line?.unit_name || "").trim()).filter(Boolean))]
	const unitSuffix = units.length === 1 ? ` ${units[0]}` : ""
	const text =
		net === 0
			? `${formatQuantity(0)}${unitSuffix}`
			: `${formatSignedQuantity(net)}${unitSuffix}`
	return {
		text,
		tone: net > 0 ? "is-pos" : net < 0 ? "is-neg" : "",
	}
}

function stockToneClass(stockValue) {
	const qty = toFiniteNumber(stockValue, 0)
	if (qty <= 0) return "is-out"
	if (qty <= 5) return "is-low"
	return "is-ok"
}

function roundQty(value) {
	return Math.round(Number(value) * 1000) / 1000
}

function focusNextInput(currentIdx) {
	const nextItem = visibleTrackedItems.value[currentIdx + 1]
	if (!nextItem) return
	const el = document.querySelector(`[data-stock-input="${nextItem.name}"]`)
	if (el && typeof el.focus === "function") {
		el.focus()
		el.select?.()
	}
}

async function loadDailyStock() {
	const outlet = activeOutlet.value
	if (!outlet) {
		items.value = []
		categories.value = []
		clearDrafts()
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.get_daily_stock_list", {
			outlet,
		})
		if (seq !== loadSeq) return
		items.value = Array.isArray(res?.items) ? res.items : []
		categories.value = Array.isArray(res?.categories) ? res.categories : []
		canToggleTracking.value = Boolean(res?.can_toggle_tracking)
	} catch (error) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = error?.message || t("dailyStock.loadError")
		notice.showHistoryLink = false
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

async function loadHistory() {
	const outlet = activeOutlet.value
	if (!outlet) {
		historyEntries.value = []
		return
	}
	const seq = ++historySeq
	historyLoading.value = true
	selectedHistoryEntry.value = null
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.get_daily_stock_history", {
			outlet,
			date_from: historyDateFrom.value || undefined,
			date_to: historyDateTo.value || undefined,
			search: historySearch.value.trim() || undefined,
			limit: 50,
		})
		if (seq !== historySeq) return
		historyEntries.value = Array.isArray(res?.items) ? res.items : []
		historyLoaded.value = true
	} catch (error) {
		if (seq !== historySeq) return
		notice.type = "error"
		notice.message = error?.message || t("dailyStock.historyLoadError")
		notice.showHistoryLink = false
	} finally {
		if (seq === historySeq) {
			historyLoading.value = false
		}
	}
}

async function submitDailyStock() {
	if (!activeOutlet.value || saving.value) return
	clearNotice()
	for (const item of trackedItems.value) {
		const raw = drafts.value[item.name]
		if (raw === "" || raw === null || raw === undefined) continue
		const parsed = parseStrictNumber(raw)
		if (parsed === null || parsed < 0) {
			notice.type = "error"
			notice.message = t("dailyStock.invalidQtyError", { name: item.product_name })
			return
		}
	}
	const payloadItems = pendingChanges.value.map((row) => ({
		product: row.product,
		qty: row.qty,
	}))
	if (!payloadItems.length) {
		notice.type = "info"
		notice.message = t("dailyStock.noChangesNotice")
		return
	}
	saving.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.save_daily_stock", {
			outlet: activeOutlet.value,
			data: {
				mode: "add",
				notes: notes.value.trim(),
				items: payloadItems,
			},
		})
		clearDrafts()
		historyLoaded.value = false
		if (res?.updated_count > 0 && res?.entry) {
			notice.type = "success"
			notice.message = t("dailyStock.savedNotice", {
				count: res.updated_count,
				entryNo: res.entry.entry_no,
			})
			notice.showHistoryLink = true
		}
		await loadDailyStock()
	} catch (error) {
		notice.type = "error"
		notice.message = error?.message || t("dailyStock.saveError")
	} finally {
		saving.value = false
	}
}

async function handleToggleTracking(item) {
	if (!activeOutlet.value || !canToggleTracking.value || togglingProduct.value) return
	const nextVal = Number(item.track_stock) === 1 ? 0 : 1
	togglingProduct.value = item.name
	clearNotice()
	try {
		const res = await callMethod("ropi_pos_2.api.inventory.toggle_product_track_stock", {
			outlet: activeOutlet.value,
			product: item.name,
			track_stock: nextVal,
		})
		item.track_stock = Number(res?.track_stock ?? nextVal)
		if (!item.track_stock) {
			setDraft(item.name, "")
		}
		notice.type = "success"
		notice.message = item.track_stock
			? t("dailyStock.trackingUpdatedOn", { name: item.product_name })
			: t("dailyStock.trackingUpdatedOff", { name: item.product_name })
	} catch (error) {
		notice.type = "error"
		notice.message = error?.message || t("dailyStock.toggleError")
	} finally {
		togglingProduct.value = ""
	}
}

watch(historySearch, () => {
	if (activeTab.value !== "history") return
	clearTimeout(historySearchTimer)
	historySearchTimer = setTimeout(() => {
		loadHistory()
	}, 250)
})

onBeforeUnmount(() => {
	clearTimeout(historySearchTimer)
})

watch(
	activeOutlet,
	() => {
		clearDrafts()
		clearNotice()
		activeTab.value = "input"
		searchQuery.value = ""
		selectedCategory.value = ""
		historySearch.value = ""
		const range = resolvePresetRange(DEFAULT_HISTORY_PRESET)
		historyPreset.value = DEFAULT_HISTORY_PRESET
		historyDateFrom.value = range.dateFrom
		historyDateTo.value = range.dateTo
		historyEntries.value = []
		historyLoaded.value = false
		selectedHistoryEntry.value = null
		manageOpen.value = false
		loadDailyStock()
	},
	{ immediate: true },
)
</script>

<style scoped>
.daily-stock-page {
	display: flex;
	flex-direction: column;
	gap: 14px;
	padding-bottom: 24px;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 40px;
}
.notice-row {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}
.page-notice {
	flex: 1 1 260px;
	margin: 0;
}
.notice-history-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 38px;
	white-space: nowrap;
}
.notice-history-btn .ms {
	font-size: 17px;
}
.view-tabs {
	display: inline-flex;
	align-items: center;
	align-self: flex-start;
	padding: 4px;
	border-radius: 12px;
	background: #f1f5f9;
	border: 1px solid var(--border, #e2e8f0);
	gap: 4px;
}
.view-tab {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	height: 36px;
	padding: 0 16px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	cursor: pointer;
	transition: background 120ms ease, color 120ms ease, box-shadow 120ms ease;
}
.view-tab .ms {
	font-size: 18px;
}
.view-tab.active {
	background: #ffffff;
	color: var(--primary, #0070cc);
	box-shadow: 0 1px 3px rgba(15, 23, 42, 0.08);
}
.panel-card {
	background: var(--surface, #ffffff);
	border: 1px solid var(--border, #e2e8f0);
	border-radius: 14px;
	overflow: hidden;
}
.list-toolbar,
.history-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
	padding: 12px 16px;
	border-bottom: 1px solid var(--border, #e2e8f0);
	background: #f8fafc;
}
.search-wrap {
	position: relative;
	flex: 1 1 220px;
	max-width: 340px;
	min-width: 0;
}
.search-ico {
	position: absolute;
	left: 11px;
	top: 50%;
	transform: translateY(-50%);
	font-size: 18px;
	color: #94a3b8;
	pointer-events: none;
}
.search-input {
	width: 100%;
	height: 38px;
	min-height: 38px;
	padding: 0 12px 0 36px;
	font-size: 13.5px;
}
.toolbar-tail {
	display: flex;
	align-items: center;
	gap: 8px;
	flex: 0 0 auto;
}
.cat-select {
	width: auto;
	min-width: 150px;
	max-width: 210px;
	height: 38px;
	min-height: 38px;
	font-size: 13px;
}
.control-btn {
	width: 38px;
	height: 38px;
	min-width: 38px;
	min-height: 38px;
	padding: 0;
	flex-shrink: 0;
}
.loading-box {
	padding: 36px 20px;
	text-align: center;
	font-size: 13.5px;
	color: var(--text-muted, #64748b);
}
.stock-list {
	display: flex;
	flex-direction: column;
}
.stock-list.has-save-bar {
	padding-bottom: 12px;
}
.stock-item-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	padding: 13px 16px;
	border-bottom: 1px solid #f1f5f9;
	transition: background 120ms ease;
}
.stock-item-row:last-child {
	border-bottom: 0;
}
.stock-item-row.is-dirty {
	background: #f0f9ff;
}
.prod-info {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1 1 auto;
}
.prod-name {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--text, #0f172a);
	line-height: 1.3;
}
.prod-sub {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.current-stock-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 6px;
	font-size: 12px;
	font-weight: 600;
}
.current-stock-pill.is-ok {
	background: #f1f5f9;
	color: #334155;
}
.current-stock-pill.is-low {
	background: #fef3c7;
	color: #92400e;
}
.current-stock-pill.is-out {
	background: #fee2e2;
	color: #b91c1c;
}
.prod-cat {
	font-size: 12px;
	color: #64748b;
}
.result-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 6px;
	background: #dcfce7;
	color: #15803d;
	font-size: 12px;
	font-weight: 700;
}
.qty-lane {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.stepper {
	display: inline-flex;
	align-items: center;
	height: 38px;
	border: 1px solid #cbd5e1;
	border-radius: 10px;
	background: #ffffff;
	overflow: hidden;
}
.stepper:focus-within {
	border-color: var(--primary, #0070cc);
	box-shadow: 0 0 0 3px rgba(0, 112, 204, 0.12);
}
.stepper-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 36px;
	height: 100%;
	border: 0;
	background: #f8fafc;
	color: #334155;
	cursor: pointer;
	transition: background 120ms ease, color 120ms ease;
}
.stepper-btn:hover:not(:disabled) {
	background: #eaf2fb;
	color: var(--primary, #0070cc);
}
.stepper-btn:disabled {
	opacity: 0.35;
	cursor: not-allowed;
}
.stepper-btn .ms {
	font-size: 18px;
}
.stepper-input {
	width: 64px;
	height: 100%;
	min-height: 0;
	border: 0;
	border-left: 1px solid #e2e8f0;
	border-right: 1px solid #e2e8f0;
	border-radius: 0;
	text-align: center;
	font-size: 14px;
	font-weight: 700;
	color: #0f172a;
	background: #ffffff;
	padding: 0 4px;
}
.stepper-input:focus {
	outline: none;
	box-shadow: none;
}
.quick-chips {
	display: inline-flex;
	align-items: center;
	gap: 4px;
}
.quick-chip {
	height: 38px;
	min-width: 44px;
	padding: 0 10px;
	border: 1px solid #cbd5e1;
	border-radius: 9px;
	background: #ffffff;
	color: #334155;
	font: inherit;
	font-size: 12.5px;
	font-weight: 700;
	cursor: pointer;
	transition: background 120ms ease, border-color 120ms ease, color 120ms ease;
}
.quick-chip:hover {
	border-color: var(--primary, #0070cc);
	color: var(--primary, #0070cc);
	background: #eff6ff;
}
.sticky-save-bar {
	position: sticky;
	bottom: 12px;
	z-index: 20;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
	padding: 12px 16px;
	border-radius: 14px;
	background: #ffffff;
	border: 1.5px solid #bfdbfe;
	color: #0f172a;
	box-shadow: 0 8px 28px rgba(15, 23, 42, 0.14);
}
.save-bar-left {
	display: flex;
	align-items: center;
	gap: 12px;
	flex: 1 1 320px;
	min-width: 0;
}
.save-summary {
	display: inline-flex;
	align-items: center;
	padding: 4px 10px;
	border-radius: 8px;
	background: #eff6ff;
	color: var(--primary, #0070cc);
	font-size: 13px;
	font-weight: 700;
	white-space: nowrap;
}
.save-notes-input {
	flex: 1 1 200px;
	min-width: 0;
	height: 38px;
	min-height: 38px;
	padding: 0 12px;
	font-size: 13px;
}
.save-bar-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.history-kpi-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.history-kpi-card {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 14px 16px;
	border-radius: 14px;
	background: var(--surface, #ffffff);
	border: 1px solid var(--border, #e2e8f0);
}
.history-kpi-icon {
	width: 40px;
	height: 40px;
	border-radius: 11px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.history-kpi-icon .ms {
	font-size: 20px;
}
.history-kpi-icon.is-blue {
	background: #eff6ff;
	color: #0070cc;
}
.history-kpi-icon.is-green {
	background: #f0fdf4;
	color: #15803d;
}
.history-kpi-body {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.history-kpi-label {
	font-size: 12px;
	font-weight: 600;
	color: #64748b;
}
.history-kpi-value {
	font-size: 18px;
	font-weight: 800;
	color: #0f172a;
	line-height: 1.25;
}
.history-kpi-value.is-pos {
	color: #15803d;
}
.history-kpi-sub {
	font-size: 12px;
	color: #64748b;
}
.history-search-wrap {
	max-width: 400px;
}
.cell-time {
	font-size: 13.5px;
	font-weight: 600;
	color: #0f172a;
	white-space: nowrap;
}
.cell-products {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
}
.cell-products-line {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.cell-products-text {
	font-size: 13.5px;
	font-weight: 600;
	color: #0f172a;
	line-height: 1.35;
}
.more-chip {
	display: inline-flex;
	align-items: center;
	padding: 1px 7px;
	border-radius: 999px;
	background: #eff6ff;
	color: #0070cc;
	font-size: 11.5px;
	font-weight: 700;
	white-space: nowrap;
}
.cell-note {
	font-size: 12px;
	color: #64748b;
	line-height: 1.35;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	max-width: 360px;
}
.cell-qty-wrap {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.cell-qty-val {
	font-size: 13.5px;
	font-weight: 700;
	color: #0f172a;
	white-space: nowrap;
}
.cell-qty-val.is-pos {
	color: #15803d;
}
.cell-qty-val.is-neg {
	color: #b91c1c;
}
.cell-qty-sub {
	font-size: 11.5px;
	color: #64748b;
	white-space: nowrap;
}
.cell-user {
	font-size: 13px;
	color: #334155;
	font-weight: 500;
}
.manage-sheet-body {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.manage-hint {
	margin: 0;
	font-size: 13px;
	line-height: 1.45;
	color: #475569;
}
.manage-search {
	max-width: none;
}
.manage-list {
	display: flex;
	flex-direction: column;
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	overflow: hidden;
}
.manage-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 11px 14px;
	border-bottom: 1px solid #f1f5f9;
}
.manage-row:last-child {
	border-bottom: 0;
}
.manage-row-info {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.manage-row-info strong {
	font-size: 13.5px;
	color: #0f172a;
}
.track-toggle-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	height: 32px;
	padding: 0 11px;
	border-radius: 999px;
	border: 1px solid #cbd5e1;
	background: #ffffff;
	font: inherit;
	font-size: 12px;
	font-weight: 600;
	cursor: pointer;
	white-space: nowrap;
	flex-shrink: 0;
}
.track-toggle-btn .track-dot {
	width: 8px;
	height: 8px;
	border-radius: 50%;
}
.track-toggle-btn.is-on {
	border-color: #86efac;
	background: #f0fdf4;
	color: #15803d;
}
.track-toggle-btn.is-on .track-dot {
	background: #16a34a;
}
.track-toggle-btn.is-off {
	border-color: #cbd5e1;
	background: #f8fafc;
	color: #64748b;
}
.track-toggle-btn.is-off .track-dot {
	background: #94a3b8;
}
@media (max-width: 1023px) {
	.sticky-save-bar {
		bottom: calc(10px + var(--bottom-nav-space, 0px));
	}
}
@media (max-width: 767px) {
	.view-tabs {
		width: 100%;
	}
	.view-tab {
		flex: 1 1 0;
		height: 40px;
	}
	.list-toolbar {
		flex-direction: column;
		align-items: stretch;
		padding: 12px;
	}
	.history-toolbar {
		flex-wrap: nowrap;
		padding: 12px;
	}
	.search-wrap,
	.history-search-wrap {
		max-width: none;
		width: 100%;
	}
	.search-input,
	.cat-select,
	.control-btn {
		height: 42px;
		min-height: 42px;
	}
	.control-btn {
		width: 42px;
		min-width: 42px;
	}
	.toolbar-tail {
		width: 100%;
	}
	.cat-select {
		flex: 1 1 0;
		min-width: 0;
		max-width: none;
		width: auto;
	}
	.history-kpi-card {
		padding: 12px;
		gap: 10px;
	}
	.history-kpi-icon {
		width: 34px;
		height: 34px;
	}
	.history-kpi-value {
		font-size: 16px;
	}
	.cell-note {
		max-width: 220px;
	}
	.cell-qty-wrap {
		align-items: flex-end;
	}
	.stock-item-row {
		flex-direction: column;
		align-items: stretch;
		gap: 10px;
		padding: 12px;
	}
	.qty-lane {
		justify-content: space-between;
	}
	.stepper {
		height: 42px;
		flex: 1 1 auto;
		max-width: 176px;
	}
	.stepper-btn {
		width: 42px;
	}
	.stepper-input {
		flex: 1 1 0;
		width: auto;
		min-width: 56px;
	}
	.quick-chip {
		height: 42px;
		min-width: 48px;
	}
	.sticky-save-bar {
		flex-direction: column;
		align-items: stretch;
		padding: 12px;
		gap: 10px;
	}
	.save-bar-left {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
		flex: none;
	}
	.save-bar-actions {
		width: 100%;
	}
	.save-bar-actions .action-btn {
		flex: 1 1 0;
		justify-content: center;
	}
}
</style>
