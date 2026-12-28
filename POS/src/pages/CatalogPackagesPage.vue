<template>
	<section class="catalog-page">
		<PageHeader title="packages.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-add-package
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("packages.add") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div class="package-toolbar">
				<label class="checkbox-control">
					<input
						v-model="includeInactive"
						type="checkbox"
						data-include-inactive
						@change="loadPackages"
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

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<div v-else-if="!packages.length" class="panel-card">
				<EmptyState
					icon="shopping_bag"
					:title="t('packages.emptyTitle')"
					:message="t('packages.emptyBody')"
				/>
			</div>

			<div v-else class="card-list">
				<article
					v-for="row in packages"
					:key="row.name"
					class="panel-card pkg-card"
					:class="{ 'is-inactive': !Number(row.is_active) }"
					:data-package-row="row.name"
					tabindex="0"
					role="button"
					@click="openEditDialog(row)"
					@keydown.enter.prevent="openEditDialog(row)"
					@keydown.space.prevent="openEditDialog(row)"
				>
					<img
						v-if="row.image && !failedImages[row.name]"
						:src="row.image"
						:alt="row.package_name"
						width="48"
						height="48"
						class="pkg-thumb"
						@error="failedImages[row.name] = true"
					/>
					<span v-else class="pkg-thumb-fallback" aria-hidden="true">
						<span class="ms">shopping_bag</span>
					</span>

					<div class="pkg-main">
						<div class="pkg-head">
							<strong class="pkg-name">{{ row.package_name }}</strong>
							<StatusBadge
								:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
								:tone="Number(row.is_active) ? 'success' : 'gray'"
							/>
						</div>
						<p v-if="row.description" class="pkg-desc">{{ row.description }}</p>
						<div class="pkg-chips">
							<span v-if="row.category" class="meta-pill">
								{{ categoryLabel(row.category) }}
							</span>
							<span class="meta-pill tabular-nums">
								{{ t("packages.countItems", { count: (row.items || []).length }) }}
							</span>
							<span v-if="(row.groups || []).length" class="meta-pill tabular-nums">
								{{ t("packages.countGroups", { count: (row.groups || []).length }) }}
							</span>
							<span v-if="row.valid_from || row.valid_upto" class="meta-pill tabular-nums">
								{{ formatValidity(row) }}
							</span>
						</div>
					</div>

					<div class="pkg-side">
						<span v-if="hasActivePrice(row)" class="pkg-price tabular-nums">
							{{ formatRupiah(row.active_price) }}
						</span>
						<span v-else class="pkg-price is-empty">-</span>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			data-package-sheet
			max-width="920px"
			:title="form.name ? t('packages.edit') : t('packages.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<template #actions>
				<ActionMenu
					v-if="form.name"
					:items="[{
						key: 'delete',
						label: t('common.delete'),
						icon: 'delete',
						tone: 'danger',
						attrs: { 'data-delete-package': form.name },
						onClick: () => requestDelete({ name: form.name, package_name: form.package_name }),
					}]"
					:disabled="saving || deleting"
				/>
				<button
					type="submit"
					form="package-form"
					class="btn btn-primary action-btn"
					data-save-package
					:disabled="saving || imageUploading"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				id="package-form"
				data-package-form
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

				<div class="form-grid-2">
					<div class="form-field span-2">
						<label for="pkg-name" class="form-label">
							{{ t("packages.nameLabel") }} <span class="required">*</span>
						</label>
						<input
							id="pkg-name"
							v-model="form.package_name"
							type="text"
							class="form-input field-control"
							data-package-name
							:placeholder="t('packages.namePlaceholder')"
						/>
					</div>

					<div class="form-field">
						<label for="pkg-category" class="form-label">
							{{ t("packages.categoryLabel") }}
						</label>
						<div class="select-with-add">
							<select
								id="pkg-category"
								v-model="form.category"
								class="form-input form-select field-control select-grow"
								data-package-category
							>
								<option value=""></option>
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

					<div class="form-field">
						<label for="pkg-base-price" class="form-label">
							{{ t("packages.basePriceLabel") }}
						</label>
						<IndonesianNumberInput
							id="pkg-base-price"
							v-model="form.base_price"
							class="field-control"
							data-package-base-price
						/>
					</div>

					<div class="form-field">
						<label for="pkg-from" class="form-label">
							{{ t("packages.validFromLabel") }}
						</label>
						<input
							id="pkg-from"
							v-model="form.valid_from"
							type="date"
							class="form-input field-control tabular-nums"
						/>
					</div>

					<div class="form-field">
						<label for="pkg-upto" class="form-label">
							{{ t("packages.validUptoLabel") }}
						</label>
						<input
							id="pkg-upto"
							v-model="form.valid_upto"
							type="date"
							class="form-input field-control tabular-nums"
						/>
					</div>
				</div>

				<div class="form-field">
					<label for="pkg-desc" class="form-label">
						{{ t("packages.descriptionLabel") }}
					</label>
					<textarea
						id="pkg-desc"
						v-model="form.description"
						rows="2"
						class="form-input form-textarea"
						:placeholder="t('packages.descriptionPlaceholder')"
					/>
				</div>

				<ImageUploadField
					v-model="form.image"
					:outlet="activeOutlet"
					:label="t('packages.imageLabel')"
					:attached-to-doctype="form.name ? 'POS 2 Package' : ''"
					:attached-to-name="form.name || ''"
					@uploading="imageUploading = $event"
				/>

				<label class="checkbox-control">
					<input v-model="form.is_active" type="checkbox" />
					<span>{{ t("common.active") }}</span>
				</label>

				<div class="builder-section">
					<div class="builder-head">
						<div>
							<h2 class="builder-title">{{ t("packages.sectionItems") }}</h2>
							<p class="builder-hint">{{ t("packages.sectionItemsHint") }}</p>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-add-item
							@click="addItem"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("packages.addItem") }}</span>
						</button>
					</div>
					<p v-if="!form.items.length" class="builder-empty">
						{{ t("packages.noItems") }}
					</p>
					<div v-else class="builder-rows">
						<div v-for="(item, index) in form.items" :key="item.uid" class="builder-row item-row">
							<div class="form-field">
								<label :for="`pkg-item-product-${item.uid}`" class="form-label">
									{{ t("packages.itemProduct") }}
								</label>
								<SearchableSelect
									:id="`pkg-item-product-${item.uid}`"
									v-model="item.product"
									:options="productOptions"
									:placeholder="t('packages.selectProduct')"
									:data-item-product="index"
								/>
							</div>
							<div class="form-field">
								<label :for="`pkg-item-qty-${item.uid}`" class="form-label">
									{{ t("packages.itemQty") }}
								</label>
								<IndonesianNumberInput
									:id="`pkg-item-qty-${item.uid}`"
									v-model="item.qty"
									:data-item-qty="index"
								/>
							</div>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline remove-btn"
								:aria-label="t('common.remove')"
								@click="form.items.splice(index, 1)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</div>
				</div>

				<div class="builder-section">
					<div class="builder-head">
						<div>
							<h2 class="builder-title">{{ t("packages.sectionGroups") }}</h2>
							<p class="builder-hint">{{ t("packages.sectionGroupsHint") }}</p>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-add-group
							@click="addGroup"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("packages.addGroup") }}</span>
						</button>
					</div>
					<p v-if="!form.groups.length" class="builder-empty">
						{{ t("packages.noGroups") }}
					</p>
					<div v-else class="builder-rows">
						<div v-for="(group, index) in form.groups" :key="group.uid" class="builder-row group-row">
							<div class="form-field">
								<label :for="`pkg-group-title-${group.uid}`" class="form-label">
									{{ t("packages.groupTitle") }}
								</label>
								<input
									:id="`pkg-group-title-${group.uid}`"
									v-model="group.group_title"
									type="text"
									class="form-input field-control"
									:data-group-title="index"
									:placeholder="t('packages.groupTitlePlaceholder')"
								/>
							</div>
							<div class="form-field">
								<label :for="`pkg-group-min-${group.uid}`" class="form-label">
									{{ t("packages.minSelect") }}
								</label>
								<input
									:id="`pkg-group-min-${group.uid}`"
									v-model="group.min_select"
									type="number"
									min="0"
									step="1"
									class="form-input field-control tabular-nums"
									:data-group-min="index"
									@input="syncGroupMax(group)"
								/>
							</div>
							<div class="form-field">
								<label :for="`pkg-group-max-${group.uid}`" class="form-label">
									{{ t("packages.maxSelect") }}
								</label>
								<input
									:id="`pkg-group-max-${group.uid}`"
									v-model="group.max_select"
									type="number"
									min="0"
									step="1"
									class="form-input field-control tabular-nums"
									:data-group-max="index"
								/>
							</div>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline remove-btn"
								:aria-label="t('common.remove')"
								@click="removeGroup(index)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</div>
				</div>

				<div class="builder-section">
					<div class="builder-head">
						<div>
							<h2 class="builder-title">{{ t("packages.sectionOptions") }}</h2>
							<p class="builder-hint">{{ t("packages.sectionOptionsHint") }}</p>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-add-option
							:disabled="!availableGroupTitles.length"
							@click="addOption"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("packages.addOption") }}</span>
						</button>
					</div>
					<p v-if="!availableGroupTitles.length" class="builder-empty">
						{{ t("packages.needGroupHint") }}
					</p>
					<p v-else-if="!form.options.length" class="builder-empty">
						{{ t("packages.noOptions") }}
					</p>
					<div v-else class="builder-rows">
						<div v-for="(opt, index) in form.options" :key="opt.uid" class="builder-row option-row">
							<div class="form-field">
								<label :for="`pkg-option-group-${opt.uid}`" class="form-label">
									{{ t("packages.optionGroup") }}
								</label>
								<select
									:id="`pkg-option-group-${opt.uid}`"
									v-model="opt.group_title"
									class="form-input form-select field-control"
									:data-option-group="index"
								>
									<option value="">{{ t("packages.selectGroup") }}</option>
									<option
										v-for="title in availableGroupTitles"
										:key="title"
										:value="title"
									>
										{{ title }}
									</option>
								</select>
							</div>
							<div class="form-field">
								<label :for="`pkg-option-product-${opt.uid}`" class="form-label">
									{{ t("packages.optionProduct") }}
								</label>
								<SearchableSelect
									:id="`pkg-option-product-${opt.uid}`"
									v-model="opt.product"
									:options="productOptions"
									:placeholder="t('packages.selectProduct')"
									:data-option-product="index"
								/>
							</div>
							<div class="form-field">
								<label :for="`pkg-option-extra-${opt.uid}`" class="form-label">
									{{ t("packages.optionExtraPrice") }}
								</label>
								<IndonesianNumberInput
									:id="`pkg-option-extra-${opt.uid}`"
									v-model="opt.extra_price"
									:data-option-extra="index"
								/>
							</div>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline remove-btn"
								:aria-label="t('common.remove')"
								@click="form.options.splice(index, 1)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</div>
				</div>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('packages.deleteTitle')"
			:message="t('packages.deleteMessage', { name: pendingDelete.package_name })"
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
import EmptyState from "@/components/ui/EmptyState.vue"
import ActionMenu from "@/components/ui/ActionMenu.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"

