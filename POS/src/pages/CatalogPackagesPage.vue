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
			:inline="true"
			:message="notice.message"
			class="page-notice"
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

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>

				<DataTable v-else :rows="packages" :columns="columns" row-key="name">
					<template #cell-package="{ row }">
						<div class="pkg-cell">
							<img
								v-if="row.image"
								:src="row.image"
								:alt="row.package_name"
								class="pkg-thumb"
							/>
							<span v-else class="pkg-thumb-fallback" aria-hidden="true">
								<span class="ms">shopping_bag</span>
							</span>
							<div class="pkg-meta">
								<strong class="cell-primary">{{ row.package_name }}</strong>
								<small v-if="row.description" class="cell-muted pkg-desc">
									{{ row.description }}
								</small>
							</div>
						</div>
					</template>
					<template #cell-category="{ row }">
						{{ categoryLabel(row.category) }}
					</template>
					<template #cell-base_price="{ row }">
						<span class="tabular-nums cell-strong">{{ formatRupiah(row.base_price) }}</span>
					</template>
					<template #cell-items_count="{ row }">
						<span class="tabular-nums">
							{{ t("packages.countItems", { count: (row.items || []).length }) }}
						</span>
					</template>
					<template #cell-groups_count="{ row }">
						<span class="tabular-nums">
							{{ t("packages.countGroups", { count: (row.groups || []).length }) }}
						</span>
					</template>
					<template #cell-validity="{ row }">
						<span class="tabular-nums validity-text">{{ formatValidity(row) }}</span>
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
								:data-edit-package="row.name"
								:aria-label="`${t('common.edit')} ${row.package_name}`"
								@click="openEditDialog(row)"
							>
								<span class="ms" aria-hidden="true">edit</span>
							</button>
							<button
								type="button"
								class="btn btn-outline btn-icon row-action-btn danger-outline"
								:data-delete-package="row.name"
								:aria-label="`${t('common.delete')} ${row.package_name}`"
								@click="requestDelete(row)"
							>
								<span class="ms" aria-hidden="true">delete</span>
							</button>
						</div>
					</template>
					<template #empty>
						<EmptyState
							icon="shopping_bag"
							:title="t('packages.emptyTitle')"
							:message="t('packages.emptyBody')"
						/>
					</template>
				</DataTable>
			</div>
		</template>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="large"
			:title="form.name ? t('packages.edit') : t('packages.add')"
			:busy="saving"
			@close="closeDialog"
		>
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
						<select
							id="pkg-category"
							v-model="form.category"
							class="form-input form-select field-control"
							data-package-category
						>
							<option value="">{{ t("common.noneOption") }}</option>
							<option v-for="cat in categories" :key="cat.name" :value="cat.name">
								{{ formatOptionLabel(cat.category_name, cat.is_active) }}
							</option>
						</select>
					</div>

					<div class="form-field">
						<label for="pkg-price" class="form-label">
							{{ t("packages.basePriceLabel") }} <span class="required">*</span>
						</label>
						<IndonesianNumberInput
							id="pkg-price"
							v-model="form.base_price"
							data-package-price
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
								<select
									:id="`pkg-item-product-${item.uid}`"
									v-model="item.product"
									class="form-input form-select field-control"
									:data-item-product="index"
								>
									<option value="">{{ t("packages.selectProduct") }}</option>
									<option v-for="prod in products" :key="prod.name" :value="prod.name">
										{{ formatOptionLabel(prod.product_name, prod.is_active) }}
									</option>
								</select>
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
							<div class="form-field">
								<label :for="`pkg-group-sort-${group.uid}`" class="form-label">
									{{ t("common.sortOrder") }}
								</label>
								<input
									:id="`pkg-group-sort-${group.uid}`"
									v-model="group.sort_order"
									type="number"
									step="1"
									class="form-input field-control tabular-nums"
									:data-group-sort="index"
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
								<select
									:id="`pkg-option-product-${opt.uid}`"
									v-model="opt.product"
									class="form-input form-select field-control"
									:data-option-product="index"
								>
									<option value="">{{ t("packages.selectProduct") }}</option>
									<option v-for="prod in products" :key="prod.name" :value="prod.name">
										{{ formatOptionLabel(prod.product_name, prod.is_active) }}
									</option>
								</select>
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

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="saving"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					form="package-form"
					class="btn btn-primary action-btn"
					data-save-package
					:disabled="saving || imageUploading"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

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
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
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
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let rowUid = 0

const columns = computed(() => [
	{ key: "package", label: t("packages.colPackage") },
	{ key: "category", label: t("packages.colCategory") },
	{ key: "base_price", label: t("packages.colBasePrice"), class: "text-right", width: "130px" },
	{ key: "items_count", label: t("packages.colItems"), width: "110px" },
	{ key: "groups_count", label: t("packages.colGroups"), width: "110px" },
	{ key: "validity", label: t("packages.colValidity"), width: "180px" },
	{ key: "status", label: t("common.status"), width: "100px" },
	{ key: "actions", label: t("common.actions"), class: "text-right", width: "110px" },
])

const categoriesById = computed(() =>
	Object.fromEntries(categories.value.map((row) => [row.name, row])),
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
		min_select: 0,
		max_select: 1,
		sort_order: 0,
	})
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

function openCreateDialog() {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
	Object.assign(form, emptyForm())
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	imageUploading.value = false
	formError.value = ""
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
		groups: (row.groups || []).map((group) => ({
			uid: nextUid(),
			group_title: group.group_title || "",
			min_select: Number(group.min_select ?? 0),
			max_select: Number(group.max_select ?? 1),
			sort_order: Number(group.sort_order ?? 0),
		})),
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
	}
}

function buildValidatedPayload() {
	const packageName = String(form.package_name || "").trim()
	if (!packageName) {
		return { error: t("packages.nameRequired") }
	}
	const basePrice = parseNonNegative(form.base_price)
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
		const maxSelect = parseInteger(row.max_select, 1)
		const sortOrder = parseInteger(row.sort_order, 0)
		if (
			minSelect === null ||
			maxSelect === null ||
			sortOrder === null ||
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
			sort_order: sortOrder,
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
		clearNotice()
		loadAll()
	},
	{ immediate: true },
)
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
.package-toolbar {
	display: flex;
	align-items: center;
	justify-content: flex-end;
	gap: 10px;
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
.pkg-cell {
	display: flex;
	align-items: center;
	gap: 10px;
	min-width: 180px;
}
.pkg-thumb,
.pkg-thumb-fallback {
	width: 40px;
	height: 40px;
	flex: 0 0 40px;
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
.pkg-meta {
	display: flex;
	flex-direction: column;
	min-width: 0;
}
.pkg-desc {
	max-width: 240px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-strong {
	font-weight: 600;
}
.cell-muted {
	color: var(--v2-muted, #64748b);
	font-size: 12px;
}
.validity-text {
	font-size: 13px;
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
	min-width: 0;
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
.builder-section {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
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
	gap: 12px;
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
	color: var(--v2-muted, #64748b);
}
.builder-empty {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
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
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
}
.item-row {
	grid-template-columns: minmax(0, 2fr) minmax(110px, 1fr) auto;
}
.group-row {
	grid-template-columns: minmax(0, 2fr) repeat(3, minmax(90px, 1fr)) auto;
}
.option-row {
	grid-template-columns: minmax(0, 1.3fr) minmax(0, 1.5fr) minmax(120px, 1fr) auto;
}
.remove-btn {
	align-self: end;
}
@media (max-width: 767px) {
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
</style>
