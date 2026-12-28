<template>
	<section class="catalog-page">
		<PageHeader title="products.title">
			<template #actions>
				<button
					v-if="!isInventoryEnabled && activeOutlet"
					type="button"
					class="btn btn-secondary action-btn"
					data-open-daily-stock
					@click="openDailyStock"
				>
					<span class="ms" aria-hidden="true">inventory_2</span>
					<span>{{ t("products.openDailyStock") }}</span>
				</button>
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
			<div v-if="isInventoryEnabled" class="page-tabs" role="tablist" :aria-label="t('products.tabsLabel')">
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ active: showInPosFilter === '' }"
					:aria-selected="showInPosFilter === ''"
					data-product-tab="all"
					@click="selectProductTab('')"
				>
					{{ t("products.tabAll") }}
				</button>
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ active: showInPosFilter === '1' }"
					:aria-selected="showInPosFilter === '1'"
					data-product-tab="menu"
					@click="selectProductTab('1')"
				>
					{{ t("products.tabMenu") }}
				</button>
				<button
					type="button"
					role="tab"
					class="tab-btn"
					:class="{ active: showInPosFilter === '0' }"
					:aria-selected="showInPosFilter === '0'"
					data-product-tab="raw"
					@click="selectProductTab('0')"
				>
					{{ t("products.tabRaw") }}
				</button>
			</div>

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

				<DataTable
					v-else
					:rows="visibleProducts"
					:columns="columns"
					row-key="name"
					:clickable="true"
					:row-attributes="(row) => ({ 'data-product-row': row.name })"
					@row-click="openEditDialog"
				>
					<template #cell-product="{ row }">
						<div class="product-name-cell">
							<strong class="cell-primary">{{ row.product_name }}</strong>
							<span
								v-if="isInventoryEnabled && isHqBridgeActive && row.hq_item_code"
								class="hq-pill"
								data-product-hq-badge
								:title="t('products.hqLinkedStatus', { code: row.hq_item_code })"
							>
								{{ t("products.hqBadge") }}
							</span>
							<span
								v-if="isInventoryEnabled && Number(row.show_in_pos ?? 1) === 0"
								class="non-pos-pill"
								data-product-non-pos
							>
								{{ t("products.nonPosTag") }}
							</span>
							<span
								v-if="isInventoryEnabled && Number(row.has_components) === 1"
								class="comp-pill"
								data-product-components-badge
							>
								{{ t("products.componentCountBadge", { count: (row.components || []).length }) }}
							</span>
						</div>
					</template>
					<template #cell-category="{ row }">
						{{ categoryLabel(row.category) }}
					</template>
					<template #cell-unit="{ row }">
						{{ unitLabel(row.unit) }}
					</template>
					<template #cell-price="{ row }">
						<div v-if="hasActivePrice(row)" class="price-cell">
							<span class="tabular-nums cell-strong">
								{{ formatRupiah(row.active_price) }}
							</span>
							<span
								v-if="row.price_source === 'price_list'"
								class="price-override-pill"
								data-product-price-override
							>
								{{ t("products.priceOverrideBadge") }}
							</span>
						</div>
						<span v-else class="cell-muted">-</span>
					</template>
					<template #cell-hpp="{ row }">
						<span class="tabular-nums">{{ formatRupiah(effectiveRowHpp(row)) }}</span>
					</template>
					<template #cell-margin="{ row }">
						<div
							v-if="hasActivePrice(row)"
							class="margin-cell tabular-nums"
							:class="marginToneClass(row.active_price, effectiveRowHpp(row))"
						>
							<span>{{ formatRupiah(computeMargin(row.active_price, effectiveRowHpp(row)).rp) }}</span>
							<small>{{ formatMarginPercent(row.active_price, effectiveRowHpp(row)) }}</small>
						</div>
						<span v-else class="cell-muted">-</span>
					</template>
					<template #cell-stock="{ row }">
						<template v-if="!isInventoryEnabled">
							<span v-if="Number(row.track_stock)" class="tabular-nums cell-strong" data-stock-tracked>
								{{ formatQuantity(row.current_stock) }}{{ row.unit_name ? ` ${row.unit_name}` : "" }}
							</span>
							<span v-else class="cell-muted">{{ t("products.untracked") }}</span>
						</template>
						<template v-else>
							<span
								v-if="Number(row.track_stock)"
								class="stock-tracked"
								data-stock-tracked
								:title="t('products.tracked')"
							>
								<span class="ms stock-check-ico" aria-hidden="true">check_circle</span>
								<span>{{ t("products.tracked") }}</span>
							</span>
							<span v-else class="cell-muted">{{ t("products.untracked") }}</span>
						</template>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
							:tone="Number(row.is_active) ? 'success' : 'gray'"
						/>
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

		<FormPageSheet
			v-if="dialogOpen"
			data-product-sheet
			max-width="960px"
			:title="form.name ? t('products.edit') : t('products.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<template #actions>
				<button
					v-if="form.name"
					type="button"
					class="btn btn-outline action-btn danger-outline"
					:data-delete-product="form.name"
					:disabled="saving || deleting"
					@click="requestDelete({ name: form.name, product_name: form.product_name })"
				>
					<span class="ms" aria-hidden="true">delete</span>
					<span>{{ t("common.delete") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="saving || deleting"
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
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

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

				<template v-if="isInventoryEnabled">
					<div class="role-header-row">
						<span class="section-heading">{{ t("products.itemRoleLabel") }}</span>
						<button
							v-if="!form.name && isHqBridgeActive"
							type="button"
							class="btn btn-secondary btn-xs"
							data-hq-picker-toggle
							@click="toggleHqPicker"
						>
							<span class="ms" aria-hidden="true">download</span>
							<span>{{ showHqPicker ? t("products.hqPickerHide") : t("products.hqPickerButton") }}</span>
						</button>
					</div>

					<div class="choice-grid" role="radiogroup" :aria-label="t('products.itemRoleLabel')">
						<button
							type="button"
							role="radio"
							class="choice-card"
							:class="{ selected: form.show_in_pos }"
							:aria-checked="form.show_in_pos"
							data-item-role="menu"
							@click="setItemRole('menu')"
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
							@click="setItemRole('raw')"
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
							v-model="selectedHqCatalogCode"
							:options="hqCatalogOptions"
							:placeholder="
								hqCatalogLoading
									? t('products.hqPickerLoading')
									: t('products.hqPickerPlaceholder')
							"
							:disabled="hqCatalogLoading"
							data-hq-catalog-select
							@change="handleSelectHqCatalogItem"
						/>
						<small v-if="hqCatalogError" class="hq-picker-error">
							{{ hqCatalogError }}
						</small>
						<small v-else class="field-hint">
							{{ t("products.hqPickerHint") }}
						</small>
					</div>
				</template>

				<div class="form-section form-grid-2">
					<div class="form-field span-2">
						<label for="prod-name" class="form-label">
							{{ form.show_in_pos ? t("products.nameLabel") : t("products.rawNameLabel") }}
							<span class="required">*</span>
						</label>
						<input
							id="prod-name"
							v-model="form.product_name"
							type="text"
							class="form-input field-control"
							data-product-name
							:placeholder="
								form.show_in_pos
									? t('products.namePlaceholder')
									: t('products.rawNamePlaceholder')
							"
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
						<label for="prod-unit" class="form-label">
							{{ form.show_in_pos ? t("products.menuUnitLabel") : t("products.rawUnitLabel") }}
						</label>
						<select
							id="prod-unit"
							v-model="form.unit"
							class="form-input form-select field-control"
							@change="form.hq_unit_name = ''"
						>
							<option value="">{{ t("common.noneOption") }}</option>
							<option v-for="unit in units" :key="unit.name" :value="unit.name">
								{{ formatOptionLabel(unit.unit_name, unit.is_active) }}
							</option>
						</select>
						<small v-if="!form.unit && form.hq_unit_name" class="field-hint">
							{{ t("products.hqUnitAutoHint", { unit: form.hq_unit_name }) }}
						</small>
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

					<div v-if="form.show_in_pos" class="form-field span-2">
						<label for="prod-price" class="form-label">
							{{ t("products.priceLabel") }}
						</label>
						<IndonesianNumberInput
							id="prod-price"
							v-model="form.price"
							data-product-price
						/>
						<small class="field-hint">{{ t("products.priceHint") }}</small>
					</div>
				</div>

				<div v-if="!isInventoryEnabled" class="form-section stock-own-block">
					<div class="form-grid-2">
						<div class="form-field">
							<label for="prod-hpp" class="form-label">{{ t("products.hppLabel") }}</label>
							<IndonesianNumberInput
								id="prod-hpp"
								v-model="form.hpp"
								data-product-hpp
							/>
						</div>
						<div class="form-field checkbox-field">
							<label class="checkbox-control">
								<input v-model="form.track_stock" type="checkbox" data-product-track-stock />
								<span>{{ t("products.trackStockLabel") }}</span>
							</label>
							<small class="field-hint">{{ t("products.trackStockSimpleHint") }}</small>
						</div>
					</div>
					<div v-if="form.track_stock" class="form-grid-2">
						<div class="form-field">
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
					</div>
				</div>

				<div v-else-if="form.show_in_pos" class="form-section">
					<span class="section-heading">{{ t("products.stockModeLabel") }}</span>
					<div class="choice-grid choice-grid-3" role="radiogroup" :aria-label="t('products.stockModeLabel')">
						<button
							type="button"
							role="radio"
							class="choice-card"
							:class="{ selected: stockMode === 'own' }"
							:aria-checked="stockMode === 'own'"
							data-stock-mode="own"
							@click="setStockMode('own')"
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
							@click="setStockMode('auto')"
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
							@click="setStockMode('batch')"
						>
							<span class="choice-copy">
								<strong>{{ t("products.stockModeBatchTitle") }}</strong>
								<small>{{ t("products.stockModeBatchDesc") }}</small>
							</span>
						</button>
					</div>

					<div v-if="stockMode === 'auto' || stockMode === 'batch'" class="components-surface">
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
								@click="addComponentRow"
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
								@click="removeComponentRow(idx)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>

						<div v-if="form.components.length" class="comp-summary" data-component-hpp-preview>
							<span>{{ t("products.componentEstHpp") }}:</span>
							<strong class="tabular-nums">{{ formatRupiah(formComponentEstHpp) }}</strong>
						</div>
					</div>

					<div v-else class="stock-own-block">
						<div class="form-grid-2">
							<div class="form-field">
								<label for="prod-hpp" class="form-label">{{ t("products.hppLabel") }}</label>
								<IndonesianNumberInput
									id="prod-hpp"
									v-model="form.hpp"
									data-product-hpp
								/>
							</div>
							<div class="form-field checkbox-field">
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
						</div>

						<label class="checkbox-control compact-toggle">
							<input
								v-model="showPurchaseConversion"
								type="checkbox"
								data-toggle-purchase-uom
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

				<div v-else class="form-section raw-stock-block">
					<div class="form-grid-2">
						<div class="form-field">
							<label for="prod-hpp" class="form-label">{{ t("products.rawHppLabel") }}</label>
							<IndonesianNumberInput
								id="prod-hpp"
								v-model="form.hpp"
								data-product-hpp
							/>
						</div>
						<div class="form-field checkbox-field">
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
					</div>

					<div class="conversion-subblock">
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

				<div class="form-section">
					<ImageUploadField
						v-if="form.show_in_pos"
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
							rows="2"
							class="form-input form-textarea"
							:placeholder="t('products.descriptionPlaceholder')"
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
		</FormPageSheet>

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
import { computed, inject, onBeforeUnmount, reactive, ref, watch } from "vue"
import { routerKey } from "vue-router"
import { callMethod } from "@/api/client"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"

const auth = useAuthStore()
const router = inject(routerKey, null)
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

function openDailyStock() {
	router?.push("/daily-stock")
}
const isInventoryEnabled = computed(() => auth.isInventoryEnabled)
const visibleProducts = computed(() => {
	if (isInventoryEnabled.value) {
		return products.value
	}
	return products.value.filter((row) => Number(row.show_in_pos ?? 1) === 1)
})
const isHqBridgeActive = computed(() => {
	const mode = String(auth.activeOutlet?.hq_bridge_mode || "Off").trim()
	return mode === "Remote REST API" || mode === "Same-Site"
})

const products = ref([])
const ingredientPool = ref([])
const categories = ref([])
const units = ref([])
const hqCatalogItems = ref([])
const hqCatalogLoading = ref(false)
const hqCatalogError = ref("")
const selectedHqCatalogCode = ref("")
const showHqPicker = ref(false)
const stockMode = ref("own")
const showPurchaseConversion = ref(false)
const searchQuery = ref("")
const selectedCategory = ref("")
const showInPosFilter = ref("")
const includeInactive = ref(false)
const filterOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const imageUploading = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const formCurrentStock = ref(0)
const initialManualStock = ref(0)
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let hqCatalogSeq = 0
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
])

