<template>
	<FormPageSheet
		data-product-sheet
		max-width="680px"
		:title="form.name ? t('products.edit') : t('products.add')"
		:busy="saving"
		@close="$emit('close')"
	>
		<template #actions>
			<button
				v-if="form.name"
				type="button"
				class="btn btn-outline action-btn danger-outline"
				:data-delete-product="form.name"
				:disabled="saving || deleting"
				@click="$emit('request-delete')"
			>
				<span class="ms" aria-hidden="true">delete</span>
				<span>{{ t("common.delete") }}</span>
			</button>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				:disabled="saving || deleting"
				@click="$emit('close')"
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
				<span class="ms" aria-hidden="true">save</span>
				<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
			</button>
		</template>

		<form
			id="product-form"
			data-product-form
			class="dialog-form"
			@submit.prevent="$emit('submit')"
		>
			<NoticeBanner
				v-if="formError"
				type="error"
				:inline="true"
				:message="formError"
				@close="$emit('clear-error')"
			/>

			<ImageUploadField
				v-if="form.show_in_pos"
				v-model="form.image"
				:outlet="activeOutlet"
				:label="t('products.imageLabel')"
				:attached-to-doctype="form.name ? 'POS 2 Product' : ''"
				:attached-to-name="form.name || ''"
				@uploading="$emit('update:imageUploading', $event)"
			/>

			<div class="form-field">
				<label for="prod-name" class="form-label">
					{{ form.show_in_pos ? t("products.nameLabel") : t("products.rawNameLabel") }}
					<span class="required">*</span>
				</label>
				<input
					id="prod-name"
					v-model="form.product_name"
					type="text"
					maxlength="120"
					class="form-input field-control"
					data-product-name
					:placeholder="
						form.show_in_pos
							? t('products.namePlaceholder')
							: t('products.rawNamePlaceholder')
					"
				/>
			</div>

			<div class="form-grid-2">
				<div class="form-field">
					<label for="prod-sku" class="form-label">{{ t("products.skuLabel") }}</label>
					<input
						id="prod-sku"
						v-model="form.sku"
						type="text"
						maxlength="60"
						autocapitalize="characters"
						autocorrect="off"
						class="form-input field-control"
						data-product-sku
						:placeholder="t('products.skuPlaceholder')"
					/>
					<div class="sku-auto-row" data-sku-auto-controls>
						<select
							v-if="skuPrefixes.length"
							v-model="selectedPrefix"
							class="form-input form-select sku-prefix-select"
							data-sku-prefix-select
							:aria-label="t('products.skuAutoPrefixLabel')"
						>
							<option v-for="item in skuPrefixes" :key="item.prefix" :value="item.prefix">
								{{ item.label ? `${item.prefix} (${item.label})` : item.prefix }}
							</option>
						</select>
						<button
							v-if="skuPrefixes.length"
							type="button"
							class="btn btn-secondary sku-gen-btn"
							data-generate-sku-btn
							:disabled="generatingSku || !selectedPrefix"
							@click="generateAutoSku"
						>
							<span class="ms" aria-hidden="true">sync</span>
							<span>{{
								generatingSku ? t("products.skuAutoGenerating") : t("products.skuAutoGenerate")
							}}</span>
						</button>
						<button
							v-if="canManageGlobalAdmin"
							type="button"
							class="btn btn-secondary inline-plus-btn"
							:class="{ 'is-labeled': !skuPrefixes.length }"
							data-open-quick-prefix
							:aria-label="t('products.skuPrefixQuickAdd')"
							:title="t('products.skuPrefixQuickAdd')"
							@click="toggleQuickPrefix"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span v-if="!skuPrefixes.length">{{ t("products.skuPrefixQuickAdd") }}</span>
						</button>
					</div>
					<p v-if="!skuPrefixes.length && !canManageGlobalAdmin && !quickPrefixOpen" class="field-hint">
						{{ t("products.skuAutoNoPrefix") }}
					</p>
					<p v-if="skuAutoError" class="inline-error">{{ skuAutoError }}</p>

					<div v-if="quickPrefixOpen && canManageGlobalAdmin" class="quick-add-box" data-quick-prefix-box>
						<strong class="quick-add-title">{{ t("products.skuPrefixQuickTitle") }}</strong>
						<div class="quick-prefix-grid">
							<label class="quick-field">
								<span class="quick-label">{{ t("settings.skuPrefixCode") }}</span>
								<input
									v-model="quickPrefixForm.prefix"
									type="text"
									maxlength="16"
									autocapitalize="characters"
									autocorrect="off"
									class="form-input quick-input"
									data-quick-prefix-code
									placeholder="ROT"
									@input="quickPrefixForm.prefix = String(quickPrefixForm.prefix || '').toUpperCase().replace(/[^A-Z0-9]/g, '')"
								/>
							</label>
							<label class="quick-field">
								<span class="quick-label">{{ t("settings.skuPrefixLabel") }}</span>
								<input
									v-model="quickPrefixForm.label"
									type="text"
									maxlength="80"
									class="form-input quick-input"
									data-quick-prefix-label
									placeholder="Roti"
								/>
							</label>
							<label class="quick-field">
								<span class="quick-label">{{ t("settings.skuPrefixSeparator") }}</span>
								<input
									v-model="quickPrefixForm.separator"
									type="text"
									maxlength="3"
									class="form-input quick-input"
									data-quick-prefix-sep
									placeholder="-"
								/>
							</label>
							<label class="quick-field">
								<span class="quick-label">{{ t("settings.skuPrefixDigits") }}</span>
								<input
									v-model.number="quickPrefixForm.digits"
									type="number"
									min="2"
									max="8"
									class="form-input quick-input tabular-nums"
									data-quick-prefix-digits
									placeholder="4"
								/>
							</label>
						</div>
						<p v-if="quickPrefixError" class="inline-error">{{ quickPrefixError }}</p>
						<div class="quick-add-footer">
							<span class="quick-preview tabular-nums">
								{{ t("settings.skuPrefixPreview", { sample: quickPrefixPreview }) }}
							</span>
							<div class="quick-add-actions">
								<button
									type="button"
									class="btn btn-secondary quick-action-btn"
									:disabled="quickPrefixSaving"
									@click="quickPrefixOpen = false"
								>
									{{ t("common.cancel") }}
								</button>
								<button
									type="button"
									class="btn btn-primary quick-action-btn"
									data-save-quick-prefix
									:disabled="quickPrefixSaving"
									@click="saveQuickPrefix"
								>
									{{ quickPrefixSaving ? t("common.saving") : t("common.save") }}
								</button>
							</div>
						</div>
					</div>
				</div>

				<div class="form-field">
					<label for="prod-category" class="form-label">
						{{ t("products.categoryLabel") }}
					</label>
					<div class="select-with-add">
						<select
							id="prod-category"
							v-model="form.category"
							class="form-input form-select field-control select-grow"
							data-product-category
						>
							<option value="">{{ t("common.noneOption") }}</option>
							<option v-for="cat in categories" :key="cat.name" :value="cat.name">
								{{ formatOptionLabel(cat.category_name, cat.is_active) }}
							</option>
						</select>
						<button
							type="button"
							class="btn btn-secondary inline-plus-btn"
							data-open-quick-category
							:aria-label="t('products.quickAddCategory')"
							:title="t('products.quickAddCategory')"
							@click="toggleQuickCategory"
						>
							<span class="ms" aria-hidden="true">add</span>
						</button>
					</div>
					<div v-if="quickCategoryOpen" class="quick-add-box" data-quick-category-box>
						<input
							v-model="quickCategoryName"
							type="text"
							maxlength="80"
							class="form-input quick-input"
							data-quick-category-input
							:placeholder="t('products.quickAddCategoryPlaceholder')"
							@keydown.enter.prevent="saveQuickCategory"
						/>
						<p v-if="quickCategoryError" class="inline-error">{{ quickCategoryError }}</p>
						<div class="quick-add-actions">
							<button
								type="button"
								class="btn btn-secondary quick-action-btn"
								:disabled="quickCategorySaving"
								@click="quickCategoryOpen = false"
							>
								{{ t("common.cancel") }}
							</button>
							<button
								type="button"
								class="btn btn-primary quick-action-btn"
								data-save-quick-category
								:disabled="quickCategorySaving"
								@click="saveQuickCategory"
							>
								{{ quickCategorySaving ? t("common.saving") : t("common.save") }}
							</button>
						</div>
					</div>
				</div>
			</div>

			<div
				v-if="form.show_in_pos || !usesComponents"
				class="form-grid-2"
				:class="{ 'single-col': !(form.show_in_pos && !usesComponents) }"
			>
				<div v-if="form.show_in_pos" class="form-field">
					<label for="prod-price" class="form-label">
						{{ t("products.priceLabel") }}
					</label>
					<IndonesianNumberInput
						id="prod-price"
						v-model="form.price"
						data-product-price
					/>
				</div>

				<div v-if="!usesComponents" class="form-field">
					<label for="prod-hpp" class="form-label">
						{{ form.show_in_pos ? t("products.hppLabel") : t("products.rawHppLabel") }}
					</label>
					<IndonesianNumberInput
						id="prod-hpp"
						v-model="form.hpp"
						data-product-hpp
					/>
				</div>
			</div>

			<p
				v-if="inlineMargin"
				class="inline-margin tabular-nums"
				:class="inlineMargin.toneClass"
			>
				<span>{{ inlineMargin.text }}</span>
				<span v-if="inlineMargin.isNegative" class="margin-warn">
					({{ t("products.marginNegativeNote") }})
				</span>
			</p>

			<label
				class="track-card"
				:class="{ 'is-active': form.track_stock, 'is-locked': usesComponents }"
			>
				<span class="track-copy">
					<strong>{{ t("products.trackStockTitle") }}</strong>
					<small>{{ trackStockDescription }}</small>
				</span>
				<span class="toggle-wrap">
					<input
						v-model="form.track_stock"
						type="checkbox"
						class="toggle-input"
						:disabled="usesComponents"
						data-product-track-stock
					/>
					<span class="toggle-track" aria-hidden="true">
						<span class="toggle-thumb" />
					</span>
				</span>
			</label>

			<div
				class="form-grid-2"
				:class="{ 'single-col': !showStockColumn }"
			>
				<div v-if="!isInventoryEnabled && form.track_stock" class="form-field">
					<label for="prod-manual-stock" class="form-label">
						{{ t("products.manualStockLabel") }}
					</label>
					<IndonesianNumberInput
						id="prod-manual-stock"
						v-model="form.manual_stock"
						data-product-manual-stock
					/>
					<small class="field-hint">{{ t("products.manualStockHint") }}</small>
				</div>

				<div
					v-else-if="isInventoryEnabled && form.name && form.track_stock && !usesComponents"
					class="form-field"
				>
					<span class="form-label">{{ t("products.currentStockShort") }}</span>
					<div class="readonly-stock-box">
						<strong class="tabular-nums">
							{{ formatQuantity(formCurrentStock) }} {{ stockUnitLabel }}
						</strong>
						<small>{{ t("products.currentStockManageHint") }}</small>
					</div>
				</div>

				<div class="form-field">
					<label for="prod-unit" class="form-label">
						{{ form.show_in_pos ? t("products.menuUnitLabel") : t("products.rawUnitLabel") }}
					</label>
					<div class="select-with-add">
						<select
							id="prod-unit"
							v-model="form.unit"
							class="form-input form-select field-control select-grow"
							data-product-unit
							@change="form.hq_unit_name = ''"
						>
							<option value="">{{ t("common.noneOption") }}</option>
							<option v-for="unit in units" :key="unit.name" :value="unit.name">
								{{ formatOptionLabel(unit.unit_name, unit.is_active) }}
							</option>
						</select>
						<button
							type="button"
							class="btn btn-secondary inline-plus-btn"
							data-open-quick-unit
							:aria-label="t('products.quickAddUnit')"
							:title="t('products.quickAddUnit')"
							@click="toggleQuickUnit"
						>
							<span class="ms" aria-hidden="true">add</span>
						</button>
					</div>
					<div v-if="quickUnitOpen" class="quick-add-box" data-quick-unit-box>
						<input
							v-model="quickUnitName"
							type="text"
							maxlength="60"
							class="form-input quick-input"
							data-quick-unit-input
							:placeholder="t('products.quickAddUnitPlaceholder')"
							@keydown.enter.prevent="saveQuickUnit"
						/>
						<p v-if="quickUnitError" class="inline-error">{{ quickUnitError }}</p>
						<div class="quick-add-actions">
							<button
								type="button"
								class="btn btn-secondary quick-action-btn"
								:disabled="quickUnitSaving"
								@click="quickUnitOpen = false"
							>
								{{ t("common.cancel") }}
							</button>
							<button
								type="button"
								class="btn btn-primary quick-action-btn"
								data-save-quick-unit
								:disabled="quickUnitSaving"
								@click="saveQuickUnit"
							>
								{{ quickUnitSaving ? t("common.saving") : t("common.save") }}
							</button>
						</div>
					</div>
					<small v-if="!form.unit && form.hq_unit_name" class="field-hint">
						{{ t("products.hqUnitAutoHint", { unit: form.hq_unit_name }) }}
					</small>
				</div>
			</div>

			<div class="form-field">
				<label for="prod-barcode" class="form-label">
					{{ t("products.barcodeLabel") }}
				</label>
				<div class="barcode-row">
					<input
						id="prod-barcode"
						v-model="form.barcode"
						type="text"
						maxlength="80"
						autocapitalize="none"
						autocorrect="off"
						class="form-input field-control barcode-input"
						data-product-barcode
						:placeholder="t('products.barcodePlaceholder')"
					/>
					<button
						type="button"
						class="btn btn-secondary copy-sku-btn"
						data-copy-sku-barcode
						:disabled="!String(form.sku || '').trim()"
						:title="t('products.copyFromSkuTitle')"
						@click="copySkuToBarcode"
					>
						<span class="ms" aria-hidden="true">content_copy</span>
						<span>{{ t("products.copyFromSku") }}</span>
					</button>
				</div>
			</div>

			<div class="form-field">
				<div class="label-row">
					<label for="prod-desc" class="form-label">
						{{ t("products.descriptionLabel") }}
					</label>
					<span class="char-count tabular-nums">{{ descriptionLength }}/500</span>
				</div>
				<textarea
					id="prod-desc"
					v-model="form.description"
					rows="2"
					maxlength="500"
					class="form-input form-textarea"
					data-product-description
					:placeholder="t('products.descriptionPlaceholder')"
				/>
			</div>

			<ProductAdvancedSection
				v-if="isInventoryEnabled"
				:open="advancedOpen"
				:form="form"
				:stock-mode="stockMode"
				:is-hq-bridge-active="isHqBridgeActive"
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
				@update:open="$emit('update:advancedOpen', $event)"
				@update:selected-hq-catalog-code="$emit('update:selectedHqCatalogCode', $event)"
				@update:show-purchase-conversion="$emit('update:showPurchaseConversion', $event)"
				@toggle-hq-picker="$emit('toggle-hq-picker')"
				@select-hq-item="$emit('select-hq-item')"
				@set-item-role="$emit('set-item-role', $event)"
				@set-stock-mode="$emit('set-stock-mode', $event)"
				@add-component="$emit('add-component')"
				@remove-component="$emit('remove-component', $event)"
			/>

			<label class="active-toggle-row">
				<input
					v-model="form.is_active"
					type="checkbox"
					data-product-active
				/>
				<span>{{ t("common.active") }}</span>
			</label>
		</form>
	</FormPageSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue"
