<template>
	<section class="catalog-page">
		<PageHeader title="taxonomy.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-add-taxonomy
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>
						{{
							activeTab === "categories"
								? t("taxonomy.addCategory")
								: t("taxonomy.addUnit")
						}}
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
			<div class="taxonomy-toolbar">
				<div
					class="taxonomy-tabs"
					role="tablist"
					:aria-label="t('taxonomy.tabsLabel')"
				>
					<button
						type="button"
						role="tab"
						data-tab="categories"
						class="tab-btn"
						:class="{ active: activeTab === 'categories' }"
						:aria-selected="String(activeTab === 'categories')"
						@click="activeTab = 'categories'"
					>
						<span class="ms" aria-hidden="true">category</span>
						<span>{{ t("taxonomy.tabCategories") }}</span>
						<span class="tab-count tabular-nums">{{ categories.length }}</span>
					</button>
					<button
						type="button"
						role="tab"
						data-tab="units"
						class="tab-btn"
						:class="{ active: activeTab === 'units' }"
						:aria-selected="String(activeTab === 'units')"
						@click="activeTab = 'units'"
					>
						<span class="ms" aria-hidden="true">view_list</span>
						<span>{{ t("taxonomy.tabUnits") }}</span>
						<span class="tab-count tabular-nums">{{ units.length }}</span>
					</button>
				</div>

				<div class="toolbar-controls">
					<label class="checkbox-control">
						<input
							v-model="includeInactive"
							type="checkbox"
							data-include-inactive
							@change="loadData"
						/>
						<span>{{ t("common.showInactive") }}</span>
					</label>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadData"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</div>
			</div>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<template v-else-if="activeTab === 'categories'">
				<div v-if="!categories.length" class="panel-card">
					<EmptyState
						icon="category"
						:title="t('taxonomy.emptyCategoriesTitle')"
						:message="t('taxonomy.emptyCategoriesBody')"
					/>
				</div>
				<div v-else class="card-list">
					<article
						v-for="row in categories"
						:key="row.name"
						class="panel-card item-card"
						:class="{ 'is-inactive': !Number(row.is_active) }"
						:data-category-row="row.name"
						tabindex="0"
						role="button"
						@click="openEditCategory(row)"
						@keydown.enter.prevent="openEditCategory(row)"
						@keydown.space.prevent="openEditCategory(row)"
					>
						<span
							class="category-chip"
							:style="{ backgroundColor: normalizeColor(row.color) }"
							aria-hidden="true"
						>
							<span class="ms">{{ row.icon || "category" }}</span>
						</span>
						<div class="item-main">
							<strong class="item-name">{{ row.category_name }}</strong>
						</div>
						<div class="item-side">
							<StatusBadge
								:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
								:tone="Number(row.is_active) ? 'success' : 'gray'"
							/>
							<span class="row-chevron" aria-hidden="true">
								<span class="ms">chevron_right</span>
							</span>
						</div>
					</article>
				</div>
			</template>

			<template v-else>
				<div v-if="!units.length" class="panel-card">
					<EmptyState
						icon="view_list"
						:title="t('taxonomy.emptyUnitsTitle')"
						:message="t('taxonomy.emptyUnitsBody')"
					/>
				</div>
				<div v-else class="card-list">
					<article
						v-for="row in units"
						:key="row.name"
						class="panel-card item-card"
						:class="{ 'is-inactive': !Number(row.is_active) }"
						:data-unit-row="row.name"
						tabindex="0"
						role="button"
						@click="openEditUnit(row)"
						@keydown.enter.prevent="openEditUnit(row)"
						@keydown.space.prevent="openEditUnit(row)"
					>
						<div class="item-main">
							<strong class="item-name">{{ row.unit_name }}</strong>
						</div>
						<div class="item-side">
							<StatusBadge
								:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
								:tone="Number(row.is_active) ? 'success' : 'gray'"
							/>
							<span class="row-chevron" aria-hidden="true">
								<span class="ms">chevron_right</span>
							</span>
						</div>
					</article>
				</div>
			</template>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			data-taxonomy-sheet
			max-width="640px"
			:title="dialogTitle"
			:busy="saving"
			@close="closeDialog"
		>
			<template #actions>
				<button
					v-if="dialogType === 'category' && categoryForm.name"
					type="button"
					class="btn btn-outline action-btn danger-outline"
					:data-delete-category="categoryForm.name"
					:disabled="saving || deleting"
					@click="requestDelete('category', { name: categoryForm.name, category_name: categoryForm.category_name })"
				>
					<span class="ms" aria-hidden="true">delete</span>
					<span>{{ t("common.delete") }}</span>
				</button>
				<button
					v-else-if="dialogType === 'unit' && unitForm.name"
					type="button"
					class="btn btn-outline action-btn danger-outline"
					:data-delete-unit="unitForm.name"
					:disabled="saving || deleting"
					@click="requestDelete('unit', { name: unitForm.name, unit_name: unitForm.unit_name })"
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
					form="taxonomy-form"
					class="btn btn-primary action-btn"
					data-save-taxonomy
					:disabled="saving"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				id="taxonomy-form"
				data-taxonomy-form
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

				<template v-if="dialogType === 'category'">
					<div class="form-field">
						<label for="cat-name" class="form-label">
							{{ t("taxonomy.categoryName") }} <span class="required">*</span>
						</label>
						<input
							id="cat-name"
							v-model="categoryForm.category_name"
							type="text"
							class="form-input field-control"
							data-category-name
							:placeholder="t('taxonomy.categoryNamePlaceholder')"
						/>
					</div>

					<div class="form-field">
						<span class="form-label">{{ t("taxonomy.categoryColor") }}</span>
						<div class="swatch-row">
							<button
								v-for="hex in CATEGORY_COLORS"
								:key="hex"
								type="button"
								class="color-swatch"
								:class="{ selected: normalizeColor(categoryForm.color) === hex }"
								:style="{ backgroundColor: hex }"
								:data-color-swatch="hex"
								:aria-label="hex"
								:aria-pressed="String(normalizeColor(categoryForm.color) === hex)"
								@click="categoryForm.color = hex"
							>
								<span
									v-if="normalizeColor(categoryForm.color) === hex"
									class="ms swatch-check"
									aria-hidden="true"
								>
									check
								</span>
							</button>
							<input
								v-model="categoryForm.color"
								type="text"
								class="form-input field-control hex-input"
								:aria-label="t('taxonomy.colorHexLabel')"
								:placeholder="t('taxonomy.colorHexPlaceholder')"
							/>
						</div>
					</div>

					<div class="form-field">
						<span class="form-label">{{ t("taxonomy.categoryIcon") }}</span>
						<div class="icon-grid">
							<button
								v-for="iconName in CATEGORY_ICONS"
								:key="iconName"
								type="button"
								class="icon-option"
								:class="{ selected: categoryForm.icon === iconName }"
								:data-icon-option="iconName"
								:aria-label="iconName"
								:aria-pressed="String(categoryForm.icon === iconName)"
								@click="categoryForm.icon = iconName"
							>
								<span class="ms" aria-hidden="true">{{ iconName }}</span>
							</button>
						</div>
					</div>

					<div class="form-field">
						<label class="checkbox-control">
							<input v-model="categoryForm.is_active" type="checkbox" />
							<span>{{ t("common.active") }}</span>
						</label>
					</div>
				</template>

				<template v-else>
					<div class="form-field">
						<label for="unit-name" class="form-label">
							{{ t("taxonomy.unitName") }} <span class="required">*</span>
						</label>
						<input
							id="unit-name"
							v-model="unitForm.unit_name"
							type="text"
							class="form-input field-control"
							data-unit-name
							:placeholder="t('taxonomy.unitNamePlaceholder')"
						/>
					</div>

					<div class="form-field">
						<label class="checkbox-control">
							<input v-model="unitForm.is_active" type="checkbox" />
							<span>{{ t("common.active") }}</span>
						</label>
					</div>
				</template>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="
				pendingDelete.type === 'category'
					? t('taxonomy.deleteCategoryTitle')
					: t('taxonomy.deleteUnitTitle')
			"
			:message="
				pendingDelete.type === 'category'
					? t('taxonomy.deleteCategoryMessage', { name: pendingDelete.label })
					: t('taxonomy.deleteUnitMessage', { name: pendingDelete.label })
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
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { CATEGORY_COLORS, CATEGORY_ICONS } from "@/constants/icons"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const DEFAULT_COLOR = CATEGORY_COLORS[0]
const DEFAULT_ICON = CATEGORY_ICONS[0]

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")