const DATE_FORMATTER = new Intl.DateTimeFormat("id-ID", {
	day: "2-digit",
	month: "short",
	year: "numeric",
})

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const packages = ref([])
const categories = ref([])
const products = ref([])
const includeInactive = ref(false)
const loading = ref(false)
const saving = ref(false)
const imageUploading = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const quickCategoryOpen = ref(false)
const quickCategoryName = ref("")
const quickCategorySaving = ref(false)
const quickCategoryError = ref("")
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())
const failedImages = reactive({})

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let rowUid = 0

const categoriesById = computed(() =>
	Object.fromEntries(categories.value.map((row) => [row.name, row])),
)

const productOptions = computed(() =>
	products.value.map((prod) => ({
		value: prod.name,
		label: formatOptionLabel(prod.product_name, prod.is_active),
		searchText: [prod.sku, prod.barcode, prod.product_name].filter(Boolean).join(" "),
	})),
)

const availableGroupTitles = computed(() => {
	const seen = new Set()
	const titles = []
	for (const group of form.groups) {
		const cleaned = String(group.group_title || "").trim()
		if (cleaned && !seen.has(cleaned)) {
			seen.add(cleaned)
			titles.push(cleaned)
		}
	}
	return titles
})

function nextUid() {
	rowUid += 1
	return rowUid
}