import { callMethod } from "@/api/client"
import ProductAdvancedSection from "@/components/catalog/ProductAdvancedSection.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { formatRupiah, t } from "@/utils/i18n"
import { formatQuantity, toFiniteNumber } from "@/utils/inventoryHelpers"

const props = defineProps({
	activeOutlet: { type: String, required: true },
	form: { type: Object, required: true },
	categories: { type: Array, default: () => [] },
	units: { type: Array, default: () => [] },
	canManageGlobalAdmin: { type: Boolean, default: false },
	isInventoryEnabled: { type: Boolean, default: false },
	isHqBridgeActive: { type: Boolean, default: false },
	stockMode: { type: String, default: "own" },
	formCurrentStock: { type: Number, default: 0 },
	stockUnitLabel: { type: String, default: "" },
	saving: { type: Boolean, default: false },
	deleting: { type: Boolean, default: false },
	imageUploading: { type: Boolean, default: false },
	formError: { type: String, default: "" },
	advancedOpen: { type: Boolean, default: false },
	showHqPicker: { type: Boolean, default: false },
	selectedHqCatalogCode: { type: String, default: "" },
	hqCatalogOptions: { type: Array, default: () => [] },
	hqCatalogLoading: { type: Boolean, default: false },
	hqCatalogError: { type: String, default: "" },
	showPurchaseConversion: { type: Boolean, default: false },
	conversionPreviewText: { type: String, default: "" },
	formComponentEstHpp: { type: Number, default: 0 },
	ingredientOptions: { type: Function, required: true },
	ingredientUnitLabel: { type: Function, required: true },
})

