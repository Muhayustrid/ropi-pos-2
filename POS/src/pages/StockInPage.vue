<template>
	<section class="stock-flow-page">
		<PageHeader title="stockIn.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-open-stock-in
					:disabled="!activeOutlet"
					@click="openDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("stockIn.add") }}</span>
				</button>
			</template>
		</PageHeader>

		<ProductStockTabs active="in" />

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="notice.message = ''"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div class="toolbar-row">
				<div class="toolbar-select">
					<SearchableSelect
						v-model="supplierFilter"
						:options="supplierFilterOptions"
						:placeholder="t('stockIn.supplierFilterAll')"
						data-filter-supplier
						@change="loadEntries"
					/>
				</div>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadAll"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</div>

			<p class="count-caption tabular-nums">
				{{ t("stockIn.count", { count: formatCount(entries.length) }) }}
			</p>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<div v-else-if="!entries.length" class="panel-card">
				<EmptyState
					icon="download"
					:title="t('stockIn.emptyTitle')"
					:message="t('stockIn.emptyBody')"
				/>
			</div>

			<div v-else class="entry-list">
				<article
					v-for="entry in renderedEntries"
					:key="entry.name"
					class="panel-card entry-card"
					:data-stock-in-row="entry.name"
				>
					<div class="entry-main">
						<div class="entry-head">
							<strong class="entry-title">{{ entryPrimaryProduct(entry) }}</strong>
							<span class="qty-pill is-in tabular-nums">
								+{{ formatQuantity(entryPrimaryQty(entry)) }} {{ entryPrimaryUnit(entry) }}
							</span>
						</div>
						<div class="entry-meta">
							<span v-if="entry.supplier_name" class="meta-chip">
								<span class="ms meta-ico" aria-hidden="true">local_shipping</span>
								<span class="meta-chip-text">{{ entry.supplier_name }}</span>
							</span>
							<span class="tabular-nums">{{ entry.entry_no || entry.name }}</span>
							<span v-if="entryPrimaryCost(entry) > 0" class="tabular-nums">
								{{ formatRupiah(entryPrimaryCost(entry)) }} / {{ entryPrimaryUnit(entry) || "unit" }}
							</span>
						</div>
						<p v-if="entry.notes" class="entry-notes">{{ entry.notes }}</p>
					</div>
					<div class="entry-side">
						<span class="entry-date tabular-nums">{{ formatDateTime(entry.posting_datetime) }}</span>
						<strong class="entry-amount tabular-nums">{{ formatRupiah(entry.total_amount) }}</strong>
					</div>
				</article>

				<button
					v-if="remainingCount > 0"
					type="button"
					class="btn btn-secondary show-more-btn"
					data-stock-in-show-more
					@click="renderLimit += PAGE_BATCH"
				>
					{{ t("stockIn.showMore", { count: formatCount(remainingCount) }) }}
				</button>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			max-width="640px"
			data-stock-in-sheet
			:title="t('stockIn.dialogTitle')"
			:busy="saving"
			@close="!saving && (dialogOpen = false)"
		>
			<template #actions>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="saving"
					@click="dialogOpen = false"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					form="stock-in-form"
					class="btn btn-primary action-btn"
					data-stock-in-submit
					:disabled="saving"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("stockIn.save") }}</span>
				</button>
			</template>

			<form id="stock-in-form" data-stock-in-form class="dialog-form" @submit.prevent="handleSave">
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-field">
					<label for="si-product" class="form-label">
						{{ t("stockIn.productLabel") }} <span class="required">*</span>
					</label>
					<SearchableSelect
						id="si-product"
						v-model="form.product"
						:options="productOptions"
						:placeholder="t('stockIn.selectProduct')"
						data-stock-in-product
					/>
				</div>

				<div class="form-field">
					<label for="si-supplier" class="form-label">
						{{ t("stockIn.supplierLabel") }}
					</label>
					<SearchableSelect
						id="si-supplier"
						v-model="form.supplier"
						:options="supplierOptions"
						:placeholder="t('stockIn.selectSupplier')"
						data-stock-in-supplier
					/>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="si-qty" class="form-label">
							{{ t("stockIn.qtyLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							id="si-qty"
							v-model="form.qty"
							data-stock-in-qty
						/>
					</div>
					<div class="form-field">
						<label for="si-cost" class="form-label">
							{{ t("stockIn.unitCostLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							id="si-cost"
							v-model="form.unit_cost"
							data-stock-in-cost
						/>
					</div>
				</div>

				<div v-if="previewSummary" class="preview-card" data-stock-in-hpp-preview>
					<div class="preview-row">
						<span>{{ t("stockIn.totalCostPreview") }}</span>
						<strong class="tabular-nums">{{ formatRupiah(previewSummary.totalCost) }}</strong>
					</div>
					<div class="preview-row">
						<span>{{ t("stockIn.stockAfterPreview") }}</span>
						<strong class="tabular-nums">
							{{ formatQuantity(previewSummary.oldStock) }} → {{ formatQuantity(previewSummary.newStock) }}
							{{ selectedProduct?.unit_name || "" }}
						</strong>
					</div>
					<div class="preview-row is-highlight">
						<span>{{ t("stockIn.hppAfterPreview") }}</span>
						<strong class="tabular-nums">
							{{ formatRupiah(previewSummary.oldHpp) }} → {{ formatRupiah(previewSummary.newHpp) }}
						</strong>
					</div>
				</div>

				<div class="form-field">
					<label for="si-notes" class="form-label">{{ t("stockIn.notesLabel") }}</label>
					<input
						id="si-notes"
						v-model="form.notes"
						type="text"
						maxlength="240"
						class="form-input field-control"
						data-stock-in-notes
						:placeholder="t('stockIn.notesPlaceholder')"
					/>
				</div>
			</form>
		</FormPageSheet>
	</section>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ProductStockTabs from "@/components/catalog/ProductStockTabs.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { computeWeightedAverageHpp, formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"

const PAGE_BATCH = 60

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const entries = ref([])
const products = ref([])
const suppliers = ref([])
const supplierFilter = ref("")
const loading = ref(false)
const dialogOpen = ref(false)
const saving = ref(false)
const formError = ref("")
const renderLimit = ref(PAGE_BATCH)
const notice = reactive({ type: "info", message: "" })
const form = reactive({ product: "", supplier: "", qty: 0, unit_cost: 0, notes: "" })

let loadSeq = 0

const renderedEntries = computed(() => entries.value.slice(0, renderLimit.value))
const remainingCount = computed(() =>
	Math.max(0, entries.value.length - renderedEntries.value.length),
)

const trackedProducts = computed(() =>
	products.value.filter((p) => Number(p.track_stock) === 1 && Number(p.is_active ?? 1) === 1),
)
const productsById = computed(() =>
	Object.fromEntries(trackedProducts.value.map((p) => [p.name, p])),
)
const selectedProduct = computed(() => productsById.value[form.product] || null)

const productOptions = computed(() =>
	trackedProducts.value.map((p) => ({
		value: p.name,
		label: `${p.product_name} (${t("stockIn.stockOptionHint", { stock: formatQuantity(p.current_stock), unit: p.unit_name || "pcs" })})`,
		searchText: [p.product_name, p.sku, p.barcode].filter(Boolean).join(" "),
	})),
)

const supplierOptions = computed(() =>
	suppliers.value.map((s) => ({ value: s.name, label: s.supplier_name })),
)

const supplierFilterOptions = computed(() => [
	{ value: "", label: t("stockIn.supplierFilterAll") },
	...supplierOptions.value,
])

const previewSummary = computed(() => {
	const prod = selectedProduct.value
	const qty = toFiniteNumber(form.qty, 0)
	const cost = toFiniteNumber(form.unit_cost, 0)
	if (!prod || qty <= 0 || cost < 0) return null
	const oldStock = toFiniteNumber(prod.current_stock, 0)
	const oldHpp = toFiniteNumber(prod.hpp, 0)
	const newHpp = computeWeightedAverageHpp(oldStock, oldHpp, qty, cost)
	return {
		oldStock,
		newStock: oldStock + qty,
		oldHpp,
		newHpp,
		totalCost: qty * cost,
	}
})

watch(
	() => form.product,
	(pid) => {
		const prod = productsById.value[pid]
		if (prod && toFiniteNumber(form.unit_cost, 0) === 0) {
			form.unit_cost = toFiniteNumber(prod.hpp, 0)
		}
	},
)

watch(
	activeOutlet,
	() => {
		dialogOpen.value = false
		supplierFilter.value = ""
		renderLimit.value = PAGE_BATCH
		loadAll()
	},
	{ immediate: true },
)

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
}

function entryPrimaryProduct(entry) {
	const list = entry?.items_preview || []
	if (!list.length) return entry?.entry_no || entry?.name || "-"
	if (list.length === 1) return list[0].product_name
	return `${list[0].product_name} (+${list.length - 1})`
}

function entryPrimaryQty(entry) {
	const list = entry?.items_preview || []
	return list.reduce((sum, item) => sum + Math.abs(toFiniteNumber(item.qty, 0)), 0)
}

function entryPrimaryUnit(entry) {
	const list = entry?.items_preview || []
	return list.length === 1 ? list[0].unit_name || "" : "item"
}

function entryPrimaryCost(entry) {
	const list = entry?.items_preview || []
	return list.length === 1 ? toFiniteNumber(list[0].unit_cost, 0) : 0
}

function openDialog() {
	formError.value = ""
	form.product = ""
	form.supplier = ""
	form.qty = 0
	form.unit_cost = 0
	form.notes = ""
	dialogOpen.value = true
}

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		entries.value = []
		products.value = []
		suppliers.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	renderLimit.value = PAGE_BATCH
	try {
		const [entryRows, prodRows, supRows] = await Promise.all([
			callMethod("ropi_pos_2.api.inventory.list_stock_entries", {
				outlet,
				entry_type: "Stock In",
				status: "Posted",
				supplier: supplierFilter.value || null,
				limit: 100,
			}),
			callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 0 }),
			callMethod("ropi_pos_2.api.purchasing.list_suppliers", { outlet, include_inactive: 0 }),
		])
		if (seq !== loadSeq) return
		entries.value = Array.isArray(entryRows) ? entryRows : []
		products.value = Array.isArray(prodRows) ? prodRows : []
		suppliers.value = Array.isArray(supRows) ? supRows : []
	} catch (err) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = err?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function loadEntries() {
	const outlet = activeOutlet.value
	if (!outlet) return
	const seq = ++loadSeq
	loading.value = true
	renderLimit.value = PAGE_BATCH
	try {
		const rows = await callMethod("ropi_pos_2.api.inventory.list_stock_entries", {
			outlet,
			entry_type: "Stock In",
			status: "Posted",
			supplier: supplierFilter.value || null,
			limit: 100,
		})
		if (seq !== loadSeq) return
		entries.value = Array.isArray(rows) ? rows : []
	} catch (err) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = err?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function handleSave() {
	if (saving.value) return
	formError.value = ""
	const outlet = activeOutlet.value
	if (!form.product) {
		formError.value = t("stockIn.productRequired")
		return
	}
	const qty = toFiniteNumber(form.qty, 0)
	const cost = toFiniteNumber(form.unit_cost, -1)
	if (qty <= 0) {
		formError.value = t("stockIn.qtyInvalid")
		return
	}
	if (cost < 0) {
		formError.value = t("stockIn.costInvalid")
		return
	}

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.inventory.create_stock_entry", {
			outlet,
			data: {
				entry_type: "Stock In",
				supplier: form.supplier || null,
				reason: "Stok Masuk",
				notes: String(form.notes || "").trim(),
				items: [{ product: form.product, qty, unit_cost: cost }],
			},
		})
		dialogOpen.value = false
		notice.type = "success"
		notice.message = t("stockIn.savedSuccess", {
			name: selectedProduct.value?.product_name || "",
			qty: formatQuantity(qty),
		})
		await loadAll()
	} catch (err) {
		formError.value = err?.message || t("common.saveFailed")
	} finally {
		saving.value = false
	}
}
</script>

<style scoped>
.stock-flow-page {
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
.toolbar-row {
	display: flex;
	align-items: center;
	gap: 8px;
}
.toolbar-select {
	flex: 1;
	min-width: 0;
	max-width: 340px;
}
.action-btn {
	min-height: 40px;
}
.control-btn {
	min-height: 42px;
	min-width: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.count-caption {
	margin: 0;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
}
.entry-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.entry-card {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 14px;
	padding: 14px 16px;
}
.entry-main {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
	flex: 1;
}
.entry-head {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	min-width: 0;
}
.entry-title {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.qty-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 700;
	flex-shrink: 0;
	white-space: nowrap;
}
.qty-pill.is-in {
	background: #dcfce7;
	color: #166534;
}
.entry-meta {
	display: flex;
	align-items: center;
	gap: 6px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	min-width: 0;
}
.meta-chip {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	color: #334155;
	font-weight: 600;
	min-width: 0;
}
.meta-chip-text {
	overflow-wrap: anywhere;
}
.meta-ico {
	font-size: 15px;
	flex-shrink: 0;
}
.entry-notes {
	margin: 0;
	font-size: 13px;
	color: #475569;
	overflow-wrap: anywhere;
}
.entry-side {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 4px;
	flex-shrink: 0;
}
.entry-date {
	font-size: 12px;
	color: #475569;
	white-space: nowrap;
}
.entry-amount {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.field-control {
	min-height: 42px;
}
.preview-card {
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	background: #f8fafc;
	padding: 12px 14px;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.preview-row {
	display: flex;
	justify-content: space-between;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
	font-size: 13.5px;
	color: #475569;
}
.preview-row.is-highlight {
	padding-top: 8px;
	border-top: 1px dashed #cbd5e1;
	color: var(--v2-ink, #0f172a);
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.toolbar-select {
		max-width: none;
	}
	.action-btn,
	.control-btn,
	.field-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 520px) {
	.entry-card {
		flex-direction: column;
		gap: 10px;
		padding: 12px 14px;
	}
	.entry-side {
		width: 100%;
		flex-direction: row;
		align-items: center;
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
</style>
