<template>
	<section class="catalog-page">
		<PageHeader title="products.title">
			<template #actions>
				<button
					v-if="canCopyErpnextItems"
					type="button"
					class="btn btn-secondary action-btn"
					data-open-erpnext-copy
					:disabled="!activeOutlet"
					@click="openCopyErpnext"
				>
					<span class="ms" aria-hidden="true">download</span>
					<span>{{ t("products.copyErpnextBtn") }}</span>
				</button>
				<button
					v-if="canManageCatalog"
					type="button"
					class="btn btn-primary action-btn"
					data-add-product
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("products.add") }}</span>
				</button>
			</template>
		</PageHeader>

		<ProductStockTabs active="products" />

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div
				v-if="isInventoryEnabled && canManageCatalog"
				class="page-tabs"
				role="tablist"
				:aria-label="t('products.tabsLabel')"
			>
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ active: showInPosFilter === '' }"
					:aria-selected="showInPosFilter === ''"
					data-product-tab="all"
					@click="selectProductTab('')"
				>
					{{ t("products.tabAll") }}
				</button>
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ active: showInPosFilter === '1' }"
					:aria-selected="showInPosFilter === '1'"
					data-product-tab="menu"
					@click="selectProductTab('1')"
				>
					{{ t("products.tabMenu") }}
				</button>
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ active: showInPosFilter === '0' }"
					:aria-selected="showInPosFilter === '0'"
					data-product-tab="raw"
					@click="selectProductTab('0')"
				>
					{{ t("products.tabRaw") }}
				</button>
			</div>

			<div class="list-toolbar">
				<div class="search-wrap">
					<span class="ms search-ico" aria-hidden="true">search</span>
					<input
						v-model="searchQuery"
						type="search"
						enterkeyhint="search"
						class="form-input search-input"
						data-products-search
						:aria-label="t('products.searchPlaceholder')"
						:placeholder="t('products.searchPlaceholder')"
						@input="scheduleSearch"
					/>
					<button
						v-if="searchQuery"
						type="button"
						class="search-clear"
						:aria-label="t('products.clearSearch')"
						@click="clearSearch"
					>
						<span class="ms" aria-hidden="true">close</span>
					</button>
				</div>

				<div class="toolbar-controls">
					<select
						v-model="selectedCategory"
						class="form-input form-select category-select"
						data-filter-category
						:aria-label="t('products.filterCategory')"
						@change="loadProducts"
					>
						<option value="">{{ t("products.allCategories") }}</option>
						<option
							v-for="cat in filterCategoryOptions"
							:key="cat.name"
							:value="cat.name"
						>
							{{ formatOptionLabel(cat.category_name, cat.is_active) }}
						</option>
					</select>

					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadProducts"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</div>
			</div>

			<div class="list-meta-bar">
				<p class="count-caption tabular-nums" data-product-count>
					{{ t("products.count", { count: formatCount(visibleProducts.length) }) }}
				</p>
				<label v-if="canManageCatalog" class="inactive-toggle">
					<input
						v-model="includeInactive"
						type="checkbox"
						data-filter-inactive
						@change="loadProducts"
					/>
					<span>{{ t("common.showInactive") }}</span>
				</label>
			</div>

			<div v-if="loading" class="panel-card loading-box">
				{{ t("common.loading") }}
			</div>

			<div v-else-if="!visibleProducts.length" class="panel-card">
				<EmptyState
					icon="inventory_2"
					:title="t('products.emptyTitle')"
					:message="
						canManageCatalog
							? t('products.emptyBody')
							: t('products.readOnlyEmptyBody')
					"
				/>
			</div>

			<div v-else class="product-list">
				<article
					v-for="row in renderedProducts"
					:key="row.name"
					class="product-card"
					:class="{
						'is-editable': canManageCatalog,
						'is-inactive': !Number(row.is_active ?? 1),
					}"
					:data-product-row="row.name"
					@click="canManageCatalog && openEditDialog(row)"
				>
					<div class="product-thumb" aria-hidden="true">
						<img
							v-if="row.image && !failedImages[row.name]"
							:src="row.image"
							:alt="row.product_name"
							width="48"
							height="48"
							loading="lazy"
							class="product-thumb-img"
							@error="markImageFailed(row.name)"
						/>
						<span v-else class="ms product-thumb-ico">inventory_2</span>
					</div>

					<div class="product-body">
						<div class="product-title-row">
							<strong class="product-name">{{ row.product_name }}</strong>
							<span
								v-if="categoryInfo(row)"
								class="category-chip"
								data-product-category-chip
							>
								<span
									v-if="categoryInfo(row).color"
									class="category-dot"
									:style="{ backgroundColor: categoryInfo(row).color }"
									aria-hidden="true"
								/>
								<span>{{ categoryInfo(row).name }}</span>
							</span>
							<span
								v-if="!Number(row.is_active ?? 1)"
								class="tag-pill is-muted"
							>
								{{ t("common.inactive") }}
							</span>
							<span
								v-if="isInventoryEnabled && isHqBridgeActive && row.hq_item_code"
								class="tag-pill is-hq"
								data-product-hq-badge
								:title="t('products.hqLinkedStatus', { code: row.hq_item_code })"
							>
								{{ t("products.hqBadge") }}
							</span>
							<span
								v-if="isInventoryEnabled && Number(row.show_in_pos ?? 1) === 0"
								class="tag-pill is-muted"
								data-product-non-pos
							>
								{{ t("products.nonPosTag") }}
							</span>
							<span
								v-if="isInventoryEnabled && Number(row.has_components) === 1"
								class="tag-pill is-comp"
								data-product-components-badge
							>
								{{
									t("products.componentCountBadge", {
										count: (row.components || []).length,
									})
								}}
							</span>
						</div>

						<p v-if="row.sku" class="product-sku tabular-nums">
							{{ t("products.skuPrefix") }}: {{ row.sku }}
						</p>
						<p v-if="row.description" class="product-desc">
							{{ row.description }}
						</p>

						<div class="product-metrics">
							<div class="price-group">
								<span
									v-if="hasActivePrice(row)"
									class="product-price tabular-nums"
								>
									{{ formatRupiah(row.active_price) }}
								</span>
								<span v-else class="product-price is-empty">-</span>
								<span
									v-if="hasActivePrice(row) && row.price_source === 'price_list'"
									class="price-override-pill"
									data-product-price-override
								>
									{{
										row.price_list_label
											? t("products.priceSourceLocal", { name: row.price_list_label })
											: t("products.priceOverrideBadge")
									}}
								</span>
								<span
									v-else-if="
										hasActivePrice(row) &&
										row.price_source === 'global_price_list' &&
										row.price_list_label
									"
									class="price-source-global"
									data-product-price-global
								>
									{{ t("products.priceSourceGlobal", { name: row.price_list_label }) }}
								</span>
							</div>

							<template v-if="canViewHpp">
								<span
									class="hpp-metric tabular-nums"
									data-product-hpp-cell
								>
									{{ t("products.hppShort") }}: {{ formatRupiah(effectiveRowHpp(row)) }}
								</span>
								<span
									v-if="hasActivePrice(row)"
									class="margin-metric tabular-nums"
									:class="marginToneClass(row.active_price, effectiveRowHpp(row))"
									data-product-margin-cell
								>
									{{ formatRupiah(computeMargin(row.active_price, effectiveRowHpp(row)).rp) }}
									({{ formatMarginPercent(row.active_price, effectiveRowHpp(row)) }})
								</span>
							</template>

							<span
								v-if="isAutoComponentProduct(row)"
								class="stock-pill tabular-nums"
								:class="autoComponentToneClass(row)"
								data-stock-auto-component
							>
								{{ autoComponentStockLabel(row) }}
							</span>
							<span
								v-else-if="Number(row.track_stock)"
								class="stock-pill tabular-nums"
								:class="stockToneClass(row.current_stock)"
								data-stock-tracked
							>
								{{
									t("products.stockQtyLabel", {
										qty: `${formatQuantity(row.current_stock)}${stockUnitSuffix(row)}`,
									})
								}}
							</span>
							<span
								v-else
								class="stock-pill is-untracked"
								data-stock-untracked
							>
								{{ t("products.stockUntracked") }}
							</span>
						</div>
					</div>

					<div v-if="canManageCatalog" class="product-actions" @click.stop>
						<button
							type="button"
							class="icon-action-btn"
							:data-edit-product="row.name"
							:aria-label="t('products.editAria', { name: row.product_name })"
							@click="openEditDialog(row)"
						>
							<span class="ms" aria-hidden="true">edit</span>
						</button>
						<button
							type="button"
							class="icon-action-btn is-danger"
							:data-delete-product="row.name"
							:aria-label="t('products.deleteAria', { name: row.product_name })"
							@click="requestDelete(row)"
						>
							<span class="ms" aria-hidden="true">delete</span>
						</button>
					</div>
				</article>

				<button
					v-if="remainingCount > 0"
					type="button"
					class="btn btn-secondary show-more-btn"
					data-products-show-more
					@click="renderLimit += PAGE_BATCH"
				>
					{{ t("products.showMore", { count: formatCount(remainingCount) }) }}
				</button>
			</div>
		</template>

		<ProductFormSheet
			v-if="dialogOpen && canManageCatalog"
			:active-outlet="activeOutlet"
			:form="form"
			:categories="categories"
			:units="units"
			:is-inventory-enabled="isInventoryEnabled"
			:is-hq-bridge-active="isHqBridgeActive"
			:stock-mode="stockMode"
			:form-current-stock="formCurrentStock"
			:stock-unit-label="formStockUnitLabel"
			:saving="saving"
			:deleting="deleting"
			:image-uploading="imageUploading"
			:form-error="formError"
			:advanced-open="advancedOpen"
			:show-hq-picker="showHqPicker"
			:selected-hq-catalog-code="selectedHqCatalogCode"
			:hq-catalog-options="hqCatalogOptions"
			:hq-catalog-loading="hqCatalogLoading"
			:hq-catalog-error="hqCatalogError"
			:show-purchase-conversion="showPurchaseConversion"
			:conversion-preview-text="conversionPreviewText"
			:form-component-est-hpp="formComponentEstHpp"
			:ingredient-options="ingredientOptions"
			:ingredient-unit-label="ingredientUnitLabel"
			@close="closeDialog"
			@submit="submitForm"
			@request-delete="requestDelete({ name: form.name, product_name: form.product_name })"
			@clear-error="formError = ''"
			@update:image-uploading="imageUploading = $event"
			@update:advanced-open="advancedOpen = $event"
			@update:selected-hq-catalog-code="selectedHqCatalogCode = $event"
			@update:show-purchase-conversion="showPurchaseConversion = $event"
			@toggle-hq-picker="toggleHqPicker"
			@select-hq-item="handleSelectHqCatalogItem"
			@set-item-role="setItemRole"
			@set-stock-mode="setStockMode"
			@add-component="addComponentRow"
			@remove-component="removeComponentRow"
			@unit-created="handleUnitCreated"
			@category-created="handleCategoryCreated"
		/>

		<ErpnextItemCopySheet
			v-if="copyErpnextOpen && activeOutlet"
			:outlet="activeOutlet"
			@close="copyErpnextOpen = false"
			@copied="handleErpnextCopied"
		/>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('products.deleteTitle')"
			:message="t('products.deleteMessage', { name: pendingDelete.product_name })"
			:confirm-label="t('common.delete')"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="cancelDelete"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ErpnextItemCopySheet from "@/components/catalog/ErpnextItemCopySheet.vue"