const emit = defineEmits([
	"close",
	"submit",
	"request-delete",
	"clear-error",
	"update:imageUploading",
	"update:advancedOpen",
	"update:selectedHqCatalogCode",
	"update:showPurchaseConversion",
	"toggle-hq-picker",
	"select-hq-item",
	"set-item-role",
	"set-stock-mode",
	"add-component",
	"remove-component",
	"unit-created",
	"category-created",
])

let alive = true
const skuPrefixes = ref([])
const selectedPrefix = ref("")
const generatingSku = ref(false)
const skuAutoError = ref("")

const quickPrefixOpen = ref(false)
const quickPrefixSaving = ref(false)
const quickPrefixError = ref("")
const quickPrefixForm = reactive({
	prefix: "",
	label: "",
	separator: "-",
	digits: 4,
})

const quickUnitOpen = ref(false)
const quickUnitName = ref("")
const quickUnitSaving = ref(false)
const quickUnitError = ref("")

const quickCategoryOpen = ref(false)
const quickCategoryName = ref("")
const quickCategorySaving = ref(false)
const quickCategoryError = ref("")

async function loadSkuPrefixes() {
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_sku_prefixes")
		if (!alive || !Array.isArray(rows)) return
		skuPrefixes.value = rows
		if (!selectedPrefix.value && rows.length) {
			const def = rows.find((item) => Number(item.is_default)) || rows[0]
			selectedPrefix.value = def.prefix || ""
		}
	} catch {
		// Keep manual SKU entry usable if prefix lookup is unavailable.
	}
}