const categoriesById = computed(() =>
	Object.fromEntries(categories.value.map((row) => [row.name, row])),
)
const unitsById = computed(() =>
	Object.fromEntries(units.value.map((row) => [row.name, row])),
)
const hqCatalogOptions = computed(() =>
	hqCatalogItems.value.map((item) => ({
		value: item.hq_item_code,
		label: formatHqCatalogOption(item),
		searchText: [item.hq_item_code, item.item_name, item.stock_uom, item.item_group]
			.filter(Boolean)
			.join(" "),
	})),
)
const activeFilterCount = computed(
	() => (selectedCategory.value ? 1 : 0) + (includeInactive.value ? 1 : 0),
)

function emptyForm() {
	return {
		name: "",
		product_name: "",
		sku: "",
		barcode: "",
		category: "",
		unit: "",
		hq_unit_name: "",
		purchase_uom: "",
		purchase_conversion_factor: 1,
		price: 0,
		hpp: 0,
		manual_stock: 0,
		track_stock: false,
		show_in_pos: true,
		hq_item_code: "",
		component_mode: "Auto",
		components: [],
		image: "",
		description: "",
		is_active: true,
	}
}

let compRowKey = 1

const productsById = computed(() => {
	const map = {}
	for (const row of products.value) {
		map[row.name] = row
	}
	for (const row of ingredientPool.value) {
		map[row.name] = row
	}
	return map
})