import ProductFormSheet from "@/components/catalog/ProductFormSheet.vue"
import ProductStockTabs from "@/components/catalog/ProductStockTabs.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"

const PAGE_BATCH = 60

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const isInventoryEnabled = computed(() => auth.isInventoryEnabled)
const canManageCatalog = computed(() => auth.hasCapability("can_manage_catalog"))
const canCopyErpnextItems = computed(
	() =>
		auth.hasCapability("can_manage_catalog") &&
		auth.hasCapability("can_copy_erpnext_items"),
)
const canManageInventory = computed(() => auth.hasCapability("can_manage_inventory"))
const canViewHpp = computed(() => auth.hasCapability("can_view_hpp"))
const canFetchTaxonomies = computed(
	() => canManageCatalog.value || canManageInventory.value,
)
const isHqBridgeActive = computed(() => {
	const mode = String(auth.activeOutlet?.hq_bridge_mode || "Off").trim()
	return mode === "Same-Site" || mode === "Remote REST API"
})

const products = ref([])
const ingredientPool = ref([])
const categories = ref([])
const derivedCategories = ref([])
const units = ref([])
const hqCatalogItems = ref([])
const hqCatalogLoading = ref(false)
const hqCatalogError = ref("")
const selectedHqCatalogCode = ref("")
const showHqPicker = ref(false)
const stockMode = ref("own")
const showPurchaseConversion = ref(false)
const advancedOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const imageUploading = ref(false)
const deleting = ref(false)
const searchQuery = ref("")
const selectedCategory = ref("")
const includeInactive = ref(false)
const showInPosFilter = ref("")
const dialogOpen = ref(false)
const copyErpnextOpen = ref(false)
const pendingDelete = ref(null)
const formError = ref("")
const formCurrentStock = ref(0)
const initialManualStock = ref(0)
const renderLimit = ref(PAGE_BATCH)
const failedImages = reactive({})
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let hqCatalogSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let searchTimer = null
let compRowKey = 1

