<template>
	<section class="stock-flow-page">
		<PageHeader title="stockOut.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-open-stock-out
					:disabled="!activeOutlet"
					@click="openDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("stockOut.add") }}</span>
				</button>
			</template>
		</PageHeader>

		<ProductStockTabs active="out" />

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
				<select
					v-model="reasonFilter"
					class="form-input form-select toolbar-select"
					:aria-label="t('stockOut.allReasons')"
					data-filter-reason
					@change="renderLimit = PAGE_BATCH"
				>
					<option value="">{{ t("stockOut.allReasons") }}</option>
					<option v-for="r in STOCK_OUT_REASONS" :key="r" :value="r">{{ r }}</option>
				</select>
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
				{{ t("stockOut.count", { count: formatCount(filteredEntries.length) }) }}
			</p>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<div v-else-if="!filteredEntries.length" class="panel-card">
				<EmptyState
					icon="upload"
					:title="t('stockOut.emptyTitle')"
					:message="t('stockOut.emptyBody')"
				/>
			</div>

			<div v-else class="entry-list">
				<article
					v-for="entry in renderedEntries"
					:key="entry.name"
					class="panel-card entry-card"
					:data-stock-out-row="entry.name"
				>
					<div class="entry-main">
						<div class="entry-head">
							<strong class="entry-title">{{ entryPrimaryProduct(entry) }}</strong>
							<span class="qty-pill is-out tabular-nums">
								-{{ formatQuantity(entryPrimaryQty(entry)) }} {{ entryPrimaryUnit(entry) }}
							</span>
							<StatusBadge :label="entry.reason || 'Lainnya'" tone="warning" />
						</div>
						<div class="entry-meta">
							<span class="tabular-nums">{{ entry.entry_no || entry.name }}</span>
							<span v-if="entry.created_by_name">{{ entry.created_by_name }}</span>
						</div>
						<p v-if="entry.notes" class="entry-notes">{{ entry.notes }}</p>
					</div>
					<div class="entry-side">
						<span class="entry-date tabular-nums">{{ formatDateTime(entry.posting_datetime) }}</span>
					</div>
				</article>

				<button
					v-if="remainingCount > 0"
					type="button"
					class="btn btn-secondary show-more-btn"
					data-stock-out-show-more
					@click="renderLimit += PAGE_BATCH"
				>
					{{ t("stockOut.showMore", { count: formatCount(remainingCount) }) }}
				</button>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			max-width="640px"
			data-stock-out-sheet
			:title="t('stockOut.dialogTitle')"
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
					form="stock-out-form"
					class="btn btn-primary action-btn"
					data-stock-out-submit
					:disabled="saving || blocksNegativeStock"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("stockOut.save") }}</span>
				</button>
			</template>

			<form id="stock-out-form" data-stock-out-form class="dialog-form" @submit.prevent="handleSave">
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-field">
					<label for="so-product" class="form-label">
						{{ t("stockOut.productLabel") }} <span class="required">*</span>
					</label>
					<SearchableSelect
						id="so-product"
						v-model="form.product"
						:options="productOptions"
						:placeholder="t('stockOut.selectProduct')"
						data-stock-out-product
					/>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="so-qty" class="form-label">
							{{ t("stockOut.qtyLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							id="so-qty"
							v-model="form.qty"
							data-stock-out-qty
						/>
					</div>
					<div class="form-field">
						<label for="so-reason" class="form-label">
							{{ t("stockOut.reasonLabel") }} <span class="required">*</span>
						</label>
						<select
							id="so-reason"
							v-model="form.reason"
							class="form-input form-select field-control"
							data-stock-out-reason
						>
							<option value="">{{ t("stockOut.selectReason") }}</option>
							<option v-for="r in STOCK_OUT_REASONS" :key="r" :value="r">{{ r }}</option>
						</select>
					</div>
				</div>

				<div
					v-if="selectedProduct && toFiniteNumber(form.qty, 0) > 0"
					class="preview-card"
					:class="{ 'is-danger': blocksNegativeStock }"
					data-stock-out-preview
				>
					<div class="preview-row">
						<span>{{ t("stockOut.stockAfterPreview") }}</span>
						<strong class="tabular-nums">
							{{ formatQuantity(remainingStock) }} {{ selectedProduct.unit_name || "" }}
						</strong>
					</div>
					<p v-if="blocksNegativeStock" class="danger-hint">
						{{ t("stockOut.exceedsStockWarning") }}
					</p>
				</div>

				<div class="form-field">
					<label for="so-notes" class="form-label">{{ t("stockOut.notesLabel") }}</label>
					<input
						id="so-notes"
						v-model="form.notes"
						type="text"
						maxlength="240"
						class="form-input field-control"
						data-stock-out-notes
						:placeholder="t('stockOut.notesPlaceholder')"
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
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, t } from "@/utils/i18n"
import { formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"

const PAGE_BATCH = 60

const STOCK_OUT_REASONS = [
	"Rusak",
	"Hilang",
	"Kadaluarsa",
	"Retur ke Supplier",
	"Pemakaian Sendiri",
	"Lainnya",
]

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const allowNegativeStock = computed(() => Boolean(Number(auth.activeOutlet?.allow_negative_stock)))

const entries = ref([])
const products = ref([])
const reasonFilter = ref("")
const loading = ref(false)
const dialogOpen = ref(false)
const saving = ref(false)
const formError = ref("")
const renderLimit = ref(PAGE_BATCH)
const notice = reactive({ type: "info", message: "" })
const form = reactive({ product: "", qty: 0, reason: "", notes: "" })

let loadSeq = 0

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
		label: `${p.product_name} (${t("stockOut.stockOptionHint", { stock: formatQuantity(p.current_stock), unit: p.unit_name || "pcs" })})`,
		searchText: [p.product_name, p.sku, p.barcode].filter(Boolean).join(" "),
	})),
)