function emptyForm() {
	return {
		name: "",
		package_name: "",
		category: "",
		base_price: 0,
		valid_from: "",
		valid_upto: "",
		description: "",
		image: "",
		is_active: true,
		items: [],
		groups: [],
		options: [],
	}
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

function parseNonNegative(value, { allowEmpty = false, defaultValue = 0 } = {}) {
	if (value === "" || value === null || value === undefined) {
		return allowEmpty ? defaultValue : null
	}
	const numeric = Number(value)
	return Number.isFinite(numeric) && numeric >= 0 ? numeric : null
}

function parseInteger(value, fallback = 0) {
	if (value === "" || value === null || value === undefined) {
		return fallback
	}
	const numeric = Number(value)
	return Number.isInteger(numeric) ? numeric : null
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

function formatDate(value) {
	if (!value) {
		return ""
	}
	const date = new Date(`${value}T00:00:00`)
	return Number.isNaN(date.getTime()) ? String(value) : DATE_FORMATTER.format(date)
}

function formatValidity(row) {
	const from = formatDate(row.valid_from)
	const upto = formatDate(row.valid_upto)
	if (from && upto) {
		return `${from} – ${upto}`
	}
	if (from) {
		return `${from} – …`
	}
	if (upto) {
		return `… – ${upto}`
	}
	return t("packages.alwaysValid")
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

async function loadAll() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		packages.value = []
		categories.value = []
		products.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const [pkgRows, catRows, prodRows] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_packages", {
				outlet,
				include_inactive: includeInactive.value ? 1 : 0,
			}),
			callMethod("ropi_pos_2.api.catalog.list_categories", {
				outlet,
				include_inactive: 1,
			}),
			callMethod("ropi_pos_2.api.catalog.list_products", {
				outlet,
				include_inactive: 1,
			}),
		])
		if (seq !== loadSeq) {
			return
		}
		packages.value = Array.isArray(pkgRows) ? pkgRows : []
		categories.value = Array.isArray(catRows) ? catRows : []
		products.value = Array.isArray(prodRows) ? prodRows : []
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

