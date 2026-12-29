<template>
	<FormPageSheet
		data-erpnext-copy-sheet
		max-width="820px"
		:title="t('erpnextCopy.title')"
		:busy="copying"
		@close="handleClose"
	>
		<template #actions>
			<button
				type="button"
				class="btn btn-primary action-btn"
				data-erpnext-copy-submit
				:disabled="selectedCodes.length === 0 || copying || !options.available"
				@click="submitCopy"
			>
				<span class="ms" aria-hidden="true">content_copy</span>
				<span>
					{{
						copying
							? t("erpnextCopy.copying")
							: t("erpnextCopy.submitBtn", { count: formatCount(selectedCodes.length) })
					}}
				</span>
			</button>
		</template>

		<div class="copy-sheet-body">
			<div v-if="optionsLoading" class="loading-box" data-copy-options-loading>
				{{ t("common.loading") }}
			</div>

			<template v-else-if="optionsError">
				<NoticeBanner
					type="error"
					:inline="true"
					:message="optionsError"
					@close="optionsError = ''"
				/>
				<div class="retry-row">
					<button
						type="button"
						class="btn btn-secondary action-btn"
						@click="loadOptions"
					>
						<span class="ms" aria-hidden="true">refresh</span>
						<span>{{ t("common.refresh") }}</span>
					</button>
				</div>
			</template>

			<EmptyState
				v-else-if="!options.available"
				icon="warning"
				:title="t('erpnextCopy.unavailableTitle')"
				:message="t('erpnextCopy.unavailableBody')"
				data-copy-unavailable
			/>

			<template v-else>
				<NoticeBanner
					v-if="bannerError"
					type="error"
					:inline="true"
					:message="bannerError"
					@close="bannerError = ''"
				/>

				<div v-if="options.price_groups.length > 0" class="copy-field">
					<span class="form-label">{{ t("erpnextCopy.sourceLabel") }}</span>
					<div
						class="segmented-control"
						role="radiogroup"
						:aria-label="t('erpnextCopy.sourceLabel')"
					>
						<button
							type="button"
							role="radio"
							class="segment-btn"
							:class="{ active: sourceType === 'item_master' }"
							:aria-checked="sourceType === 'item_master'"
							:disabled="copying"
							data-copy-source="item_master"
							@click="selectSourceType('item_master')"
						>
							<span class="ms" aria-hidden="true">inventory_2</span>
							<span>{{ t("erpnextCopy.sourceItemMaster") }}</span>
						</button>
						<button
							type="button"
							role="radio"
							class="segment-btn"
							:class="{ active: sourceType === 'price_group' }"
							:aria-checked="sourceType === 'price_group'"
							:disabled="copying"
							data-copy-source="price_group"
							@click="selectSourceType('price_group')"
						>
							<span class="ms" aria-hidden="true">sell</span>
							<span>{{ t("erpnextCopy.sourcePriceGroup") }}</span>
						</button>
					</div>
				</div>

				<div v-if="sourceType === 'price_group'" class="copy-field">
					<label for="copy-price-group" class="form-label">
						{{ t("erpnextCopy.priceGroupLabel") }}
					</label>
					<select
						id="copy-price-group"
						v-model="selectedPriceGroup"
						class="form-input form-select field-control"
						:disabled="copying"
						data-copy-price-group
						@change="onPriceGroupChange"
					>
						<option value="">{{ t("erpnextCopy.priceGroupPlaceholder") }}</option>
						<option
							v-for="pg in options.price_groups"
							:key="pg.name"
							:value="pg.name"
						>
							{{ formatPriceGroupOption(pg) }}
						</option>
					</select>
				</div>

				<div v-if="hasAnyFilterControl" class="filters-grid">
					<div v-if="options.item_groups.length > 0" class="copy-field">
						<label for="copy-item-group" class="form-label">
							{{ t("erpnextCopy.itemGroupLabel") }}
						</label>
						<select
							id="copy-item-group"
							v-model="selectedItemGroup"
							class="form-input form-select field-control"
							:disabled="copying"
							data-copy-item-group
							@change="onFilterChange"
						>
							<option value="">{{ t("erpnextCopy.allItemGroups") }}</option>
							<option
								v-for="group in options.item_groups"
								:key="group.name"
								:value="group.name"
							>
								{{ group.name }} ({{ formatCount(group.count) }})
							</option>
						</select>
					</div>

					<div
						v-if="sourceType === 'item_master' && options.source_mode === 'same_site'"
						class="copy-field"
					>
						<label for="copy-item-type" class="form-label">
							{{ t("erpnextCopy.itemTypeLabel") }}
						</label>
						<select
							id="copy-item-type"
							v-model="itemType"
							class="form-input form-select field-control"
							:disabled="copying"
							data-copy-item-type
							@change="onFilterChange"
						>
							<option value="all">{{ t("erpnextCopy.itemTypeAll") }}</option>
							<option value="sales">{{ t("erpnextCopy.itemTypeSales") }}</option>
							<option value="raw">{{ t("erpnextCopy.itemTypeRaw") }}</option>
						</select>
					</div>

					<div v-if="showSellingPriceListSelect" class="copy-field">
						<label for="copy-selling-pl" class="form-label">
							{{ t("erpnextCopy.sellingPriceListLabel") }}
						</label>
						<select
							id="copy-selling-pl"
							v-model="sellingPriceList"
							class="form-input form-select field-control"
							:disabled="copying"
							data-copy-selling-pl
							@change="onFilterChange"
						>
							<option value="">
								{{
									sourceType === "price_group"
										? t("erpnextCopy.sellingPriceListFromGroup")
										: t("erpnextCopy.sellingPriceListNone")
								}}
							</option>
							<option
								v-for="pl in options.selling_price_lists"
								:key="pl"
								:value="pl"
							>
								{{ pl }}
							</option>
						</select>
					</div>

					<div v-if="options.can_view_hpp" class="copy-field">
						<label for="copy-hpp-pl" class="form-label">
							{{ t("erpnextCopy.hppPriceListLabel") }}
						</label>
						<select
							id="copy-hpp-pl"
							v-model="hppPriceList"
							class="form-input form-select field-control"
							:disabled="copying"
							data-copy-hpp-pl
							@change="onFilterChange"
						>
							<option value="">{{ t("erpnextCopy.hppPriceListAuto") }}</option>
							<option
								v-for="pl in hppPriceListOptions"
								:key="pl"
								:value="pl"
							>
								{{ pl }}
							</option>
						</select>
					</div>
				</div>

				<div class="dest-section">
					<div v-if="options.enable_inventory" class="copy-field">
						<span class="form-label">{{ t("erpnextCopy.destRoleLabel") }}</span>
						<div
							class="segmented-control"
							role="radiogroup"
							:aria-label="t('erpnextCopy.destRoleLabel')"
						>
							<button
								type="button"
								role="radio"
								class="segment-btn"
								:class="{ active: destRole === 'menu' }"
								:aria-checked="destRole === 'menu'"
								:disabled="copying"
								data-copy-dest="menu"
								@click="destRole = 'menu'"
							>
								<span class="ms" aria-hidden="true">storefront</span>
								<span>{{ t("erpnextCopy.destMenu") }}</span>
							</button>
							<button
								type="button"
								role="radio"
								class="segment-btn"
								:class="{ active: destRole === 'raw' }"
								:aria-checked="destRole === 'raw'"
								:disabled="copying"
								data-copy-dest="raw"
								@click="destRole = 'raw'"
							>
								<span class="ms" aria-hidden="true">inventory_2</span>
								<span>{{ t("erpnextCopy.destRaw") }}</span>
							</button>
						</div>
					</div>

					<label class="track-stock-check">
						<input
							v-model="trackStock"
							type="checkbox"
							:disabled="copying"
							data-copy-track-stock
						/>
						<span>{{ t("erpnextCopy.trackStockLabel") }}</span>
					</label>
				</div>

				<div class="list-section">
					<div class="search-row">
						<div class="search-wrap">
							<span class="ms search-ico" aria-hidden="true">search</span>
							<input
								v-model="searchQuery"
								type="search"
								enterkeyhint="search"
								class="form-input search-input"
								:disabled="copying"
								:aria-label="t('erpnextCopy.searchPlaceholder')"
								:placeholder="t('erpnextCopy.searchPlaceholder')"
								data-copy-search
								@input="scheduleSearch"
							/>
							<button
								v-if="searchQuery"
								type="button"
								class="search-clear"
								:disabled="copying"
								:aria-label="t('products.clearSearch')"
								@click="clearSearch"
							>
								<span class="ms" aria-hidden="true">close</span>
							</button>
						</div>

						<button
							type="button"
							class="btn btn-secondary btn-icon refresh-btn"
							:aria-label="t('common.refresh')"
							:disabled="itemsLoading || copying || waitingForPriceGroup"
							@click="loadItems({ reset: true })"
						>
							<span class="ms" aria-hidden="true">refresh</span>
						</button>
					</div>

					<div class="selection-bar">
						<div class="selection-actions">
							<button
								type="button"
								class="btn btn-secondary btn-sm selection-btn"
								data-copy-select-all
								:disabled="availableVisibleItems.length === 0 || copying"
								@click="selectAllVisible"
							>
								<span class="ms" aria-hidden="true">check</span>
								<span>
									{{
										t("erpnextCopy.selectAllVisible", {
											count: formatCount(availableVisibleItems.length),
										})
									}}
								</span>
							</button>
							<button
								v-if="selectedCodes.length > 0"
								type="button"
								class="btn btn-ghost btn-sm selection-btn"
								data-copy-clear-selection
								:disabled="copying"
								@click="clearSelection"
							>
								{{ t("erpnextCopy.clearSelection") }}
							</button>
						</div>

						<span class="selected-counter tabular-nums" data-copy-selected-count>
							{{ t("erpnextCopy.selectedCount", { count: formatCount(selectedCodes.length) }) }}
						</span>
					</div>

					<EmptyState
						v-if="waitingForPriceGroup"
						icon="sell"
						:message="t('erpnextCopy.selectPriceGroupFirst')"
						data-copy-pick-price-group
					/>

					<div v-else-if="itemsLoading && items.length === 0" class="loading-box">
						{{ t("common.loading") }}
					</div>

					<EmptyState
						v-else-if="items.length === 0"
						icon="inventory_2"
						:title="t('erpnextCopy.emptyTitle')"
						:message="t('erpnextCopy.emptyBody')"
					/>

					<div v-else class="copy-item-list">
						<label
							v-for="item in items"
							:key="item.item_code"
							class="copy-item-row"
							:class="{
								'is-selected': isSelected(item.item_code),
								'is-existing': Boolean(item.already_exists),
							}"
							:data-copy-item-row="item.item_code"
						>
							<input
								type="checkbox"
								class="copy-item-checkbox"
								:checked="isSelected(item.item_code)"
								:disabled="Boolean(item.already_exists) || copying"
								:aria-label="item.item_name"
								@change="setItemSelected(item, $event.target.checked)"
							/>

							<div class="copy-item-content">
								<div class="copy-item-main">
									<div class="copy-item-title-row">
										<span class="copy-item-name">{{ item.item_name }}</span>
										<StatusBadge
											v-if="item.already_exists"
											tone="gray"
											:label="t('erpnextCopy.alreadyExistsBadge')"
											data-copy-already-exists
										/>
									</div>
									<span v-if="itemMeta(item)" class="copy-item-meta tabular-nums">
										{{ itemMeta(item) }}
									</span>
								</div>

								<div class="copy-item-prices">
									<span
										class="copy-price-sell tabular-nums"
										data-copy-item-selling
									>
										{{ t("erpnextCopy.sellingShort") }}:
										{{ formatRupiah(item.selling_price) }}
									</span>
									<span
										v-if="options.can_view_hpp"
										class="copy-price-hpp tabular-nums"
										data-copy-item-hpp
									>
										{{ t("erpnextCopy.hppShort") }}:
										{{ formatRupiah(item.hpp_price) }}
									</span>
								</div>
							</div>
						</label>
					</div>

					<button
						v-if="hasMore && !waitingForPriceGroup"
						type="button"
						class="btn btn-secondary load-more-btn"
						data-copy-load-more
						:disabled="loadingMore || itemsLoading || copying"
						@click="loadMore"
					>
						{{
							loadingMore
								? t("common.loading")
								: t("erpnextCopy.loadMore", {
										loaded: formatCount(items.length),
										total: formatCount(totalCount),
									})
						}}
					</button>
				</div>
			</template>
		</div>
	</FormPageSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callGetMethod, callMethod } from "@/api/client"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { formatRupiah, t } from "@/utils/i18n"

