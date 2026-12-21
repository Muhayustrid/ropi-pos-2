<template>
	<section class="catalog-page">
		<PageHeader title="products.title">
			<template #actions>
				<button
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
			<FilterBar
				v-model:search="searchQuery"
				v-model:open="filterOpen"
				:placeholder="t('products.searchPlaceholder')"
				:filter-count="activeFilterCount"
				@update:search="scheduleSearch"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label for="filter-product-category" class="form-label">
								{{ t("products.filterCategory") }}
							</label>
							<select
								id="filter-product-category"
								v-model="selectedCategory"
								class="form-input form-select field-control"
								data-filter-category
							>
								<option value="">{{ t("products.allCategories") }}</option>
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
								v-model="includeInactive"
								type="checkbox"
								data-filter-inactive
							/>
							<span>{{ t("common.showInactive") }}</span>
						</label>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadProducts"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>

				<DataTable v-else :rows="products" :columns="columns" row-key="name">
					<template #cell-product="{ row }">
						<div class="product-cell">
							<img
								v-if="row.image"
								:src="row.image"
								:alt="row.product_name"
								class="product-thumb"
							/>
							<span
								v-else
								class="product-thumb-fallback"
								:style="categoryChipStyle(row.category)"
								aria-hidden="true"
							>
								<span class="ms">{{ categoryIcon(row.category) }}</span>
							</span>
							<div class="product-meta">
								<strong class="cell-primary">{{ row.product_name }}</strong>
								<small v-if="row.sku || row.barcode" class="cell-muted">
									{{ [row.sku, row.barcode].filter(Boolean).join(" · ") }}
								</small>
							</div>
						</div>
					</template>
					<template #cell-category="{ row }">
						{{ categoryLabel(row.category) }}
					</template>
					<template #cell-unit="{ row }">
						{{ unitLabel(row.unit) }}
					</template>
					<template #cell-price="{ row }">
						<span class="tabular-nums cell-strong">{{ formatRupiah(row.price) }}</span>
					</template>
					<template #cell-hpp="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.hpp) }}</span>
					</template>
					<template #cell-margin="{ row }">
						<div class="margin-cell tabular-nums" :class="marginToneClass(row.price, row.hpp)">
							<span>{{ formatRupiah(computeMargin(row.price, row.hpp).rp) }}</span>
							<small>{{ formatMarginPercent(row.price, row.hpp) }}</small>
						</div>
					</template>
					<template #cell-stock="{ row }">
						<div v-if="Number(row.track_stock)" class="stock-cell">
							<StatusBadge :label="t('products.tracked')" tone="info" />
							<span class="tabular-nums stock-qty">
								{{ formatQuantity(row.current_stock) }}
							</span>
						</div>
						<span v-else class="cell-muted">{{ t("products.untracked") }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
							:tone="Number(row.is_active) ? 'success' : 'gray'"
						/>
					</template>
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-edit-product="row.name"
								:aria-label="`${t('common.edit')} ${row.product_name}`"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-product="row.name"
								:aria-label="`${t('common.delete')} ${row.product_name}`"
								@click="requestDelete(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="inventory"
							:title="t('products.emptyTitle')"
							:message="t('products.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="large"
			:title="form.name ? t('products.edit') : t('products.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<form
				id="product-form"
				data-product-form
				class="dialog-form"
				@submit.prevent="submitForm"
			>
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-grid-2">
					<div class="form-field span-2">
						<label for="prod-name" class="form-label">
							{{ t("products.nameLabel") }} <span class="required">*</span>
						</label>
						<input
							id="prod-name"
							v-model="form.product_name"
							type="text"
							class="form-input field-control"
							data-product-name
							:placeholder="t('products.namePlaceholder')"
						/>
					</div>

					<div class="form-field">
						<label for="prod-sku" class="form-label">{{ t("products.skuLabel") }}</label>
						<input
							id="prod-sku"
							v-model="form.sku"
							type="text"
							class="form-input field-control"
							:placeholder="t('products.skuPlaceholder')"
						/>
					</div>

					<div class="form-field">
						<label for="prod-barcode" class="form-label">
							{{ t("products.barcodeLabel") }}
						</label>
						<input
							id="prod-barcode"
							v-model="form.barcode"
							type="text"
							class="form-input field-control"
							:placeholder="t('products.barcodePlaceholder')"
						/>
					</div>

					<div class="form-field">
						<label for="prod-category" class="form-label">
							{{ t("products.categoryLabel") }}
						</label>
						<select
							id="prod-category"
							v-model="form.category"
							class="form-input form-select field-control"
						>
							<option value="">{{ t("common.noneOption") }}</option>
							<option v-for="cat in categories" :key="cat.name" :value="cat.name">
								{{ formatOptionLabel(cat.category_name, cat.is_active) }}
							</option>
						</select>
					</div>

					<div class="form-field">
						<label for="prod-unit" class="form-label">{{ t("products.unitLabel") }}</label>
						<select
							id="prod-unit"
							v-model="form.unit"
							class="form-input form-select field-control"
						>
							<option value="">{{ t("common.noneOption") }}</option>
							<option v-for="unit in units" :key="unit.name" :value="unit.name">
								{{ formatOptionLabel(unit.unit_name, unit.is_active) }}
							</option>
						</select>
					</div>

					<div class="form-field">
						<label for="prod-price" class="form-label">
							{{ t("products.priceLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							id="prod-price"
							v-model="form.price"
							data-product-price
						/>
					</div>

					<div class="form-field">
						<label for="prod-hpp" class="form-label">{{ t("products.hppLabel") }}</label>
						<IndonesianNumberInput
							id="prod-hpp"
							v-model="form.hpp"
							data-product-hpp
						/>
					</div>
				</div>

				<div
					class="margin-preview"
					:class="marginToneClass(form.price, form.hpp)"
					data-margin-preview
				>
					<span class="margin-preview-label">{{ t("products.marginPreviewTitle") }}</span>
					<strong class="margin-preview-value tabular-nums">
						{{ formatRupiah(formMargin.rp) }} ({{ formMargin.percentText }})
					</strong>
					<small v-if="formMargin.rp < 0" class="margin-negative-note">
						{{ t("products.marginNegativeNote") }}
					</small>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label class="checkbox-control">
							<input v-model="form.track_stock" type="checkbox" />
							<span>{{ t("products.trackStockLabel") }}</span>
						</label>
						<div v-if="form.name" class="readonly-stock">
							<span>{{ t("products.currentStockLabel") }}:</span>
							<strong class="tabular-nums">{{ formatQuantity(formCurrentStock) }}</strong>
							<small>{{ t("products.currentStockHint") }}</small>
						</div>
					</div>

					<div class="form-field">
						<label for="prod-hq" class="form-label">
							{{ t("products.hqItemCodeLabel") }}
						</label>
						<input
							id="prod-hq"
							v-model="form.hq_item_code"
							type="text"
							class="form-input field-control"
							:placeholder="t('products.hqItemCodePlaceholder')"
						/>
					</div>
				</div>

				<ImageUploadField
					v-model="form.image"
					:outlet="activeOutlet"
					:label="t('products.imageLabel')"
					:attached-to-doctype="form.name ? 'POS 2 Product' : ''"
					:attached-to-name="form.name || ''"
					@uploading="imageUploading = $event"
				/>

				<div class="form-field">
					<label for="prod-desc" class="form-label">
						{{ t("products.descriptionLabel") }}
					</label>
					<textarea
						id="prod-desc"
						v-model="form.description"
						rows="3"
						class="form-input form-textarea"
						:placeholder="t('products.descriptionPlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="prod-sort" class="form-label">
							{{ t("common.sortOrder") }}
						</label>
						<input
							id="prod-sort"
							v-model="form.sort_order"
							type="number"
							step="1"
							class="form-input field-control tabular-nums"
						/>
					</div>
					<div class="form-field checkbox-field">
						<label class="checkbox-control">
							<input v-model="form.is_active" type="checkbox" />
							<span>{{ t("common.active") }}</span>
						</label>
					</div>
				</div>
			</form>

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="saving"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					form="product-form"
					class="btn btn-primary action-btn"
					data-save-product
					:disabled="saving || imageUploading"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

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
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { CATEGORY_COLORS } from "@/constants/icons"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const products = ref([])
const categories = ref([])
const units = ref([])
const searchQuery = ref("")
const selectedCategory = ref("")
const includeInactive = ref(false)
const filterOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const imageUploading = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const formCurrentStock = ref(0)
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let searchTimer = null

const columns = computed(() => [
	{ key: "product", label: t("products.colProduct") },
	{ key: "category", label: t("products.colCategory") },
	{ key: "unit", label: t("products.colUnit"), width: "90px" },
	{ key: "price", label: t("products.colPrice"), class: "text-right", width: "120px" },
	{ key: "hpp", label: t("products.colHpp"), class: "text-right", width: "120px" },
	{ key: "margin", label: t("products.colMargin"), class: "text-right", width: "130px" },
	{ key: "stock", label: t("products.colStock"), width: "130px" },
	{ key: "status", label: t("common.status"), width: "100px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "110px" },
])

const categoriesById = computed(() =>
	Object.fromEntries(categories.value.map((row) => [row.name, row])),
)
const unitsById = computed(() =>
	Object.fromEntries(units.value.map((row) => [row.name, row])),
)
const activeFilterCount = computed(
	() => (selectedCategory.value ? 1 : 0) + (includeInactive.value ? 1 : 0),
)

const formMargin = computed(() => {
	const result = computeMargin(form.price, form.hpp)
	return {
		...result,
		percentText: formatMarginPercent(form.price, form.hpp),
	}
})

function emptyForm() {
	return {
		name: "",
		product_name: "",
		sku: "",
		barcode: "",
		category: "",
		unit: "",
		price: 0,
		hpp: 0,
		track_stock: false,
		hq_item_code: "",
		image: "",
		description: "",
		sort_order: 0,
		is_active: true,
	}
}

function toFiniteNumber(value, fallback = 0) {
	if (value === "" || value === null || value === undefined) {
		return fallback
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) ? numeric : fallback
}

function parseStrictNonNegative(value, { allowEmpty = false, defaultValue = 0 } = {}) {
	if (value === "" || value === null || value === undefined) {
		return allowEmpty ? defaultValue : null
	}
	const numeric = Number(value)
	if (!Number.isFinite(numeric) || numeric < 0) {
		return null
	}
	return numeric
}

function parseCleanInteger(value) {
	if (value === "" || value === null || value === undefined) {
		return 0
	}
	const numeric = Number(value)
	return Number.isInteger(numeric) ? numeric : null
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
	if (pct === null) {
		return t("products.marginPreviewEmpty")
	}
	return `${pct.toFixed(1).replace(".", ",")}%`
}

function marginToneClass(priceRaw, hppRaw) {
	const { rp, pct } = computeMargin(priceRaw, hppRaw)
	if (rp < 0) {
		return "is-negative"
	}
	if (pct !== null && pct > 0) {
		return "is-positive"
	}
	return ""
}

function formatQuantity(value) {
	return toFiniteNumber(value, 0).toLocaleString("id-ID", {
		maximumFractionDigits: 3,
	})
}

function formatOptionLabel(label, isActive) {
	return Number(isActive) ? label : `${label} ${t("common.inactiveSuffix")}`
}

function categoryLabel(id) {
	if (!id) {
		return "-"
	}
	return categoriesById.value[id]?.category_name || id
}

function unitLabel(id) {
	if (!id) {
		return "-"
	}
	return unitsById.value[id]?.unit_name || id
}

function categoryIcon(id) {
	return categoriesById.value[id]?.icon || "inventory_2"
}

function categoryChipStyle(id) {
	const color = categoriesById.value[id]?.color || CATEGORY_COLORS[0]
	return { backgroundColor: color }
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

function applyFilters() {
	clearSearchTimer()
	filterOpen.value = false
	loadProducts()
}

function resetFilters() {
	clearSearchTimer()
	searchQuery.value = ""
	selectedCategory.value = ""
	includeInactive.value = false
	filterOpen.value = false
	loadProducts()
}

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		products.value = []
		categories.value = []
		units.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const [catRows, unitRows, productRows] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_categories", {
				outlet,
				include_inactive: 1,
			}),
			callMethod("ropi_pos_2.api.catalog.list_units", {
				outlet,
				include_inactive: 1,
			}),
			callMethod("ropi_pos_2.api.catalog.list_products", {
				outlet,
				search: searchQuery.value.trim() || null,
				category: selectedCategory.value || null,
				include_inactive: includeInactive.value ? 1 : 0,
			}),
		])
		if (seq !== loadSeq) {
			return
		}
		categories.value = Array.isArray(catRows) ? catRows : []
		units.value = Array.isArray(unitRows) ? unitRows : []
		products.value = Array.isArray(productRows) ? productRows : []
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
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
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_products", {
			outlet,
			search: searchQuery.value.trim() || null,
			category: selectedCategory.value || null,
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (seq !== loadSeq) {
			return
		}
		products.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

function openCreateDialog() {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	formCurrentStock.value = 0
	Object.assign(form, emptyForm())
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	formCurrentStock.value = toFiniteNumber(row.current_stock, 0)
	Object.assign(form, {
		name: row.name,
		product_name: row.product_name || "",
		sku: row.sku || "",
		barcode: row.barcode || "",
		category: row.category || "",
		unit: row.unit || "",
		price: toFiniteNumber(row.price, 0),
		hpp: toFiniteNumber(row.hpp, 0),
		track_stock: Boolean(Number(row.track_stock)),
		hq_item_code: row.hq_item_code || "",
		image: row.image || "",
		description: row.description || "",
		sort_order: Number(row.sort_order ?? 0),
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	dialogOpen.value = true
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
	if (saving.value || imageUploading.value) {
		return
	}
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
	const price = parseStrictNonNegative(form.price)
	if (price === null) {
		formError.value = t("products.priceRequired")
		return
	}
	const hpp = parseStrictNonNegative(form.hpp, { allowEmpty: true, defaultValue: 0 })
	if (hpp === null) {
		formError.value = t("products.hppInvalid")
		return
	}
	const sortOrder = parseCleanInteger(form.sort_order)
	if (sortOrder === null) {
		formError.value = t("taxonomy.invalidSortOrder")
		return
	}

	// Explicitly omit current_stock because stock balance is ledger-owned on the server.
	const data = {
		...(form.name ? { name: form.name } : {}),
		product_name: productName,
		sku: String(form.sku || "").trim() || null,
		barcode: String(form.barcode || "").trim(),
		category: String(form.category || "").trim() || null,
		unit: String(form.unit || "").trim() || null,
		price,
		hpp,
		track_stock: form.track_stock ? 1 : 0,
		hq_item_code: String(form.hq_item_code || "").trim(),
		image: String(form.image || "").trim(),
		description: String(form.description || "").trim(),
		sort_order: sortOrder,
		is_active: form.is_active ? 1 : 0,
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.catalog.save_product", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("products.saved", { name: productName }))
		await loadProducts()
	} catch (error) {
		if (!isCurrentSave()) {
			return
		}
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrentSave()) {
			saving.value = false
		}
	}
}

function requestDelete(row) {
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
	if (!pendingDelete.value || !activeOutlet.value) {
		return
	}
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
		if (!isCurrentDelete()) {
			return
		}
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		if (result?.action === "archived") {
			setNotice("warning", t("common.archivedNotice", { name: target.product_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.product_name }))
		}
		await loadProducts()
	} catch (error) {
		if (!isCurrentDelete()) {
			return
		}
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		setNotice("error", error?.message || t("common.deleteFailed"))
	} finally {
		if (isCurrentDelete()) {
			deleting.value = false
		}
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
		pendingDelete.value = null
		filterOpen.value = false
		selectedCategory.value = ""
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
	max-width: 1200px;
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
.product-cell {
	display: flex;
	align-items: center;
	gap: 10px;
	min-width: 180px;
}
.product-thumb,
.product-thumb-fallback {
	width: 40px;
	height: 40px;
	flex: 0 0 40px;
	border-radius: 10px;
}
.product-thumb {
	object-fit: cover;
	border: 1px solid var(--v2-border, #e8eef6);
}
.product-thumb-fallback {
	color: #ffffff;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.product-thumb-fallback .ms {
	font-size: 20px;
}
.product-meta {
	display: flex;
	flex-direction: column;
	min-width: 0;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-strong {
	font-weight: 600;
}
.cell-muted {
	color: var(--v2-muted, #64748b);
	font-size: 12px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.margin-cell {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	font-weight: 600;
}
.margin-cell small {
	font-size: 11.5px;
	font-weight: 600;
	opacity: 0.9;
}
.is-positive {
	color: #15803d;
}
.is-negative {
	color: #b91c1c;
}
.stock-cell {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.stock-qty {
	font-size: 13px;
	font-weight: 600;
}
.row-actions {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	gap: 6px;
}
.action-btn,
.control-btn,
.row-action-btn,
.field-control {
	min-height: 40px;
}
.control-btn,
.row-action-btn {
	min-width: 40px;
	justify-content: center;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.span-2 {
	grid-column: span 2;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.checkbox-field {
	justify-content: flex-end;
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
.margin-preview {
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.margin-preview.is-positive {
	background: #ecfdf3;
	border-color: #bbf7d0;
}
.margin-preview.is-negative {
	background: #fef2f2;
	border-color: #fecaca;
}
.margin-preview-label {
	font-size: 13px;
	font-weight: 600;
}
.margin-preview-value {
	font-size: 15px;
}
.margin-negative-note {
	width: 100%;
	font-size: 12px;
}
.readonly-stock {
	padding: 8px 12px;
	border-radius: 10px;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	font-size: 13px;
}
.readonly-stock small {
	width: 100%;
	color: var(--v2-muted, #64748b);
	font-size: 11.5px;
}
@media (max-width: 767px) {
	.action-btn,
	.control-btn,
	.row-action-btn,
	.field-control,
	.checkbox-control {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn {
		min-width: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.span-2 {
		grid-column: span 1;
	}
}
</style>