const filteredEntries = computed(() => {
	if (!reasonFilter.value) return entries.value
	return entries.value.filter((e) => (e.reason || "Lainnya") === reasonFilter.value)
})
const renderedEntries = computed(() =>
	filteredEntries.value.slice(0, renderLimit.value),
)
const remainingCount = computed(() =>
	Math.max(0, filteredEntries.value.length - renderedEntries.value.length),
)

const remainingStock = computed(() => {
	if (!selectedProduct.value) return 0
	return toFiniteNumber(selectedProduct.value.current_stock, 0) - toFiniteNumber(form.qty, 0)
})

const blocksNegativeStock = computed(
	() => !allowNegativeStock.value && Boolean(selectedProduct.value) && remainingStock.value < 0,
)

watch(
	activeOutlet,
	() => {
		dialogOpen.value = false
		reasonFilter.value = ""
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

function openDialog() {
	formError.value = ""
	form.product = ""
	form.qty = 0
	form.reason = ""
	form.notes = ""
	dialogOpen.value = true
}

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		entries.value = []
		products.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	renderLimit.value = PAGE_BATCH
	try {
		const [entryRows, prodRows] = await Promise.all([
			callMethod("ropi_pos_2.api.inventory.list_stock_entries", {
				outlet,
				entry_type: "Stock Out",
				status: "Posted",
				limit: 100,
			}),
			callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 0 }),
		])
		if (seq !== loadSeq) return
		entries.value = Array.isArray(entryRows) ? entryRows : []
		products.value = Array.isArray(prodRows) ? prodRows : []
	} catch (err) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = err?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function handleSave() {
	if (saving.value || blocksNegativeStock.value) return
	formError.value = ""
	if (!form.product) {
		formError.value = t("stockOut.productRequired")
		return
	}
	const qty = toFiniteNumber(form.qty, 0)
	if (qty <= 0) {
		formError.value = t("stockOut.qtyInvalid")
		return
	}
	if (!form.reason) {
		formError.value = t("stockOut.reasonRequired")
		return
	}

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.inventory.create_stock_entry", {
			outlet: activeOutlet.value,
			data: {
				entry_type: "Stock Out",
				reason: form.reason,
				notes: String(form.notes || "").trim(),
				items: [{ product: form.product, qty }],
			},
		})
		dialogOpen.value = false
		notice.type = "success"
		notice.message = t("stockOut.savedSuccess", {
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
	max-width: 280px;
	min-height: 42px;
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
.qty-pill.is-out {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 700;
	background: #fee2e2;
	color: #b91c1c;
	flex-shrink: 0;
	white-space: nowrap;
}
.entry-meta {
	display: flex;
	gap: 6px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
	min-width: 0;
}
.entry-notes {
	margin: 0;
	font-size: 13px;
	color: #475569;
	overflow-wrap: anywhere;
}
.entry-side {
	flex-shrink: 0;
}
.entry-date {
	font-size: 12px;
	color: #475569;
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
	gap: 6px;
}
.preview-card.is-danger {
	border-color: #fecaca;
	background: #fef2f2;
}
.preview-row {
	display: flex;
	justify-content: space-between;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
	font-size: 13.5px;
	color: #334155;
}
.danger-hint {
	margin: 0;
	font-size: 12.5px;
	font-weight: 600;
	color: #b91c1c;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
}
@media (pointer: coarse) {
	.toolbar-select,
	.field-control {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.toolbar-select {
		max-width: none;
		min-height: 44px;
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
		gap: 8px;
		padding: 12px 14px;
	}
	.entry-side {
		width: 100%;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
</style>