const PAGE_LIMIT = 100
const SEARCH_DEBOUNCE_MS = 250

const props = defineProps({
	outlet: { type: String, required: true },
})

const emit = defineEmits(["close", "copied"])

const options = reactive({
	available: false,
	source_mode: "unavailable",
	item_groups: [],
	selling_price_lists: [],
	hpp_price_lists: [],
	price_groups: [],
	default_hpp_price_list: "",
	can_view_hpp: false,
	enable_inventory: false,
})

const optionsLoading = ref(false)
const optionsError = ref("")
const bannerError = ref("")

const sourceType = ref("item_master")
const selectedPriceGroup = ref("")
const selectedItemGroup = ref("")
const itemType = ref("all")
const sellingPriceList = ref("")
const hppPriceList = ref("")
const destRole = ref("menu")
const trackStock = ref(true)
const searchQuery = ref("")

const items = ref([])
const totalCount = ref(0)
const hasMore = ref(false)
const itemsLoading = ref(false)
const loadingMore = ref(false)
const copying = ref(false)
const selectedCodes = ref([])

let alive = true
let optionsSeq = 0
let itemsSeq = 0
let searchTimer = null

const selectedCodeSet = computed(() => new Set(selectedCodes.value))
const availableVisibleItems = computed(() =>
	items.value.filter((item) => !item.already_exists),
)
const waitingForPriceGroup = computed(
	() => sourceType.value === "price_group" && !selectedPriceGroup.value,
)
const showSellingPriceListSelect = computed(
	() =>
		options.source_mode === "same_site" ||
		options.selling_price_lists.length > 0,
)
const hppPriceListOptions = computed(() => {
	const list = Array.isArray(options.hpp_price_lists)
		? [...options.hpp_price_lists]
		: []
	if (
		options.default_hpp_price_list &&
		!list.includes(options.default_hpp_price_list)
	) {
		list.unshift(options.default_hpp_price_list)
	}
	return list
})
const hasAnyFilterControl = computed(
	() =>
		options.item_groups.length > 0 ||
		(sourceType.value === "item_master" && options.source_mode === "same_site") ||
		showSellingPriceListSelect.value ||
		options.can_view_hpp,
)

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
}

