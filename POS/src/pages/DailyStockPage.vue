<template>
	<section class="daily-stock-page">
		<PageHeader title="dailyStock.title">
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
				<div class="panel-card">
					<div class="list-toolbar">
						<div class="search-wrap">
							<span class="ms search-ico" aria-hidden="true">search</span>
							<input
								v-model="searchQuery"
								type="search"
								enterkeyhint="search"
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

					<p v-if="loading" class="loading-box">{{ t("common.loading") }}</p>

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
							v-for="(item, idx) in renderedTrackedItems"
							:key="item.name"
							class="stock-item-row"
							:class="{ 'is-dirty': Boolean(rowPreview(item)) }"
							:data-daily-stock-row="item.name"
						>
							<div class="prod-info">
								<strong class="prod-name">{{ item.product_name }}</strong>
								<div class="prod-meta">
									<span
										class="current-stock-text tabular-nums"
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
										· {{ item.category_name }}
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

						<div v-if="remainingTrackedCount > 0" class="show-more-wrap">
							<button
								type="button"
								class="btn btn-secondary show-more-btn"
								data-daily-stock-show-more
								@click="visibleLimit += PAGE_STEP"
							>
								{{ t("dailyStock.showMore", { count: remainingTrackedCount }) }}
							</button>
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
							maxlength="240"
							enterkeyhint="done"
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

			<DailyStockHistoryPanel
				v-else
				:outlet="activeOutlet"
				:refresh-key="historyRefreshKey"
				@error="handleHistoryError"
			/>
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
						enterkeyhint="search"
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
	</section>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import DailyStockHistoryPanel from "@/components/inventory/DailyStockHistoryPanel.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import {
	formatQuantity,
	formatQuantityWithUnit,
	parseStrictNumber,
	toFiniteNumber,
} from "@/utils/inventoryHelpers"

const QUICK_ADD_STEPS = [5, 10]
const PAGE_STEP = 60

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("input")
const items = ref([])
const categories = ref([])
const canToggleTracking = ref(false)
const loading = ref(false)
const saving = ref(false)
const togglingProduct = ref("")

const searchQuery = ref("")
const selectedCategory = ref("")
const visibleLimit = ref(PAGE_STEP)
const notes = ref("")
const drafts = ref({})
const notice = reactive({ type: "info", message: "", showHistoryLink: false })
const historyRefreshKey = ref(0)

const manageOpen = ref(false)
const manageSearch = ref("")

let loadSeq = 0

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

const renderedTrackedItems = computed(() =>
	visibleTrackedItems.value.slice(0, visibleLimit.value),
)
const remainingTrackedCount = computed(() =>
	Math.max(0, visibleTrackedItems.value.length - renderedTrackedItems.value.length),
)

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

function switchTab(nextTab) {
	if (activeTab.value === nextTab) return
	activeTab.value = nextTab
}

function viewLatestHistory() {
	activeTab.value = "history"
	historyRefreshKey.value += 1
}

function handleHistoryError(message) {
	notice.type = "error"
	notice.message = message
	notice.showHistoryLink = false
}

function openManageSheet() {
	manageSearch.value = ""
	manageOpen.value = true
}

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
	const nextItem = renderedTrackedItems.value[currentIdx + 1]
	if (!nextItem) return
	const el = document.querySelector(`[data-stock-input="${nextItem.name}"]`)
	if (el && typeof el.focus === "function") {
		el.focus()
		el.select?.()
	}
}

watch([searchQuery, selectedCategory], () => {
	visibleLimit.value = PAGE_STEP
})

