<template>
	<CashierDialog
		form-sheet
		size="large"
		:busy="submitting"
		:title="form.name ? t('purchasing.editPo') : t('purchasing.createPo')"
		@close="!submitting && emit('close')"
	>
		<form
			:id="`${uid}-po-form`"
			data-po-form
			class="dialog-form"
			@submit.prevent="handleSubmit"
		>
			<fieldset :disabled="submitting" class="dialog-fieldset">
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
							class="form-input field-control"
							data-po-expected-date
						/>
					</div>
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

					<div v-for="(row, idx) in form.items" :key="row.key" class="item-row-card">
						<div class="item-row-grid">
							<div class="form-field">
								<label :for="`${uid}-prod-${row.key}`" class="form-label">
									{{ t("purchasing.colProduct") }}
								</label>
								<select
									:id="`${uid}-prod-${row.key}`"
									v-model="row.product"
									class="form-input form-select field-control"
									:data-po-row-product="idx"
									@change="handleProductPick(row)"
								>
									<option value="">{{ t("purchasing.selectProduct") }}</option>
									<option
										v-if="showFallbackProduct(row)"
										:value="row.product"
									>
										{{ row.fallbackName }}
									</option>
									<option
										v-for="prod in products"
										:key="prod.name"
										:value="prod.name"
									>
										{{ prod.product_name }}
									</option>
								</select>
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
								<label :for="`${uid}-cost-${row.key}`" class="form-label">
									{{ t("purchasing.unitCostLabel") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-cost-${row.key}`"
									v-model="row.unit_cost"
									class="field-control"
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
								:disabled="form.items.length <= 1"
								:data-po-remove-row="idx"
								:aria-label="t('purchasing.removeRow', { index: idx + 1 })"
								@click="removeRow(idx)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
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

		<template #footer>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				:disabled="submitting"
				@click="emit('close')"
			>
				{{ t("common.cancel") }}
			</button>
			<button
				type="submit"
				:form="`${uid}-po-form`"
				class="btn btn-primary action-btn"
				data-po-submit-form
				:disabled="submitting"
			>
				{{ submitting ? t("purchasing.savingPo") : t("purchasing.savePo") }}
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, reactive, ref, useId } from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { formatRupiah, t } from "@/utils/i18n"
import { parseStrictNumber, toFiniteNumber } from "@/utils/inventoryHelpers"
import { computeLineTotal, isIsoDate, todayIsoDate } from "@/utils/purchasingHelpers"

const props = defineProps({
	initialPo: { type: Object, default: null },
	suppliers: { type: Array, default: () => [] },
	products: { type: Array, default: () => [] },
	submitting: { type: Boolean, default: false },
	formError: { type: String, default: "" },
	suppliersLoadError: { type: String, default: "" },
	productsLoadError: { type: String, default: "" },
})

const emit = defineEmits(["submit", "close", "clear-error"])

const uid = useId()
const localError = ref("")
let nextKey = 1

const form = reactive(buildInitialForm(props.initialPo))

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

const missingHqCodeNames = computed(() => {
	if (!Number(selectedSupplier.value?.is_hq_supplier)) {
		return []
	}
	const seen = new Set()
	const missing = []
	for (const row of form.items) {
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

function buildInitialForm(po) {
	if (!po) {
		return {
			name: "",
			supplier: "",
			order_date: todayIsoDate(),
			expected_date: "",
			notes: "",
			items: [makeRow()],
		}
	}
	const rows = Array.isArray(po.items) && po.items.length
		? po.items.map((item) => ({
				key: nextKey++,
				product: item.product || "",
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
		notes: po.notes || "",
		items: rows,
	}
}

function makeRow() {
	return { key: nextKey++, product: "", qty: "", unit_cost: "", fallbackName: "", fallbackHqCode: "" }
}

function formatSupplierOption(sup) {
	return Number(sup.is_hq_supplier) ? `${sup.supplier_name} (${t("purchasing.hqBadge")})` : sup.supplier_name
}

function showFallbackProduct(row) {
	return Boolean(row.product && row.fallbackName && !productsById.value[row.product])
}

function handleProductPick(row) {
	const prod = productsById.value[row.product]
	if (prod) {
		row.unit_cost = toFiniteNumber(prod.hpp, 0)
		row.fallbackName = ""
		row.fallbackHqCode = ""
	}
}

function rowLineTotal(row) {
	const qty = parseStrictNumber(row.qty, { allowZero: false })
	const cost = parseStrictNumber(row.unit_cost, { allowZero: true })
	if (qty === null || cost === null) {
		return 0
	}
	return computeLineTotal(qty, cost)
}

function addRow() {
	form.items.push(makeRow())
}

function removeRow(index) {
	if (form.items.length > 1) {
		form.items.splice(index, 1)
	}
}

function handleSubmit() {
	localError.value = ""
	if (!form.supplier) {
		localError.value = t("purchasing.supplierRequired")
		return
	}
	if (!isIsoDate(form.order_date)) {
		localError.value = t("purchasing.orderDateRequired")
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
		if (!row.product) {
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
		items.push({ product: row.product, qty, unit_cost: unitCost })
	}
	emit("submit", {
		...(form.name ? { name: form.name } : {}),
		supplier: form.supplier,
		order_date: form.order_date,
		expected_date: form.expected_date || null,
		notes: String(form.notes || "").trim(),
		items,
	})
}
</script>

<style scoped>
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
.item-row-card {
	padding: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
	margin-bottom: 10px;
}
.item-row-grid {
	display: grid;
	grid-template-columns: minmax(180px, 2fr) minmax(90px, 0.9fr) minmax(120px, 1.1fr) minmax(120px, 1.1fr) auto;
	gap: 10px;
	align-items: end;
}
.readonly-metric {
	min-height: 40px;
	display: flex;
	align-items: center;
	padding: 0 12px;
	border-radius: 10px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	font-size: 13.5px;
	font-weight: 600;
}
.total-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding: 10px 14px;
	border-radius: 10px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary-dark, #005ba6);
	font-size: 14px;
}
.action-btn,
.control-btn,
.field-control {
	min-height: 40px;
}
.control-btn {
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
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.form-grid-3,
	.item-row-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.field-control,
	.readonly-metric {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