function formatPriceGroupOption(pg) {
	const name = String(pg?.price_group_name || pg?.name || "").trim()
	const count = formatCount(pg?.item_count || 0)
	return `${name} (${count} item)`
}

function itemMeta(item) {
	return [item?.item_code, item?.item_group, item?.stock_uom]
		.map((part) => String(part || "").trim())
		.filter(Boolean)
		.join(" · ")
}

function isSelected(code) {
	return selectedCodeSet.value.has(code)
}

function clearSearchTimer() {
	if (searchTimer) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
}

function handleClose() {
	if (!copying.value) {
		emit("close")
	}
}

function resetOptionsState() {
	options.available = false
	options.source_mode = "unavailable"
	options.item_groups = []
	options.selling_price_lists = []
	options.hpp_price_lists = []
	options.price_groups = []
	options.default_hpp_price_list = ""
	options.can_view_hpp = false
	options.enable_inventory = false
}

async function loadOptions() {
	const outlet = String(props.outlet || "").trim()
	clearSearchTimer()
	optionsSeq += 1
	itemsSeq += 1
	const seq = optionsSeq

	resetOptionsState()
	optionsError.value = ""
	bannerError.value = ""
	sourceType.value = "item_master"
	selectedPriceGroup.value = ""
	selectedItemGroup.value = ""
	itemType.value = "all"
	sellingPriceList.value = ""
	hppPriceList.value = ""
	destRole.value = "menu"
	trackStock.value = true
	searchQuery.value = ""
	items.value = []
	totalCount.value = 0
	hasMore.value = false
	selectedCodes.value = []

	if (!outlet) {
		optionsLoading.value = false
		return
	}

	optionsLoading.value = true
	try {
		const res = await callGetMethod(
			"ropi_pos_2.api.catalog.get_erpnext_import_options",
			{ outlet },
		)
		if (!alive || seq !== optionsSeq) return

		options.available = Boolean(res?.available)
		options.source_mode = String(res?.source_mode || "unavailable")
		options.item_groups = Array.isArray(res?.item_groups) ? res.item_groups : []
		options.selling_price_lists = Array.isArray(res?.selling_price_lists)
			? res.selling_price_lists
			: []
		options.hpp_price_lists = Array.isArray(res?.hpp_price_lists)
			? res.hpp_price_lists
			: []
		options.price_groups = Array.isArray(res?.price_groups)
			? res.price_groups
			: []
		options.can_view_hpp = Boolean(res?.can_view_hpp)
		options.default_hpp_price_list = options.can_view_hpp
			? String(res?.default_hpp_price_list || "")
			: ""
		options.enable_inventory = Boolean(res?.enable_inventory)
		hppPriceList.value = options.default_hpp_price_list

		optionsLoading.value = false
		if (options.available) {
			await loadItems({ reset: true })
		}
	} catch (error) {
		if (!alive || seq !== optionsSeq) return
		optionsLoading.value = false
		optionsError.value = error?.message || t("common.loadFailed")
	}
}

