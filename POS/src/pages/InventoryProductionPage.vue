<template>
	<section class="inventory-page">
		<PageHeader title="production.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-create-production
					:disabled="!activeOutlet"
					@click="openCreateSheet"
				>
					<span class="ms" aria-hidden="true">bakery_dining</span>
					<span>{{ t("production.create") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice"
			@close="notice.message = ''"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<FilterBar
				v-model:open="filterOpen"
				:filter-count="activeFilterCount"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #search>
					<div class="toolbar-select-wrap">
						<label for="filter-production-product" class="sr-only">
							{{ t("production.filterProduct") }}
						</label>
						<select
							id="filter-production-product"
							v-model="productFilter"
							class="form-input form-select field-control"
							@change="loadEntries"
						>
							<option value="">{{ t("production.allProducts") }}</option>
							<option v-for="prod in batchProducts" :key="prod.name" :value="prod.name">
								{{ prod.product_name }}
							</option>
						</select>
					</div>
				</template>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label for="prod-filter-from" class="form-label">
								{{ t("inventory.filterDateFrom") }}
							</label>
							<input
								id="prod-filter-from"
								v-model="dateFrom"
								type="date"
								:max="todayIso"
								class="form-input field-control"
							/>
						</div>
						<div class="form-field">
							<label for="prod-filter-to" class="form-label">
								{{ t("inventory.filterDateTo") }}
							</label>
							<input
								id="prod-filter-to"
								v-model="dateTo"
								type="date"
								:max="todayIso"
								class="form-input field-control"
							/>
						</div>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadAll"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="!entries.length" class="panel-card">
				<EmptyState
					icon="bakery_dining"
					:title="t('production.emptyTitle')"
					:message="t('production.emptyBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in entries"
					:key="row.name"
					class="panel-card prod-card"
					:data-production-row="row.name"
					tabindex="0"
					role="button"
					@click="detailTarget = row"
					@keydown.enter.prevent="detailTarget = row"
					@keydown.space.prevent="detailTarget = row"
				>
					<div class="prod-main">
						<div class="prod-head">
							<strong class="cell-primary">{{ row.output_product_name }}</strong>
							<span class="qty-pill tabular-nums">
								{{ formatQuantityWithUnit(row.output_qty, row.output_unit_name) }}
							</span>
						</div>
						<div class="prod-meta">
							<span class="tabular-nums">{{ row.entry_no }}</span>
							<span class="tabular-nums">{{ formatDateTime(row.posting_datetime) }}</span>
							<span v-if="row.created_by_name || row.created_by">
								{{ row.created_by_name || row.created_by }}
							</span>
						</div>
					</div>
					<div class="prod-side">
						<div class="prod-amounts tabular-nums">
							<strong class="cell-primary">{{ formatRupiah(row.total_amount) }}</strong>
							<span class="prod-unit-cost">{{ formatRupiah(row.unit_cost) }}/unit</span>
						</div>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>
			</div>
		</template>

		<FormPageSheet
			v-if="createOpen"
			max-width="760px"
			:title="t('production.createTitle')"
			:busy="saving"
			@close="closeCreateSheet"
		>
			<template #actions>
				<button
					type="submit"
					form="production-create-form"
					class="btn btn-primary action-btn"
					data-production-submit
					:disabled="saving || !canSubmitProduction"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				id="production-create-form"
				data-production-form
				class="dialog-form"
				@submit.prevent="submitProduction"
			>
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div v-if="!batchProducts.length" class="empty-batch-box">
					<p>{{ t("production.noBatchMenus") }}</p>
					<router-link to="/catalog/products" class="btn btn-secondary action-btn">
						{{ t("production.openCatalogLink") }}
					</router-link>
				</div>

				<template v-else>
					<div class="form-grid-2">
						<div class="form-field span-2">
							<label for="prod-run-product" class="form-label">
								{{ t("production.productLabel") }} <span class="required">*</span>
							</label>
							<SearchableSelect
								id="prod-run-product"
								v-model="form.product"
								:options="batchProductOptions"
								:placeholder="t('production.productPlaceholder')"
								data-production-product
							/>
						</div>

						<div class="form-field">
							<label for="prod-run-qty" class="form-label">
								{{ t("production.qtyLabel") }}
								<span v-if="selectedBatchProduct?.unit_name">
									({{ selectedBatchProduct.unit_name }})
								</span>
								<span class="required">*</span>
							</label>
							<IndonesianNumberInput
								id="prod-run-qty"
								v-model="form.qty"
								data-production-qty
							/>
						</div>

						<div class="form-field">
							<label for="prod-run-date" class="form-label">
								{{ t("production.dateLabel") }}
							</label>
							<input
								id="prod-run-date"
								v-model="form.posting_date"
								type="date"
								:max="todayIso"
								class="form-input field-control"
								data-production-date
							/>
						</div>

						<div class="form-field span-2">
							<label for="prod-run-notes" class="form-label">
								{{ t("production.notesLabel") }}
							</label>
							<input
								id="prod-run-notes"
								v-model="form.notes"
								type="text"
								class="form-input field-control"
								:placeholder="t('production.notesPlaceholder')"
								data-production-notes
							/>
						</div>
					</div>

					<div v-if="selectedBatchProduct" class="preview-card" data-production-preview>
						<h3 class="section-heading">{{ t("production.previewHeading") }}</h3>

						<NoticeBanner
							v-if="hasShortage && !allowNegativeStock"
							type="error"
							:inline="true"
							:dismissible="false"
							data-production-shortage
							:message="t('production.shortageWarning')"
						/>
						<NoticeBanner
							v-else-if="hasShortage && allowNegativeStock"
							type="warning"
							:inline="true"
							:dismissible="false"
							:message="t('production.negativeAllowedHint')"
						/>

						<div class="preview-table-wrap">
							<table class="preview-table">
								<thead>
									<tr>
										<th>{{ t("production.colIngredient") }}</th>
										<th class="text-right">{{ t("production.colNeeded") }}</th>
										<th class="text-right">{{ t("production.colAvailable") }}</th>
										<th class="text-right">{{ t("production.colRemaining") }}</th>
										<th class="text-right">{{ t("production.colCost") }}</th>
									</tr>
								</thead>
								<tbody>
									<tr
										v-for="row in ingredientPreview"
										:key="row.ingredient"
										:class="{ 'row-short': row.isShort }"
									>
										<td>{{ row.ingredient_name }}</td>
										<td class="text-right tabular-nums">
											{{ formatQuantityWithUnit(row.needed, row.unit_name) }}
										</td>
										<td class="text-right tabular-nums">
											{{ formatQuantityWithUnit(row.available, row.unit_name) }}
										</td>
										<td class="text-right tabular-nums" :class="{ 'text-danger': row.isShort }">
											{{ formatQuantityWithUnit(row.remaining, row.unit_name) }}
										</td>
										<td class="text-right tabular-nums">{{ formatRupiah(row.cost) }}</td>
									</tr>
								</tbody>
							</table>
						</div>

						<div class="preview-summary">
							<div>
								<span>{{ t("production.colTotalCost") }}:</span>
								<strong class="tabular-nums">{{ formatRupiah(previewTotalCost) }}</strong>
							</div>
							<div>
								<span>{{ t("production.colUnitHpp") }}:</span>
								<strong class="tabular-nums">{{ formatRupiah(previewUnitHpp) }}</strong>
							</div>
						</div>
					</div>
				</template>
			</form>
		</FormPageSheet>

		<FormPageSheet
			v-if="detailTarget"
			max-width="760px"
			:title="t('production.detailTitle', { no: detailTarget.entry_no })"
			@close="detailTarget = null"
		>
			<div class="detail-stack" data-production-detail>
				<div class="info-card">
					<div class="info-row">
						<span class="info-label">{{ t("production.colProduct") }}</span>
						<strong class="info-val">{{ detailTarget.output_product_name }}</strong>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("production.colQty") }}</span>
						<span class="info-val tabular-nums">
							{{ formatQuantityWithUnit(detailTarget.output_qty, detailTarget.output_unit_name) }}
						</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("production.colDate") }}</span>
						<span class="info-val tabular-nums">{{ formatDateTime(detailTarget.posting_datetime) }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("production.colTotalCost") }}</span>
						<span class="info-val tabular-nums">{{ formatRupiah(detailTarget.total_amount) }}</span>
					</div>
					<div class="info-row">
						<span class="info-label">{{ t("production.colUnitHpp") }}</span>
						<strong class="info-val tabular-nums">{{ formatRupiah(detailTarget.unit_cost) }}</strong>
					</div>
					<div v-if="detailTarget.notes" class="info-row">
						<span class="info-label">{{ t("production.notesLabel") }}</span>
						<span class="info-val">{{ detailTarget.notes }}</span>
					</div>
				</div>

				<div class="preview-card">
					<h3 class="section-heading">{{ t("production.ingredientsHeading") }}</h3>
					<table class="preview-table">
						<thead>
							<tr>
								<th>{{ t("production.colIngredient") }}</th>
								<th class="text-right">{{ t("production.colNeeded") }}</th>
								<th class="text-right">{{ t("production.colUnitHpp") }}</th>
								<th class="text-right">{{ t("production.colCost") }}</th>
							</tr>
						</thead>
						<tbody>
							<tr v-for="ing in detailTarget.ingredients || []" :key="ing.product">
								<td>{{ ing.product_name }}</td>
								<td class="text-right tabular-nums">
									{{ formatQuantityWithUnit(ing.qty_used, ing.unit_name) }}
								</td>
								<td class="text-right tabular-nums">{{ formatRupiah(ing.unit_cost) }}</td>
								<td class="text-right tabular-nums">{{ formatRupiah(ing.total_cost) }}</td>
							</tr>
						</tbody>
					</table>
				</div>
			</div>
		</FormPageSheet>
	</section>