const visibleProducts = computed(() => {
	if (!isInventoryEnabled.value || !canFetchTaxonomies.value) {
		return products.value.filter((row) => Number(row.show_in_pos ?? 1) !== 0)
	}
	return products.value
})
const renderedProducts = computed(() =>
	visibleProducts.value.slice(0, renderLimit.value),
)
const remainingCount = computed(() =>
	Math.max(0, visibleProducts.value.length - renderedProducts.value.length),
)
const categoriesById = computed(() =>
	Object.fromEntries(categories.value.map((row) => [row.name, row])),
)
const filterCategoryOptions = computed(() =>
	categories.value.length ? categories.value : derivedCategories.value,
)
const unitsById = computed(() =>
	Object.fromEntries(units.value.map((row) => [row.name, row])),
)
const productsById = computed(() => {
	const map = {}
	for (const row of products.value) map[row.name] = row
	for (const row of ingredientPool.value) map[row.name] = row
	return map
})
const hqCatalogOptions = computed(() =>
	hqCatalogItems.value.map((item) => ({
		value: item.hq_item_code,
		label: String(item?.item_name || item?.hq_item_code || "").trim(),
		searchText: [item.hq_item_code, item.item_name, item.stock_uom, item.item_group]
			.filter(Boolean)
			.join(" "),
	})),
)
const formStockUnitLabel = computed(() => {
	if (form.unit) return unitLabel(form.unit)
	if (form.hq_unit_name) return form.hq_unit_name
	return "unit"
})
const conversionPreviewText = computed(() => {
	const pUom = String(form.purchase_uom || "").trim()
	const factor = toFiniteNumber(form.purchase_conversion_factor, 1)
	if (!pUom || factor <= 0) return ""
	return t("products.conversionPreview", {
		purchaseUom: pUom,
		factor: formatQuantity(factor),
		stockUnit: formStockUnitLabel.value,
	})
})
const formComponentEstHpp = computed(() =>
	form.components.reduce((sum, row) => {
		const prod = productsById.value[row.ingredient]
		const qty = toFiniteNumber(row.qty, 0)
		if (!prod || qty <= 0) return sum
		return sum + qty * toFiniteNumber(prod.hpp, 0)
	}, 0),
)

function emptyForm() {
	return {
		name: "",
		product_name: "",
		sku: "",
		barcode: "",
		category: "",
		unit: "",
		hq_unit_name: "",
		purchase_uom: "",
		purchase_conversion_factor: 1,
		price: 0,
		hpp: 0,
		manual_stock: 0,
		track_stock: false,
		show_in_pos: true,
		hq_item_code: "",
		component_mode: "Auto",
		components: [],
		image: "",
		description: "",
		is_active: true,
	}
}

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
}

function formatOptionLabel(label, isActive) {
	return Number(isActive ?? 1) ? label : `${label} ${t("common.inactiveSuffix")}`
}

function categoryInfo(row) {
	if (!row?.category) return null
	const cat = categoriesById.value[row.category]
	const name = row.category_name || cat?.category_name
	if (!name) return null
	return {
		name,
		color: String(row.category_color || cat?.color || "").trim(),
	}
}

function unitLabel(id) {
	if (!id) return ""
	return unitsById.value[id]?.unit_name || id
}