async function loadItems({ reset = true } = {}) {
	const outlet = String(props.outlet || "").trim()
	if (!outlet || !options.available) return
	if (waitingForPriceGroup.value) {
		itemsSeq += 1
		items.value = []
		totalCount.value = 0
		hasMore.value = false
		itemsLoading.value = false
		loadingMore.value = false
		return
	}

	const seq = ++itemsSeq
	const nextOffset = reset ? 0 : items.value.length
	bannerError.value = ""
	if (reset) {
		itemsLoading.value = true
	} else {
		loadingMore.value = true
	}

	const params = {
		outlet,
		source_type: sourceType.value,
		item_type: sourceType.value === "item_master" ? itemType.value : "all",
		limit: PAGE_LIMIT,
		offset: nextOffset,
	}
	if (selectedItemGroup.value) {
		params.item_group = selectedItemGroup.value
	}
	if (sourceType.value === "price_group" && selectedPriceGroup.value) {
		params.price_group = selectedPriceGroup.value
	}
	if (sellingPriceList.value) {
		params.selling_price_list = sellingPriceList.value
	}
	if (options.can_view_hpp && hppPriceList.value) {
		params.hpp_price_list = hppPriceList.value
	}
	const cleanSearch = searchQuery.value.trim()
	if (cleanSearch) {
		params.search = cleanSearch
	}

	try {
		const res = await callGetMethod(
			"ropi_pos_2.api.catalog.list_erpnext_import_items",
			params,
		)
		if (!alive || seq !== itemsSeq) return

		if (res?.available === false) {
			options.available = false
			items.value = []
			totalCount.value = 0
			hasMore.value = false
			return
		}

		const incoming = Array.isArray(res?.items) ? res.items : []
		if (reset) {
			items.value = incoming
		} else {
			const seen = new Set(items.value.map((row) => row.item_code))
			const merged = [...items.value]
			for (const row of incoming) {
				if (row?.item_code && !seen.has(row.item_code)) {
					seen.add(row.item_code)
					merged.push(row)
				}
			}
			items.value = merged
		}
		totalCount.value = Math.max(items.value.length, Number(res?.total_count) || 0)
		hasMore.value = Boolean(res?.has_more)
		if (res?.error) {
			bannerError.value = String(res.error)
		}
	} catch (error) {
		if (!alive || seq !== itemsSeq) return
		if (reset) {
			items.value = []
			totalCount.value = 0
			hasMore.value = false
		}
		bannerError.value = error?.message || t("common.loadFailed")
	} finally {
		if (alive && seq === itemsSeq) {
			itemsLoading.value = false
			loadingMore.value = false
		}
	}
}