</template>

<script setup>
import { computed, onMounted, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"
import { formatQuantityWithUnit, roundQty, toFiniteNumber } from "@/utils/inventoryHelpers"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const allowNegativeStock = computed(() => Boolean(Number(auth.activeOutlet?.allow_negative_stock)))

function localTodayIso() {
	const now = new Date()
	const y = now.getFullYear()
	const m = String(now.getMonth() + 1).padStart(2, "0")
	const d = String(now.getDate()).padStart(2, "0")
	return `${y}-${m}-${d}`
}

const todayIso = computed(() => localTodayIso())
const entries = ref([])
const products = ref([])
const loading = ref(false)
const saving = ref(false)
const filterOpen = ref(false)
const productFilter = ref("")
const dateFrom = ref("")
const dateTo = ref("")
const createOpen = ref(false)
const detailTarget = ref(null)
const formError = ref("")
const notice = reactive({ type: "info", message: "" })
const form = reactive({
	product: "",
	qty: 1,
	posting_date: localTodayIso(),
	notes: "",
})

let loadSeq = 0

const columns = computed(() => [
	{ key: "entry_no", label: t("production.colNo") },
	{ key: "posting_datetime", label: t("production.colDate") },
	{ key: "output_product_name", label: t("production.colProduct") },
	{ key: "output_qty", label: t("production.colQty"), class: "text-right" },
	{ key: "total_amount", label: t("production.colTotalCost"), class: "text-right" },
	{ key: "unit_cost", label: t("production.colUnitHpp"), class: "text-right" },
	{ key: "created_by_name", label: t("production.colCreatedBy") },
])

const activeFilterCount = computed(
	() => (dateFrom.value ? 1 : 0) + (dateTo.value ? 1 : 0),
)

const batchProducts = computed(() =>
	products.value.filter(
		(p) =>
			Number(p.is_active ?? 1) === 1 &&
			Number(p.track_stock ?? 0) === 1 &&
			String(p.component_mode || "Auto").trim() === "Batch" &&
			Array.isArray(p.components) &&
			p.components.length > 0,
	),
)

const batchProductOptions = computed(() =>
	batchProducts.value.map((p) => ({
		value: p.name,
		label: p.unit_name ? `${p.product_name} (${p.unit_name})` : p.product_name,
	})),
)

const selectedBatchProduct = computed(
	() => batchProducts.value.find((p) => p.name === form.product) || null,
)

const parsedQty = computed(() => {
	const val = Number(form.qty)
	return Number.isFinite(val) && val > 0 ? roundQty(val) : 0
})

const ingredientPreview = computed(() => {
	const prod = selectedBatchProduct.value
	if (!prod) return []
	const qty = parsedQty.value
	return (prod.components || []).map((comp) => {
		const needed = roundQty(toFiniteNumber(comp.qty, 0) * qty)
		const available = roundQty(toFiniteNumber(comp.current_stock, 0))
		const remaining = roundQty(available - needed)
		const cost = Math.round(needed * toFiniteNumber(comp.hpp, 0))
		return {
			ingredient: comp.ingredient,
			ingredient_name: comp.ingredient_name || comp.ingredient,
			unit_name: comp.unit_name || "",
			needed,
			available,
			remaining,
			cost,
			isShort: qty > 0 && remaining < 0,
		}
	})
})

const hasShortage = computed(() => ingredientPreview.value.some((row) => row.isShort))
const previewTotalCost = computed(() =>
	ingredientPreview.value.reduce((sum, row) => sum + row.cost, 0),
)
const previewUnitHpp = computed(() =>
	parsedQty.value > 0 ? Math.round(previewTotalCost.value / parsedQty.value) : 0,
)

const canSubmitProduction = computed(
	() =>
		Boolean(selectedBatchProduct.value) &&
		parsedQty.value > 0 &&
		(!hasShortage.value || allowNegativeStock.value),
)

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		entries.value = []
		products.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const [prodRows, runRes] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 0 }),
			callMethod("ropi_pos_2.api.inventory.list_production_entries", {
				outlet,
				product: productFilter.value || null,
				date_from: dateFrom.value || null,
				date_to: dateTo.value || null,
			}),
		])
		if (seq !== loadSeq) return
		products.value = Array.isArray(prodRows) ? prodRows : []
		entries.value = Array.isArray(runRes?.items) ? runRes.items : []
	} catch (error) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = error?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