function effectiveRowHpp(row) {
	if (isInventoryEnabled.value && Number(row?.has_components) === 1 && row?.component_mode !== "Batch") {
		return toFiniteNumber(row.estimated_component_hpp, row.hpp)
	}
	return toFiniteNumber(row?.hpp, 0)
}

const formStockUnitLabel = computed(() => {
	if (form.unit) return unitLabel(form.unit)
	if (form.hq_unit_name) return form.hq_unit_name
	return "unit"
})

const conversionPreviewText = computed(() => {
	const pUom = String(form.purchase_uom || "").trim()
	const factor = toFiniteNumber(form.purchase_conversion_factor, 1)
	if (!pUom || factor <= 0) return ""
	return t("products.conversionPreview", {
		purchaseUom: pUom,
		factor: formatQuantity(factor),
		stockUnit: formStockUnitLabel.value,
	})
})

function ingredientOptions(currentRow) {
	const usedOther = new Set(
		form.components
			.filter((r) => r !== currentRow && r.ingredient)
			.map((r) => r.ingredient),
	)
	const source = ingredientPool.value.length ? ingredientPool.value : products.value
	return source
		.filter((p) => {
			if (!Number(p.is_active ?? 1)) return false
			if (form.name && p.name === form.name) return false
			if (Number(p.has_components) === 1 && p.name !== currentRow.ingredient) return false
			if (usedOther.has(p.name)) return false
			return true
		})
		.map((p) => {
			const unit = p.unit_name || unitLabel(p.unit)
			return {
				value: p.name,
				label: unit && unit !== "-" ? `${p.product_name} (${unit})` : p.product_name,
			}
		})
}