const activeTab = ref("categories")
const includeInactive = ref(false)
const categories = ref([])
const units = ref([])
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const dialogType = ref("category")
const formError = ref("")
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })

const categoryForm = reactive(emptyCategoryForm())
const unitForm = reactive(emptyUnitForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0

const dialogTitle = computed(() => {
	if (dialogType.value === "category") {
		return categoryForm.name ? t("taxonomy.editCategory") : t("taxonomy.addCategory")
	}
	return unitForm.name ? t("taxonomy.editUnit") : t("taxonomy.addUnit")
})

function emptyCategoryForm() {
	return {
		name: "",
		category_name: "",
		color: DEFAULT_COLOR,
		icon: DEFAULT_ICON,
		is_active: true,
	}
}

function emptyUnitForm() {
	return {
		name: "",
		unit_name: "",
		is_active: true,
	}
}

function normalizeColor(value) {
	const cleaned = String(value || "").trim().toLowerCase()
	return cleaned || DEFAULT_COLOR
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

async function loadData() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		categories.value = []
		units.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	try {
		const flag = includeInactive.value ? 1 : 0
		const [catRows, unitRows] = await Promise.all([
			callMethod("ropi_pos_2.api.catalog.list_categories", {
				outlet,
				include_inactive: flag,
			}),
			callMethod("ropi_pos_2.api.catalog.list_units", {
				outlet,
				include_inactive: flag,
			}),
		])
		if (seq !== loadSeq) {
			return
		}
		categories.value = Array.isArray(catRows) ? catRows : []
		units.value = Array.isArray(unitRows) ? unitRows : []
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

function openCreateDialog() {
	dialogSeq += 1
	formError.value = ""
	if (activeTab.value === "categories") {
		dialogType.value = "category"
		Object.assign(categoryForm, emptyCategoryForm())
	} else {
		dialogType.value = "unit"
		Object.assign(unitForm, emptyUnitForm())
	}
	dialogOpen.value = true
}

function openEditCategory(row) {
	dialogSeq += 1
	formError.value = ""
	dialogType.value = "category"
	Object.assign(categoryForm, {
		name: row.name,
		category_name: row.category_name || "",
		color: row.color || DEFAULT_COLOR,
		icon: row.icon || DEFAULT_ICON,
		is_active: Boolean(Number(row.is_active ?? 1)),
	})
	dialogOpen.value = true
}

function openEditUnit(row) {
	dialogSeq += 1
	formError.value = ""
	dialogType.value = "unit"
	Object.assign(unitForm, {
		name: row.name,
		unit_name: row.unit_name || "",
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

async function submitForm() {
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}

	if (dialogType.value === "category") {
		const categoryName = String(categoryForm.category_name || "").trim()
		if (!categoryName) {
			formError.value = t("taxonomy.categoryNameRequired")
			return
		}
		const data = {
			...(categoryForm.name ? { name: categoryForm.name } : {}),
			category_name: categoryName,
			color: String(categoryForm.color || "").trim(),
			icon: String(categoryForm.icon || "").trim(),
			is_active: categoryForm.is_active ? 1 : 0,
		}
		await saveRecord(
			"ropi_pos_2.api.catalog.save_category",
			outlet,
			data,
			t("taxonomy.categorySaved", { name: categoryName }),
		)
		return
	}

	const unitName = String(unitForm.unit_name || "").trim()
	if (!unitName) {
		formError.value = t("taxonomy.unitNameRequired")
		return
	}
	const data = {
		...(unitForm.name ? { name: unitForm.name } : {}),
		unit_name: unitName,
		is_active: unitForm.is_active ? 1 : 0,
	}
	await saveRecord(
		"ropi_pos_2.api.catalog.save_unit",
		outlet,
		data,
		t("taxonomy.unitSaved", { name: unitName }),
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
		await loadData()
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
		label: type === "category" ? row.category_name : row.unit_name,
	}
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
		const method =
			target.type === "category"
				? "ropi_pos_2.api.catalog.delete_category"
				: "ropi_pos_2.api.catalog.delete_unit"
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
		const activeId = dialogType.value === "category" ? categoryForm.name : unitForm.name
		if (dialogOpen.value && dialogType.value === target.type && activeId === target.name) {
			dialogSeq += 1
			dialogOpen.value = false
			formError.value = ""
		}
		if (result?.action === "archived") {
			setNotice("warning", t("common.archivedNotice", { name: target.label }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.label }))
		}
		await loadData()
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
		clearNotice()
		loadData()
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
.taxonomy-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.taxonomy-tabs {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
}
.tab-btn {
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	display: inline-flex;
	align-items: center;
	gap: 6px;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
}
.tab-count {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	min-width: 20px;
	padding: 1px 6px;
	border-radius: 999px;
	font-size: 11.5px;
	font-weight: 700;
	background: rgba(255, 255, 255, 0.72);
	color: #475569;
}
.tab-btn.active .tab-count {
	background: #eef2f6;
	color: #0f172a;
}
.toolbar-controls {
	display: flex;
	align-items: center;
	gap: 10px;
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
.item-card {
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
.item-card:active {
	background: #f8fafc;
}
.item-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.item-card.is-inactive {
	opacity: 0.72;
}
.category-chip {
	width: 38px;
	height: 38px;
	border-radius: 10px;
	color: #ffffff;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.category-chip .ms {
	font-size: 20px;
}
.item-main {
	flex: 1;
	min-width: 0;
}
.item-name {
	display: block;
	font-size: 14.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.item-side {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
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
.control-btn {
	min-height: 40px;
}
.control-btn {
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
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.form-label {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.required {
	color: #dc2626;
}
.field-control {
	min-height: 42px;
}
.swatch-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.color-swatch {
	width: 40px;
	height: 40px;
	border-radius: 10px;
	border: 2px solid transparent;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #ffffff;
	cursor: pointer;
}
.color-swatch.selected {
	border-color: var(--v2-ink, #0f172a);
	box-shadow: 0 0 0 2px #ffffff inset;
}
.swatch-check {
	font-size: 18px;
}
.hex-input {
	width: 112px;
	font-variant-numeric: tabular-nums;
}
.icon-grid {
	display: grid;
	grid-template-columns: repeat(7, minmax(0, 1fr));
	gap: 8px;
}
.icon-option {
	min-width: 40px;
	min-height: 40px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.icon-option.selected {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
@media (hover: hover) and (pointer: fine) {
	.item-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (max-width: 640px) {
	.taxonomy-tabs {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.tab-btn {
		justify-content: center;
		min-height: 40px;
	}
	.toolbar-controls {
		width: 100%;
		justify-content: space-between;
	}
}
@media (max-width: 767px) {
	.action-btn,
	.control-btn,
	.checkbox-control,
	.field-control,
	.color-swatch,
	.icon-option {
		min-height: 44px;
	}
	.control-btn,
	.color-swatch,
	.icon-option {
		min-width: 44px;
	}
	.icon-grid {
		grid-template-columns: repeat(5, minmax(0, 1fr));
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