async function generateAutoSku() {
	if (!props.activeOutlet || !selectedPrefix.value || generatingSku.value) return
	generatingSku.value = true
	skuAutoError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.generate_next_sku", {
			outlet: props.activeOutlet,
			prefix: selectedPrefix.value,
		})
		if (!alive) return
		if (res?.sku) {
			props.form.sku = res.sku
		}
	} catch (error) {
		if (alive) {
			skuAutoError.value = error?.message || t("products.skuAutoGenerateError")
		}
	} finally {
		if (alive) generatingSku.value = false
	}
}

function toggleQuickPrefix() {
	quickPrefixOpen.value = !quickPrefixOpen.value
	quickPrefixError.value = ""
	if (quickPrefixOpen.value) {
		quickPrefixForm.prefix = ""
		quickPrefixForm.label = ""
		quickPrefixForm.separator = "-"
		quickPrefixForm.digits = 4
	}
}

async function saveQuickPrefix() {
	if (quickPrefixSaving.value) return
	const code = String(quickPrefixForm.prefix || "").trim().toUpperCase()
	if (!code) {
		quickPrefixError.value = t("products.quickAddRequired")
		return
	}
	quickPrefixSaving.value = true
	quickPrefixError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.create_sku_prefix", {
			prefix: code,
			label: String(quickPrefixForm.label || "").trim(),
			separator: quickPrefixForm.separator ?? "-",
			digits: Number(quickPrefixForm.digits) || 4,
			is_default: skuPrefixes.value.length === 0 ? 1 : 0,
		})
		if (!alive) return
		if (Array.isArray(res?.prefixes)) {
			skuPrefixes.value = res.prefixes
		}
		const addedCode = res?.prefix?.prefix || code
		selectedPrefix.value = addedCode
		quickPrefixOpen.value = false
		await generateAutoSku()
	} catch (error) {
		if (alive) {
			quickPrefixError.value = error?.message || t("products.quickAddFailed")
		}
	} finally {
		if (alive) quickPrefixSaving.value = false
	}
}

