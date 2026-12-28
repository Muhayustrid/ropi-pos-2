<template>
	<details
		class="adv-details"
		:open="open"
		data-product-advanced
		@toggle="$emit('update:open', $event.target.open)"
	>
		<summary class="adv-summary">
			<span class="adv-summary-left">
				<span class="ms adv-summary-ico" aria-hidden="true">tune</span>
				<span>{{ t("products.advancedSettings") }}</span>
			</span>
			<span class="ms adv-chevron" aria-hidden="true">expand_more</span>
		</summary>

		<div class="adv-body">
			<div class="role-header-row">
				<span class="section-heading">{{ t("products.itemRoleLabel") }}</span>
				<button
					v-if="!form.name && isHqBridgeActive"
					type="button"
					class="btn btn-secondary btn-xs"
					data-hq-picker-toggle
					@click="$emit('toggle-hq-picker')"
				>
					<span class="ms" aria-hidden="true">download</span>
					<span>
						{{ showHqPicker ? t("products.hqPickerHide") : t("products.hqPickerButton") }}
					</span>
				</button>
			</div>

			<div
				class="choice-grid"
				role="radiogroup"
				:aria-label="t('products.itemRoleLabel')"
			>
				<button
					type="button"
					role="radio"
					class="choice-card"
					:class="{ selected: form.show_in_pos }"
					:aria-checked="form.show_in_pos"
					data-item-role="menu"
					@click="$emit('set-item-role', 'menu')"
				>
					<span class="ms choice-ico" aria-hidden="true">storefront</span>
					<span class="choice-copy">
						<strong>{{ t("products.roleMenuTitle") }}</strong>
						<small>{{ t("products.roleMenuDesc") }}</small>
					</span>
				</button>
				<button
					type="button"
					role="radio"
					class="choice-card"
					:class="{ selected: !form.show_in_pos }"
					:aria-checked="!form.show_in_pos"
					data-item-role="raw"
					@click="$emit('set-item-role', 'raw')"
				>
					<span class="ms choice-ico" aria-hidden="true">inventory</span>
					<span class="choice-copy">
						<strong>{{ t("products.roleRawTitle") }}</strong>
						<small>{{ t("products.roleRawDesc") }}</small>
					</span>
				</button>
			</div>

			<div
				v-if="!form.name && isHqBridgeActive && showHqPicker"
				class="hq-picker-box"
				data-hq-catalog-picker
			>
				<label for="prod-hq-picker" class="form-label">
					{{ t("products.hqPickerTitle") }}
				</label>
				<SearchableSelect
					id="prod-hq-picker"
					:model-value="selectedHqCatalogCode"
					:options="hqCatalogOptions"
					:placeholder="
						hqCatalogLoading
							? t('products.hqPickerLoading')
							: t('products.hqPickerPlaceholder')
					"
					:disabled="hqCatalogLoading"
					data-hq-catalog-select
					@update:model-value="$emit('update:selectedHqCatalogCode', $event)"
					@change="$emit('select-hq-item')"
				/>
				<small v-if="hqCatalogError" class="hq-picker-error">
					{{ hqCatalogError }}
				</small>
				<small v-else class="field-hint">
					{{ t("products.hqPickerHint") }}
				</small>
			</div>

			<div v-if="form.show_in_pos" class="adv-subblock">
				<span class="section-heading">{{ t("products.stockModeLabel") }}</span>
				<div
					class="choice-grid choice-grid-3"
					role="radiogroup"
					:aria-label="t('products.stockModeLabel')"
				>
					<button
						type="button"
						role="radio"
						class="choice-card"
						:class="{ selected: stockMode === 'own' }"
						:aria-checked="stockMode === 'own'"
						data-stock-mode="own"
						@click="$emit('set-stock-mode', 'own')"
					>
						<span class="choice-copy">
							<strong>{{ t("products.stockModeOwnTitle") }}</strong>
							<small>{{ t("products.stockModeOwnDesc") }}</small>
						</span>
					</button>
					<button
						type="button"
						role="radio"
						class="choice-card"
						:class="{ selected: stockMode === 'auto' }"
						:aria-checked="stockMode === 'auto'"
						data-stock-mode="auto"
						@click="$emit('set-stock-mode', 'auto')"
					>
						<span class="choice-copy">
							<strong>{{ t("products.stockModeAutoTitle") }}</strong>
							<small>{{ t("products.stockModeAutoDesc") }}</small>
						</span>
					</button>
					<button
						type="button"
						role="radio"
						class="choice-card"
						:class="{ selected: stockMode === 'batch' }"
						:aria-checked="stockMode === 'batch'"
						data-stock-mode="batch"
						@click="$emit('set-stock-mode', 'batch')"
					>
						<span class="choice-copy">
							<strong>{{ t("products.stockModeBatchTitle") }}</strong>
							<small>{{ t("products.stockModeBatchDesc") }}</small>
						</span>
					</button>
				</div>

				<div
					v-if="stockMode === 'auto' || stockMode === 'batch'"
					class="components-surface"
				>
					<div class="components-head">
						<small class="field-hint">
							{{
								stockMode === "batch"
									? t("products.batchComponentsHint")
									: t("products.componentsHint")
							}}
						</small>
						<button
							type="button"
							class="btn btn-secondary btn-xs"
							data-add-component
							@click="$emit('add-component')"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("products.addComponent") }}</span>
						</button>
					</div>

					<div
						v-for="(row, idx) in form.components"
						:key="row.key"
						class="component-row"
					>
						<div class="form-field">
							<SearchableSelect
								v-model="row.ingredient"
								:options="ingredientOptions(row)"
								:placeholder="t('products.selectComponentIngredient')"
								:data-component-ingredient="idx"
							/>
						</div>
						<div class="component-qty-wrap">
							<IndonesianNumberInput
								v-model="row.qty"
								class="field-control"
								:placeholder="t('products.componentQtyLabel')"
								:data-component-qty="idx"
							/>
							<span class="comp-unit-pill" :data-component-unit="idx">
								{{ ingredientUnitLabel(row.ingredient) || "-" }}
							</span>
						</div>
						<button
							type="button"
							class="btn btn-outline btn-icon control-btn danger-outline"
							:data-remove-component="idx"
							:aria-label="t('products.removeComponent', { index: idx + 1 })"
							@click="$emit('remove-component', idx)"
						>
							<span class="ms" aria-hidden="true">delete</span>
						</button>
					</div>

					<div
						v-if="form.components.length"
						class="comp-summary"
						data-component-hpp-preview
					>
						<span>{{ t("products.componentEstHpp") }}:</span>
						<strong class="tabular-nums">
							{{ formatRupiah(formComponentEstHpp) }}
						</strong>
					</div>
				</div>

				<div v-else class="conversion-subblock">
					<label class="checkbox-control compact-toggle">
						<input
							:checked="showPurchaseConversion"
							type="checkbox"
							data-toggle-purchase-uom
							@change="$emit('update:showPurchaseConversion', $event.target.checked)"
						/>
						<span>{{ t("products.togglePurchaseUom") }}</span>
					</label>

					<div v-if="showPurchaseConversion" class="form-grid-2">
						<div class="form-field">
							<label for="prod-purchase-uom" class="form-label">
								{{ t("products.purchaseUomLabel") }}
							</label>
							<input
								id="prod-purchase-uom"
								v-model="form.purchase_uom"
								type="text"
								class="form-input field-control"
								:placeholder="t('products.purchaseUomPlaceholder')"
								data-product-purchase-uom
							/>
						</div>
						<div class="form-field">
							<label for="prod-conv-factor" class="form-label">
								{{ t("products.conversionFactorLabel") }}
							</label>
							<IndonesianNumberInput
								id="prod-conv-factor"
								v-model="form.purchase_conversion_factor"
								:disabled="!String(form.purchase_uom || '').trim()"
								data-product-conversion-factor
							/>
							<small v-if="conversionPreviewText" class="field-hint">
								{{ conversionPreviewText }}
							</small>
						</div>
					</div>
				</div>
			</div>

			<div v-else class="conversion-subblock">
				<span class="section-heading">{{ t("products.conversionHeading") }}</span>
				<small class="field-hint">{{ t("products.conversionHint") }}</small>
				<div class="form-grid-2">
					<div class="form-field">
						<label for="prod-purchase-uom" class="form-label">
							{{ t("products.purchaseUomLabel") }}
						</label>
						<input
							id="prod-purchase-uom"
							v-model="form.purchase_uom"
							type="text"
							class="form-input field-control"
							:placeholder="t('products.purchaseUomPlaceholder')"
							data-product-purchase-uom
						/>
					</div>
					<div class="form-field">
						<label for="prod-conv-factor" class="form-label">
							{{ t("products.conversionFactorLabel") }}
						</label>
						<IndonesianNumberInput
							id="prod-conv-factor"
							v-model="form.purchase_conversion_factor"
							:disabled="!String(form.purchase_uom || '').trim()"
							data-product-conversion-factor
						/>
						<small v-if="conversionPreviewText" class="field-hint">
							{{ conversionPreviewText }}
						</small>
					</div>
				</div>
			</div>
		</div>
	</details>
