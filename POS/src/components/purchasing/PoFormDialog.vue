<template>
	<FormPageSheet
		data-po-sheet
		:title="reviseMode ? t('purchasing.revisePoTitle') : form.name ? t('purchasing.editPo') : t('purchasing.createPo')"
		:busy="submitting"
		@close="emit('close')"
	>
		<template v-if="form.name" #title-meta>
			<span v-if="savedPoNo" class="po-no-pill tabular-nums">{{ savedPoNo }}</span>
			<StatusBadge
				:label="reviseMode ? t('purchasing.statusOrdered') : t('purchasing.statusDraft')"
				:tone="reviseMode ? 'info' : 'gray'"
			/>
		</template>

		<template #actions>
			<button
				v-if="!reviseMode && form.name"
				type="button"
				class="btn btn-outline action-btn danger-outline"
				data-po-delete-draft
				:disabled="submitting"
				@click="emit('delete-po', { name: form.name, po_no: savedPoNo })"
			>
				<span class="ms" aria-hidden="true">delete</span>
				<span>{{ t("purchasing.poDelete") }}</span>
			</button>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				data-po-cancel-sheet
				:disabled="submitting"
				@click="emit('close')"
			>
				{{ t("common.cancel") }}
			</button>
			<button
				v-if="reviseMode"
				type="button"
				class="btn btn-primary action-btn"
				data-po-save-revision
				:disabled="submitting"
				@click="handleSave"
			>
				<span class="ms" aria-hidden="true">save</span>
				<span>
					{{ submitting && submittingMode === "revise" ? t("purchasing.savingRevision") : t("purchasing.saveRevision") }}
				</span>
			</button>
			<button
				v-else-if="canOrderDirectly"
				type="button"
				class="btn btn-order-confirm action-btn"
				data-po-order-now
				:disabled="submitting"
				@click="handleOrderNow"
			>
				<span class="ms" aria-hidden="true">check_circle</span>
				<span>
					{{ submitting && submittingMode === "order" ? t("purchasing.orderingPo") : t("purchasing.orderNow") }}
				</span>
			</button>
			<button
				v-else
				type="button"
				class="btn btn-primary action-btn"
				data-po-save-draft
				:disabled="submitting"
				@click="handleSave"
			>
				<span class="ms" aria-hidden="true">save</span>
				<span>
					{{ submitting && submittingMode === "draft" ? t("purchasing.savingPo") : t("purchasing.saveDraft") }}
				</span>
			</button>
		</template>

		<form
			:id="`${uid}-po-form`"
			data-po-form
			class="dialog-form"
			@submit.prevent="handlePrimaryAction"
		>
			<fieldset :disabled="submitting" class="dialog-fieldset">
				<NoticeBanner
					v-if="formSuccess"
					type="success"
					:inline="true"
					data-po-saved-banner
					:message="formSuccess"
					@close="emit('clear-success')"
				/>

				<NoticeBanner
					v-if="displayError"
					type="error"
					:inline="true"
					:message="displayError"
					@close="localError = ''; emit('clear-error')"
				/>

				<NoticeBanner
					v-if="suppliersLoadError"
					type="error"
					:inline="true"
					:dismissible="false"
					:message="suppliersLoadError"
				/>

				<NoticeBanner
					v-if="productsLoadError"
					type="error"
					:inline="true"
					:dismissible="false"
					:message="productsLoadError"
				/>

				<NoticeBanner
					v-if="hqCatalogError"
					type="warning"
					:inline="true"
					:dismissible="false"
					data-hq-catalog-error
					:message="t('purchasing.hqCatalogOfflineWarning', { error: hqCatalogError })"
				/>

				<NoticeBanner
					v-if="missingHqCodeNames.length"
					type="warning"
					:inline="true"
					:dismissible="false"
					data-hq-missing-code-warning
					:message="t('purchasing.hqMissingCodeWarning', { items: missingHqCodeNames.join(', ') })"
				/>

				<div class="form-grid-3">
					<div class="form-field">
						<label :for="`${uid}-supplier`" class="form-label">
							{{ t("purchasing.supplierLabel") }} <span class="required">*</span>
						</label>
						<select
							:id="`${uid}-supplier`"
							v-model="form.supplier"
							class="form-input form-select field-control"
							data-po-supplier
							:disabled="reviseMode"
						>
							<option value="">{{ t("purchasing.selectSupplier") }}</option>
							<option
								v-if="fallbackSupplier"
								:value="fallbackSupplier.name"
							>
								{{ fallbackSupplier.label }}
							</option>
							<option
								v-for="sup in activeSuppliers"
								:key="sup.name"
								:value="sup.name"
							>
								{{ formatSupplierOption(sup) }}
							</option>
						</select>
					</div>

					<div class="form-field">
						<label :for="`${uid}-order-date`" class="form-label">
							{{ t("purchasing.orderDateLabel") }} <span class="required">*</span>
						</label>
						<input
							:id="`${uid}-order-date`"
							v-model="form.order_date"
							type="date"
							:max="maxToday"
							class="form-input field-control"
							data-po-order-date
						/>
					</div>

					<div class="form-field">
						<label :for="`${uid}-expected-date`" class="form-label">
							{{ t("purchasing.expectedDateLabel") }}
						</label>
						<input
							:id="`${uid}-expected-date`"
							v-model="form.expected_date"
							type="date"
							:min="form.order_date || undefined"
							class="form-input field-control"
							data-po-expected-date
						/>
					</div>
				</div>

				<div v-if="showHqWarehouseField" class="form-field">
					<label :for="`${uid}-hq-warehouse`" class="form-label">
						{{ t("purchasing.hqWarehouseLabel") }}
						<span v-if="hqWarehouses.length" class="required">*</span>
					</label>
					<select
						:id="`${uid}-hq-warehouse`"
						v-model="form.hq_warehouse"
						class="form-input form-select field-control"
						data-po-hq-warehouse
						:disabled="hqWarehouseLoading"
					>
						<option value="">
							{{
								hqWarehouseLoading
									? t("purchasing.hqWarehouseLoading")
									: t("purchasing.selectHqWarehouse")
							}}
						</option>
						<option
							v-if="fallbackHqWarehouse"
							:value="fallbackHqWarehouse"
						>
							{{ fallbackHqWarehouse }}
						</option>
						<option
							v-for="wh in hqWarehouses"
							:key="wh.name"
							:value="wh.name"
						>
							{{ wh.warehouse_name || wh.name }}
						</option>
					</select>
				</div>

				<div class="form-field">
					<label :for="`${uid}-notes`" class="form-label">
						{{ t("purchasing.notesLabel") }}
					</label>
					<textarea
						:id="`${uid}-notes`"
						v-model="form.notes"
						rows="2"
						class="form-input form-textarea"
						data-po-notes
						:placeholder="t('purchasing.notesPlaceholder')"
					/>
				</div>

				<div class="items-section">
					<div class="items-head">
						<h3 class="section-heading">{{ t("purchasing.itemsHeading") }}</h3>
					</div>

					<p v-if="!form.items.length" class="empty-rows-hint" data-po-empty-items>
						{{ t("purchasing.emptyItemsHint") }}
					</p>

					<div v-for="(row, idx) in form.items" :key="row.key" class="item-row-card">
						<div class="item-row-grid">
							<div class="form-field">
								<label :for="`${uid}-prod-${row.key}`" class="form-label">
									{{ t("purchasing.colProduct") }}
								</label>
								<SearchableSelect
									:id="`${uid}-prod-${row.key}`"
									:model-value="resolveRowSelectValue(row)"
									:options="rowProductOptions(row)"
									:placeholder="
										hqCatalogLoading
											? t('purchasing.hqCatalogLoading')
											: t('purchasing.selectProduct')
									"
									:disabled="hqCatalogLoading"
									:data-po-row-product="idx"
									@update:model-value="(val) => handleRowSelectChange(row, val)"
								/>
							</div>

							<div class="form-field">
								<label :for="`${uid}-qty-${row.key}`" class="form-label">
									{{ t("purchasing.qtyLabel") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-qty-${row.key}`"
									v-model="row.qty"
									class="field-control"
									:data-po-row-qty="idx"
								/>
							</div>

							<div class="form-field">
								<span class="form-label">{{ t("purchasing.colUnit") }}</span>
								<div class="readonly-metric unit-metric" :data-po-row-unit="idx">
									{{ resolveRowUnit(row) || "-" }}
								</div>
							</div>

							<div class="form-field">
								<div class="cost-label-row">
									<label :for="`${uid}-cost-${row.key}`" class="form-label">
										{{ t("purchasing.unitCostLabel") }}
									</label>
									<span
										v-if="isRowCostLocked(row)"
										class="hq-price-pill"
										:data-po-row-cost-locked="idx"
									>
										{{ t("purchasing.hqPriceLockedHint") }}
									</span>
								</div>
								<IndonesianNumberInput
									:id="`${uid}-cost-${row.key}`"
									v-model="row.unit_cost"
									:readonly="isRowCostLocked(row)"
									:class="['field-control', { 'is-locked-cost': isRowCostLocked(row) }]"
									:data-po-row-cost="idx"
								/>
							</div>

							<div class="form-field">
								<span class="form-label">{{ t("purchasing.colLineTotal") }}</span>
								<div class="readonly-metric tabular-nums" :data-po-row-total="idx">
									{{ formatRupiah(rowLineTotal(row)) }}
								</div>
							</div>

							<button
								type="button"
								class="btn btn-outline btn-icon control-btn danger-outline"
								:data-po-remove-row="idx"
								:aria-label="t('purchasing.removeRow', { index: idx + 1 })"
								@click="removeRow(idx)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</div>

					<div class="items-add-footer" data-po-add-row-footer>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-po-add-row
							@click="addRow"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("purchasing.addRow") }}</span>
						</button>
					</div>

					<div class="total-bar">
						<span>{{ t("purchasing.grandTotalLabel") }}</span>
						<strong class="tabular-nums" data-po-grand-total>
							{{ formatRupiah(grandTotal) }}
						</strong>
					</div>
				</div>
			</fieldset>
		</form>
	</FormPageSheet>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"
import { parseStrictNumber, toFiniteNumber } from "@/utils/inventoryHelpers"
import { computeLineTotal, isIsoDate, todayIsoDate } from "@/utils/purchasingHelpers"

const props = defineProps({
	initialPo: { type: Object, default: null },
	reviseMode: { type: Boolean, default: false },
	suppliers: { type: Array, default: () => [] },
	products: { type: Array, default: () => [] },
	submitting: { type: Boolean, default: false },
	submittingMode: { type: String, default: "" },
	formError: { type: String, default: "" },
	formSuccess: { type: String, default: "" },
	suppliersLoadError: { type: String, default: "" },
	productsLoadError: { type: String, default: "" },
})

const emit = defineEmits(["submit", "order", "delete-po", "close", "clear-error", "clear-success"])

const auth = useAuthStore()
const uid = useId()
const localError = ref("")
const hqCatalogItems = ref([])
const hqCatalogLoading = ref(false)
const hqCatalogError = ref("")
const hqWarehouses = ref([])
const hqWarehouseLoading = ref(false)
const maxToday = computed(() => todayIsoDate())
let nextKey = 1
let hqCatalogSeq = 0

const form = reactive(buildInitialForm(props.initialPo))
const savedPoNo = ref(props.initialPo?.po_no || "")
const savedSnapshot = ref(props.initialPo?.name ? serializeForm(form) : "")

const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const isHqBridgeActive = computed(() => {
	const mode = String(auth.activeOutlet?.hq_bridge_mode || "Off").trim()
	return mode === "Remote REST API" || mode === "Same-Site"
})

const displayError = computed(() => localError.value || props.formError)
const activeSuppliers = computed(() =>
	props.suppliers.filter((sup) => Number(sup.is_active) === 1),
)
const suppliersById = computed(() =>
	Object.fromEntries(props.suppliers.map((sup) => [sup.name, sup])),
)
const productsById = computed(() =>
	Object.fromEntries(props.products.map((prod) => [prod.name, prod])),
)
const hqItemsByCode = computed(() =>
	Object.fromEntries(
		hqCatalogItems.value.map((item) => [String(item.hq_item_code || "").trim().toLowerCase(), item]),
	),
)
const hqItemsByLocalProduct = computed(() => {
	const map = {}
	for (const item of hqCatalogItems.value) {
		if (item.local_product?.name) {
			map[item.local_product.name] = item
		}
	}
	return map
})

const isDirty = computed(() => !form.name || serializeForm(form) !== savedSnapshot.value)
const canOrderDirectly = computed(
	() => Boolean(form.name) && !isDirty.value && (props.initialPo?.status || "Draft") === "Draft",
)

const fallbackSupplier = computed(() => {
	const name = props.initialPo?.supplier
	if (!name || activeSuppliers.value.some((sup) => sup.name === name)) {
		return null
	}
	const known = suppliersById.value[name]
	const baseLabel = known?.supplier_name || props.initialPo?.supplier_name || name
	const label = props.suppliersLoadError
		? baseLabel
		: `${baseLabel} ${t("common.inactiveSuffix")}`
	return { name, label }
})

const selectedSupplier = computed(() =>
	form.supplier ? suppliersById.value[form.supplier] || null : null,
)
const isHqCatalogMode = computed(
	() => Boolean(Number(selectedSupplier.value?.is_hq_supplier)) && isHqBridgeActive.value,
)
const showHqWarehouseField = computed(
	() => isHqCatalogMode.value || Boolean(String(form.hq_warehouse || "").trim()),
)
const fallbackHqWarehouse = computed(() => {
	const current = String(form.hq_warehouse || "").trim()
	if (!current) return ""
	return hqWarehouses.value.some((wh) => wh.name === current) ? "" : current
})
const useHqCatalogDropdown = computed(
	() => isHqCatalogMode.value && hqCatalogItems.value.length > 0,
)
const selectableLocalProducts = computed(() => {
	if (isHqCatalogMode.value && hqCatalogError.value) {
		const linked = props.products.filter((prod) => String(prod.hq_item_code || "").trim())
		return linked.length ? linked : props.products
	}
	return props.products
})

const baseProductOptions = computed(() => {
	if (useHqCatalogDropdown.value) {
		return hqCatalogItems.value.map((item) => ({
			value: `hq:${item.hq_item_code}`,
			label: formatHqCatalogOption(item),
			searchText: [
				item.hq_item_code,
				item.item_name,
				item.stock_uom,
				item.local_product?.sku,
			]
				.filter(Boolean)
				.join(" "),
		}))
	}
	return selectableLocalProducts.value.map((prod) => ({
		value: prod.name,
		label: formatProductOption(prod),
		searchText: [prod.sku, prod.barcode, prod.hq_item_code, prod.product_name]
			.filter(Boolean)
			.join(" "),
	}))
})

function rowProductOptions(row) {
	if (!showFallbackOption(row)) return baseProductOptions.value
	const val = resolveRowSelectValue(row)
	return [
		{ value: val, label: row.fallbackName || row.hq_item_code || row.product },
		...baseProductOptions.value,
	]
}

const missingHqCodeNames = computed(() => {
	if (!Number(selectedSupplier.value?.is_hq_supplier)) {
		return []
	}
	const seen = new Set()
	const missing = []
	for (const row of form.items) {
		if (String(row.hq_item_code || "").trim()) continue
		if (!row.product || seen.has(row.product)) continue
		seen.add(row.product)
		const prod = productsById.value[row.product]
		const code = prod ? String(prod.hq_item_code || "").trim() : String(row.fallbackHqCode || "").trim()
		if (!code) {
			missing.push(prod?.product_name || row.fallbackName || row.product)
		}
	}
	return missing
})

const grandTotal = computed(() =>
	form.items.reduce((sum, row) => sum + rowLineTotal(row), 0),
)

watch(
	activeSuppliers,
	(list) => {
		if (!form.name && !props.initialPo?.name && !form.supplier && list.length === 1) {
			form.supplier = list[0].name
		}
	},
	{ immediate: true },
)

watch(
	() => [isHqCatalogMode.value, activeOutlet.value],
	async ([hqMode, outlet]) => {
		hqCatalogSeq += 1
		const seq = hqCatalogSeq
		if (!hqMode || !outlet) {
			hqCatalogItems.value = []
			hqCatalogError.value = ""
			hqCatalogLoading.value = false
			hqWarehouses.value = []
			hqWarehouseLoading.value = false
			if (!Number(selectedSupplier.value?.is_hq_supplier)) {
				form.hq_warehouse = ""
			}
			for (const row of form.items) {
				if (!row.product && row.hq_item_code) {
					row.hq_item_code = ""
					row.hqUnitName = ""
				}
			}
			return
		}
		hqCatalogLoading.value = true
		hqWarehouseLoading.value = true
		hqCatalogError.value = ""
		const [catalogRes, whRes] = await Promise.allSettled([
			callMethod("ropi_pos_2.api.catalog.list_hq_catalog_items", {
				outlet,
				limit: 500,
			}),
			callMethod("ropi_pos_2.api.purchasing.list_hq_warehouses", {
				outlet,
			}),
		])
		if (seq !== hqCatalogSeq) return
		if (catalogRes.status === "fulfilled") {
			hqCatalogItems.value = Array.isArray(catalogRes.value?.items) ? catalogRes.value.items : []
			hqCatalogError.value = catalogRes.value?.error || ""
			for (const row of form.items) {
				const matchedHq = resolveRowHqItem(row)
				if (!matchedHq) continue
				if (!row.hqUnitName && matchedHq.stock_uom) {
					row.hqUnitName = matchedHq.stock_uom
				}
				const rate = toFiniteNumber(matchedHq.hq_rate, 0)
				if (rate > 0 && !(toFiniteNumber(row.unit_cost, 0) > 0)) {
					row.unit_cost = rate
				}
			}
		} else {
			hqCatalogItems.value = []
			hqCatalogError.value = catalogRes.reason?.message || t("common.loadFailed")
		}
		if (whRes.status === "fulfilled" && Array.isArray(whRes.value?.warehouses)) {
			hqWarehouses.value = whRes.value.warehouses
		} else {
			hqWarehouses.value = []
		}
		hqCatalogLoading.value = false
		hqWarehouseLoading.value = false
	},
	{ immediate: true },
)

watch(
	() => props.initialPo,
	(po) => {
		if (!po?.name) return
		form.name = po.name
		savedPoNo.value = po.po_no || po.name
		savedSnapshot.value = serializeForm(form)
	},
)

function serializeForm(state) {
	return JSON.stringify({
		supplier: String(state.supplier || ""),
		order_date: String(state.order_date || ""),
		expected_date: String(state.expected_date || ""),
		hq_warehouse: String(state.hq_warehouse || ""),
		notes: String(state.notes || "").trim(),
		items: state.items.map((row) => ({
			product: String(row.product || ""),
			hq_item_code: String(row.hq_item_code || ""),
			qty: String(row.qty ?? ""),
			unit_cost: String(row.unit_cost ?? ""),
		})),
	})
}

function buildInitialForm(po) {
	if (!po) {
		return {
			name: "",
			supplier: "",
			order_date: todayIsoDate(),
			expected_date: "",
			hq_warehouse: "",
			notes: "",
			items: [makeRow()],
		}
	}
	const rows = Array.isArray(po.items) && po.items.length
		? po.items.map((item) => ({
				key: nextKey++,
				product: item.product || "",
				hq_item_code: item.hq_item_code || "",
				hqUnitName: "",
				qty: toFiniteNumber(item.qty, 0),
				unit_cost: toFiniteNumber(item.unit_cost, 0),
				fallbackName: item.item_name_snapshot || item.product || "",
				fallbackHqCode: item.hq_item_code || "",
			}))
		: [makeRow()]
	return {
		name: po.name || "",
		supplier: po.supplier || "",
		order_date: po.order_date || todayIsoDate(),
		expected_date: po.expected_date || "",
		hq_warehouse: po.hq_warehouse || "",
		notes: po.notes || "",
		items: rows,
	}
}

function makeRow() {
	return {
		key: nextKey++,
		product: "",
		hq_item_code: "",
		hqUnitName: "",
		qty: "",
		unit_cost: "",
		fallbackName: "",
		fallbackHqCode: "",
	}
}

function formatSupplierOption(sup) {
	return Number(sup.is_hq_supplier) ? `${sup.supplier_name} (${t("purchasing.hqBadge")})` : sup.supplier_name
}

function formatProductOption(prod) {
	const unit = String(prod?.unit_name || "").trim()
	return unit ? `${prod.product_name} (${unit})` : prod.product_name
}

function formatHqCatalogOption(item) {
	return String(item?.item_name || item?.hq_item_code || "").trim()
}

function resolveRowHqItem(row) {
	const codeKey = String(row.hq_item_code || "").trim().toLowerCase()
	if (codeKey && hqItemsByCode.value[codeKey]) {
		return hqItemsByCode.value[codeKey]
	}
	if (row.product && hqItemsByLocalProduct.value[row.product]) {
		return hqItemsByLocalProduct.value[row.product]
	}
	return null
}

function isRowCostLocked(row) {
	if (!isHqCatalogMode.value) return false
	const hqItem = resolveRowHqItem(row)
	return Boolean(hqItem && Number(hqItem.hq_rate) > 0)
}

function resolveRowSelectValue(row) {
	if (useHqCatalogDropdown.value) {
		const codeKey = String(row.hq_item_code || "").trim().toLowerCase()
		if (codeKey && hqItemsByCode.value[codeKey]) {
			return `hq:${hqItemsByCode.value[codeKey].hq_item_code}`
		}
		if (row.product && hqItemsByLocalProduct.value[row.product]) {
			return `hq:${hqItemsByLocalProduct.value[row.product].hq_item_code}`
		}
		if (row.hq_item_code) {
			return `hq:${row.hq_item_code}`
		}
		return row.product || ""
	}
	return row.product || ""
}

function resolveRowUnit(row) {
	if (row.hqUnitName) {
		return row.hqUnitName
	}
	if (row.product && productsById.value[row.product]) {
		const prod = productsById.value[row.product]
		return prod.purchase_uom || prod.unit_name || ""
	}
	const codeKey = String(row.hq_item_code || "").trim().toLowerCase()
	if (codeKey && hqItemsByCode.value[codeKey]?.stock_uom) {
		return hqItemsByCode.value[codeKey].stock_uom
	}
	return ""
}

function showFallbackOption(row) {
	const val = resolveRowSelectValue(row)
	if (!val) return false
	if (useHqCatalogDropdown.value) {
		if (val.startsWith("hq:")) {
			return !hqItemsByCode.value[val.slice(3).toLowerCase()]
		}
		return true
	}
	return !selectableLocalProducts.value.some((prod) => prod.name === val)
}

function handleRowSelectChange(row, rawValue) {
	const value = String(rawValue || "")
	if (!value) {
		row.product = ""
		row.hq_item_code = ""
		row.hqUnitName = ""
		row.fallbackName = ""
		row.fallbackHqCode = ""
		return
	}
	if (value.startsWith("hq:")) {
		const code = value.slice(3)
		const hqItem = hqItemsByCode.value[code.toLowerCase()]
		if (hqItem) {
			row.product = hqItem.local_product?.name || ""
			row.hq_item_code = hqItem.hq_item_code
			row.hqUnitName = hqItem.stock_uom || ""
			row.unit_cost = toFiniteNumber(hqItem.hq_rate, 0)
			row.fallbackName = ""
			row.fallbackHqCode = ""
		}
		return
	}
	row.product = value
	row.hqUnitName = ""
	const prod = productsById.value[value]
	if (prod) {
		row.hq_item_code = String(prod.hq_item_code || "").trim()
		const stockUnit = String(prod.unit_name || "").trim().toLowerCase()
		const purchaseUom = String(prod.purchase_uom || "").trim()
		const usesPurchaseUom = Boolean(
			purchaseUom && (!stockUnit || purchaseUom.toLowerCase() !== stockUnit),
		)
		const rawCf = toFiniteNumber(prod.purchase_conversion_factor, 1)
		const cf = usesPurchaseUom && rawCf > 0 ? rawCf : 1
		const baseHpp = toFiniteNumber(prod.hpp, 0)
		row.unit_cost = cf === 1 ? baseHpp : Math.round(baseHpp * cf)
		row.fallbackName = ""
		row.fallbackHqCode = ""
	}
}

function rowLineTotal(row) {
	const qty = parseStrictNumber(row.qty, { allowZero: false })
	const cost = parseStrictNumber(row.unit_cost, { allowZero: true })
	if (qty === null || cost === null) return 0
	return computeLineTotal(qty, cost)
}

function addRow() {
	form.items.push(makeRow())
}

function removeRow(index) {
	if (index >= 0 && index < form.items.length) {
		form.items.splice(index, 1)
	}
}

function handlePrimaryAction() {
	if (!props.reviseMode && canOrderDirectly.value) {
		handleOrderNow()
		return
	}
	handleSave()
}

function handleOrderNow() {
	if (!form.name || props.submitting) return
	localError.value = ""
	emit("order", form.name)
}

function handleSave() {
	localError.value = ""
	if (!form.supplier) {
		localError.value = t("purchasing.supplierRequired")
		return
	}
	if (isHqCatalogMode.value && hqWarehouses.value.length > 0 && !String(form.hq_warehouse || "").trim()) {
		localError.value = t("purchasing.hqWarehouseRequired")
		return
	}
	if (!isIsoDate(form.order_date)) {
		localError.value = t("purchasing.orderDateRequired")
		return
	}
	if (form.order_date > todayIsoDate()) {
		localError.value = t("purchasing.orderDateFutureError")
		return
	}
	if (form.expected_date) {
		if (!isIsoDate(form.expected_date)) {
			localError.value = t("purchasing.expectedDateInvalid")
			return
		}
		if (form.expected_date < form.order_date) {
			localError.value = t("purchasing.expectedDateOrderError")
			return
		}
	}
	if (!form.items.length) {
		localError.value = t("purchasing.itemsRequired")
		return
	}
	const items = []
	for (let i = 0; i < form.items.length; i += 1) {
		const row = form.items[i]
		const index = i + 1
		const hasProduct = Boolean(String(row.product || "").trim())
		const hasHqCode = Boolean(String(row.hq_item_code || "").trim())
		if (!hasProduct && !hasHqCode) {
			localError.value = t("purchasing.rowProductRequired", { index })
			return
		}
		const qty = parseStrictNumber(row.qty, { allowZero: false })
		if (qty === null) {
			localError.value = t("purchasing.rowQtyInvalid", { index })
			return
		}
		const unitCost = parseStrictNumber(row.unit_cost, { allowZero: true })
		if (unitCost === null) {
			localError.value = t("purchasing.rowCostInvalid", { index })
			return
		}
		items.push(
			hasProduct
				? { product: row.product, qty, unit_cost: unitCost }
				: { hq_item_code: row.hq_item_code, qty, unit_cost: unitCost },
		)
	}
	const hqWarehouse = String(form.hq_warehouse || "").trim()
	emit("submit", {
		...(form.name ? { name: form.name } : {}),
		supplier: form.supplier,
		order_date: form.order_date,
		expected_date: form.expected_date || null,
		...(hqWarehouse ? { hq_warehouse: hqWarehouse } : {}),
		notes: String(form.notes || "").trim(),
		items,
	})
}
</script>

<style scoped>
.po-no-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 6px;
	background: #f1f5f9;
	font-size: 12.5px;
	font-weight: 600;
	color: #334155;
}
.items-add-footer {
	display: flex;
	justify-content: flex-start;
	align-items: center;
	padding-top: 2px;
}
.btn-order-confirm {
	background: #16a34a;
	color: #ffffff;
	border: 1px solid #16a34a;
}
.btn-order-confirm:hover:not(:disabled) {
	background: #15803d;
	border-color: #15803d;
}
.btn-order-confirm:disabled {
	opacity: 0.6;
	cursor: not-allowed;
}
.dialog-form,
.dialog-fieldset {
	display: flex;
	flex-direction: column;
	gap: 14px;
	border: 0;
	padding: 0;
	margin: 0;
	min-width: 0;
}
.form-grid-3 {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.cost-label-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px;
}
.hq-price-pill {
	display: inline-flex;
	align-items: center;
	padding: 1px 6px;
	border-radius: 999px;
	background: #eff6ff;
	border: 1px solid #bfdbfe;
	color: #1d4ed8;
	font-size: 10.5px;
	font-weight: 700;
	line-height: 1.4;
}
:deep(.is-locked-cost) {
	background: #f1f5f9;
	color: #334155;
	cursor: not-allowed;
}
.items-section {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 14px;
}
.items-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	margin-bottom: 12px;
}
.section-heading {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.02em;
	color: var(--v2-muted, #64748b);
	text-transform: uppercase;
}
.empty-rows-hint {
	margin: 0 0 10px;
	padding: 16px;
	border: 1px dashed var(--v2-border, #cbd5e1);
	border-radius: 10px;
	text-align: center;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.item-row-card {
	padding: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	margin-bottom: 10px;
}
.item-row-grid {
	display: grid;
	grid-template-columns: minmax(180px, 1.5fr) minmax(88px, 0.7fr) minmax(72px, 0.5fr) minmax(130px, 1fr) minmax(120px, 0.85fr) auto;
	gap: 10px;
	align-items: end;
}
.readonly-metric {
	min-height: 44px;
	padding: 10px 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	background: var(--v2-surface, #ffffff);
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	display: flex;
	align-items: center;
}
.unit-metric {
	background: #f1f5f9;
	color: #334155;
	font-weight: 600;
}
.total-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 12px 14px;
	border-radius: 10px;
	background: var(--primary-light, #e6f1fb);
	color: var(--primary-dark, #005ba6);
	font-size: 14px;
}
.action-btn,
.control-btn,
.field-control {
	min-height: 40px;
}
.action-btn {
	gap: 6px;
}
.control-btn {
	min-width: 44px;
	min-height: 44px;
	justify-content: center;
}
.danger-outline {
	color: var(--danger-text, #b91c1c);
	border-color: #fecaca;
}
.required {
	color: var(--danger-text, #b91c1c);
}

@media (max-width: 900px) {
	.form-grid-3 {
		grid-template-columns: 1fr;
	}
	.item-row-grid {
		grid-template-columns: 1fr;
	}
}
</style>