async function loadPackages() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		packages.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.catalog.list_packages", {
			outlet,
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (seq !== loadSeq) {
			return
		}
		packages.value = Array.isArray(rows) ? rows : []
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

function addItem() {
	form.items.push({ uid: nextUid(), product: "", qty: 1 })
}

function addGroup() {
	form.groups.push({
		uid: nextUid(),
		group_title: "",
		min_select: 1,
		max_select: 1,
	})
}

function syncGroupMax(group) {
	const minVal = parseInteger(group.min_select, 0)
	const maxVal = parseInteger(group.max_select, 0)
	if (minVal !== null && minVal > 0 && (maxVal === null || maxVal < minVal)) {
		group.max_select = minVal
	}
}

function removeGroup(index) {
	const removedTitle = String(form.groups[index]?.group_title || "").trim()
	form.groups.splice(index, 1)
	if (removedTitle && !availableGroupTitles.value.includes(removedTitle)) {
		form.options = form.options.filter(
			(opt) => String(opt.group_title || "").trim() !== removedTitle,
		)
	}
}

function addOption() {
	form.options.push({
		uid: nextUid(),
		group_title: availableGroupTitles.value[0] || "",
		product: "",
		extra_price: 0,
	})
}

function resetQuickCategory() {
	quickCategoryOpen.value = false
	quickCategoryName.value = ""
	quickCategoryError.value = ""
	quickCategorySaving.value = false
}

function toggleQuickCategory() {
	quickCategoryOpen.value = !quickCategoryOpen.value
	quickCategoryError.value = ""
	if (quickCategoryOpen.value) {
		quickCategoryName.value = ""
	}
}

async function saveQuickCategory() {
	if (quickCategorySaving.value || !activeOutlet.value) {
		return
	}
	const name = String(quickCategoryName.value || "").trim()
	if (!name) {
		quickCategoryError.value = t("products.quickAddRequired")
		return
	}
	const reqOutlet = activeOutlet.value
	const reqDialogSeq = dialogSeq
	const isCurrent = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	quickCategorySaving.value = true
	quickCategoryError.value = ""
	try {
		const created = await callMethod("ropi_pos_2.api.catalog.save_category", {
			outlet: reqOutlet,
			data: { category_name: name, is_active: 1 },
		})
		if (!isCurrent()) {
			return
		}
		if (created?.name) {
			if (!categories.value.some((row) => row.name === created.name)) {
				categories.value = [...categories.value, created]
			}
			form.category = created.name
		}
		quickCategoryOpen.value = false
		quickCategoryName.value = ""
	} catch (error) {
		if (isCurrent()) {
			quickCategoryError.value = error?.message || t("products.quickAddFailed")
		}
	} finally {
		if (isCurrent()) {
			quickCategorySaving.value = false
		}
	}
}