function toggleQuickUnit() {
	quickUnitOpen.value = !quickUnitOpen.value
	quickUnitError.value = ""
	if (quickUnitOpen.value) {
		quickUnitName.value = ""
	}
}

async function saveQuickUnit() {
	if (quickUnitSaving.value) return
	const name = String(quickUnitName.value || "").trim()
	if (!name) {
		quickUnitError.value = t("products.quickAddRequired")
		return
	}
	quickUnitSaving.value = true
	quickUnitError.value = ""
	try {
		const created = await callMethod("ropi_pos_2.api.catalog.save_unit", {
			outlet: props.activeOutlet,
			data: { unit_name: name, is_active: 1 },
		})
		if (!alive) return
		if (created?.name) {
			emit("unit-created", created)
			props.form.unit = created.name
			props.form.hq_unit_name = ""
		}
		quickUnitOpen.value = false
		quickUnitName.value = ""
	} catch (error) {
		if (alive) {
			quickUnitError.value = error?.message || t("products.quickAddFailed")
		}
	} finally {
		if (alive) quickUnitSaving.value = false
	}
}

function toggleQuickCategory() {
	quickCategoryOpen.value = !quickCategoryOpen.value
	quickCategoryError.value = ""
	if (quickCategoryOpen.value) {
		quickCategoryName.value = ""
	}
}