function stockUnitSuffix(row) {
	const label = row.unit_name || unitLabel(row.unit)
	return label ? ` ${label}` : ""
}

function isAutoComponentProduct(row) {
	return (
		isInventoryEnabled.value &&
		Number(row?.has_components) === 1 &&
		row?.component_mode !== "Batch"
	)
}

function autoComponentToneClass(row) {
	if (
		row?.available_from_components === null ||
		row?.available_from_components === undefined ||
		!Number.isFinite(Number(row.available_from_components))
	) {
		return "is-untracked"
	}
	return stockToneClass(row.available_from_components)
}

function autoComponentStockLabel(row) {
	if (
		row?.available_from_components === null ||
		row?.available_from_components === undefined ||
		!Number.isFinite(Number(row.available_from_components))
	) {
		return t("products.stockFollowIngredientsOnly")
	}
	return t("products.stockFollowIngredients", {
		qty: `${formatQuantity(row.available_from_components)}${stockUnitSuffix(row)}`,
	})
}

function stockToneClass(qty) {
	const n = toFiniteNumber(qty, 0)
	if (n <= 0) return "is-out"
	if (n <= 5) return "is-low"
	return "is-ok"
}

function markImageFailed(productId) {
	failedImages[productId] = true
}

function effectiveRowHpp(row) {
	if (
		isInventoryEnabled.value &&
		Number(row?.has_components) === 1 &&
		row?.component_mode !== "Batch"
	) {
		return toFiniteNumber(row.estimated_component_hpp, row.hpp)
	}
	return toFiniteNumber(row?.hpp, 0)
}

function hasActivePrice(row) {
	return (
		row?.active_price !== null &&
		row?.active_price !== undefined &&
		Number.isFinite(Number(row.active_price))
	)
}

function computeMargin(priceRaw, hppRaw) {
	const price = toFiniteNumber(priceRaw, 0)
	const hpp = toFiniteNumber(hppRaw, 0)
	const rp = price - hpp
	const pct = price > 0 ? (rp / price) * 100 : null
	return { rp, pct }
}

function formatMarginPercent(priceRaw, hppRaw) {
	const { pct } = computeMargin(priceRaw, hppRaw)
	return pct === null ? "-" : `${pct.toFixed(1).replace(".", ",")}%`
}

function marginToneClass(priceRaw, hppRaw) {
	const { rp, pct } = computeMargin(priceRaw, hppRaw)
	if (rp < 0) return "is-negative"
	if (pct !== null && pct > 0) return "is-positive"
	return ""
}

function parseStrictNonNegative(value, { allowEmpty = false, defaultValue = 0 } = {}) {
	if (value === "" || value === null || value === undefined) {
		return allowEmpty ? defaultValue : null
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) && numeric >= 0 ? numeric : null
}

function deriveCategoriesFromProducts(rows) {
	const seen = new Map()
	for (const row of rows) {
		if (row.category && row.category_name && !seen.has(row.category)) {
			seen.set(row.category, {
				name: row.category,
				category_name: row.category_name,
				color: row.category_color || "",
				is_active: 1,
			})
		}
	}
	return Array.from(seen.values()).sort((a, b) =>
		a.category_name.localeCompare(b.category_name, "id"),
	)
}

function ingredientOptions(currentRow) {
	const usedOther = new Set(
		form.components
			.filter((r) => r !== currentRow && r.ingredient)
			.map((r) => r.ingredient),
	)
	const source = ingredientPool.value.length ? ingredientPool.value : products.value
	return source
		.filter((p) => {
			if (!Number(p.is_active ?? 1)) return false
			if (form.name && p.name === form.name) return false
			if (Number(p.has_components) === 1 && p.name !== currentRow.ingredient) return false
			if (usedOther.has(p.name)) return false
			return true
		})
		.map((p) => {
			const unit = p.unit_name || unitLabel(p.unit)
			return {
				value: p.name,
				label: unit ? `${p.product_name} (${unit})` : p.product_name,
			}
		})
}

function ingredientUnitLabel(productId) {
	const prod = productsById.value[productId]
	if (!prod) return ""
	return prod.unit_name || (prod.unit ? unitLabel(prod.unit) : "")
}

function addComponentRow() {
	form.components.push({ key: compRowKey++, ingredient: "", qty: 1 })
}

function removeComponentRow(idx) {
	form.components.splice(idx, 1)
}

function setItemRole(role) {
	const isMenu = role === "menu"
	form.show_in_pos = isMenu
	if (!isMenu) {
		advancedOpen.value = true
		stockMode.value = "own"
		if (!form.name) form.track_stock = true
	}
}

function setStockMode(mode) {
	stockMode.value = mode
	if (mode === "auto" || mode === "batch") {
		advancedOpen.value = true
		form.track_stock = true
		form.component_mode = mode === "batch" ? "Batch" : "Auto"
		if (!form.components.length) addComponentRow()
	}
}

function toggleHqPicker() {
	showHqPicker.value = !showHqPicker.value
	if (showHqPicker.value) advancedOpen.value = true
	if (showHqPicker.value && !hqCatalogItems.value.length && !hqCatalogLoading.value) {
		loadHqCatalog()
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
	if (searchTimer) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
}

function scheduleSearch() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		loadProducts()
	}, 250)
}

function clearSearch() {
	clearSearchTimer()
	searchQuery.value = ""
	loadProducts()
}

function selectProductTab(val) {
	if (showInPosFilter.value === val) return
	clearSearchTimer()
	showInPosFilter.value = val
	loadProducts()
}

