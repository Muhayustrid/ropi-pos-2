<template>
	<FormPageSheet
		data-receipt-sheet
		:busy="submitting"
		:title="t('purchasing.createReceipt')"
		@close="!submitting && emit('close')"
	>
		<template #actions>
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
				:form="`${uid}-receipt-form`"
				class="btn btn-primary action-btn"
				data-receipt-submit
				:disabled="submitting || (mode === 'po' && poDetailLoading)"
			>
				<span class="ms" aria-hidden="true">save</span>
				<span>{{ submitting ? t("purchasing.savingPo") : t("purchasing.submitReceipt") }}</span>
			</button>
		</template>

		<form
			:id="`${uid}-receipt-form`"
			data-receipt-form
			class="dialog-form"
			@submit.prevent="handleSubmit"
		>
			<fieldset :disabled="submitting" class="dialog-fieldset">
				<NoticeBanner
					type="info"
					:inline="true"
					:dismissible="false"
					:message="t('purchasing.receiptInfoNote')"
				/>

				<NoticeBanner
					v-if="displayError"
					type="error"
					:inline="true"
					:message="displayError"
					@close="localError = ''; emit('clear-error')"
				/>

				<div class="mode-tabs" role="tablist" :aria-label="t('purchasing.receiptModeLabel')">
					<button
						:id="`${uid}-mode-tab-po`"
						type="button"
						role="tab"
						data-receipt-mode="po"
						class="tab-btn"
						:class="{ active: mode === 'po' }"
						:aria-selected="String(mode === 'po')"
						:aria-controls="`${uid}-mode-panel-po`"
						:tabindex="mode === 'po' ? 0 : -1"
						@click="switchMode('po')"
						@keydown="onModeKeydown"
					>
						<span class="ms" aria-hidden="true">receipt_long</span>
						<span>{{ t("purchasing.receiptModePo") }}</span>
					</button>
					<button
						:id="`${uid}-mode-tab-standalone`"
						type="button"
						role="tab"
						data-receipt-mode="standalone"
						class="tab-btn"
						:class="{ active: mode === 'standalone' }"
						:aria-selected="String(mode === 'standalone')"
						:aria-controls="`${uid}-mode-panel-standalone`"
						:tabindex="mode === 'standalone' ? 0 : -1"
						@click="switchMode('standalone')"
						@keydown="onModeKeydown"
					>
						<span class="ms" aria-hidden="true">shopping_cart</span>
						<span>{{ t("purchasing.receiptModeStandalone") }}</span>
					</button>
				</div>

				<div class="form-grid-2">
					<div v-if="mode === 'po'" class="form-field">
						<label :for="`${uid}-po-select`" class="form-label">
							{{ t("purchasing.receiptPoLabel") }} <span class="required">*</span>
						</label>
						<select
							:id="`${uid}-po-select`"
							v-model="selectedPoName"
							class="form-input form-select field-control"
							data-receipt-po
							@change="handlePoChange"
						>
							<option value="">{{ t("purchasing.selectPo") }}</option>
							<option v-for="po in openPos" :key="po.name" :value="po.name">
								{{ po.po_no }} — {{ po.supplier_name || po.supplier }}
							</option>
						</select>
					</div>

					<div v-else class="form-field">
						<label :for="`${uid}-supplier`" class="form-label">
							{{ t("purchasing.supplierLabel") }} <span class="required">*</span>
						</label>
						<select
							:id="`${uid}-supplier`"
							v-model="standaloneSupplier"
							class="form-input form-select field-control"
							data-receipt-supplier
						>
							<option value="">{{ t("purchasing.selectSupplier") }}</option>
							<option v-for="sup in activeSuppliers" :key="sup.name" :value="sup.name">
								{{ sup.supplier_name }}
							</option>
						</select>
					</div>

					<div class="form-field">
						<label :for="`${uid}-date`" class="form-label">
							{{ t("purchasing.receiptDateLabel") }} <span class="required">*</span>
						</label>
						<input
							:id="`${uid}-date`"
							v-model="receiptDate"
							type="date"
							:max="maxToday"
							class="form-input field-control"
							data-receipt-date
						/>
					</div>
				</div>

				<div class="form-field">
					<label :for="`${uid}-notes`" class="form-label">
						{{ t("purchasing.notesLabel") }}
					</label>
					<textarea
						:id="`${uid}-notes`"
						v-model="notes"
						rows="2"
						class="form-input form-textarea"
						data-receipt-notes
						:placeholder="t('purchasing.notesPlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label :for="`${uid}-proof`" class="form-label">
						{{ t("purchasing.receiptProofFileLabel") }}
					</label>
					<div class="proof-box">
						<input
							:id="`${uid}-proof`"
							type="file"
							class="proof-input"
							data-receipt-proof-input
							:accept="PROOF_ACCEPT"
							:disabled="uploadingProof || submitting"
							@change="handleProofPick"
						/>
						<p class="proof-hint">{{ t("purchasing.proofHint") }}</p>
						<div v-if="uploadingProof" class="proof-status">
							<span class="ms" aria-hidden="true">cloud_upload</span>
							<span>{{ t("purchasing.proofUploading") }}</span>
						</div>
						<div v-else-if="proofUrl" class="proof-selected">
							<span class="ms" aria-hidden="true">attach_file</span>
							<span class="proof-name">{{ proofFileName || proofUrl }}</span>
							<button
								type="button"
								class="btn btn-outline btn-sm"
								data-receipt-clear-proof
								@click="emit('clear-proof')"
							>
								{{ t("purchasing.proofClear") }}
							</button>
						</div>
					</div>
				</div>

				<div
					v-if="mode === 'po'"
					:id="`${uid}-mode-panel-po`"
					role="tabpanel"
					:aria-labelledby="`${uid}-mode-tab-po`"
					class="items-section"
				>
					<h3 class="section-heading">{{ t("purchasing.itemsHeading") }}</h3>
					<NoticeBanner
						v-if="openPosLoadError"
						type="error"
						:inline="true"
						:dismissible="false"
						:message="openPosLoadError"
					/>
					<p v-else-if="!openPos.length" class="hint-text">{{ t("purchasing.noOpenPos") }}</p>
					<div v-if="poDetailLoading" class="loading-box">{{ t("common.loading") }}</div>
					<NoticeBanner
						v-else-if="poDetailError"
						type="error"
						:inline="true"
						:dismissible="false"
						:message="poDetailError"
					/>
					<p v-else-if="selectedPoName && !poLines.length" class="hint-text">
						{{ t("purchasing.poNoRemainingLines") }}
					</p>

					<div v-for="(line, idx) in poLines" :key="line.po_item_ref" class="item-row-card" data-receipt-po-row>
						<div class="po-line-grid">
							<label class="checkbox-control line-check">
								<input v-model="line.included" type="checkbox" :data-receipt-po-check="idx" />
								<span class="line-title">
									<strong>{{ line.item_name_snapshot }}</strong>
									<small class="tabular-nums">
										{{ t("purchasing.colQtyRemaining") }}: {{ formatQuantity(line.remaining) }}
									</small>
								</span>
							</label>
							<div class="form-field">
								<label :for="`${uid}-po-qty-${idx}`" class="form-label">
									{{ t("purchasing.receiptQtyLabel") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-po-qty-${idx}`"
									v-model="line.qty"
									class="field-control"
									:data-receipt-po-qty="idx"
								/>
							</div>
							<div class="form-field">
								<span class="form-label">{{ t("purchasing.colUnit") }}</span>
								<div class="readonly-metric unit-metric" :data-receipt-po-unit="idx">
									{{ resolveRowUnit(line) }}
								</div>
								<small
									v-if="convertedStockHint(line)"
									class="conv-stock-hint tabular-nums"
									:data-receipt-po-converted="idx"
								>
									{{ convertedStockHint(line) }}
								</small>
							</div>
							<div class="form-field">
								<label :for="`${uid}-po-cost-${idx}`" class="form-label">
									{{ t("purchasing.unitCostLabel") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-po-cost-${idx}`"
									v-model="line.unit_cost"
									class="field-control"
									:data-receipt-po-cost="idx"
								/>
							</div>
							<div class="form-field">
								<span class="form-label">{{ t("purchasing.colLineTotal") }}</span>
								<div class="readonly-metric tabular-nums">
									{{ formatRupiah(line.included ? rowLineTotal(line) : 0) }}
								</div>
							</div>
						</div>
					</div>
				</div>

				<div
					v-else
					:id="`${uid}-mode-panel-standalone`"
					role="tabpanel"
					:aria-labelledby="`${uid}-mode-tab-standalone`"
					class="items-section"
				>
					<div class="items-head">
						<h3 class="section-heading">{{ t("purchasing.itemsHeading") }}</h3>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-receipt-add-row
							@click="addStandaloneRow"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("purchasing.addRow") }}</span>
						</button>
					</div>

					<div v-for="(row, idx) in standaloneRows" :key="row.key" class="item-row-card">
						<div class="standalone-line-grid">
							<div class="form-field">
								<label :for="`${uid}-st-prod-${row.key}`" class="form-label">
									{{ t("purchasing.colProduct") }}
								</label>
								<SearchableSelect
									:id="`${uid}-st-prod-${row.key}`"
									v-model="row.product"
									:options="productOptions"
									:placeholder="t('purchasing.selectProduct')"
									:data-receipt-row-product="idx"
									@change="handleStandaloneProductPick(row)"
								/>
							</div>
							<div class="form-field">
								<label :for="`${uid}-st-qty-${row.key}`" class="form-label">
									{{ t("purchasing.qtyLabel") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-st-qty-${row.key}`"
									v-model="row.qty"
									class="field-control"
									:data-receipt-row-qty="idx"
								/>
							</div>
							<div class="form-field">
								<span class="form-label">{{ t("purchasing.colUnit") }}</span>
								<div class="readonly-metric unit-metric" :data-receipt-row-unit="idx">
									{{ resolveRowUnit(row) }}
								</div>
								<small
									v-if="convertedStockHint(row)"
									class="conv-stock-hint tabular-nums"
									:data-receipt-row-converted="idx"
								>
									{{ convertedStockHint(row) }}
								</small>
							</div>
							<div class="form-field">
								<label :for="`${uid}-st-cost-${row.key}`" class="form-label">
									{{ t("purchasing.unitCostLabel") }}
								</label>
								<IndonesianNumberInput
									:id="`${uid}-st-cost-${row.key}`"
									v-model="row.unit_cost"
									class="field-control"
									:data-receipt-row-cost="idx"
								/>
							</div>
							<div class="form-field">
								<span class="form-label">{{ t("purchasing.colLineTotal") }}</span>
								<div class="readonly-metric tabular-nums">
									{{ formatRupiah(rowLineTotal(row)) }}
								</div>
							</div>
							<button
								type="button"
								class="btn btn-outline btn-icon control-btn danger-outline"
								:disabled="standaloneRows.length <= 1"
								:aria-label="t('purchasing.removeRow', { index: idx + 1 })"
								@click="removeStandaloneRow(idx)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</div>
				</div>

				<div class="total-bar">
					<span>{{ t("purchasing.receiptTotalLabel") }}</span>
					<strong class="tabular-nums">{{ formatRupiah(grandTotal) }}</strong>
				</div>
			</fieldset>
		</form>
	</FormPageSheet>
</template>

<script setup>
import { computed, ref, useId, watch } from "vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, parseStrictNumber, roundQty, toFiniteNumber } from "@/utils/inventoryHelpers"
import { PROOF_ACCEPT, computeLineTotal, isIsoDate, todayIsoDate, validateProofFile } from "@/utils/purchasingHelpers"

const props = defineProps({
	openPos: { type: Array, default: () => [] },
	openPosLoadError: { type: String, default: "" },
	selectedPoDetail: { type: Object, default: null },
	poDetailLoading: { type: Boolean, default: false },
	poDetailError: { type: String, default: "" },
	suppliers: { type: Array, default: () => [] },
	products: { type: Array, default: () => [] },
	submitting: { type: Boolean, default: false },
	uploadingProof: { type: Boolean, default: false },
	proofUrl: { type: String, default: "" },
	proofFileName: { type: String, default: "" },
	formError: { type: String, default: "" },
})

const emit = defineEmits(["select-po", "upload-proof", "clear-proof", "submit", "close", "clear-error"])

const uid = useId()
const maxToday = computed(() => todayIsoDate())
const mode = ref("po")
const selectedPoName = ref("")
const standaloneSupplier = ref("")
const receiptDate = ref(todayIsoDate())
const notes = ref("")
const localError = ref("")
const poLines = ref([])
let nextKey = 1
const standaloneRows = ref([makeStandaloneRow()])

const displayError = computed(() => localError.value || props.formError)
const activeSuppliers = computed(() =>
	props.suppliers.filter((sup) => Number(sup.is_active) === 1),
)
const productsById = computed(() =>
	Object.fromEntries(props.products.map((prod) => [prod.name, prod])),
)
const productOptions = computed(() =>
	props.products.map((prod) => ({
		value: prod.name,
		label: prod.product_name,
		searchText: [prod.sku, prod.barcode, prod.hq_item_code, prod.product_name]
			.filter(Boolean)
			.join(" "),
	})),
)

const grandTotal = computed(() => {
	if (mode.value === "po") {
		return poLines.value.reduce((sum, line) => sum + (line.included ? rowLineTotal(line) : 0), 0)
	}
	return standaloneRows.value.reduce((sum, row) => sum + rowLineTotal(row), 0)
})

watch(
	() => props.selectedPoDetail,
	(detail) => {
		if (!detail || detail.name !== selectedPoName.value) {
			poLines.value = []
			return
		}
		poLines.value = (detail.items || [])
			.map((line) => {
				const remaining = Math.max(
					0,
					roundQty(toFiniteNumber(line.qty) - toFiniteNumber(line.received_qty)),
				)
				return {
					po_item_ref: line.name,
					product: line.product,
					item_name_snapshot: line.item_name_snapshot || line.product,
					unit_name: line.unit_name || "",
					purchase_uom: line.purchase_uom || "",
					conversion_factor: toFiniteNumber(line.conversion_factor, 1) || 1,
					remaining,
					qty: remaining,
					unit_cost: toFiniteNumber(line.unit_cost, 0),
					included: remaining > 0,
				}
			})
			.filter((line) => line.remaining > 0)
	},
	{ immediate: true },
)

function makeStandaloneRow() {
	return { key: nextKey++, product: "", qty: "", unit_cost: "" }
}

function switchMode(nextMode) {
	mode.value = nextMode
	localError.value = ""
	emit("clear-error")
}

function onModeKeydown(event) {
	const modes = ["po", "standalone"]
	const idx = modes.indexOf(mode.value)
	let next = -1
	if (event.key === "ArrowRight") next = (idx + 1) % modes.length
	else if (event.key === "ArrowLeft") next = (idx - 1 + modes.length) % modes.length
	else if (event.key === "Home") next = 0
	else if (event.key === "End") next = modes.length - 1
	if (next < 0) return
	event.preventDefault()
	switchMode(modes[next])
	event.currentTarget?.parentElement?.querySelector(`[data-receipt-mode="${modes[next]}"]`)?.focus()
}

function handlePoChange() {
	localError.value = ""
	emit("clear-error")
	poLines.value = []
	emit("select-po", selectedPoName.value)
}

function handleStandaloneProductPick(row) {
	const prod = productsById.value[row.product]
	if (!prod) {
		row.unit_cost = ""
		return
	}
	const cf = prod.purchase_uom ? toFiniteNumber(prod.purchase_conversion_factor, 1) || 1 : 1
	row.unit_cost = Math.round(toFiniteNumber(prod.hpp, 0) * cf)
}

function addStandaloneRow() {
	standaloneRows.value.push(makeStandaloneRow())
}

function removeStandaloneRow(idx) {
	if (standaloneRows.value.length > 1) {
		standaloneRows.value.splice(idx, 1)
	}
}

function resolveRowUnit(row) {
	const prod = productsById.value[row.product]
	return row.purchase_uom || prod?.purchase_uom || row.unit_name || prod?.unit_name || "-"
}

function convertedStockHint(row) {
	const prod = productsById.value[row.product]
	const cf = toFiniteNumber(row.conversion_factor, 0) || (prod?.purchase_uom ? toFiniteNumber(prod.purchase_conversion_factor, 1) : 1)
	if (cf <= 1) return ""
	const qty = parseStrictNumber(row.qty, { allowZero: false })
	if (qty === null) return ""
	const stockUnit = row.unit_name || prod?.unit_name || ""
	const stockQty = roundQty(qty * cf)
	return stockUnit ? `→ +${formatQuantity(stockQty)} ${stockUnit}` : `→ +${formatQuantity(stockQty)}`
}

function rowLineTotal(row) {
	const qty = parseStrictNumber(row.qty, { allowZero: false })
	const cost = parseStrictNumber(row.unit_cost, { allowZero: true })
	if (qty === null || cost === null) return 0
	return computeLineTotal(qty, cost)
}

function buildPoPayload() {
	if (!selectedPoName.value) return { error: t("purchasing.poRequired") }
	if (!poLines.value.length) return { error: t("purchasing.poNoRemainingLines") }
	const items = []
	for (const line of poLines.value) {
		if (!line.included) continue
		const qty = parseStrictNumber(line.qty, { allowZero: true })
		if (qty === null) {
			return { error: t("purchasing.receiptQtyInvalid", { name: line.item_name_snapshot }) }
		}
		if (qty === 0) continue
		if (qty > line.remaining) {
			return {
				error: t("purchasing.receiptQtyExceedsRemaining", {
					name: line.item_name_snapshot,
					qty: formatQuantity(qty),
					remaining: formatQuantity(line.remaining),
				}),
			}
		}
		const unitCost = parseStrictNumber(line.unit_cost, { allowZero: true })
		if (unitCost === null) {
			return { error: t("purchasing.receiptCostInvalid", { name: line.item_name_snapshot }) }
		}
		items.push({
			po_item_ref: line.po_item_ref,
			product: line.product,
			qty,
			unit_cost: unitCost,
		})
	}
	if (!items.length) return { error: t("purchasing.receiptSelectAtLeastOne") }
	return {
		data: {
			purchase_order: selectedPoName.value,
			receipt_date: receiptDate.value,
			notes: String(notes.value || "").trim(),
			items,
		},
	}
}

function buildStandalonePayload() {
	if (!standaloneSupplier.value) return { error: t("purchasing.supplierRequired") }
	const items = []
	for (let i = 0; i < standaloneRows.value.length; i += 1) {
		const row = standaloneRows.value[i]
		const index = i + 1
		if (!row.product) return { error: t("purchasing.rowProductRequired", { index }) }
		const qty = parseStrictNumber(row.qty, { allowZero: false })
		if (qty === null) return { error: t("purchasing.rowQtyInvalid", { index }) }
		const unitCost = parseStrictNumber(row.unit_cost, { allowZero: true })
		if (unitCost === null) return { error: t("purchasing.rowCostInvalid", { index }) }
		items.push({ product: row.product, qty, unit_cost: unitCost })
	}
	return {
		data: {
			supplier: standaloneSupplier.value,
			receipt_date: receiptDate.value,
			notes: String(notes.value || "").trim(),
			items,
		},
	}
}

function handleProofPick(event) {
	localError.value = ""
	emit("clear-error")
	const file = event?.target?.files?.[0]
	if (event?.target) event.target.value = ""
	if (!file) return
	const err = validateProofFile(file)
	if (err) {
		localError.value = err
		return
	}
	const supplierId =
		mode.value === "po"
			? props.selectedPoDetail?.supplier ||
				props.openPos.find((po) => po.name === selectedPoName.value)?.supplier ||
				""
			: standaloneSupplier.value
	if (!supplierId) {
		localError.value = mode.value === "po" ? t("purchasing.poRequired") : t("purchasing.supplierRequired")
		return
	}
	emit("upload-proof", { file, supplier: supplierId })
}

function handleSubmit() {
	if (props.uploadingProof || (mode.value === "po" && props.poDetailLoading)) return
	localError.value = ""
	if (!isIsoDate(receiptDate.value)) {
		localError.value = t("purchasing.receiptDateRequired")
		return
	}
	if (receiptDate.value > todayIsoDate()) {
		localError.value = t("purchasing.receiptDateFutureError")
		return
	}
	const built = mode.value === "po" ? buildPoPayload() : buildStandalonePayload()
	if (built.error) {
		localError.value = built.error
		return
	}
	if (props.proofUrl) {
		built.data.proof_file = props.proofUrl
	}
	emit("submit", built.data)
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
.mode-tabs {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px;
	align-self: flex-start;
	background: var(--v2-bg, #f7f9fc);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
}
.tab-btn {
	min-height: 40px;
	padding: 0 14px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
}
.tab-btn.active {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 1px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.items-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 14px;
}
.items-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.section-heading {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	letter-spacing: 0.02em;
	color: var(--v2-muted, #64748b);
	text-transform: uppercase;
}
.hint-text,
.loading-box {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.item-row-card {
	padding: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	background: var(--v2-bg, #f7f9fc);
}
.po-line-grid {
	display: grid;
	grid-template-columns: minmax(170px, 1.6fr) minmax(90px, 0.8fr) minmax(72px, 0.55fr) minmax(120px, 1fr) minmax(120px, 1fr);
	gap: 10px;
	align-items: end;
}
.standalone-line-grid {
	display: grid;
	grid-template-columns: minmax(170px, 1.7fr) minmax(88px, 0.75fr) minmax(72px, 0.55fr) minmax(120px, 1fr) minmax(120px, 0.95fr) auto;
	gap: 10px;
	align-items: end;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13.5px;
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.line-title {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.conv-stock-hint {
	font-size: 11.5px;
	font-weight: 600;
	color: #0e7490;
	white-space: nowrap;
}
.line-title small {
	color: var(--v2-muted, #64748b);
	font-size: 12px;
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
.unit-metric {
	background: #f1f5f9;
	color: #334155;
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
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.form-grid-2,
	.po-line-grid,
	.standalone-line-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.field-control,
	.tab-btn,
	.readonly-metric {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