async function saveQuickCategory() {
	if (quickCategorySaving.value) return
	const name = String(quickCategoryName.value || "").trim()
	if (!name) {
		quickCategoryError.value = t("products.quickAddRequired")
		return
	}
	quickCategorySaving.value = true
	quickCategoryError.value = ""
	try {
		const created = await callMethod("ropi_pos_2.api.catalog.save_category", {
			outlet: props.activeOutlet,
			data: { category_name: name, is_active: 1 },
		})
		if (!alive) return
		if (created?.name) {
			emit("category-created", created)
			props.form.category = created.name
		}
		quickCategoryOpen.value = false
		quickCategoryName.value = ""
	} catch (error) {
		if (alive) {
			quickCategoryError.value = error?.message || t("products.quickAddFailed")
		}
	} finally {
		if (alive) quickCategorySaving.value = false
	}
}

onMounted(() => {
	loadSkuPrefixes()
})

onBeforeUnmount(() => {
	alive = false
})

const usesComponents = computed(
	() =>
		props.isInventoryEnabled &&
		props.form.show_in_pos &&
		(props.stockMode === "auto" || props.stockMode === "batch"),
)

const showStockColumn = computed(() => {
	if (!props.form.track_stock) return false
	if (!props.isInventoryEnabled) return true
	return Boolean(props.form.name) && !usesComponents.value
})

const trackStockDescription = computed(() => {
	if (usesComponents.value) return t("products.trackStockLockedComponent")
	return props.form.track_stock
		? t("products.trackStockOnDesc")
		: t("products.trackStockOffDesc")
})

const descriptionLength = computed(
	() => String(props.form.description || "").length,
)

const quickPrefixPreview = computed(() => {
	const code =
		String(quickPrefixForm.prefix || "")
			.trim()
			.toUpperCase()
			.replace(/[^A-Z0-9]/g, "") || "ROT"
	const sep = String(quickPrefixForm.separator ?? "-")
	const digits = Math.min(8, Math.max(2, Number(quickPrefixForm.digits) || 4))
	return `${code}${sep}${"1".padStart(digits, "0")}`
})

const inlineMargin = computed(() => {
	if (!props.form.show_in_pos || usesComponents.value) return null
	const price = toFiniteNumber(props.form.price, 0)
	const hpp = toFiniteNumber(props.form.hpp, 0)
	if (price <= 0 && hpp <= 0) return null
	const rp = price - hpp
	const pct = price > 0 ? `${((rp / price) * 100).toFixed(1).replace(".", ",")}%` : "-"
	return {
		text: t("products.marginInline", { rp: formatRupiah(rp), pct }),
		isNegative: rp < 0,
		toneClass: rp < 0 ? "is-negative" : rp > 0 ? "is-positive" : "",
	}
})

function formatOptionLabel(label, isActive) {
	return Number(isActive) ? label : `${label} ${t("common.inactiveSuffix")}`
}

function copySkuToBarcode() {
	const sku = String(props.form.sku || "").trim()
	if (sku) {
		props.form.barcode = sku
	}
}
</script>