function buildProductQueryParams(outlet) {
	const params = {
		outlet,
		search: searchQuery.value.trim() || null,
		category: selectedCategory.value || null,
		include_inactive: canManageCatalog.value && includeInactive.value ? 1 : 0,
	}
	if (!canFetchTaxonomies.value) {
		params.show_in_pos = 1
	} else if (showInPosFilter.value !== "") {
		params.show_in_pos = Number(showInPosFilter.value)
	}
	return params
}

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		products.value = []
		categories.value = []
		derivedCategories.value = []
		units.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	renderLimit.value = PAGE_BATCH
	try {
		if (canFetchTaxonomies.value) {
			const [catRows, unitRows, productRows] = await Promise.all([
				callMethod("ropi_pos_2.api.catalog.list_categories", {
					outlet,
					include_inactive: 1,
				}),
				callMethod("ropi_pos_2.api.catalog.list_units", {
					outlet,
					include_inactive: 1,
				}),
				callMethod(
					"ropi_pos_2.api.catalog.list_products",
					buildProductQueryParams(outlet),
				),
			])
			if (seq !== loadSeq) return
			categories.value = Array.isArray(catRows) ? catRows : []
			units.value = Array.isArray(unitRows) ? unitRows : []
			const list = Array.isArray(productRows) ? productRows : []
			products.value = list
			ingredientPool.value = list
		} else {
			const productRows = await callMethod(
				"ropi_pos_2.api.catalog.list_products",
				buildProductQueryParams(outlet),
			)
			if (seq !== loadSeq) return
			const list = Array.isArray(productRows) ? productRows : []
			categories.value = []
			units.value = []
			products.value = list
			derivedCategories.value = deriveCategoriesFromProducts(list)
		}
	} catch (error) {
		if (seq !== loadSeq) return
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function loadProducts() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		products.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	renderLimit.value = PAGE_BATCH
	try {
		const rows = await callMethod(
			"ropi_pos_2.api.catalog.list_products",
			buildProductQueryParams(outlet),
		)
		if (seq !== loadSeq) return
		const list = Array.isArray(rows) ? rows : []
		products.value = list
		if (
			canFetchTaxonomies.value &&
			showInPosFilter.value === "" &&
			!searchQuery.value.trim() &&
			!selectedCategory.value &&
			!includeInactive.value
		) {
			ingredientPool.value = list
		} else if (
			!canFetchTaxonomies.value &&
			!searchQuery.value.trim() &&
			!selectedCategory.value
		) {
			derivedCategories.value = deriveCategoriesFromProducts(list)
		}
	} catch (error) {
		if (seq !== loadSeq) return
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function loadHqCatalog() {
	const outlet = activeOutlet.value
	if (!outlet || !isHqBridgeActive.value) {
		hqCatalogItems.value = []
		hqCatalogError.value = ""
		hqCatalogLoading.value = false
		return
	}
	const seq = ++hqCatalogSeq
	hqCatalogLoading.value = true
	hqCatalogError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.list_hq_catalog_items", {
			outlet,
			limit: 500,
		})
		if (seq !== hqCatalogSeq) return
		hqCatalogItems.value = Array.isArray(res?.items) ? res.items : []
		hqCatalogError.value = res?.error || ""
	} catch (error) {
		if (seq !== hqCatalogSeq) return
		hqCatalogItems.value = []
		hqCatalogError.value = error?.message || t("common.loadFailed")
	} finally {
		if (seq === hqCatalogSeq) hqCatalogLoading.value = false
	}
}

function handleSelectHqCatalogItem() {
	const code = selectedHqCatalogCode.value
	if (!code) return
	const selected = hqCatalogItems.value.find((item) => item.hq_item_code === code)
	if (!selected) return
	if (selected.local_product?.name) {
		const existing = products.value.find((row) => row.name === selected.local_product.name)
		if (existing) {
			selectedHqCatalogCode.value = ""
			openEditDialog(existing)
			return
		}
	}
	form.product_name = selected.item_name || selected.hq_item_code
	form.hq_item_code = selected.hq_item_code
	const baseUom = String(selected.base_stock_uom || selected.stock_uom || "").trim()
	const purchaseUom = String(selected.stock_uom || baseUom).trim()
	const hasDistinctPurchase = Boolean(
		purchaseUom && baseUom && purchaseUom.toLowerCase() !== baseUom.toLowerCase(),
	)
	const cf =
		hasDistinctPurchase && toFiniteNumber(selected.conversion_factor, 1) > 0
			? toFiniteNumber(selected.conversion_factor, 1)
			: 1
	const rawRate = toFiniteNumber(selected.hq_rate, 0)
	form.hpp = cf > 1 ? Math.round((rawRate / cf) * 100) / 100 : rawRate
	form.purchase_uom = hasDistinctPurchase ? purchaseUom : ""
	form.purchase_conversion_factor = cf
	showPurchaseConversion.value = hasDistinctPurchase
	form.track_stock = true
	const uomKey = baseUom.toLowerCase()
	const matchedUnit = uomKey
		? units.value.find((u) => String(u.unit_name || "").trim().toLowerCase() === uomKey)
		: null
	if (matchedUnit) {
		form.unit = matchedUnit.name
		form.hq_unit_name = ""
	} else {
		form.unit = ""
		form.hq_unit_name = baseUom
	}
}

function openCreateDialog() {
	if (!canManageCatalog.value) return
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	formCurrentStock.value = 0
	initialManualStock.value = 0
	selectedHqCatalogCode.value = ""
	showHqPicker.value = false
	stockMode.value = "own"
	showPurchaseConversion.value = false
	const isRawTab = isInventoryEnabled.value && showInPosFilter.value === "0"
	advancedOpen.value = isRawTab
	Object.assign(form, {
		...emptyForm(),
		show_in_pos: !isRawTab,
		track_stock: isRawTab || !isInventoryEnabled.value,
		manual_stock: 0,
	})
	dialogOpen.value = true
}