function selectSourceType(nextSource) {
	if (sourceType.value === nextSource || copying.value) return
	clearSearchTimer()
	sourceType.value = nextSource
	selectedCodes.value = []
	bannerError.value = ""
	if (nextSource === "price_group") {
		sellingPriceList.value = ""
		if (!selectedPriceGroup.value) {
			itemsSeq += 1
			items.value = []
			totalCount.value = 0
			hasMore.value = false
			itemsLoading.value = false
			loadingMore.value = false
			return
		}
	}
	loadItems({ reset: true })
}

function onPriceGroupChange() {
	clearSearchTimer()
	selectedCodes.value = []
	bannerError.value = ""
	if (!selectedPriceGroup.value) {
		itemsSeq += 1
		items.value = []
		totalCount.value = 0
		hasMore.value = false
		itemsLoading.value = false
		loadingMore.value = false
		return
	}
	loadItems({ reset: true })
}

function onFilterChange() {
	clearSearchTimer()
	if (waitingForPriceGroup.value) return
	loadItems({ reset: true })
}

function scheduleSearch() {
	clearSearchTimer()
	if (waitingForPriceGroup.value) return
	searchTimer = setTimeout(() => {
		loadItems({ reset: true })
	}, SEARCH_DEBOUNCE_MS)
}