function openCreateDialog() {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	resetQuickCategory()
	Object.assign(form, emptyForm())
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	resetQuickCategory()
	Object.assign(form, {
		name: row.name,
		package_name: row.package_name || "",
		category: row.category || "",
		base_price: toFiniteNumber(row.base_price, 0),
		valid_from: row.valid_from || "",
		valid_upto: row.valid_upto || "",
		description: row.description || "",
		image: row.image || "",
		is_active: Boolean(Number(row.is_active ?? 1)),
		items: (row.items || []).map((item) => ({
			uid: nextUid(),
			product: item.product || "",
			qty: toFiniteNumber(item.qty, 1),
		})),
		groups: (row.groups || []).map((group) => {
			const minVal = Number(group.min_select ?? 0)
			const rawMax = Number(group.max_select ?? 1)
			return {
				uid: nextUid(),
				group_title: group.group_title || "",
				min_select: minVal,
				max_select: rawMax === 0 && minVal > 0 ? minVal : rawMax,
			}
		}),
		options: (row.options || []).map((opt) => ({
			uid: nextUid(),
			group_title: opt.group_title || "",
			product: opt.product || "",
			extra_price: toFiniteNumber(opt.extra_price, 0),
		})),
	})
	dialogOpen.value = true
}

function closeDialog() {
	if (!saving.value) {
		dialogSeq += 1
		imageUploading.value = false
		dialogOpen.value = false
		formError.value = ""
		resetQuickCategory()
	}
}

function buildValidatedPayload() {
	const packageName = String(form.package_name || "").trim()
	if (!packageName) {
		return { error: t("packages.nameRequired") }
	}
	const basePrice = parseNonNegative(form.base_price, {
		allowEmpty: true,
		defaultValue: 0,
	})
	if (basePrice === null) {
		return { error: t("packages.basePriceRequired") }
	}
	const validFrom = String(form.valid_from || "").trim() || null
	const validUpto = String(form.valid_upto || "").trim() || null
	if (validFrom && validUpto && validFrom > validUpto) {
		return { error: t("packages.invalidDateRange") }
	}

	const items = []
	for (const row of form.items) {
		const product = String(row.product || "").trim()
		if (!product) {
			return { error: t("packages.itemProductRequired") }
		}
		const qty = parseNonNegative(row.qty)
		if (qty === null || qty <= 0) {
			return { error: t("packages.itemQtyInvalid") }
		}
		items.push({ product, qty })
	}

	const groups = []
	const groupTitles = new Set()
	for (const row of form.groups) {
		const title = String(row.group_title || "").trim()
		if (!title) {
			return { error: t("packages.groupTitleRequired") }
		}
		if (groupTitles.has(title)) {
			return { error: t("packages.groupTitleDuplicate", { title }) }
		}
		const minSelect = parseInteger(row.min_select, 0)
		const rawMaxSelect = parseInteger(row.max_select, 1)
		const maxSelect =
			minSelect !== null && minSelect > 0 && rawMaxSelect === 0
				? minSelect
				: rawMaxSelect
		if (
			minSelect === null ||
			maxSelect === null ||
			minSelect < 0 ||
			maxSelect < 0 ||
			(maxSelect > 0 && minSelect > maxSelect)
		) {
			return { error: t("packages.groupRangeInvalid", { title }) }
		}
		groupTitles.add(title)
		groups.push({
			group_title: title,
			min_select: minSelect,
			max_select: maxSelect,
		})
	}

	const options = []
	for (const row of form.options) {
		const groupTitle = String(row.group_title || "").trim()
		if (!groupTitle || !groupTitles.has(groupTitle)) {
			return { error: t("packages.optionGroupInvalid") }
		}
		const product = String(row.product || "").trim()
		if (!product) {
			return { error: t("packages.optionProductRequired") }
		}
		const extraPrice = parseNonNegative(row.extra_price, {
			allowEmpty: true,
			defaultValue: 0,
		})
		if (extraPrice === null) {
			return { error: t("packages.optionExtraInvalid") }
		}
		options.push({
			group_title: groupTitle,
			product,
			extra_price: extraPrice,
		})
	}

	return {
		data: {
			...(form.name ? { name: form.name } : {}),
			package_name: packageName,
			category: String(form.category || "").trim() || null,
			base_price: basePrice,
			valid_from: validFrom,
			valid_upto: validUpto,
			description: String(form.description || "").trim(),
			image: String(form.image || "").trim(),
			is_active: form.is_active ? 1 : 0,
			items,
			groups,
			options,
		},
		packageName,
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
	const built = buildValidatedPayload()
	if (built.error) {
		formError.value = built.error
		return
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.catalog.save_package", {
			outlet: reqOutlet,
			data: built.data,
		})
		if (!isCurrentSave()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("packages.saved", { name: built.packageName }))
		await loadPackages()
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
		const result = await callMethod("ropi_pos_2.api.catalog.delete_package", {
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
			setNotice("warning", t("common.archivedNotice", { name: target.package_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.package_name }))
		}
		await loadPackages()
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
		imageUploading.value = false
		deleting.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		formError.value = ""
		resetQuickCategory()
		clearNotice()
		loadAll()
	},
	{ immediate: true },
)
</script>