function ingredientUnitLabel(productId) {
	const prod = productsById.value[productId]
	if (!prod) return ""
	return prod.unit_name || (prod.unit ? unitLabel(prod.unit) : "")
}

const formComponentEstHpp = computed(() =>
	form.components.reduce((sum, row) => {
		const prod = productsById.value[row.ingredient]
		const qty = toFiniteNumber(row.qty, 0)
		if (!prod || qty <= 0) return sum
		return sum + qty * toFiniteNumber(prod.hpp, 0)
	}, 0),
)

function addComponentRow() {
	form.components.push({ key: compRowKey++, ingredient: "", qty: 1 })
}

function removeComponentRow(idx) {
	form.components.splice(idx, 1)
}

function hasActivePrice(row) {
	return (
		row?.active_price !== null &&
		row?.active_price !== undefined &&
		Number.isFinite(Number(row.active_price))
	)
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

function selectProductTab(val) {
	if (showInPosFilter.value === val) {
		return
	}
	clearSearchTimer()
	showInPosFilter.value = val
	loadProducts()
}

function setItemRole(role) {
	const isMenu = role === "menu"
	form.show_in_pos = isMenu
	if (!isMenu) {
		stockMode.value = "own"
		if (!form.name) {
			form.track_stock = true
		}
	}
}

function setStockMode(mode) {
	stockMode.value = mode
	if (mode === "auto" || mode === "batch") {
		form.track_stock = true
		form.component_mode = mode === "batch" ? "Batch" : "Auto"
		if (!form.components.length) {
			addComponentRow()
		}
	}
}

function toggleHqPicker() {
	showHqPicker.value = !showHqPicker.value
	if (showHqPicker.value && !hqCatalogItems.value.length && !hqCatalogLoading.value) {
		loadHqCatalog()
	}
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
		const list = Array.isArray(productRows) ? productRows : []
		products.value = list
		ingredientPool.value = list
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
		const params = {
			outlet,
			search: searchQuery.value.trim() || null,
			category: selectedCategory.value || null,
			include_inactive: includeInactive.value ? 1 : 0,
		}
		if (showInPosFilter.value !== "") {
			params.show_in_pos = Number(showInPosFilter.value)
		}
		const rows = await callMethod("ropi_pos_2.api.catalog.list_products", params)
		if (seq !== loadSeq) {
			return
		}
		const list = Array.isArray(rows) ? rows : []
		products.value = list
		if (
			showInPosFilter.value === "" &&
			!searchQuery.value.trim() &&
			!selectedCategory.value &&
			!includeInactive.value
		) {
			ingredientPool.value = list
		}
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

async function loadHqCatalog() {
	const outlet = activeOutlet.value
	if (!outlet || !isHqBridgeActive.value) {
		hqCatalogItems.value = []
		hqCatalogError.value = ""
		hqCatalogLoading.value = false
		return
	}
	const seq = ++hqCatalogSeq
	hqCatalogLoading.value = true
	hqCatalogError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.list_hq_catalog_items", {
			outlet,
			limit: 500,
		})
		if (seq !== hqCatalogSeq) {
			return
		}
		hqCatalogItems.value = Array.isArray(res?.items) ? res.items : []
		hqCatalogError.value = res?.error || ""
	} catch (error) {
		if (seq !== hqCatalogSeq) {
			return
		}
		hqCatalogItems.value = []
		hqCatalogError.value = error?.message || t("common.loadFailed")
	} finally {
		if (seq === hqCatalogSeq) {
			hqCatalogLoading.value = false
		}
	}
}