watch(
	activeOutlet,
	() => {
		clearDrafts()
		clearNotice()
		activeTab.value = "input"
		searchQuery.value = ""
		selectedCategory.value = ""
		visibleLimit.value = PAGE_STEP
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
	gap: 12px;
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
	gap: 8px;
	flex-wrap: wrap;
}
.page-notice {
	flex: 1 1 240px;
	margin: 0;
}
.notice-history-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 40px;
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
	border: 1px solid var(--v2-border, #e8eef6);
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
	border-radius: 8px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	cursor: pointer;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		transform 100ms ease-out;
}
.view-tab:active {
	transform: scale(0.98);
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
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	overflow: hidden;
}
.list-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
	padding: 12px 16px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	background: #f8fafc;
}
.search-wrap {
	position: relative;
	flex: 1 1 200px;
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
	height: 40px;
	min-height: 40px;
	padding: 0 12px 0 36px;
	font-size: 14px;
}
.toolbar-tail {
	display: flex;
	align-items: center;
	gap: 8px;
	flex: 0 0 auto;
}
.cat-select {
	width: auto;
	min-width: 144px;
	max-width: 210px;
	height: 40px;
	min-height: 40px;
	font-size: 13.5px;
}
.control-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 40px;
	height: 40px;
	min-width: 40px;
	min-height: 40px;
	padding: 0;
	flex-shrink: 0;
}
.loading-box {
	margin: 0;
	padding: 28px 16px;
	text-align: center;
	font-size: 13.5px;
	color: var(--v2-muted, #64748b);
}
.stock-list {
	display: flex;
	flex-direction: column;
}
.stock-list.has-save-bar {
	padding-bottom: 8px;
}
.stock-item-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	padding: 12px 16px;
	border-bottom: 1px solid #f1f5f9;
	transition: background-color 120ms ease-out;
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
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
.prod-meta {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	font-size: 12.5px;
}
.current-stock-text {
	font-weight: 600;
	color: #334155;
}
.current-stock-text.is-low {
	color: #b45309;
}
.current-stock-text.is-out {
	color: #b91c1c;
}
.prod-cat {
	color: var(--v2-muted, #64748b);
	overflow-wrap: anywhere;
}
.result-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 6px;
	background: #dcfce7;
	color: #15803d;
	font-size: 12px;
	font-weight: 600;
	white-space: nowrap;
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
	height: 40px;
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
	width: 38px;
	height: 100%;
	border: 0;
	background: #f8fafc;
	color: #334155;
	cursor: pointer;
	flex-shrink: 0;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		transform 100ms ease-out;
}
.stepper-btn:active:not(:disabled) {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	transform: scale(0.95);
}
.stepper-btn:disabled {
	opacity: 0.35;
	cursor: not-allowed;
}
.stepper-btn .ms {
	font-size: 18px;
}
.stepper-input {
	width: 78px;
	min-width: 78px;
	height: 100%;
	min-height: 0;
	border: 0;
	border-left: 1px solid #e2e8f0;
	border-right: 1px solid #e2e8f0;
	border-radius: 0;
	text-align: center;
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	background: #ffffff;
	padding: 0 6px;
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
	height: 40px;
	min-width: 44px;
	padding: 0 10px;
	border: 1px solid #cbd5e1;
	border-radius: 10px;
	background: #ffffff;
	color: #334155;
	font: inherit;
	font-size: 12.5px;
	font-weight: 600;
	cursor: pointer;
	transition:
		background-color 120ms ease-out,
		border-color 120ms ease-out,
		color 120ms ease-out,
		transform 100ms ease-out;
}
.quick-chip:active {
	background: var(--primary-light, #eaf2fb);
	border-color: var(--primary, #0070cc);
	color: var(--primary, #0070cc);
	transform: scale(0.96);
}
.show-more-wrap {
	display: flex;
	justify-content: center;
	padding: 12px 16px;
	border-top: 1px solid #f1f5f9;
}
.show-more-btn {
	min-height: 44px;
}
.sticky-save-bar {
	position: sticky;
	bottom: calc(12px + var(--bottom-nav-space, 68px));
	z-index: 20;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
	padding: 12px 16px;
	border-radius: 16px;
	background: #ffffff;
	border: 1.5px solid #bfdbfe;
	color: var(--v2-ink, #0f172a);
	box-shadow: 0 8px 24px rgba(15, 23, 42, 0.12);
}
.save-bar-left {
	display: flex;
	align-items: center;
	gap: 10px;
	flex: 1 1 280px;
	min-width: 0;
}
.save-summary {
	display: inline-flex;
	align-items: center;
	padding: 4px 10px;
	border-radius: 8px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	font-size: 13px;
	font-weight: 600;
	white-space: nowrap;
	flex-shrink: 0;
}
.save-notes-input {
	flex: 1 1 180px;
	min-width: 0;
	height: 40px;
	min-height: 40px;
	padding: 0 12px;
	font-size: 14px;
}
.save-bar-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.manage-sheet-body {
	display: flex;
	flex-direction: column;
	gap: 12px;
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
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	overflow: hidden;
}
.manage-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 14px;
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
	flex: 1 1 auto;
}
.manage-row-info strong {
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.track-toggle-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 40px;
	padding: 0 12px;
	border-radius: 999px;
	border: 1px solid #cbd5e1;
	background: #ffffff;
	font: inherit;
	font-size: 12.5px;
	font-weight: 600;
	cursor: pointer;
	white-space: nowrap;
	flex-shrink: 0;
	transition: transform 100ms ease-out;
}
.track-toggle-btn:active {
	transform: scale(0.96);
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

@media (hover: hover) and (pointer: fine) {
	.stepper-btn:hover:not(:disabled) {
		background: var(--primary-light, #eaf2fb);
		color: var(--primary, #0070cc);
	}
	.quick-chip:hover {
		border-color: var(--primary, #0070cc);
		color: var(--primary, #0070cc);
		background: var(--primary-light, #eaf2fb);
	}
}

@media (pointer: coarse) {
	.search-input,
	.cat-select,
	.stepper-input,
	.save-notes-input {
		font-size: 16px;
	}
}

@media (max-width: 767px) {
	.view-tabs {
		width: 100%;
	}
	.view-tab {
		flex: 1 1 0;
		height: 44px;
	}
	.list-toolbar {
		flex-direction: column;
		align-items: stretch;
		padding: 12px;
	}
	.search-wrap {
		flex: 0 0 auto;
		max-width: none;
		width: 100%;
	}
	.search-input,
	.cat-select,
	.control-btn {
		height: 44px;
		min-height: 44px;
	}
	.control-btn {
		width: 44px;
		min-width: 44px;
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
		height: 44px;
		flex: 1 1 auto;
		max-width: 196px;
	}
	.stepper-btn {
		width: 44px;
	}
	.stepper-input {
		flex: 1 1 0;
		width: auto;
		min-width: 68px;
	}
	.quick-chip {
		height: 44px;
		min-width: 46px;
	}
	.track-toggle-btn {
		min-height: 44px;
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
	.save-notes-input {
		height: 44px;
		min-height: 44px;
	}
	.save-bar-actions {
		width: 100%;
	}
	.save-bar-actions .action-btn {
		flex: 1 1 0;
		min-height: 44px;
		justify-content: center;
	}
}
</style>