</template>

<script setup>
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import { formatRupiah, t } from "@/utils/i18n"

defineProps({
	open: { type: Boolean, default: false },
	form: { type: Object, required: true },
	stockMode: { type: String, required: true },
	isHqBridgeActive: { type: Boolean, default: false },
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

defineEmits([
	"update:open",
	"update:selectedHqCatalogCode",
	"update:showPurchaseConversion",
	"toggle-hq-picker",
	"select-hq-item",
	"set-item-role",
	"set-stock-mode",
	"add-component",
	"remove-component",
])
</script>

<style scoped>
.adv-details {
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	background: #f8fafc;
}
.adv-summary {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	min-height: 44px;
	padding: 10px 14px;
	list-style: none;
	cursor: pointer;
	font-size: 13.5px;
	font-weight: 600;
	color: #334155;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
}
.adv-summary::-webkit-details-marker {
	display: none;
}
.adv-summary-left {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
}
.adv-summary-ico,
.adv-chevron {
	font-size: 19px;
	color: #475569;
	flex-shrink: 0;
}
.adv-details[open] .adv-chevron {
	transform: rotate(180deg);
}
.adv-body {
	display: flex;
	flex-direction: column;
	gap: 14px;
	padding: 0 14px 14px;
	border-top: 1px solid #e2e8f0;
	padding-top: 14px;
}
.adv-subblock,
.conversion-subblock,
.components-surface {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.role-header-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.section-heading {
	font-size: 13px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.choice-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 8px;
}
.choice-grid-3 {
	grid-template-columns: repeat(3, minmax(0, 1fr));
}
.choice-card {
	display: flex;
	align-items: flex-start;
	gap: 8px;
	padding: 10px 12px;
	border: 1.5px solid #cbd5e1;
	border-radius: 10px;
	background: #ffffff;
	text-align: left;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out,
		transform 100ms ease-out;
}
.choice-card:active {
	transform: scale(0.98);
}
.choice-card.selected {
	border-color: var(--primary, #0070cc);
	background: #eff6ff;
}
.choice-ico {
	font-size: 19px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
	margin-top: 1px;
}
.choice-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.choice-copy strong {
	font-size: 13px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
}
.choice-copy small {
	font-size: 11.5px;
	color: #475569;
	line-height: 1.35;
}
.hq-picker-box {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 12px;
	border-radius: 10px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
}
.hq-picker-error {
	font-size: 12px;
	color: #b91c1c;
}
.components-surface {
	padding: 12px;
	border-radius: 10px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
}
.components-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.component-row {
	display: grid;
	grid-template-columns: minmax(0, 1fr) 156px auto;
	gap: 8px;
	align-items: center;
}
.component-qty-wrap {
	display: flex;
	align-items: center;
	gap: 6px;
}
.comp-unit-pill {
	min-width: 44px;
	text-align: center;
	padding: 6px 8px;
	border-radius: 8px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	font-size: 12px;
	font-weight: 600;
	color: #475569;
	flex-shrink: 0;
}
.comp-summary {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	padding-top: 8px;
	border-top: 1px dashed #cbd5e1;
	font-size: 13px;
	color: #0f172a;
}
.conversion-subblock {
	padding-top: 10px;
	border-top: 1px dashed #cbd5e1;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
}
.field-control {
	min-height: 40px;
}
.control-btn {
	min-height: 40px;
	min-width: 40px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.btn-xs {
	min-height: 34px;
	padding: 4px 10px;
	font-size: 12px;
	display: inline-flex;
	align-items: center;
	gap: 4px;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 36px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
	flex-shrink: 0;
}
@media (hover: hover) and (pointer: fine) {
	.choice-card:hover:not(.selected) {
		border-color: #93c5fd;
		background: #f8fafc;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (max-width: 680px) {
	.choice-grid,
	.choice-grid-3,
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.component-row {
		grid-template-columns: minmax(0, 1fr) auto;
	}
	.component-row > .form-field {
		grid-column: 1 / -1;
	}
	.field-control,
	.control-btn,
	.checkbox-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