function formatHqCatalogOption(item) {
	return String(item?.item_name || item?.hq_item_code || "").trim()
}

function handleSelectHqCatalogItem() {
	const code = selectedHqCatalogCode.value
	if (!code) {
		return
	}
	const selected = hqCatalogItems.value.find((item) => item.hq_item_code === code)
	if (!selected) {
		return
	}
	if (selected.local_product?.name) {
		const existing = products.value.find((row) => row.name === selected.local_product.name)
		if (existing) {
			selectedHqCatalogCode.value = ""
			openEditDialog(existing)
			return
		}
	}
	form.product_name = selected.item_name || selected.hq_item_code
	form.hq_item_code = selected.hq_item_code
	const baseUom = String(selected.base_stock_uom || selected.stock_uom || "").trim()
	const purchaseUom = String(selected.stock_uom || baseUom).trim()
	const hasDistinctPurchase = Boolean(
		purchaseUom && baseUom && purchaseUom.toLowerCase() !== baseUom.toLowerCase(),
	)
	const cf = hasDistinctPurchase && toFiniteNumber(selected.conversion_factor, 1) > 0
		? toFiniteNumber(selected.conversion_factor, 1)
		: 1
	const rawRate = toFiniteNumber(selected.hq_rate, 0)
	form.hpp = cf > 1 ? Math.round((rawRate / cf) * 100) / 100 : rawRate
	form.purchase_uom = hasDistinctPurchase ? purchaseUom : ""
	form.purchase_conversion_factor = cf
	showPurchaseConversion.value = hasDistinctPurchase
	form.track_stock = true
	const uomKey = baseUom.toLowerCase()
	const matchedUnit = uomKey
		? units.value.find((u) => String(u.unit_name || "").trim().toLowerCase() === uomKey)
		: null
	if (matchedUnit) {
		form.unit = matchedUnit.name
		form.hq_unit_name = ""
	} else {
		form.unit = ""
		form.hq_unit_name = baseUom
	}
}