function clearSearch() {
	clearSearchTimer()
	searchQuery.value = ""
	if (!waitingForPriceGroup.value) {
		loadItems({ reset: true })
	}
}

function setItemSelected(item, checked) {
	if (!item?.item_code || item.already_exists || copying.value) return
	const code = item.item_code
	if (checked) {
		if (!selectedCodeSet.value.has(code)) {
			selectedCodes.value = [...selectedCodes.value, code]
		}
	} else if (selectedCodeSet.value.has(code)) {
		selectedCodes.value = selectedCodes.value.filter((entry) => entry !== code)
	}
}

function selectAllVisible() {
	if (copying.value) return
	const next = new Set(selectedCodes.value)
	for (const item of availableVisibleItems.value) {
		if (item?.item_code) {
			next.add(item.item_code)
		}
	}
	selectedCodes.value = Array.from(next)
}

function clearSelection() {
	if (copying.value) return
	selectedCodes.value = []
}

function loadMore() {
	if (loadingMore.value || itemsLoading.value || copying.value || !hasMore.value) {
		return
	}
	loadItems({ reset: false })
}

async function submitCopy() {
	if (copying.value || !options.available) return
	if (selectedCodes.value.length === 0) {
		bannerError.value = t("erpnextCopy.pickAtLeastOne")
		return
	}

	const reqOutlet = String(props.outlet || "").trim()
	if (!reqOutlet) return

	bannerError.value = ""
	copying.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.catalog.copy_erpnext_items", {
			outlet: reqOutlet,
			item_codes: [...selectedCodes.value],
			options: {
				source_type: sourceType.value,
				price_group:
					sourceType.value === "price_group" ? selectedPriceGroup.value : "",
				selling_price_list: sellingPriceList.value || "",
				hpp_price_list: options.can_view_hpp ? hppPriceList.value || "" : "",
				show_in_pos: options.enable_inventory
					? destRole.value === "menu"
						? 1
						: 0
					: 1,
				track_stock: trackStock.value ? 1 : 0,
			},
		})
		if (!alive || props.outlet !== reqOutlet) return
		copying.value = false
		emit("copied", result)
	} catch (error) {
		if (!alive || props.outlet !== reqOutlet) return
		copying.value = false
		bannerError.value = error?.message || t("common.saveFailed")
	}
}

watch(
	() => props.outlet,
	() => {
		loadOptions()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	alive = false
	clearSearchTimer()
})
</script>

