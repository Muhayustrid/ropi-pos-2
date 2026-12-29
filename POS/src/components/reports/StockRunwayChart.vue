<template>
	<div class="runway-card">
		<div class="rw-head">
			<h2 class="rw-title">{{ title }}</h2>
			<span class="rw-badge tabular-nums">{{ visibleItems.length }} barang</span>
		</div>

		<div class="rw-filters">
			<label class="rw-filter-field">
				<span class="rw-filter-label">Kategori grafik</span>
				<select v-model="selectedCategory" class="form-select rw-select" data-runway-category>
					<option value="">Semua</option>
					<option v-for="cat in categoryOptions" :key="cat" :value="cat">{{ cat }}</option>
				</select>
			</label>
			<div class="rw-filter-field">
				<label :for="`${uid}-product`" class="rw-filter-label">Barang grafik</label>
				<SearchableSelect
					:id="`${uid}-product`"
					v-model="selectedProduct"
					:options="productSelectOptions"
					input-class="rw-select"
					empty-label="Semua"
					placeholder="Semua"
					data-runway-product
				/>
			</div>
		</div>

		<EmptyState
			v-if="!visibleItems.length"
			icon="inventory_2"
			title="Belum ada produk untuk grafik"
			message="Pilih kategori lain atau ubah filter untuk melihat estimasi stok habis."
		/>

		<div v-else class="rw-body" data-stock-runway-chart>
			<div class="rw-axis-row">
				<span class="rw-axis-spacer" />
				<div class="rw-axis-ticks tabular-nums">
					<span v-for="tick in dateTicks" :key="tick.iso" class="rw-tick">
						{{ tick.label }}
					</span>
				</div>
			</div>

			<div class="rw-rows">
				<div v-for="row in visibleItems" :key="row.name" class="rw-row">
					<div class="rw-name" :title="row.product_name">{{ row.product_name }}</div>
					<div class="rw-track-wrap" :title="rowTooltip(row)">
						<div class="rw-track">
							<div
								class="rw-bar"
								:class="barToneClass(row)"
								:style="{ width: `${barPct(row)}%` }"
							/>
							<span
								v-if="orderMarkerPct(row) !== null"
								class="rw-marker is-order"
								:style="{ left: `${orderMarkerPct(row)}%` }"
								title="Batas pesan paling lambat"
							/>
							<span
								v-if="stockoutMarkerPct(row) !== null"
								class="rw-marker is-stockout"
								:style="{ left: `${stockoutMarkerPct(row)}%` }"
								title="Perkiraan stok habis"
							/>
							<span
								v-if="exceedsHorizon(row)"
								class="rw-overflow-arrow"
								aria-hidden="true"
							>
								›
							</span>
						</div>
					</div>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import { formatShortDayMonth } from "@/utils/reportFormat"

const uid = useId()
const HORIZON_DAYS = 30

const props = defineProps({
	title: { type: String, default: "Prediksi habis" },
	items: { type: Array, default: () => [] },
	baseDate: { type: String, default: "" },
	leadTimeDays: { type: Number, default: 5 },
})

const selectedCategory = ref("")
const selectedProduct = ref("")

const categoryOptions = computed(() => {
	const set = new Set()
	for (const item of props.items || []) {
		if (item.category_name) set.add(item.category_name)
	}
	return [...set].sort((a, b) => a.localeCompare(b))
})

const productOptions = computed(() => {
	const list = props.items || []
	if (!selectedCategory.value) return list
	return list.filter((item) => item.category_name === selectedCategory.value)
})

const productSelectOptions = computed(() =>
	productOptions.value.map((prod) => ({
		value: prod.name,
		label: prod.product_name,
		searchText: [prod.sku, prod.product_name, prod.category_name].filter(Boolean).join(" "),
	})),
)

watch(selectedCategory, () => {
	if (selectedProduct.value && !productOptions.value.some((p) => p.name === selectedProduct.value)) {
		selectedProduct.value = ""
	}
})

const visibleItems = computed(() => {
	let list = productOptions.value
	if (selectedProduct.value) {
		list = list.filter((item) => item.name === selectedProduct.value)
	}
	return list.slice(0, 8)
})

const dateTicks = computed(() => {
	const base = parseBaseDate(props.baseDate)
	const offsets = [0, 7, 14, 21, 28]
	return offsets.map((off) => {
		const dt = new Date(base.getTime())
		dt.setDate(dt.getDate() + off)
		const iso = toIsoDate(dt)
		return { iso, label: formatShortDayMonth(iso) }
	})
})

function parseBaseDate(raw) {
	const m = String(raw || "").match(/^(\d{4})-(\d{2})-(\d{2})/)
	if (m) return new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3]))
	const now = new Date()
	return new Date(now.getFullYear(), now.getMonth(), now.getDate())
}