async function loadEntries() {
	const outlet = activeOutlet.value
	if (!outlet) {
		entries.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const runRes = await callMethod("ropi_pos_2.api.inventory.list_production_entries", {
			outlet,
			product: productFilter.value || null,
			date_from: dateFrom.value || null,
			date_to: dateTo.value || null,
		})
		if (seq !== loadSeq) return
		entries.value = Array.isArray(runRes?.items) ? runRes.items : []
	} catch (error) {
		if (seq !== loadSeq) return
		notice.type = "error"
		notice.message = error?.message || t("common.loadFailed")
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

function applyFilters() {
	filterOpen.value = false
	loadEntries()
}

function resetFilters() {
	productFilter.value = ""
	dateFrom.value = ""
	dateTo.value = ""
	filterOpen.value = false
	loadEntries()
}

function openCreateSheet() {
	formError.value = ""
	form.product = batchProducts.value.length === 1 ? batchProducts.value[0].name : ""
	form.qty = 1
	form.posting_date = localTodayIso()
	form.notes = ""
	createOpen.value = true
}

function closeCreateSheet() {
	if (!saving.value) {
		createOpen.value = false
		formError.value = ""
	}
}

async function submitProduction() {
	if (saving.value) return
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	if (!form.product) {
		formError.value = t("production.productRequired")
		return
	}
	if (parsedQty.value <= 0) {
		formError.value = t("production.qtyInvalid")
		return
	}
	if (form.posting_date && form.posting_date > todayIso.value) {
		formError.value = t("production.dateFutureError")
		return
	}
	if (hasShortage.value && !allowNegativeStock.value) {
		formError.value = t("production.shortageWarning")
		return
	}

	const data = {
		product: form.product,
		qty: parsedQty.value,
		notes: String(form.notes || "").trim(),
	}
	if (form.posting_date && form.posting_date !== todayIso.value) {
		data.posting_datetime = `${form.posting_date} 12:00:00`
	}

	saving.value = true
	try {
		const created = await callMethod("ropi_pos_2.api.inventory.create_production_entry", {
			outlet,
			data,
		})
		createOpen.value = false
		notice.type = "success"
		notice.message = t("production.created", { no: created?.entry_no || "" })
		await loadAll()
	} catch (error) {
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		saving.value = false
	}
}

watch(activeOutlet, () => {
	createOpen.value = false
	detailTarget.value = null
	productFilter.value = ""
	loadAll()
})

onMounted(() => {
	loadAll()
})
</script>

<style scoped>
.inventory-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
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
.prod-card {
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
.prod-card:active {
	background: #f8fafc;
}
.prod-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.prod-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.prod-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.qty-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #eaf2fb;
	color: #0070cc;
	font-size: 12px;
	font-weight: 700;
}
.prod-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
}
.prod-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.prod-amounts {
	display: flex;
	flex-direction: column;
	align-items: flex-end;
	gap: 2px;
}
.prod-unit-cost {
	font-size: 12px;
	color: #475569;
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
.cell-primary {
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.loading-box {
	padding: 28px;
	text-align: center;
	color: #475569;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.span-2 {
	grid-column: span 2;
}
.empty-batch-box {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 12px;
	padding: 16px;
	border: 1px dashed var(--border, #cbd5e1);
	border-radius: 10px;
	background: var(--surface-subtle, #f8fafc);
}
.preview-card {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding: 14px;
	border: 1px solid var(--border, #e2e8f0);
	border-radius: 10px;
	background: var(--surface-subtle, #f8fafc);
	min-width: 0;
}
.preview-table-wrap {
	width: 100%;
	max-width: 100%;
	overflow-x: auto;
	-webkit-overflow-scrolling: touch;
}
.section-heading {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--text, #0f172a);
}
.preview-table {
	width: 100%;
	min-width: 440px;
	border-collapse: collapse;
	font-size: 13px;
}
.preview-table th,
.preview-table td {
	padding: 8px 10px;
	border-bottom: 1px solid var(--border, #e2e8f0);
	text-align: left;
}
.preview-table th {
	font-size: 12px;
	color: var(--text-muted, #64748b);
	font-weight: 600;
}
.preview-table .text-right {
	text-align: right;
}
.row-short {
	background: #fef2f2;
}
.text-danger {
	color: #b91c1c;
	font-weight: 700;
}
.preview-summary {
	display: flex;
	justify-content: flex-end;
	gap: 24px;
	padding-top: 6px;
	font-size: 13px;
}
.preview-summary span {
	color: var(--text-muted, #64748b);
	margin-right: 6px;
}
.detail-stack {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.info-card {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding: 14px;
	border: 1px solid var(--border, #e2e8f0);
	border-radius: 10px;
	background: #fff;
}
.info-row {
	display: flex;
	justify-content: space-between;
	gap: 12px;
	font-size: 13px;
}
.info-label {
	color: var(--text-muted, #64748b);
}
.info-val {
	color: var(--text, #0f172a);
	text-align: right;
}
@media (hover: hover) and (pointer: fine) {
	.prod-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
}
@media (max-width: 640px) {
	.form-grid-2 {
		grid-template-columns: 1fr;
	}
	.span-2 {
		grid-column: span 1;
	}
	.preview-summary {
		flex-direction: column;
		gap: 6px;
	}
	.prod-card {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
	}
	.prod-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
	.prod-amounts {
		align-items: flex-start;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
		height: auto;
		min-height: 44px;
		padding-top: 6px;
		padding-bottom: 6px;
	}
}
</style>