<style scoped>
.copy-sheet-body {
	display: flex;
	flex-direction: column;
	gap: 16px;
	min-width: 0;
}
.loading-box {
	padding: 32px 16px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.retry-row {
	display: flex;
	justify-content: center;
}
.action-btn {
	min-height: 40px;
}
.copy-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.field-control {
	min-height: 42px;
	width: 100%;
	min-width: 0;
}
.segmented-control {
	display: inline-flex;
	align-items: stretch;
	gap: 4px;
	padding: 4px;
	border-radius: 12px;
	background: #f1f5f9;
	border: 1px solid var(--v2-border, #e2e8f0);
	width: 100%;
	max-width: 100%;
}
.segment-btn {
	flex: 1 1 0;
	min-width: 0;
	min-height: 38px;
	padding: 6px 12px;
	border: none;
	border-radius: 9px;
	background: transparent;
	color: #475569;
	font-size: 13px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	text-align: center;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		transform 100ms ease-out;
}
.segment-btn .ms {
	font-size: 18px;
	flex-shrink: 0;
}
.segment-btn:active:not(:disabled) {
	transform: scale(0.98);
}
.segment-btn.active {
	background: var(--primary, #0070cc);
	color: #ffffff;
}
.segment-btn:disabled {
	opacity: 0.6;
	cursor: not-allowed;
}
.filters-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.dest-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-top: 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.track-stock-check {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
	align-self: flex-start;
	user-select: none;
	-webkit-user-select: none;
}
.track-stock-check input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
	flex-shrink: 0;
}
.list-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-top: 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	min-width: 0;
}
.search-row {
	display: flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
}
.search-wrap {
	position: relative;
	flex: 1 1 auto;
	min-width: 0;
	display: flex;
	align-items: center;
}
.search-ico {
	position: absolute;
	left: 12px;
	font-size: 19px;
	color: #475569;
	pointer-events: none;
}
.search-input {
	width: 100%;
	min-height: 42px;
	padding-left: 38px;
	padding-right: 36px;
}
.search-clear {
	position: absolute;
	right: 6px;
	width: 32px;
	height: 32px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: #475569;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.search-clear .ms {
	font-size: 18px;
}
.refresh-btn {
	min-height: 42px;
	min-width: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.selection-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px 12px;
	flex-wrap: wrap;
}
.selection-actions {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.selection-btn {
	min-height: 36px;
	display: inline-flex;
	align-items: center;
	gap: 5px;
}
.selection-btn .ms {
	font-size: 16px;
}
.selected-counter {
	font-size: 13px;
	font-weight: 600;
	color: #475569;
}
.copy-item-list {
	display: flex;
	flex-direction: column;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	overflow: hidden;
	background: var(--v2-surface, #ffffff);
}
.copy-item-row {
	display: flex;
	align-items: center;
	gap: 12px;
	min-height: 56px;
	padding: 10px 14px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
	transition: background-color 120ms ease-out;
}
.copy-item-row:last-child {
	border-bottom: none;
}
.copy-item-row.is-selected {
	background: #eff6ff;
}
.copy-item-row.is-existing {
	background: #f8fafc;
	opacity: 0.72;
	cursor: not-allowed;
}
.copy-item-checkbox {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
	flex-shrink: 0;
	cursor: inherit;
}
.copy-item-content {
	flex: 1 1 auto;
	min-width: 0;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px 12px;
	flex-wrap: wrap;
}
.copy-item-main {
	flex: 1 1 220px;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.copy-item-title-row {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	min-width: 0;
}
.copy-item-name {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.copy-item-meta {
	font-size: 12px;
	color: #475569;
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.copy-item-prices {
	flex: 0 0 auto;
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
	text-align: right;
	margin-left: auto;
}
.copy-price-sell {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--primary, #0070cc);
	white-space: nowrap;
}
.copy-price-hpp {
	font-size: 12px;
	font-weight: 500;
	color: #475569;
	white-space: nowrap;
}
.load-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}

@media (hover: hover) and (pointer: fine) {
	.segment-btn:hover:not(.active):not(:disabled) {
		background: #e2e8f0;
		color: var(--v2-ink, #0f172a);
	}
	.copy-item-row:not(.is-existing):not(.is-selected):hover {
		background: #f8fafc;
	}
}

@media (pointer: coarse) {
	.field-control,
	.search-input {
		font-size: 16px;
	}
}

@media (max-width: 640px) {
	.filters-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.field-control,
	.search-input,
	.refresh-btn,
	.segment-btn,
	.track-stock-check,
	.selection-btn {
		min-height: 44px;
	}
	.refresh-btn {
		min-width: 44px;
	}
	.copy-item-row {
		padding: 12px;
		gap: 10px;
	}
}

@media (max-width: 480px) {
	.segment-btn {
		padding: 6px 8px;
		font-size: 12.5px;
		gap: 4px;
	}
	.segment-btn .ms {
		font-size: 16px;
	}
	.copy-item-prices {
		align-items: flex-start;
		text-align: left;
		margin-left: 0;
		width: 100%;
	}
}
</style>