<style scoped>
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
.form-grid-2.single-col {
	grid-template-columns: minmax(0, 1fr);
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
}
.field-control {
	min-height: 42px;
}
.sku-auto-row,
.select-with-add {
	display: flex;
	align-items: stretch;
	gap: 6px;
}
.sku-auto-row {
	margin-top: 2px;
	flex-wrap: wrap;
}
.sku-prefix-select,
.select-grow {
	flex: 1 1 auto;
	min-width: 0;
}
.sku-prefix-select {
	flex: 1 1 130px;
	min-width: 110px;
	min-height: 36px;
	font-size: 13px;
}
.sku-gen-btn {
	flex-shrink: 0;
	min-height: 36px;
	padding: 0 10px;
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12.5px;
	white-space: nowrap;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.sku-gen-btn .ms {
	font-size: 16px;
}
.inline-plus-btn {
	flex-shrink: 0;
	min-width: 38px;
	min-height: 38px;
	padding: 0 8px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 4px;
	font-size: 12.5px;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.inline-plus-btn.is-labeled {
	padding: 0 12px;
}
.inline-plus-btn .ms {
	font-size: 18px;
}
.quick-add-box {
	margin-top: 4px;
	padding: 10px;
	border-radius: 10px;
	border: 1px solid #cbd5e1;
	background: #f8fafc;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.quick-add-title {
	font-size: 12.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.quick-prefix-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 8px;
}
.quick-field {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
}
.quick-label {
	font-size: 11.5px;
	font-weight: 600;
	color: #475569;
}
.quick-input {
	min-height: 38px;
	font-size: 13px;
}
.quick-add-footer {
	display: flex;
	flex-wrap: wrap;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.quick-preview {
	font-size: 11.5px;
	font-weight: 700;
	color: #0369a1;
	background: #e0f2fe;
	padding: 3px 8px;
	border-radius: 999px;
}
.quick-add-actions {
	display: flex;
	justify-content: flex-end;
	gap: 6px;
}
.quick-action-btn {
	min-height: 36px;
	padding: 0 12px;
	font-size: 12.5px;
}
.inline-error {
	margin: 0;
	font-size: 12px;
	color: #b91c1c;
}
.action-btn {
	min-height: 40px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.inline-margin {
	margin: -4px 0 0;
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
}
.inline-margin.is-positive {
	color: #15803d;
}
.inline-margin.is-negative {
	color: #b91c1c;
}
.margin-warn {
	font-weight: 500;
}
.track-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 14px;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid #cbd5e1;
	background: #f8fafc;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.track-card.is-active {
	border-color: #93c5fd;
	background: #eff6ff;
}
.track-card.is-locked {
	cursor: default;
	opacity: 0.88;
}
.track-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.track-copy strong {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.track-copy small {
	font-size: 12px;
	color: #475569;
	line-height: 1.4;
}
.toggle-wrap {
	position: relative;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
}
.toggle-input {
	position: absolute;
	opacity: 0;
	width: 44px;
	height: 28px;
	margin: 0;
	cursor: pointer;
}
.toggle-track {
	width: 44px;
	height: 24px;
	border-radius: 999px;
	background: #94a3b8;
	padding: 2px;
	display: inline-flex;
	align-items: center;
	transition: background-color 140ms ease-out;
}
.toggle-thumb {
	width: 20px;
	height: 20px;
	border-radius: 999px;
	background: #ffffff;
	transition: transform 140ms ease-out;
}
.toggle-input:checked + .toggle-track {
	background: var(--primary, #0070cc);
}
.toggle-input:checked + .toggle-track .toggle-thumb {
	transform: translateX(20px);
}
.toggle-input:focus-visible + .toggle-track {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.readonly-stock-box {
	display: flex;
	flex-direction: column;
	gap: 2px;
	padding: 9px 12px;
	border-radius: 10px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
}
.readonly-stock-box strong {
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.readonly-stock-box small {
	font-size: 11.5px;
	color: #475569;
}
.barcode-row {
	display: flex;
	align-items: stretch;
	gap: 8px;
}
.barcode-input {
	flex: 1;
	min-width: 0;
}
.copy-sku-btn {
	flex-shrink: 0;
	min-height: 42px;
	padding: 0 12px;
	display: inline-flex;
	align-items: center;
	gap: 5px;
	white-space: nowrap;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.copy-sku-btn .ms {
	font-size: 17px;
}
.label-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
}
.char-count {
	font-size: 12px;
	color: #475569;
}
.active-toggle-row {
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
.active-toggle-row input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
@media (hover: hover) and (pointer: fine) {
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.field-control,
	.form-textarea,
	.sku-prefix-select,
	.quick-input {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.field-control,
	.copy-sku-btn,
	.active-toggle-row,
	.sku-prefix-select,
	.sku-gen-btn,
	.inline-plus-btn,
	.quick-input,
	.quick-action-btn {
		min-height: 44px;
	}
	.inline-plus-btn {
		min-width: 44px;
	}
}
</style>
