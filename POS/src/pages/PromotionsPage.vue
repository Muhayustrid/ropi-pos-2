<template>
	<section class="master-page">
		<PageHeader title="promo.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					:data-add-promo="activeTab === 'promos' ? '' : undefined"
					:data-add-coupon="activeTab === 'coupons' ? '' : undefined"
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>
						{{ activeTab === "promos" ? t("promo.addPromo") : t("promo.addCoupon") }}
					</span>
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
			<div class="promo-mode-bar">
				<div
					class="promo-mode-tabs"
					role="tablist"
					:aria-label="t('promo.tabsLabel')"
				>
					<button
						id="tab-promos"
						type="button"
						role="tab"
						data-tab="promos"
						class="promo-mode-tab"
						:class="{ 'is-active': activeTab === 'promos' }"
						:aria-selected="String(activeTab === 'promos')"
						aria-controls="panel-promos"
						@click="switchTab('promos')"
					>
						<span class="ms promo-mode-ico" aria-hidden="true">local_offer</span>
						<span>{{ t("promo.tabPromos") }}</span>
						<span class="promo-mode-count tabular-nums">{{ filteredPromos.length }}</span>
					</button>
					<button
						id="tab-coupons"
						type="button"
						role="tab"
						data-tab="coupons"
						class="promo-mode-tab"
						:class="{ 'is-active': activeTab === 'coupons' }"
						:aria-selected="String(activeTab === 'coupons')"
						aria-controls="panel-coupons"
						@click="switchTab('coupons')"
					>
						<span class="ms promo-mode-ico" aria-hidden="true">confirmation_number</span>
						<span>{{ t("promo.tabCoupons") }}</span>
						<span class="promo-mode-count tabular-nums">{{ filteredCoupons.length }}</span>
					</button>
				</div>

				<div class="toolbar-controls">
					<label class="checkbox-control">
						<input
							v-model="includeInactive"
							type="checkbox"
							data-include-inactive
							@change="loadLists"
						/>
						<span>{{ t("common.showInactive") }}</span>
					</label>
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
			</div>

			<PeriodBar
				v-model:preset="periodPreset"
				v-model:date-from="dateFrom"
				v-model:date-to="dateTo"
				:aria-label="t('promo.title')"
			/>

			<ErpFilterPopover
				v-model:search="searchQuery"
				v-model:conditions="filterConditions"
				:fields="activeFilterFields"
				:placeholder="t('promo.searchPlaceholder')"
			/>

			<div
				id="panel-promos"
				v-show="activeTab === 'promos'"
				role="tabpanel"
				aria-labelledby="tab-promos"
				class="panel-card table-card"
			>
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="filteredPromos" :columns="promoColumns" row-key="name">
					<template #cell-promo_name="{ row }">
						<div class="cell-stack">
							<strong class="cell-primary">{{ row.promo_name }}</strong>
							<StatusBadge
								v-if="Number(row.auto_apply)"
								:label="t('promo.autoBadge')"
								tone="info"
							/>
						</div>
					</template>
					<template #cell-discount="{ row }">
						<span class="tabular-nums cell-strong">
							{{ formatDiscountSummary(row, formatRupiah) }}
						</span>
					</template>
					<template #cell-scope="{ row }">
						<span>{{ scopeLabel(row) }}</span>
					</template>
					<template #cell-min_order_amount="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.min_order_amount) }}</span>
					</template>
					<template #cell-validity="{ row }">
						<span>{{ formatValidityRange(row.valid_from, row.valid_upto) }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
							:tone="Number(row.is_active) ? 'success' : 'gray'"
						/>
					</template>
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-edit-promo="row.name"
								:aria-label="`${t('common.edit')} ${row.promo_name}`"
								@click="openEditPromo(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-promo="row.name"
								:aria-label="`${t('common.delete')} ${row.promo_name}`"
								@click="requestDelete('promo', row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="local_offer"
							:title="t('promo.emptyPromosTitle')"
							:message="t('promo.emptyPromosBody')"
						/>
					</template>
				</DataTable>
			</div>

			<div
				id="panel-coupons"
				v-show="activeTab === 'coupons'"
				role="tabpanel"
				aria-labelledby="tab-coupons"
				class="panel-card table-card"
			>
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
				<DataTable v-else :rows="filteredCoupons" :columns="couponColumns" row-key="name">
					<template #cell-coupon_code="{ row }">
						<div class="cell-meta">
							<strong class="coupon-code">{{ row.coupon_code }}</strong>
							<small v-if="row.description" class="cell-muted">{{ row.description }}</small>
						</div>
					</template>
					<template #cell-discount="{ row }">
						<span class="tabular-nums cell-strong">
							{{ formatDiscountSummary(row, formatRupiah) }}
						</span>
					</template>
					<template #cell-min_order_amount="{ row }">
						<span class="tabular-nums">{{ formatRupiah(row.min_order_amount) }}</span>
					</template>
					<template #cell-usage="{ row }">
						<span class="tabular-nums">
							{{ Number(row.used_count || 0) }} /
							{{ Number(row.max_uses || 0) > 0 ? Number(row.max_uses) : t("promo.unlimited") }}
						</span>
					</template>
					<template #cell-validity="{ row }">
						<span>{{ formatValidityRange(row.valid_from, row.valid_upto) }}</span>
					</template>
					<template #cell-status="{ row }">
						<StatusBadge
							:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
							:tone="Number(row.is_active) ? 'success' : 'gray'"
						/>
					</template>
					<template #cell-actions="{ row }">
						<div class="row-actions">
							<button
								type="button"
								class="btn btn-secondary btn-icon row-action-btn"
								:data-edit-coupon="row.name"
								:aria-label="`${t('common.edit')} ${row.coupon_code}`"
								@click="openEditCoupon(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-coupon="row.name"
								:aria-label="`${t('common.delete')} ${row.coupon_code}`"
								@click="requestDelete('coupon', row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="confirmation_number"
							:title="t('promo.emptyCouponsTitle')"
							:message="t('promo.emptyCouponsBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			data-promo-sheet
			max-width="860px"
			:title="dialogTitle"
			:busy="saving"
			@close="closeDialog"
		>
			<template #title-meta>
				<div
					v-if="!isEditing"
					class="promo-mode-tabs is-compact"
					role="tablist"
					:aria-label="t('promo.formTypeLabel')"
				>
					<button
						type="button"
						role="tab"
						data-form-type="promo"
						class="promo-mode-tab"
						:class="{ 'is-active': dialogType === 'promo' }"
						:aria-selected="String(dialogType === 'promo')"
						:disabled="saving"
						@click="switchFormType('promo')"
					>
						<span class="ms promo-mode-ico" aria-hidden="true">local_offer</span>
						<span>{{ t("promo.tabPromos") }}</span>
					</button>
					<button
						type="button"
						role="tab"
						data-form-type="coupon"
						class="promo-mode-tab"
						:class="{ 'is-active': dialogType === 'coupon' }"
						:aria-selected="String(dialogType === 'coupon')"
						:disabled="saving"
						@click="switchFormType('coupon')"
					>
						<span class="ms promo-mode-ico" aria-hidden="true">confirmation_number</span>
						<span>{{ t("promo.tabCoupons") }}</span>
					</button>
				</div>
				<span v-else class="promo-type-badge" data-form-type-badge>
					<span class="ms promo-mode-ico" aria-hidden="true">
						{{ dialogType === "promo" ? "local_offer" : "confirmation_number" }}
					</span>
					<span>
						{{ dialogType === "promo" ? t("promo.tabPromos") : t("promo.tabCoupons") }}
					</span>
				</span>
			</template>

			<template #actions>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-close-promo-sheet
					:disabled="saving"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					:form="dialogType === 'promo' ? 'promo-form' : 'coupon-form'"
					class="btn btn-primary action-btn"
					:disabled="saving"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				v-if="dialogType === 'promo'"
				id="promo-form"
				data-promo-form
				class="dialog-form"
				@submit.prevent="submitPromo"
			>
						<NoticeBanner
							v-if="formError"
							type="error"
							:inline="true"
							:message="formError"
							@close="formError = ''"
						/>

						<section class="form-section">
							<h3 class="form-section-title">{{ t("promo.sectionInfo") }}</h3>
							<div class="form-field">
								<label for="promo-name" class="form-label">
									{{ t("promo.promoNameLabel") }} <span class="required">*</span>
								</label>
								<input
									id="promo-name"
									v-model="promoForm.promo_name"
									type="text"
									class="form-input field-control"
									data-promo-name
									:placeholder="t('promo.promoNamePlaceholder')"
								/>
							</div>

							<div class="form-grid-2">
								<div class="form-field">
									<label for="promo-scope" class="form-label">
										{{ t("promo.scopeLabel") }} <span class="required">*</span>
									</label>
									<select
										id="promo-scope"
										:value="promoForm.scope"
										class="form-input form-select field-control"
										data-promo-scope
										@change="handlePromoScopeChange($event.target.value)"
									>
										<option value="Order">{{ t("promo.scopeOrder") }}</option>
										<option value="Category">{{ t("promo.scopeCategory") }}</option>
										<option value="Product">{{ t("promo.scopeProduct") }}</option>
									</select>
								</div>

								<div v-if="promoForm.scope === 'Category'" class="form-field">
									<label for="promo-target-category" class="form-label">
										{{ t("promo.targetCategoryLabel") }} <span class="required">*</span>
									</label>
									<select
										id="promo-target-category"
										v-model="promoForm.target_category"
										class="form-input form-select field-control"
										data-promo-target-category
									>
										<option value="">{{ t("common.noneOption") }}</option>
										<option v-for="cat in categories" :key="cat.name" :value="cat.name">
											{{ formatOptionLabel(cat.category_name, cat.is_active) }}
										</option>
									</select>
								</div>

								<div v-else-if="promoForm.scope === 'Product'" class="form-field">
									<label for="promo-target-product" class="form-label">
										{{ t("promo.targetProductLabel") }} <span class="required">*</span>
									</label>
									<SearchableSelect
										id="promo-target-product"
										v-model="promoForm.target_product"
										:options="productOptions"
										:placeholder="t('common.noneOption')"
										data-promo-target-product
									/>
								</div>
							</div>
						</section>

						<section class="form-section">
							<h3 class="form-section-title">{{ t("promo.sectionDiscount") }}</h3>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="promo-discount-type" class="form-label">
										{{ t("promo.discountTypeLabel") }}
									</label>
									<select
										id="promo-discount-type"
										v-model="promoForm.discount_type"
										class="form-input form-select field-control"
										data-promo-discount-type
									>
										<option value="Percentage">{{ t("promo.discountTypePercent") }}</option>
										<option value="Amount">{{ t("promo.discountTypeAmount") }}</option>
									</select>
								</div>

								<div class="form-field">
									<label for="promo-discount-value" class="form-label">
										{{
											promoForm.discount_type === "Percentage"
												? t("promo.discountValuePercentLabel")
												: t("promo.discountValueAmountLabel")
										}}
										<span class="required">*</span>
									</label>
									<input
										v-if="promoForm.discount_type === 'Percentage'"
										id="promo-discount-value"
										v-model="promoForm.discount_value"
										type="number"
										step="any"
										min="0"
										max="100"
										class="form-input field-control tabular-nums"
										data-promo-discount-value
									/>
									<IndonesianNumberInput
										v-else
										id="promo-discount-value"
										v-model="promoForm.discount_value"
										data-promo-discount-value
									/>
								</div>

								<div v-if="promoForm.discount_type === 'Percentage'" class="form-field">
									<label for="promo-max-discount" class="form-label">
										{{ t("promo.maxDiscountLabel") }}
									</label>
									<IndonesianNumberInput
										id="promo-max-discount"
										v-model="promoForm.max_discount_amount"
										data-promo-max-discount
									/>
								</div>

								<div class="form-field">
									<label for="promo-min-order" class="form-label">
										{{ t("promo.minOrderLabel") }}
									</label>
									<IndonesianNumberInput
										id="promo-min-order"
										v-model="promoForm.min_order_amount"
										data-promo-min-order
									/>
								</div>
							</div>
						</section>

						<section class="form-section">
							<h3 class="form-section-title">{{ t("promo.sectionValidity") }}</h3>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="promo-valid-from" class="form-label">
										{{ t("promo.validFromLabel") }}
									</label>
									<input
										id="promo-valid-from"
										v-model="promoForm.valid_from"
										type="date"
										class="form-input field-control"
									/>
								</div>

								<div class="form-field">
									<label for="promo-valid-upto" class="form-label">
										{{ t("promo.validUptoLabel") }}
									</label>
									<input
										id="promo-valid-upto"
										v-model="promoForm.valid_upto"
										type="date"
										class="form-input field-control"
									/>
								</div>
							</div>

							<div class="form-grid-2">
								<label class="checkbox-control">
									<input v-model="promoForm.auto_apply" type="checkbox" />
									<span>{{ t("promo.autoApplyLabel") }}</span>
								</label>
								<label class="checkbox-control">
									<input v-model="promoForm.is_active" type="checkbox" />
									<span>{{ t("common.active") }}</span>
								</label>
							</div>
						</section>
					</form>

					<form
						v-else
						id="coupon-form"
						data-coupon-form
						class="dialog-form"
						@submit.prevent="submitCoupon"
					>
						<NoticeBanner
							v-if="formError"
							type="error"
							:inline="true"
							:message="formError"
							@close="formError = ''"
						/>

						<section class="form-section">
							<h3 class="form-section-title">{{ t("promo.sectionCouponInfo") }}</h3>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="coupon-code" class="form-label">
										{{ t("promo.couponCodeLabel") }} <span class="required">*</span>
									</label>
									<input
										id="coupon-code"
										:value="couponForm.coupon_code"
										type="text"
										class="form-input field-control coupon-input"
										data-coupon-code
										:placeholder="t('promo.couponCodePlaceholder')"
										@input="handleCouponCodeInput"
									/>
								</div>

								<div class="form-field">
									<label for="coupon-max-uses" class="form-label">
										{{ t("promo.maxUsesLabel") }}
									</label>
									<input
										id="coupon-max-uses"
										v-model="couponForm.max_uses"
										type="number"
										step="1"
										min="0"
										class="form-input field-control tabular-nums"
										data-coupon-max-uses
									/>
								</div>
							</div>

							<div class="form-field">
								<label for="coupon-desc" class="form-label">
									{{ t("promo.couponDescLabel") }}
								</label>
								<textarea
									id="coupon-desc"
									v-model="couponForm.description"
									rows="2"
									class="form-input form-textarea"
									:placeholder="t('promo.couponDescPlaceholder')"
								/>
							</div>
						</section>

						<section class="form-section">
							<h3 class="form-section-title">{{ t("promo.sectionDiscount") }}</h3>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="coupon-discount-type" class="form-label">
										{{ t("promo.discountTypeLabel") }}
									</label>
									<select
										id="coupon-discount-type"
										v-model="couponForm.discount_type"
										class="form-input form-select field-control"
										data-coupon-discount-type
									>
										<option value="Percentage">{{ t("promo.discountTypePercent") }}</option>
										<option value="Amount">{{ t("promo.discountTypeAmount") }}</option>
									</select>
								</div>

								<div class="form-field">
									<label for="coupon-discount-value" class="form-label">
										{{
											couponForm.discount_type === "Percentage"
												? t("promo.discountValuePercentLabel")
												: t("promo.discountValueAmountLabel")
										}}
										<span class="required">*</span>
									</label>
									<input
										v-if="couponForm.discount_type === 'Percentage'"
										id="coupon-discount-value"
										v-model="couponForm.discount_value"
										type="number"
										step="any"
										min="0"
										max="100"
										class="form-input field-control tabular-nums"
										data-coupon-discount-value
									/>
									<IndonesianNumberInput
										v-else
										id="coupon-discount-value"
										v-model="couponForm.discount_value"
										data-coupon-discount-value
									/>
								</div>

								<div v-if="couponForm.discount_type === 'Percentage'" class="form-field">
									<label for="coupon-max-discount" class="form-label">
										{{ t("promo.maxDiscountLabel") }}
									</label>
									<IndonesianNumberInput
										id="coupon-max-discount"
										v-model="couponForm.max_discount_amount"
										data-coupon-max-discount
									/>
								</div>

								<div class="form-field">
									<label for="coupon-min-order" class="form-label">
										{{ t("promo.minOrderLabel") }}
									</label>
									<IndonesianNumberInput
										id="coupon-min-order"
										v-model="couponForm.min_order_amount"
										data-coupon-min-order
									/>
								</div>
							</div>
						</section>

						<section class="form-section">
							<h3 class="form-section-title">{{ t("promo.sectionValidity") }}</h3>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="coupon-valid-from" class="form-label">
										{{ t("promo.validFromLabel") }}
									</label>
									<input
										id="coupon-valid-from"
										v-model="couponForm.valid_from"
										type="date"
										class="form-input field-control"
									/>
								</div>

								<div class="form-field">
									<label for="coupon-valid-upto" class="form-label">
										{{ t("promo.validUptoLabel") }}
									</label>
									<input
										id="coupon-valid-upto"
										v-model="couponForm.valid_upto"
										type="date"
										class="form-input field-control"
									/>
								</div>
							</div>

							<label class="checkbox-control">
								<input v-model="couponForm.is_active" type="checkbox" />
								<span>{{ t("common.active") }}</span>
							</label>
						</section>
					</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="
				pendingDelete.type === 'promo'
					? t('promo.deletePromoTitle')
					: t('promo.deleteCouponTitle')
			"
			:message="
				pendingDelete.type === 'promo'
					? t('promo.deletePromoMessage', { name: pendingDelete.label })
					: t('promo.deleteCouponMessage', { name: pendingDelete.label })
			"
			:confirm-label="t('common.delete')"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="cancelDelete"
		/>
	</section>
</template>

<script setup>
import { computed, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ErpFilterPopover from "@/components/ui/ErpFilterPopover.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import PeriodBar from "@/components/ui/PeriodBar.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { applyErpFilters } from "@/utils/erpFilters"
import { formatRupiah, t } from "@/utils/i18n"
import {
	assignOptionalField,
	formatDiscountSummary,
	formatOptionLabel,
	formatValidityRange,
	parseCleanInteger,
	parseStrictNonNegative,
	toFiniteNumber,
} from "@/utils/masterHelpers"
import { dateRangeOverlaps, resolvePresetRange } from "@/utils/periodPresets"

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const initialRange = resolvePresetRange("30d")
const periodPreset = ref("30d")
const dateFrom = ref(initialRange.dateFrom)
const dateTo = ref(initialRange.dateTo)
const searchQuery = ref("")
const filterConditions = ref([])

const activeTab = ref("promos")
const includeInactive = ref(false)
const promos = ref([])
const coupons = ref([])
const categories = ref([])
const products = ref([])
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const dialogType = ref("promo")
const formError = ref("")
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const promoForm = reactive(emptyPromoForm())
const couponForm = reactive(emptyCouponForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let editingOriginalDates = { valid_from: "", valid_upto: "" }

const categoriesById = computed(() =>
	Object.fromEntries(categories.value.map((row) => [row.name, row])),
)
const productsById = computed(() =>
	Object.fromEntries(products.value.map((row) => [row.name, row])),
)
const productOptions = computed(() =>
	products.value.map((prod) => ({
		value: prod.name,
		label: formatOptionLabel(prod.product_name, prod.is_active),
		searchText: [prod.sku, prod.barcode, prod.product_name].filter(Boolean).join(" "),
	})),
)

const promoFilterFields = computed(() => [
	{
		key: "is_active",
		label: t("common.status"),
		type: "select",
		getValue: (row) => String(Number(row.is_active) ? 1 : 0),
		options: [
			{ value: "1", label: t("common.active") },
			{ value: "0", label: t("common.inactive") },
		],
	},
	{
		key: "discount_type",
		label: t("promo.discountTypeLabel"),
		type: "select",
		options: [
			{ value: "Percentage", label: t("promo.discountTypePercent") },
			{ value: "Amount", label: t("promo.discountTypeAmount") },
		],
	},
	{
		key: "scope",
		label: t("promo.colScope"),
		type: "select",
		options: [
			{ value: "Order", label: t("promo.scopeOrder") },
			{ value: "Category", label: t("promo.scopeCategory") },
			{ value: "Product", label: t("promo.scopeProduct") },
		],
	},
	{ key: "min_order_amount", label: t("promo.colMinOrder"), type: "number" },
	{ key: "promo_name", label: t("promo.colPromo"), type: "text" },
])

const couponFilterFields = computed(() => [
	{
		key: "is_active",
		label: t("common.status"),
		type: "select",
		getValue: (row) => String(Number(row.is_active) ? 1 : 0),
		options: [
			{ value: "1", label: t("common.active") },
			{ value: "0", label: t("common.inactive") },
		],
	},
	{
		key: "discount_type",
		label: t("promo.discountTypeLabel"),
		type: "select",
		options: [
			{ value: "Percentage", label: t("promo.discountTypePercent") },
			{ value: "Amount", label: t("promo.discountTypeAmount") },
		],
	},
	{ key: "min_order_amount", label: t("promo.colMinOrder"), type: "number" },
	{ key: "coupon_code", label: t("promo.colCoupon"), type: "text" },
])

const activeFilterFields = computed(() =>
	activeTab.value === "promos" ? promoFilterFields.value : couponFilterFields.value,
)

function matchesPromoSearch(row, needle) {
	if (!needle) {
		return true
	}
	const hay = `${row.promo_name || ""} ${scopeLabel(row)}`.toLowerCase()
	return hay.includes(needle)
}

function matchesCouponSearch(row, needle) {
	if (!needle) {
		return true
	}
	const hay = `${row.coupon_code || ""} ${row.description || ""}`.toLowerCase()
	return hay.includes(needle)
}

const filteredPromos = computed(() => {
	const needle = searchQuery.value.trim().toLowerCase()
	const base = promos.value.filter(
		(row) =>
			dateRangeOverlaps(row.valid_from, row.valid_upto, dateFrom.value, dateTo.value) &&
			matchesPromoSearch(row, needle),
	)
	if (activeTab.value !== "promos") {
		return base
	}
	return applyErpFilters(base, filterConditions.value, promoFilterFields.value)
})

const filteredCoupons = computed(() => {
	const needle = searchQuery.value.trim().toLowerCase()
	const base = coupons.value.filter(
		(row) =>
			dateRangeOverlaps(row.valid_from, row.valid_upto, dateFrom.value, dateTo.value) &&
			matchesCouponSearch(row, needle),
	)
	if (activeTab.value !== "coupons") {
		return base
	}
	return applyErpFilters(base, filterConditions.value, couponFilterFields.value)
})

function switchTab(nextTab) {
	if (activeTab.value === nextTab) {
		return
	}
	activeTab.value = nextTab
	filterConditions.value = []
}

const promoColumns = computed(() => [
	{ key: "promo_name", label: t("promo.colPromo") },
	{ key: "discount", label: t("promo.colDiscount"), width: "180px" },
	{ key: "scope", label: t("promo.colScope") },
	{ key: "min_order_amount", label: t("promo.colMinOrder"), class: "text-right", width: "130px" },
	{ key: "validity", label: t("promo.colValidity"), width: "190px" },
	{ key: "status", label: t("common.status"), width: "100px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "110px" },
])

const couponColumns = computed(() => [
	{ key: "coupon_code", label: t("promo.colCoupon") },
	{ key: "discount", label: t("promo.colDiscount"), width: "180px" },
	{ key: "min_order_amount", label: t("promo.colMinOrder"), class: "text-right", width: "130px" },
	{ key: "usage", label: t("promo.colUsage"), class: "text-right", width: "130px" },
	{ key: "validity", label: t("promo.colValidity"), width: "190px" },
	{ key: "status", label: t("common.status"), width: "100px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "110px" },
])

const isEditing = computed(() =>
	dialogType.value === "promo" ? Boolean(promoForm.name) : Boolean(couponForm.name),
)

const dialogTitle = computed(() => {
	if (dialogType.value === "promo") {
		return promoForm.name ? t("promo.editPromo") : t("promo.addPromo")
	}
	return couponForm.name ? t("promo.editCoupon") : t("promo.addCoupon")
})

function switchFormType(nextType) {
	if (saving.value || isEditing.value || dialogType.value === nextType) {
		return
	}
	formError.value = ""
	editingOriginalDates = { valid_from: "", valid_upto: "" }
	dialogType.value = nextType
	if (nextType === "promo") {
		Object.assign(promoForm, emptyPromoForm())
		activeTab.value = "promos"
	} else {
		Object.assign(couponForm, emptyCouponForm())
		activeTab.value = "coupons"
	}
}

function emptyPromoForm() {
	return {
		name: "",
		promo_name: "",
		scope: "Order",
		target_category: "",
		target_product: "",
		discount_type: "Percentage",
		discount_value: 0,
		max_discount_amount: 0,
		min_order_amount: 0,
		valid_from: "",
		valid_upto: "",
		auto_apply: true,
		is_active: true,
	}
}

function emptyCouponForm() {
	return {
		name: "",
		coupon_code: "",
		description: "",
		discount_type: "Percentage",
		discount_value: 0,
		max_discount_amount: 0,
		min_order_amount: 0,
		max_uses: 0,
		valid_from: "",
		valid_upto: "",
		is_active: true,
	}
}

function scopeLabel(row) {
	if (row.scope === "Category") {
		const name = categoriesById.value[row.target_category]?.category_name || row.target_category || "-"
		return t("promo.scopeCategoryLabel", { name })
	}
	if (row.scope === "Product") {
		const name = productsById.value[row.target_product]?.product_name || row.target_product || "-"
		return t("promo.scopeProductLabel", { name })
	}
	return t("promo.scopeOrder")
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function handlePromoScopeChange(nextScope) {
	promoForm.scope = nextScope
	if (nextScope === "Order") {
		promoForm.target_category = ""
		promoForm.target_product = ""
	} else if (nextScope === "Category") {
		promoForm.target_product = ""
	} else if (nextScope === "Product") {
		promoForm.target_category = ""
	}
}

function handleCouponCodeInput(event) {
	const upper = String(event.target.value || "").toUpperCase()
	couponForm.coupon_code = upper
	event.target.value = upper
}

function validateDiscountFields(formState) {
	const discountValue = parseStrictNonNegative(formState.discount_value)
	if (discountValue === null) {
		return { error: t("promo.discountValueInvalid") }
	}
	if (formState.discount_type === "Percentage" && discountValue > 100) {
		return { error: t("promo.discountPercentInvalid") }
	}
	const maxDiscountAmount =
		formState.discount_type === "Percentage"
			? parseStrictNonNegative(formState.max_discount_amount, {
					allowEmpty: true,
					defaultValue: 0,
				})
			: 0
	if (maxDiscountAmount === null) {
		return { error: t("promo.maxDiscountInvalid") }
	}
	const minOrderAmount = parseStrictNonNegative(formState.min_order_amount, {
		allowEmpty: true,
		defaultValue: 0,
	})
	if (minOrderAmount === null) {
		return { error: t("promo.minOrderInvalid") }
	}
	const validFrom = String(formState.valid_from || "").trim()
	const validUpto = String(formState.valid_upto || "").trim()
	if (validFrom && validUpto && validUpto < validFrom) {
		return { error: t("promo.invalidDateRange") }
	}
	return { discountValue, maxDiscountAmount, minOrderAmount, validFrom, validUpto }
}

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		promos.value = []
		coupons.value = []
		categories.value = []
		products.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const flag = includeInactive.value ? 1 : 0
		const [promoRows, couponRows, catRows, prodRows] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_promos", { outlet, include_inactive: flag }),
			callMethod("ropi_pos_2.api.catalog.list_coupons", { outlet, include_inactive: flag }),
			callMethod("ropi_pos_2.api.catalog.list_categories", { outlet, include_inactive: 1 }),
			callMethod("ropi_pos_2.api.catalog.list_products", { outlet, include_inactive: 1 }),
		])
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		promos.value = Array.isArray(promoRows) ? promoRows : []
		coupons.value = Array.isArray(couponRows) ? couponRows : []
		categories.value = Array.isArray(catRows) ? catRows : []
		products.value = Array.isArray(prodRows) ? prodRows : []
	} catch (error) {
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

async function loadLists() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		promos.value = []
		coupons.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const flag = includeInactive.value ? 1 : 0
		const [promoRows, couponRows] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_promos", { outlet, include_inactive: flag }),
			callMethod("ropi_pos_2.api.catalog.list_coupons", { outlet, include_inactive: flag }),
		])
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		promos.value = Array.isArray(promoRows) ? promoRows : []
		coupons.value = Array.isArray(couponRows) ? couponRows : []
	} catch (error) {
		if (seq !== loadSeq || activeOutlet.value !== outlet) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

function openCreateDialog() {
	dialogSeq += 1
	formError.value = ""
	editingOriginalDates = { valid_from: "", valid_upto: "" }
	if (activeTab.value === "promos") {
		dialogType.value = "promo"
		Object.assign(promoForm, emptyPromoForm())
	} else {
		dialogType.value = "coupon"
		Object.assign(couponForm, emptyCouponForm())
	}
	dialogOpen.value = true
}

function openEditPromo(row) {
	dialogSeq += 1
	formError.value = ""
	dialogType.value = "promo"
	editingOriginalDates = {
		valid_from: row.valid_from || "",
		valid_upto: row.valid_upto || "",
	}
	Object.assign(promoForm, {
		name: row.name,
		promo_name: row.promo_name || "",
		scope: row.scope || "Order",
		target_category: row.target_category || "",
		target_product: row.target_product || "",
		discount_type: row.discount_type || "Percentage",
		discount_value: toFiniteNumber(row.discount_value, 0),
		max_discount_amount: toFiniteNumber(row.max_discount_amount, 0),
		min_order_amount: toFiniteNumber(row.min_order_amount, 0),
		valid_from: row.valid_from || "",
		valid_upto: row.valid_upto || "",
		auto_apply: Boolean(Number(row.auto_apply ?? 0)),
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	dialogOpen.value = true
}

function openEditCoupon(row) {
	dialogSeq += 1
	formError.value = ""
	dialogType.value = "coupon"
	editingOriginalDates = {
		valid_from: row.valid_from || "",
		valid_upto: row.valid_upto || "",
	}
	Object.assign(couponForm, {
		name: row.name,
		coupon_code: String(row.coupon_code || "").toUpperCase(),
		description: row.description || "",
		discount_type: row.discount_type || "Percentage",
		discount_value: toFiniteNumber(row.discount_value, 0),
		max_discount_amount: toFiniteNumber(row.max_discount_amount, 0),
		min_order_amount: toFiniteNumber(row.min_order_amount, 0),
		max_uses: Number(row.max_uses ?? 0),
		valid_from: row.valid_from || "",
		valid_upto: row.valid_upto || "",
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	dialogOpen.value = true
}

function closeDialog() {
	if (!saving.value) {
		dialogSeq += 1
		dialogOpen.value = false
		formError.value = ""
	}
}

async function submitPromo() {
	if (saving.value) {
		return
	}
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const promoName = String(promoForm.promo_name || "").trim()
	if (!promoName) {
		formError.value = t("promo.promoNameRequired")
		return
	}
	if (promoForm.scope === "Category" && !String(promoForm.target_category || "").trim()) {
		formError.value = t("promo.targetCategoryRequired")
		return
	}
	if (promoForm.scope === "Product" && !String(promoForm.target_product || "").trim()) {
		formError.value = t("promo.targetProductRequired")
		return
	}
	const validated = validateDiscountFields(promoForm)
	if (validated.error) {
		formError.value = validated.error
		return
	}

	const data = {
		...(promoForm.name ? { name: promoForm.name } : {}),
		promo_name: promoName,
		scope: promoForm.scope,
		discount_type: promoForm.discount_type,
		discount_value: validated.discountValue,
		max_discount_amount: validated.maxDiscountAmount,
		min_order_amount: validated.minOrderAmount,
		auto_apply: promoForm.auto_apply ? 1 : 0,
		is_active: promoForm.is_active ? 1 : 0,
	}
	if (promoForm.scope === "Category") {
		data.target_category = String(promoForm.target_category).trim()
	} else if (promoForm.scope === "Product") {
		data.target_product = String(promoForm.target_product).trim()
	}
	assignOptionalField(data, "valid_from", validated.validFrom, editingOriginalDates.valid_from)
	assignOptionalField(data, "valid_upto", validated.validUpto, editingOriginalDates.valid_upto)

	await saveRecord(
		"ropi_pos_2.api.catalog.save_promo",
		outlet,
		data,
		t("promo.promoSaved", { name: promoName }),
	)
}

async function submitCoupon() {
	if (saving.value) {
		return
	}
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const couponCode = String(couponForm.coupon_code || "").trim().toUpperCase()
	if (!couponCode) {
		formError.value = t("promo.couponCodeRequired")
		return
	}
	const maxUses = parseCleanInteger(couponForm.max_uses, { defaultValue: 0, min: 0 })
	if (maxUses === null) {
		formError.value = t("promo.maxUsesInvalid")
		return
	}
	const validated = validateDiscountFields(couponForm)
	if (validated.error) {
		formError.value = validated.error
		return
	}

	// Never send used_count so coupon usage remains server-owned.
	const data = {
		...(couponForm.name ? { name: couponForm.name } : {}),
		coupon_code: couponCode,
		description: String(couponForm.description || "").trim(),
		discount_type: couponForm.discount_type,
		discount_value: validated.discountValue,
		max_discount_amount: validated.maxDiscountAmount,
		min_order_amount: validated.minOrderAmount,
		max_uses: maxUses,
		is_active: couponForm.is_active ? 1 : 0,
	}
	assignOptionalField(data, "valid_from", validated.validFrom, editingOriginalDates.valid_from)
	assignOptionalField(data, "valid_upto", validated.validUpto, editingOriginalDates.valid_upto)

	await saveRecord(
		"ropi_pos_2.api.catalog.save_coupon",
		outlet,
		data,
		t("promo.couponSaved", { name: couponCode }),
	)
}

async function saveRecord(method, outlet, data, successMessage) {
	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod(method, { outlet: reqOutlet, data })
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", successMessage)
		await loadLists()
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

function requestDelete(type, row) {
	deleteSeq += 1
	pendingDelete.value = {
		type,
		name: row.name,
		label: type === "promo" ? row.promo_name : row.coupon_code,
	}
}

function cancelDelete() {
	if (!deleting.value) {
		deleteSeq += 1
		pendingDelete.value = null
	}
}

async function confirmDelete() {
	if (!pendingDelete.value || !activeOutlet.value || deleting.value) {
		return
	}
	const reqOutlet = activeOutlet.value
	const reqDeleteSeq = deleteSeq
	const target = pendingDelete.value
	const isCurrentDelete = () =>
		activeOutlet.value === reqOutlet && deleteSeq === reqDeleteSeq

	deleting.value = true
	try {
		const method =
			target.type === "promo"
				? "ropi_pos_2.api.catalog.delete_promo"
				: "ropi_pos_2.api.catalog.delete_coupon"
		const result = await callMethod(method, {
			outlet: reqOutlet,
			name: target.name,
		})
		if (!isCurrentDelete()) {
			return
		}
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		if (result?.action === "archived") {
			setNotice("warning", t("common.archivedNotice", { name: target.label }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.label }))
		}
		await loadLists()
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
		dialogSeq += 1
		deleteSeq += 1
		saving.value = false
		deleting.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		formError.value = ""
		searchQuery.value = ""
		filterConditions.value = []
		const nextRange = resolvePresetRange("30d")
		periodPreset.value = "30d"
		dateFrom.value = nextRange.dateFrom
		dateTo.value = nextRange.dateTo
		clearNotice()
		loadAll()
	},
	{ immediate: true },
)
</script>

<style scoped>
.master-page {
	display: flex;
	flex-direction: column;
	gap: 14px;
	width: 100%;
	max-width: 1440px;
}
.page-notice {
	margin: 0;
}
.promo-mode-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.promo-mode-tabs {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 4px;
	border-radius: 13px;
	background: #e9eef5;
	border: 1px solid #dbe4ef;
}
.promo-mode-tabs.is-compact {
	padding: 3px;
	border-radius: 11px;
}
.promo-mode-tab {
	min-height: 40px;
	padding: 0 16px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: #334155;
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
	white-space: nowrap;
	transition: background 0.15s ease, color 0.15s ease, box-shadow 0.15s ease;
}
.promo-mode-tabs.is-compact .promo-mode-tab {
	min-height: 36px;
	padding: 0 12px;
	font-size: 13px;
	border-radius: 8px;
}
.promo-mode-tab:hover:not(.is-active):not(:disabled) {
	background: rgba(255, 255, 255, 0.72);
	color: var(--v2-ink, #0f172a);
}
.promo-mode-tab.is-active {
	background: var(--primary, #0070cc);
	color: #ffffff;
	font-weight: 700;
	box-shadow: 0 2px 6px rgba(0, 112, 204, 0.22);
}
.promo-mode-tab:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.promo-mode-ico {
	font-size: 18px;
	line-height: 1;
	flex-shrink: 0;
}
.promo-mode-count {
	min-width: 22px;
	height: 22px;
	padding: 0 7px;
	border-radius: 999px;
	background: #ffffff;
	color: #475569;
	font-size: 12px;
	font-weight: 700;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.promo-mode-tab.is-active .promo-mode-count {
	background: rgba(255, 255, 255, 0.22);
	color: #ffffff;
}
.toolbar-controls {
	display: flex;
	align-items: center;
	gap: 10px;
}
/* Full content-body sheet: fills main body flush without covering sidebar or top header. */
.promo-sheet-overlay {
	position: fixed;
	top: var(--header-height, 64px);
	right: 0;
	bottom: 0;
	left: var(--sidebar-width, 260px);
	z-index: 25;
	background: var(--v2-surface, #ffffff);
	display: flex;
	flex-direction: column;
	overflow: hidden;
}
.promo-sheet-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	flex-wrap: wrap;
	padding: 16px 28px;
	background: var(--v2-surface, #ffffff);
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	flex-shrink: 0;
}
.promo-sheet-header-left,
.promo-sheet-header-right {
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
}
.promo-sheet-back,
.promo-sheet-close {
	min-width: 40px;
	min-height: 40px;
	justify-content: center;
	flex-shrink: 0;
}
.promo-sheet-title {
	margin: 0;
	font-size: 18px;
	font-weight: 700;
	line-height: 1.25;
	color: var(--v2-ink, #0f172a);
}
.promo-type-badge {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 34px;
	padding: 0 12px;
	border-radius: 999px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	font-size: 13px;
	font-weight: 700;
	white-space: nowrap;
}
.promo-sheet-body {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	padding: 24px 28px 32px;
}
.promo-sheet-card {
	width: 100%;
	max-width: 1120px;
}
.promo-sheet-footer {
	padding: 14px 28px;
	background: var(--v2-surface, #ffffff);
	border-top: 1px solid var(--v2-border, #e8eef6);
	flex-shrink: 0;
}
.promo-sheet-footer-inner {
	width: 100%;
	max-width: 1120px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.form-section {
	display: flex;
	flex-direction: column;
	gap: 14px;
	padding-top: 18px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.form-section:first-of-type {
	padding-top: 0;
	border-top: none;
}
.form-section-title {
	margin: 0;
	font-size: 13px;
	font-weight: 700;
	letter-spacing: 0.03em;
	text-transform: uppercase;
	color: var(--v2-muted, #64748b);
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
.cell-stack {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.cell-meta {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-strong {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-muted {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.coupon-code,
.coupon-input {
	font-family: ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace;
	letter-spacing: 0.04em;
	text-transform: uppercase;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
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
.checkbox-control,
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
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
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
@media (max-width: 1023px) {
	.promo-sheet-overlay {
		top: calc(var(--header-height, 64px) + env(safe-area-inset-top, 0px));
		left: 0;
	}
}
@media (max-width: 767px) {
	.promo-mode-tabs {
		width: 100%;
	}
	.promo-mode-tab {
		flex: 1;
		justify-content: center;
		min-height: 44px;
	}
	.promo-sheet-header,
	.promo-sheet-footer {
		padding: 12px 16px;
	}
	.promo-sheet-body {
		padding: 16px;
	}
	.promo-sheet-header-right {
		width: 100%;
		justify-content: space-between;
	}
	.action-btn,
	.control-btn,
	.row-action-btn,
	.checkbox-control,
	.field-control {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn {
		min-width: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