function openEditDialog(row) {
	if (!canManageCatalog.value) return
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	selectedHqCatalogCode.value = ""
	showHqPicker.value = false
	const curStock = toFiniteNumber(row.current_stock, 0)
	formCurrentStock.value = curStock
	initialManualStock.value = curStock
	const existingComponents = (row.components || []).map((c) => ({
		key: compRowKey++,
		ingredient: c.ingredient || "",
		qty: toFiniteNumber(c.qty, 1),
	}))
	const isMenu = Boolean(Number(row.show_in_pos ?? 1))
	const compMode = String(row.component_mode || "Auto").trim() === "Batch" ? "Batch" : "Auto"
	if (isInventoryEnabled.value && isMenu && existingComponents.length) {
		stockMode.value = compMode === "Batch" ? "batch" : "auto"
	} else {
		stockMode.value = "own"
	}
	showPurchaseConversion.value = Boolean(String(row.purchase_uom || "").trim())
	advancedOpen.value = Boolean(
		isInventoryEnabled.value &&
			(!isMenu ||
				stockMode.value !== "own" ||
				showPurchaseConversion.value ||
				String(row.hq_item_code || "").trim()),
	)
	Object.assign(form, {
		name: row.name,
		product_name: row.product_name || "",
		sku: row.sku || "",
		barcode: row.barcode || "",
		category: row.category || "",
		unit: row.unit || "",
		hq_unit_name: "",
		purchase_uom: row.purchase_uom || "",
		purchase_conversion_factor: toFiniteNumber(row.purchase_conversion_factor, 1) || 1,
		price: toFiniteNumber(row.price, 0),
		hpp: toFiniteNumber(row.hpp, 0),
		manual_stock: curStock,
		track_stock: Boolean(Number(row.track_stock)),
		show_in_pos: isMenu,
		hq_item_code: row.hq_item_code || "",
		component_mode: compMode,
		components: existingComponents,
		image: row.image || "",
		description: row.description || "",
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	dialogOpen.value = true
}

function handleUnitCreated(created) {
	if (!created?.name) return
	if (!units.value.some((u) => u.name === created.name)) {
		units.value = [...units.value, created].sort((a, b) =>
			String(a.unit_name || "").localeCompare(String(b.unit_name || ""), "id"),
		)
	}
}

function handleCategoryCreated(created) {
	if (!created?.name) return
	if (!categories.value.some((c) => c.name === created.name)) {
		categories.value = [...categories.value, created].sort((a, b) =>
			String(a.category_name || "").localeCompare(String(b.category_name || ""), "id"),
		)
	}
}

function openCopyErpnext() {
	if (!canCopyErpnextItems.value || !activeOutlet.value) return
	copyErpnextOpen.value = true
}

async function handleErpnextCopied(result) {
	copyErpnextOpen.value = false
	const created = Number(result?.created_count) || 0
	const skipped = Number(result?.skipped_count) || 0
	if (created > 0 && skipped > 0) {
		setNotice("success", t("erpnextCopy.successMixed", { created, skipped }))
	} else if (created > 0) {
		setNotice("success", t("erpnextCopy.successAll", { created }))
	} else {
		setNotice("info", t("erpnextCopy.skippedOnly", { skipped }))
	}
	await loadAll()
}

function closeDialog() {
	if (!saving.value) {
		dialogSeq += 1
		imageUploading.value = false
		dialogOpen.value = false
		formError.value = ""
	}
}

async function submitForm() {
	if (saving.value || imageUploading.value || !canManageCatalog.value) return
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const productName = String(form.product_name || "").trim()
	if (!productName) {
		formError.value = t("products.nameRequired")
		return
	}

	const invOn = isInventoryEnabled.value
	const usesComponents =
		invOn && form.show_in_pos && (stockMode.value === "auto" || stockMode.value === "batch")
	let hpp = 0
	let purchaseUom = ""
	let conversionFactor = 1
	let manualStockToSend
	const parsedComponents = []

	if (usesComponents) {
		if (!form.components.length) {
			formError.value = t("products.componentsRequired")
			return
		}
		const seenIngredients = new Set()
		for (let idx = 0; idx < form.components.length; idx += 1) {
			const row = form.components[idx]
			const ingredient = String(row.ingredient || "").trim()
			if (!ingredient) {
				formError.value = t("products.componentIngredientRequired", { index: idx + 1 })
				return
			}
			if (seenIngredients.has(ingredient)) {
				formError.value = t("products.componentDuplicateError")
				return
			}
			seenIngredients.add(ingredient)
			const qty = Number(row.qty)
			if (!Number.isFinite(qty) || qty <= 0) {
				formError.value = t("products.componentQtyInvalid", { index: idx + 1 })
				return
			}
			parsedComponents.push({ ingredient, qty })
		}
		hpp = Math.round(formComponentEstHpp.value * 100) / 100
	} else {
		const parsedHpp = parseStrictNonNegative(form.hpp, { allowEmpty: true, defaultValue: 0 })
		if (parsedHpp === null) {
			formError.value = t("products.hppInvalid")
			return
		}
		hpp = parsedHpp
		if (invOn) {
			const allowConversion = !form.show_in_pos || showPurchaseConversion.value
			purchaseUom = allowConversion ? String(form.purchase_uom || "").trim() : ""
			if (purchaseUom) {
				const parsedCf = Number(form.purchase_conversion_factor)
				if (!Number.isFinite(parsedCf) || parsedCf <= 0) {
					formError.value = t("products.conversionFactorInvalid")
					return
				}
				conversionFactor = parsedCf
			}
		} else if (form.track_stock) {
			const parsedManual = parseStrictNonNegative(form.manual_stock, {
				allowEmpty: true,
				defaultValue: 0,
			})
			if (parsedManual === null) {
				formError.value = t("products.manualStockInvalid")
				return
			}
			const changed = !form.name ? parsedManual > 0 : parsedManual !== initialManualStock.value
			if (changed) manualStockToSend = parsedManual
		}
	}

	const showInPosFlag = invOn ? (form.show_in_pos ? 1 : 0) : 1
	const parsedPrice = parseStrictNonNegative(form.price, { allowEmpty: true, defaultValue: 0 })
	if (parsedPrice === null) {
		formError.value = t("products.priceInvalid")
		return
	}
	// Omit current_stock (ledger-owned); send direct price (Price List overrides when active).
	const data = {
		...(form.name ? { name: form.name } : {}),
		product_name: productName,
		sku: String(form.sku || "").trim() || null,
		barcode: String(form.barcode || "").trim(),
		category: String(form.category || "").trim() || null,
		unit: String(form.unit || "").trim() || null,
		...(!form.unit && form.hq_unit_name ? { hq_unit_name: String(form.hq_unit_name).trim() } : {}),
		...(invOn && purchaseUom
			? { purchase_uom: purchaseUom, purchase_conversion_factor: conversionFactor }
			: {}),
		...(invOn && form.name && !purchaseUom
			? { purchase_uom: "", purchase_conversion_factor: 1 }
			: {}),
		price: showInPosFlag ? parsedPrice : 0,
		hpp,
		...(manualStockToSend !== undefined ? { manual_stock: manualStockToSend } : {}),
		track_stock: usesComponents || form.track_stock ? 1 : 0,
		show_in_pos: showInPosFlag,
		hq_item_code: String(form.hq_item_code || "").trim(),
		...(invOn && (parsedComponents.length || form.name)
			? {
					components: parsedComponents,
					component_mode: usesComponents
						? stockMode.value === "batch"
							? "Batch"
							: "Auto"
						: "Auto",
				}
			: {}),
		image: showInPosFlag ? String(form.image || "").trim() : "",
		description: String(form.description || "").trim(),
		is_active: form.is_active ? 1 : 0,
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		const saved = await callMethod("ropi_pos_2.api.catalog.save_product", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) return
		if (saved?.name) {
			const idx = ingredientPool.value.findIndex((item) => item.name === saved.name)
			if (idx >= 0) ingredientPool.value.splice(idx, 1, saved)
			else ingredientPool.value.push(saved)
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("products.saved", { name: productName }))
		await loadProducts()
	} catch (error) {
		if (!isCurrentSave()) return
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrentSave()) saving.value = false
	}
}

function requestDelete(row) {
	if (!canManageCatalog.value) return
	deleteSeq += 1
	pendingDelete.value = row
}

function cancelDelete() {
	if (!deleting.value) {
		deleteSeq += 1
		pendingDelete.value = null
	}
}

async function confirmDelete() {
	if (!pendingDelete.value || !activeOutlet.value) return
	const reqOutlet = activeOutlet.value
	const reqDeleteSeq = deleteSeq
	const target = pendingDelete.value
	const isCurrentDelete = () =>
		activeOutlet.value === reqOutlet && deleteSeq === reqDeleteSeq

	deleting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.catalog.delete_product", {
			outlet: reqOutlet,
			name: target.name,
		})
		if (!isCurrentDelete()) return
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		if (dialogOpen.value && form.name === target.name) {
			dialogSeq += 1
			dialogOpen.value = false
			formError.value = ""
		}
		if (result?.action === "archived") {
			ingredientPool.value = ingredientPool.value.map((item) =>
				item.name === target.name ? { ...item, is_active: 0 } : item,
			)
			setNotice("warning", t("common.archivedNotice", { name: target.product_name }))
		} else {
			ingredientPool.value = ingredientPool.value.filter((item) => item.name !== target.name)
			setNotice("success", t("common.deletedNotice", { name: target.product_name }))
		}
		await loadProducts()
	} catch (error) {
		if (!isCurrentDelete()) return
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		setNotice("error", error?.message || t("common.deleteFailed"))
	} finally {
		if (isCurrentDelete()) deleting.value = false
	}
}