function toIsoDate(dt) {
	const y = dt.getFullYear()
	const m = String(dt.getMonth() + 1).padStart(2, "0")
	const d = String(dt.getDate()).padStart(2, "0")
	return `${y}-${m}-${d}`
}

function barPct(row) {
	if (row.status === "out") return 4
	if (row.days_of_stock === null || row.days_of_stock === undefined) return 100
	return Math.max(5, Math.min(100, (Number(row.days_of_stock) / HORIZON_DAYS) * 100))
}

function exceedsHorizon(row) {
	return row.days_of_stock === null || row.days_of_stock === undefined || Number(row.days_of_stock) > HORIZON_DAYS
}

function orderMarkerPct(row) {
	if (row.days_to_order === null || row.days_to_order === undefined) return null
	const d = Number(row.days_to_order)
	if (d <= 0 || d >= HORIZON_DAYS) return null
	return (d / HORIZON_DAYS) * 100
}

function stockoutMarkerPct(row) {
	if (row.days_of_stock === null || row.days_of_stock === undefined) return null
	const d = Number(row.days_of_stock)
	if (d <= 0 || d >= HORIZON_DAYS) return null
	return (d / HORIZON_DAYS) * 100
}

function barToneClass(row) {
	if (row.status === "out" || row.status === "critical") return "tone-danger"
	if (row.status === "reorder") return "tone-warning"
	if (row.status === "no_sales") return "tone-slate"
	return "tone-primary"
}

function rowTooltip(row) {
	if (row.status === "out") return `${row.product_name}: Stok habis`
	if (row.days_of_stock === null || row.days_of_stock === undefined) {
		return `${row.product_name}: Belum ada penjualan pada periode analisis`
	}
	return `${row.product_name}: Estimasi habis ${row.days_of_stock} hari (${row.predicted_stockout_date || "-"})`
}
</script>

<style scoped>
.runway-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px 22px;
	display: flex;
	flex-direction: column;
	gap: 14px;
	min-width: 0;
}
.rw-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
}
.rw-title {
	margin: 0;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.rw-badge {
	padding: 4px 11px;
	border-radius: 999px;
	background: #e6f2ff;
	color: #0066cc;
	font-size: 12px;
	font-weight: 600;
}
.rw-filters {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 180px));
	gap: 10px;
}
.rw-filter-field {
	display: flex;
	flex-direction: column;
	gap: 5px;
}
.rw-filter-label {
	font-size: 12px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.rw-select,
:deep(.rw-select) {
	height: 38px;
	padding: 0 34px 0 12px;
	border-radius: 10px;
	border: 1px solid #e2e8f0;
	background-color: #f1f5f9;
	color: var(--v2-ink, #0f172a);
	font-size: 13.5px;
	font-weight: 600;
	cursor: pointer;
}
:deep(.rw-select) {
	padding-right: 34px;
	cursor: text;
}
:deep(.rw-select.has-clear) {
	padding-right: 58px;
}
.rw-body {
	display: flex;
	flex-direction: column;
	gap: 10px;
	margin-top: 2px;
}
.rw-axis-row {
	display: grid;
	grid-template-columns: 150px minmax(0, 1fr);
	align-items: center;
	gap: 14px;
}
.rw-axis-ticks {
	display: flex;
	justify-content: space-between;
	font-size: 11px;
	color: #64748b;
}
.rw-rows {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.rw-row {
	display: grid;
	grid-template-columns: 150px minmax(0, 1fr);
	align-items: center;
	gap: 14px;
}
.rw-name {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #1e293b);
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.rw-track-wrap {
	position: relative;
	padding: 6px 0;
}
.rw-track {
	position: relative;
	height: 8px;
	border-radius: 999px;
	background: #edf2f7;
}
.rw-bar {
	height: 100%;
	border-radius: 999px;
	transition: width 0.2s ease;
}
.rw-bar.tone-primary {
	background: #0070cc;
}
.rw-bar.tone-warning {
	background: #f59e0b;
}
.rw-bar.tone-danger {
	background: #dc2626;
}
.rw-bar.tone-slate {
	background: #94a3b8;
}
.rw-marker {
	position: absolute;
	top: -7px;
	width: 2px;
	height: 22px;
	border-radius: 2px;
}
.rw-marker.is-order {
	background: #0070cc;
}
.rw-marker.is-stockout {
	background: #10b981;
}
.rw-overflow-arrow {
	position: absolute;
	right: -2px;
	top: -8px;
	font-size: 16px;
	line-height: 1;
	font-weight: 700;
	color: #0070cc;
}

@media (max-width: 640px) {
	.rw-filters {
		grid-template-columns: 1fr;
	}
	.rw-axis-row,
	.rw-row {
		grid-template-columns: 112px minmax(0, 1fr);
		gap: 10px;
	}
}
</style>