<style scoped>
.catalog-page {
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
.package-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.pkg-card {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 12px 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.pkg-card:active {
	background: #f8fafc;
}
.pkg-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.pkg-card.is-inactive {
	opacity: 0.72;
}
.pkg-thumb,
.pkg-thumb-fallback {
	width: 48px;
	height: 48px;
	flex: 0 0 48px;
	border-radius: 10px;
}
.pkg-thumb {
	object-fit: cover;
	border: 1px solid var(--v2-border, #e8eef6);
}
.pkg-thumb-fallback {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.pkg-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1;
}
.pkg-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.pkg-name {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.pkg-desc {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.35;
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	overflow-wrap: anywhere;
}
.pkg-chips {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
	margin-top: 2px;
}
.meta-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
	font-size: 11.5px;
	font-weight: 600;
}
.pkg-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.pkg-price {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	white-space: nowrap;
}
.pkg-price.is-empty {
	color: #475569;
	font-weight: 500;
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
.tabular-nums {
	font-variant-numeric: tabular-nums;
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
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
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
.span-2 {
	grid-column: span 2;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.select-with-add {
	display: flex;
	align-items: stretch;
	gap: 6px;
}
.select-grow {
	flex: 1 1 auto;
	min-width: 0;
}
.inline-plus-btn {
	flex-shrink: 0;
	min-width: 40px;
	min-height: 40px;
	padding: 0 8px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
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
.quick-input {
	min-height: 38px;
	font-size: 13px;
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
.form-label {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.required {
	color: #dc2626;
}
.form-textarea {
	padding: 10px 12px;
	font-family: inherit;
	resize: vertical;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.builder-section {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 14px;
	background: var(--v2-bg, #f7f9fc);
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.builder-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.builder-title {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.builder-hint {
	margin: 2px 0 0;
	font-size: 12px;
	color: #475569;
}
.builder-empty {
	margin: 0;
	font-size: 13px;
	color: #475569;
}
.builder-rows {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.builder-row {
	display: grid;
	gap: 10px;
	align-items: end;
	padding: 12px;
	border-radius: 10px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
}
.item-row {
	grid-template-columns: minmax(0, 2fr) minmax(110px, 1fr) auto;
}
.group-row {
	grid-template-columns: minmax(0, 2fr) repeat(2, minmax(90px, 1fr)) auto;
}
.option-row {
	grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.5fr) minmax(120px, 1fr) auto;
}
.remove-btn {
	align-self: end;
}
@media (hover: hover) and (pointer: fine) {
	.pkg-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (max-width: 767px) {
	.action-btn,
	.control-btn,
	.row-action-btn,
	.field-control,
	.checkbox-control,
	.inline-plus-btn,
	.quick-input,
	.quick-action-btn {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn,
	.inline-plus-btn {
		min-width: 44px;
	}
	.form-grid-2,
	.item-row,
	.group-row,
	.option-row {
		grid-template-columns: minmax(0, 1fr);
	}
	.span-2 {
		grid-column: span 1;
	}
	.remove-btn {
		width: 100%;
	}
}
@media (max-width: 520px) {
	.pkg-card {
		flex-wrap: wrap;
	}
	.pkg-side {
		width: 100%;
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
@media (pointer: coarse) {
	.field-control,
	.form-textarea,
	.quick-input {
		font-size: 16px;
	}
}
</style>