watch(
	activeOutlet,
	() => {
		clearSearchTimer()
		dialogSeq += 1
		deleteSeq += 1
		saving.value = false
		imageUploading.value = false
		deleting.value = false
		dialogOpen.value = false
		copyErpnextOpen.value = false
		pendingDelete.value = null
		selectedCategory.value = ""
		showInPosFilter.value = ""
		hqCatalogItems.value = []
		hqCatalogError.value = ""
		selectedHqCatalogCode.value = ""
		showHqPicker.value = false
		ingredientPool.value = []
		derivedCategories.value = []
		Object.keys(failedImages).forEach((key) => delete failedImages[key])
		formError.value = ""
		clearNotice()
		loadAll()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
})
</script>

<style scoped>
.catalog-page {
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
	padding: 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.action-btn {
	min-height: 40px;
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 4px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	flex-wrap: nowrap;
	overflow-x: auto;
	max-width: 100%;
	align-self: flex-start;
	scrollbar-width: none;
}
.page-tabs::-webkit-scrollbar {
	display: none;
}
.tab-btn {
	min-height: 36px;
	padding: 6px 12px;
	border: none;
	border-radius: 9px;
	background: transparent;
	color: #475569;
	font-size: 13px;
	font-weight: 600;
	white-space: nowrap;
	flex-shrink: 0;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		transform 100ms ease-out;
}
.tab-btn:active {
	transform: scale(0.98);
}
.tab-btn.active {
	background: var(--primary, #0070cc);
	color: #ffffff;
}
.list-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.search-wrap {
	position: relative;
	flex: 1 1 220px;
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
.toolbar-controls {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.category-select {
	min-height: 42px;
	min-width: 160px;
	max-width: 240px;
}
.control-btn {
	min-height: 42px;
	min-width: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.list-meta-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.count-caption {
	margin: 0;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
}
.inactive-toggle {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.inactive-toggle input[type="checkbox"] {
	width: 16px;
	height: 16px;
	accent-color: var(--primary, #0070cc);
}
.product-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.product-card {
	display: flex;
	align-items: flex-start;
	gap: 12px;
	padding: 12px 14px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.product-card.is-editable {
	cursor: pointer;
}
.product-card.is-inactive {
	opacity: 0.72;
}
.product-thumb {
	width: 48px;
	height: 48px;
	border-radius: 10px;
	background: #f1f5f9;
	border: 1px solid #e2e8f0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	overflow: hidden;
	flex-shrink: 0;
}
.product-thumb-img {
	width: 48px;
	height: 48px;
	object-fit: cover;
	display: block;
}
.product-thumb-ico {
	font-size: 22px;
	color: #64748b;
}
.product-body {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.product-title-row {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	min-width: 0;
}
.product-name {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.category-chip {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	color: #334155;
	font-size: 11.5px;
	font-weight: 600;
	max-width: 100%;
	overflow-wrap: anywhere;
}
.category-dot {
	width: 7px;
	height: 7px;
	border-radius: 999px;
	flex-shrink: 0;
}
.tag-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 7px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 600;
}
.tag-pill.is-hq {
	background: #e0f2fe;
	color: #0369a1;
}
.tag-pill.is-muted {
	background: #f1f5f9;
	color: #475569;
}
.tag-pill.is-comp {
	background: #ecfeff;
	color: #0e7490;
	border: 1px solid #a5f3fc;
}
.product-sku {
	margin: 0;
	font-size: 12px;
	color: #475569;
	overflow-wrap: anywhere;
}
.product-desc {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.4;
	overflow-wrap: anywhere;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
}
.product-metrics {
	display: flex;
	align-items: center;
	gap: 8px 12px;
	flex-wrap: wrap;
	margin-top: 2px;
}
.price-group {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.product-price {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--primary, #0070cc);
	white-space: nowrap;
}
.product-price.is-empty {
	color: #64748b;
	font-weight: 600;
}
.price-override-pill {
	display: inline-flex;
	align-items: center;
	padding: 1px 6px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 600;
	background: #eff6ff;
	color: #1d4ed8;
}
.price-source-global {
	font-size: 11.5px;
	font-weight: 500;
	color: #475569;
	overflow-wrap: anywhere;
}
.hpp-metric {
	font-size: 12.5px;
	color: #475569;
	white-space: nowrap;
}
.margin-metric {
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
	white-space: nowrap;
}
.margin-metric.is-positive {
	color: #15803d;
}
.margin-metric.is-negative {
	color: #b91c1c;
}
.stock-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 600;
	white-space: nowrap;
}
.stock-pill.is-ok {
	background: #ecfdf3;
	color: #166534;
}
.stock-pill.is-low {
	background: #fef3c7;
	color: #92400e;
}
.stock-pill.is-out {
	background: #fee2e2;
	color: #b91c1c;
}
.stock-pill.is-untracked {
	background: #f1f5f9;
	color: #475569;
}
.product-actions {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	flex-shrink: 0;
}
.icon-action-btn {
	width: 38px;
	height: 38px;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	background: #ffffff;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		border-color 120ms ease-out,
		transform 100ms ease-out;
}
.icon-action-btn .ms {
	font-size: 18px;
}
.icon-action-btn:active {
	transform: scale(0.95);
}
.icon-action-btn.is-danger {
	color: #b91c1c;
	border-color: #fecaca;
}
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}
@media (hover: hover) and (pointer: fine) {
	.tab-btn:hover:not(.active) {
		background: #f1f5f9;
		color: var(--v2-ink, #0f172a);
	}
	.product-card.is-editable:hover {
		border-color: #bfdbfe;
		background: #fbfdff;
	}
	.icon-action-btn:hover {
		background: #f8fafc;
		border-color: #cbd5e1;
	}
	.icon-action-btn.is-danger:hover {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.search-input,
	.category-select {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.list-toolbar {
		flex-direction: column;
		align-items: stretch;
	}
	.search-wrap {
		flex: 0 0 auto;
	}
	.toolbar-controls {
		width: 100%;
	}
	.category-select {
		flex: 1;
		min-width: 0;
		max-width: none;
		min-height: 44px;
	}
	.search-input,
	.action-btn,
	.control-btn {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
	.product-card {
		padding: 12px;
		gap: 10px;
	}
	.product-actions {
		flex-direction: column;
		gap: 6px;
	}
	.icon-action-btn {
		width: 44px;
		height: 44px;
	}
}
@media (max-width: 480px) {
	:deep(.page-topbar-actions) {
		width: 100%;
		justify-content: flex-start;
		flex-wrap: wrap;
		max-width: 100%;
	}
	.action-btn {
		min-height: 44px;
		max-width: 100%;
		flex: 1 1 auto;
		justify-content: center;
	}
}
</style>