function openCreateDialog() {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	formCurrentStock.value = 0
	initialManualStock.value = 0
	selectedHqCatalogCode.value = ""
	showHqPicker.value = false
	stockMode.value = "own"
	showPurchaseConversion.value = false
	const isRawTab = isInventoryEnabled.value && showInPosFilter.value === "0"
	Object.assign(form, {
		...emptyForm(),
		show_in_pos: !isRawTab,
		track_stock: isRawTab || !isInventoryEnabled.value,
		manual_stock: 0,
	})
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	selectedHqCatalogCode.value = ""
	showHqPicker.value = false
	const curStock = toFiniteNumber(row.current_stock, 0)
	formCurrentStock.value = curStock
	initialManualStock.value = curStock
	const existingComponents = (row.components || []).map((c) => ({
		key: compRowKey++,
		ingredient: c.ingredient || "",
		qty: toFiniteNumber(c.qty, 1),
	}))
	const isMenu = Boolean(Number(row.show_in_pos ?? 1))
	const compMode = String(row.component_mode || "Auto").trim() === "Batch" ? "Batch" : "Auto"
	if (isInventoryEnabled.value && isMenu && existingComponents.length) {
		stockMode.value = compMode === "Batch" ? "batch" : "auto"
	} else {
		stockMode.value = "own"
	}
	showPurchaseConversion.value = Boolean(String(row.purchase_uom || "").trim())
	Object.assign(form, {
		name: row.name,
		product_name: row.product_name || "",
		sku: row.sku || "",
		barcode: row.barcode || "",
		category: row.category || "",
		unit: row.unit || "",
		hq_unit_name: "",
		purchase_uom: row.purchase_uom || "",
		purchase_conversion_factor: toFiniteNumber(row.purchase_conversion_factor, 1) || 1,
		price: toFiniteNumber(row.price, 0),
		hpp: toFiniteNumber(row.hpp, 0),
		manual_stock: curStock,
		track_stock: Boolean(Number(row.track_stock)),
		show_in_pos: isMenu,
		hq_item_code: row.hq_item_code || "",
		component_mode: compMode,
		components: existingComponents,
		image: row.image || "",
		description: row.description || "",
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

	const invOn = isInventoryEnabled.value
	const usesComponents = invOn && form.show_in_pos && (stockMode.value === "auto" || stockMode.value === "batch")
	let hpp = 0
	let purchaseUom = ""
	let conversionFactor = 1
	let manualStockToSend
	const parsedComponents = []

	if (usesComponents) {
		if (!form.components.length) {
			formError.value = t("products.componentsRequired")
			return
		}
		const seenIngredients = new Set()
		for (let idx = 0; idx < form.components.length; idx += 1) {
			const row = form.components[idx]
			const ingredient = String(row.ingredient || "").trim()
			if (!ingredient) {
				formError.value = t("products.componentIngredientRequired", { index: idx + 1 })
				return
			}
			if (seenIngredients.has(ingredient)) {
				formError.value = t("products.componentDuplicateError")
				return
			}
			seenIngredients.add(ingredient)
			const qty = Number(row.qty)
			if (!Number.isFinite(qty) || qty <= 0) {
				formError.value = t("products.componentQtyInvalid", { index: idx + 1 })
				return
			}
			parsedComponents.push({ ingredient, qty })
		}
		hpp = Math.round(formComponentEstHpp.value * 100) / 100
	} else {
		const parsedHpp = parseStrictNonNegative(form.hpp, { allowEmpty: true, defaultValue: 0 })
		if (parsedHpp === null) {
			formError.value = t("products.hppInvalid")
			return
		}
		hpp = parsedHpp
		if (invOn) {
			const allowConversion = !form.show_in_pos || showPurchaseConversion.value
			purchaseUom = allowConversion ? String(form.purchase_uom || "").trim() : ""
			if (purchaseUom) {
				const parsedCf = Number(form.purchase_conversion_factor)
				if (!Number.isFinite(parsedCf) || parsedCf <= 0) {
					formError.value = t("products.conversionFactorInvalid")
					return
				}
				conversionFactor = parsedCf
			}
		} else if (form.track_stock) {
			const parsedManual = parseStrictNonNegative(form.manual_stock, {
				allowEmpty: true,
				defaultValue: 0,
			})
			if (parsedManual === null) {
				formError.value = t("products.manualStockInvalid")
				return
			}
			const changed = !form.name ? parsedManual > 0 : parsedManual !== initialManualStock.value
			if (changed) {
				manualStockToSend = parsedManual
			}
		}
	}

	const showInPosFlag = invOn ? (form.show_in_pos ? 1 : 0) : 1
	const parsedPrice = parseStrictNonNegative(form.price, { allowEmpty: true, defaultValue: 0 })
	if (parsedPrice === null) {
		formError.value = t("products.priceInvalid")
		return
	}
	// Explicitly omit current_stock (ledger-owned); send direct selling price (optional Price List overrides).
	const data = {
		...(form.name ? { name: form.name } : {}),
		product_name: productName,
		sku: String(form.sku || "").trim() || null,
		barcode: String(form.barcode || "").trim(),
		category: String(form.category || "").trim() || null,
		unit: String(form.unit || "").trim() || null,
		...(!form.unit && form.hq_unit_name ? { hq_unit_name: String(form.hq_unit_name).trim() } : {}),
		...(invOn && purchaseUom ? { purchase_uom: purchaseUom, purchase_conversion_factor: conversionFactor } : {}),
		...(invOn && form.name && !purchaseUom ? { purchase_uom: "", purchase_conversion_factor: 1 } : {}),
		price: showInPosFlag ? parsedPrice : 0,
		hpp,
		...(manualStockToSend !== undefined ? { manual_stock: manualStockToSend } : {}),
		track_stock: usesComponents || form.track_stock ? 1 : 0,
		show_in_pos: showInPosFlag,
		hq_item_code: String(form.hq_item_code || "").trim(),
		...(invOn && (parsedComponents.length || form.name)
			? {
					components: parsedComponents,
					component_mode: usesComponents ? (stockMode.value === "batch" ? "Batch" : "Auto") : "Auto",
				}
			: {}),
		image: showInPosFlag ? String(form.image || "").trim() : "",
		description: String(form.description || "").trim(),
		is_active: form.is_active ? 1 : 0,
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		const saved = await callMethod("ropi_pos_2.api.catalog.save_product", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) {
			return
		}
		if (saved?.name) {
			const idx = ingredientPool.value.findIndex((item) => item.name === saved.name)
			if (idx >= 0) {
				ingredientPool.value.splice(idx, 1, saved)
			} else {
				ingredientPool.value.push(saved)
			}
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
		if (dialogOpen.value && form.name === target.name) {
			dialogSeq += 1
			dialogOpen.value = false
			formError.value = ""
		}
		if (result?.action === "archived") {
			ingredientPool.value = ingredientPool.value.map((item) =>
				item.name === target.name ? { ...item, is_active: 0 } : item,
			)
			setNotice("warning", t("common.archivedNotice", { name: target.product_name }))
		} else {
			ingredientPool.value = ingredientPool.value.filter((item) => item.name !== target.name)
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
		showInPosFilter.value = ""
		hqCatalogItems.value = []
		hqCatalogError.value = ""
		selectedHqCatalogCode.value = ""
		showHqPicker.value = false
		ingredientPool.value = []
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
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.product-name-cell {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.hq-pill {
	display: inline-flex;
	align-items: center;
	padding: 1px 6px;
	border-radius: 999px;
	background: #e0f2fe;
	color: #0369a1;
	font-size: 10.5px;
	font-weight: 700;
	letter-spacing: 0.03em;
}
.non-pos-pill {
	display: inline-flex;
	align-items: center;
	padding: 1px 6px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #475569;
	font-size: 10.5px;
	font-weight: 600;
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 4px;
	margin-bottom: 14px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	flex-wrap: wrap;
}
.tab-btn {
	min-height: 36px;
	padding: 6px 14px;
	border: none;
	border-radius: 9px;
	background: transparent;
	color: var(--v2-muted, #475569);
	font-size: 13px;
	font-weight: 600;
	cursor: pointer;
	transition: background 0.15s ease, color 0.15s ease;
}
.tab-btn:hover {
	color: var(--v2-ink, #0f172a);
	background: #f1f5f9;
}
.tab-btn.active {
	background: var(--primary, #0070cc);
	color: #ffffff;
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
	gap: 10px;
}

.choice-grid-3 {
	grid-template-columns: repeat(3, minmax(0, 1fr));
}
.choice-card {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	padding: 12px 14px;
	border: 1.5px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	background: #ffffff;
	text-align: left;
	cursor: pointer;
	transition: border-color 0.15s ease, background 0.15s ease;
}
.choice-card:hover {
	border-color: #93c5fd;
	background: #f8fafc;
}
.choice-card.selected {
	border-color: var(--primary, #0070cc);
	background: #eff6ff;
}
.choice-ico {
	font-size: 20px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
	margin-top: 1px;
}
.choice-copy {
	display: flex;
	flex-direction: column;
	gap: 3px;
}
.choice-copy strong {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
}
.choice-copy small {
	font-size: 12px;
	color: #475569;
	line-height: 1.4;
}
.form-section {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding-top: 16px;
	border-top: 1px solid #eef2f7;
}
.form-section.form-grid-2 {
	display: grid;
}
.hq-picker-box {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #f8fafc;
	border: 1px solid var(--v2-border, #e8eef6);
}
.hq-picker-error {
	font-size: 12px;
	color: #b91c1c;
}
.btn-xs {
	min-height: 30px;
	padding: 4px 10px;
	font-size: 12px;
}
.comp-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 7px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 600;
	background: #ecfeff;
	color: #0e7490;
	border: 1px solid #a5f3fc;
}
.components-surface,
.stock-own-block,
.raw-stock-block,
.conversion-subblock {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.components-surface {
	padding: 14px;
	border-radius: 12px;
	background: #f8fafc;
}
.conversion-subblock {
	padding-top: 12px;
	border-top: 1px dashed #e2e8f0;
}
.compact-toggle {
	min-height: 32px;
}
.components-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.component-row {
	display: grid;
	grid-template-columns: minmax(0, 1fr) 168px auto;
	gap: 10px;
	align-items: center;
}
.component-qty-wrap {
	display: flex;
	align-items: center;
	gap: 6px;
}
.comp-unit-pill {
	min-width: 46px;
	text-align: center;
	padding: 6px 8px;
	border-radius: 8px;
	background: #fff;
	border: 1px solid var(--v2-border, #e2e8f0);
	font-size: 12px;
	font-weight: 600;
	color: var(--v2-muted, #475569);
}
.comp-summary {
	display: flex;
	align-items: center;
	justify-content: space-between;
	padding-top: 8px;
	border-top: 1px dashed var(--v2-border, #cbd5e1);
	font-size: 13px;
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
.stock-tracked {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	color: #15803d;
	font-size: 12.5px;
	font-weight: 600;
	white-space: nowrap;
}
.stock-check-ico {
	font-size: 16px;
	line-height: 1;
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
.price-cell {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	justify-content: flex-end;
}
.price-override-pill {
	display: inline-flex;
	align-items: center;
	padding: 1px 6px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 600;
	background: #eff6ff;
	color: #1d4ed8;
}
.readonly-stock small {
	width: 100%;
	color: var(--v2-muted, #64748b);
	font-size: 11.5px;
}
@media (max-width: 767px) {
	.choice-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.component-row {
		grid-template-columns: minmax(0, 1fr) auto;
	}
	.component-row > .form-field {
		grid-column: 1 / -1;
	}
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
