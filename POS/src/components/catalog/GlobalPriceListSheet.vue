<template>
	<FormPageSheet
		data-global-price-list-sheet
		:title="isEditing ? t('priceLists.globalEditTitle') : t('priceLists.globalCreateTitle')"
		max-width="960px"
		:busy="saving || deleting"
		@close="handleClose"
	>
		<template #actions>
			<ActionMenu
				v-if="isEditing"
				:items="[{
					key: 'delete',
					label: t('common.delete'),
					icon: 'delete',
					tone: 'danger',
					attrs: { 'data-gpl-delete': '' },
					onClick: () => { confirmDeleteOpen = true },
				}]"
				:disabled="saving || deleting"
			/>
			<button
				type="submit"
				form="global-price-list-form"
				class="btn btn-primary action-btn"
				data-gpl-save
				:disabled="saving || deleting || loading"
			>
				<span class="ms" aria-hidden="true">save</span>
				<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
			</button>
		</template>

		<form
			id="global-price-list-form"
			ref="formRef"
			class="dialog-form"
			data-global-price-list-form
			novalidate
			@submit.prevent="submitForm"
		>
			<div v-if="formError" class="sticky-form-error">
				<NoticeBanner
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>
			</div>

			<NoticeBanner
				v-if="copyNotice"
				type="success"
				:inline="true"
				:message="copyNotice"
				@close="copyNotice = ''"
			/>

			<div class="meta-grid">
				<div class="form-field">
					<label for="gpl-name-input" class="form-label">
						{{ t("priceLists.globalNameLabel") }}
						<span class="required">*</span>
					</label>
					<input
						id="gpl-name-input"
						ref="nameInputRef"
						v-model="form.price_list_name"
						type="text"
						class="form-input field-control"
						data-gpl-name
						:placeholder="t('priceLists.globalNamePlaceholder')"
						required
					/>
				</div>

				<div class="form-field">
					<label for="gpl-priority-input" class="form-label">
						{{ t("priceLists.globalPriorityLabel") }}
					</label>
					<input
						id="gpl-priority-input"
						v-model.number="form.priority"
						type="number"
						min="0"
						step="1"
						class="form-input field-control tabular-nums"
						data-gpl-priority
					/>
					<span class="field-hint">{{ t("priceLists.globalPriorityHint") }}</span>
				</div>
			</div>

			<div class="meta-row">
				<div class="form-field notes-field">
					<label for="gpl-notes-input" class="form-label">
						{{ t("priceLists.notesLabel") }}
					</label>
					<input
						id="gpl-notes-input"
						v-model="form.notes"
						type="text"
						class="form-input field-control"
						data-gpl-notes
						:placeholder="t('priceLists.notesPlaceholder')"
					/>
				</div>

				<label class="checkbox-control active-check">
					<input
						v-model="form.is_active"
						type="checkbox"
						data-gpl-active
					/>
					<span>{{ t("common.active") }}</span>
				</label>
			</div>

			<div v-if="form.source_price_group" class="source-tag-row">
				<span class="source-tag-pill">
					<span class="ms" aria-hidden="true">local_offer</span>
					<span>{{ t("priceLists.globalSourceTag", { name: form.source_price_group }) }}</span>
				</span>
			</div>

			<section class="flat-section">
				<div class="section-head">
					<div>
						<h3 class="section-heading">{{ t("priceLists.globalScopeLabel") }}</h3>
						<p v-if="form.scope === 'selected'" class="section-hint">
							{{ t("priceLists.globalOutletsHint") }}
						</p>
					</div>
					<span v-if="form.scope === 'selected'" class="count-pill tabular-nums">
						{{ t("priceLists.globalScopeSelected", { count: form.outlets.length }) }}
					</span>
				</div>

				<div
					v-if="effectiveIsGlobalAdmin"
					class="scope-toggle"
					role="group"
					:aria-label="t('priceLists.globalScopeLabel')"
				>
					<button
						type="button"
						class="scope-btn"
						:class="{ active: form.scope === 'all' }"
						:aria-pressed="form.scope === 'all'"
						data-gpl-scope="all"
						:disabled="loading"
						@click="setScope('all')"
					>
						<span class="ms" aria-hidden="true">storefront</span>
						<span>{{ t("priceLists.globalScopeAllOption") }}</span>
					</button>
					<button
						type="button"
						class="scope-btn"
						:class="{ active: form.scope === 'selected' }"
						:aria-pressed="form.scope === 'selected'"
						data-gpl-scope="selected"
						:disabled="loading"
						@click="setScope('selected')"
					>
						<span class="ms" aria-hidden="true">check_circle</span>
						<span>{{ t("priceLists.globalScopeSelectedOption") }}</span>
					</button>
				</div>

				<div v-if="form.scope === 'selected'" class="outlet-picker">
					<div class="outlet-picker-toolbar">
						<div class="search-input-wrap outlet-search-wrap">
							<span class="ms search-icon" aria-hidden="true">search</span>
							<input
								v-model="outletSearch"
								type="search"
								class="form-input search-input field-control"
								data-gpl-outlet-search
								:placeholder="t('priceLists.globalOutletsLabel')"
							/>
						</div>
						<div class="outlet-quick-links">
							<button
								type="button"
								class="quick-link-btn"
								data-gpl-select-all-outlets
								:disabled="!filteredOutletOptions.length"
								@click="selectAllVisibleOutlets"
							>
								{{ t("priceLists.globalSelectAllOutlets") }}
							</button>
							<button
								type="button"
								class="quick-link-btn"
								data-gpl-clear-outlets
								:disabled="!form.outlets.length"
								@click="clearSelectedOutlets"
							>
								{{ t("priceLists.globalClearOutlets") }}
							</button>
						</div>
					</div>

					<div v-if="!filteredOutletOptions.length" class="editor-empty">
						{{ t("common.noResults") }}
					</div>
					<div v-else class="outlet-list">
						<label
							v-for="outlet in filteredOutletOptions"
							:key="outlet.name"
							class="outlet-option"
						>
							<input
								v-model="form.outlets"
								type="checkbox"
								:value="outlet.name"
								:data-gpl-outlet="outlet.name"
							/>
							<span class="outlet-option-text">
								<span class="outlet-option-name">{{ outlet.outlet_name || outlet.name }}</span>
								<span
									v-if="outlet.outlet_code && outlet.outlet_code !== outlet.outlet_name"
									class="outlet-option-code"
								>
									{{ outlet.outlet_code }}
								</span>
							</span>
						</label>
					</div>
				</div>
			</section>

			<section v-if="availablePriceGroups.length" class="flat-section price-group-bar">
				<div class="price-group-copy">
					<span class="price-group-title">
						<span class="ms" aria-hidden="true">content_copy</span>
						<span>{{ t("priceLists.globalCopyPriceGroupBtn") }}</span>
					</span>
					<span class="section-hint">{{ t("priceLists.globalCopyPriceGroupLabel") }}</span>
				</div>
				<div class="price-group-controls">
					<select
						v-model="selectedPriceGroup"
						class="form-input form-select field-control price-group-select"
						data-gpl-price-group-select
						:disabled="applyingPriceGroup || loading"
					>
						<option value="">{{ t("priceLists.globalCopyPriceGroupPlaceholder") }}</option>
						<option
							v-for="pg in availablePriceGroups"
							:key="pg.name"
							:value="pg.name"
						>
							{{ formatPriceGroupOption(pg) }}
						</option>
					</select>
					<button
						type="button"
						class="btn btn-secondary action-btn apply-pg-btn"
						data-gpl-apply-price-group
						:disabled="!selectedPriceGroup || applyingPriceGroup || loading"
						@click="applyPriceGroup"
					>
						<span class="ms" aria-hidden="true">download</span>
						<span>{{
							applyingPriceGroup
								? t("common.loading")
								: t("priceLists.globalCopyPriceGroupApply")
						}}</span>
					</button>
				</div>
			</section>

			<section class="editor-section">
				<div class="editor-head">
					<div>
						<h3 class="editor-heading">{{ t("priceLists.globalItemsTitle") }}</h3>
						<p class="editor-hint">{{ t("priceLists.globalItemsHint") }}</p>
					</div>
					<span class="override-counter tabular-nums">
						{{
							t("priceLists.overrideSummary", {
								custom: pricedCount,
								total: mergedEntries.length,
							})
						}}
					</span>
				</div>

				<div class="editor-toolbar">
					<div class="type-pills" role="group">
						<button
							type="button"
							class="type-pill"
							:class="{ active: itemTypeFilter === 'ALL' }"
							@click="itemTypeFilter = 'ALL'"
						>
							{{ t("priceLists.filterAll") }}
						</button>
						<button
							type="button"
							class="type-pill"
							:class="{ active: itemTypeFilter === 'Product' }"
							@click="itemTypeFilter = 'Product'"
						>
							{{ t("priceLists.typeProduct") }}
						</button>
						<button
							type="button"
							class="type-pill"
							:class="{ active: itemTypeFilter === 'Package' }"
							@click="itemTypeFilter = 'Package'"
						>
							{{ t("priceLists.typePackage") }}
						</button>
					</div>

					<div class="editor-filter-right">
						<label class="checkbox-control priced-only-check">
							<input
								v-model="pricedOnly"
								type="checkbox"
								data-gpl-priced-only
							/>
							<span class="tabular-nums">
								{{ t("priceLists.globalPricedOnly", { count: pricedCount }) }}
							</span>
						</label>
						<div class="search-input-wrap editor-search-wrap">
							<span class="ms search-icon" aria-hidden="true">search</span>
							<input
								v-model="itemSearch"
								type="search"
								class="form-input search-input editor-search"
								data-gpl-item-search
								:placeholder="t('priceLists.globalItemsSearchPlaceholder')"
							/>
						</div>
					</div>
				</div>

				<div v-if="loading || catalogLoading" class="editor-empty">
					{{ t("common.loading") }}
				</div>
				<div v-else-if="!mergedEntries.length" class="editor-empty">
					{{ t("priceLists.noCatalogItems") }}
				</div>
				<div v-else-if="!filteredEntries.length" class="editor-empty">
					{{ t("priceLists.noMatchingItems") }}
				</div>
				<div v-else class="editor-list">
					<div
						v-for="entry in filteredEntries"
						:key="entry.key"
						class="editor-row"
						:data-gpl-item-row="entry.key"
					>
						<div class="item-cell">
							<div class="item-title-line">
								<span class="item-name">{{ entry.item_name }}</span>
								<span
									class="item-type-pill"
									:class="entry.item_type === 'Package' ? 'is-pkg' : 'is-prod'"
								>
									{{
										entry.item_type === "Package"
											? t("priceLists.typePackage")
											: t("priceLists.typeProduct")
									}}
								</span>
							</div>
							<div class="item-meta-line">
								<span v-if="entry.match_code" class="item-code">{{ entry.match_code }}</span>
								<span v-if="entry.uom" class="item-uom">{{ entry.uom }}</span>
								<span v-if="entry.outlet_count > 0" class="item-coverage tabular-nums">
									{{ t("priceLists.globalOutletCoverage", { count: entry.outlet_count }) }}
								</span>
								<span v-else-if="entry.fromPriceGroup" class="item-group-tag">
									{{ t("priceLists.globalFromGroupOnly") }}
								</span>
							</div>
						</div>

						<div class="editor-price-controls">
							<label class="price-input-group">
								<span class="sr-only-mobile">{{ t("priceLists.colCustomPrice") }}</span>
								<IndonesianNumberInput
									v-model="priceOverrides[entry.key]"
									class="field-control price-input"
									:placeholder="t('priceLists.pricePlaceholder')"
									:data-gpl-item-price="entry.key"
								/>
								<button
									v-if="hasOverride(entry.key)"
									type="button"
									class="clear-price-btn"
									:data-gpl-clear-price="entry.key"
									:aria-label="t('priceLists.clearRowAria', { name: entry.item_name })"
									@click="clearOverride(entry.key)"
								>
									<span class="ms" aria-hidden="true">close</span>
								</button>
							</label>
						</div>
					</div>
				</div>
			</section>
		</form>

		<ConfirmDialog
			v-if="confirmDeleteOpen"
			data-confirm-delete-gpl
			:title="t('priceLists.globalDeleteTitle')"
			:message="t('priceLists.globalDeleteMessage', { name: form.price_list_name })"
			:confirm-label="t('common.delete')"
			tone="danger"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="confirmDeleteOpen = false"
		/>
	</FormPageSheet>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { callGetMethod, callMethod } from "@/api/client"
import ActionMenu from "@/components/ui/ActionMenu.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { t } from "@/utils/i18n"

const props = defineProps({
	editName: { type: String, default: "" },
	isGlobalAdmin: { type: Boolean, default: false },
	allowedOutlets: { type: Array, default: () => [] },
	priceGroups: { type: Array, default: () => [] },
})

const emit = defineEmits(["close", "saved", "deleted"])

const isEditing = computed(() => Boolean(props.editName))
const effectiveIsGlobalAdmin = computed(() => Boolean(props.isGlobalAdmin))

const formRef = ref(null)
const nameInputRef = ref(null)
const loading = ref(false)
const catalogLoading = ref(false)
const applyingPriceGroup = ref(false)
const saving = ref(false)
const deleting = ref(false)
const confirmDeleteOpen = ref(false)
const formError = ref("")
const copyNotice = ref("")

const outletSearch = ref("")
const selectedPriceGroup = ref("")
const itemTypeFilter = ref("ALL")
const itemSearch = ref("")
const pricedOnly = ref(false)

const catalogProducts = ref([])
const catalogPackages = ref([])
const localAllowedOutlets = ref([])
const localPriceGroups = ref([])
const extraItems = reactive({})
const priceOverrides = reactive({})

const form = reactive({
	name: "",
	price_list_name: "",
	scope: props.isGlobalAdmin ? "all" : "selected",
	priority: 10,
	source_price_group: "",
	notes: "",
	is_active: true,
	outlets: [],
})

let isMounted = true
let initialized = false
let initSeq = 0
let catalogSeq = 0

onBeforeUnmount(() => {
	isMounted = false
})

const outletOptions = computed(() =>
	localAllowedOutlets.value.length ? localAllowedOutlets.value : props.allowedOutlets,
)

const availablePriceGroups = computed(() =>
	localPriceGroups.value.length ? localPriceGroups.value : props.priceGroups,
)

const filteredOutletOptions = computed(() => {
	const keyword = outletSearch.value.trim().toLowerCase()
	if (!keyword) {
		return outletOptions.value
	}
	return outletOptions.value.filter((outlet) =>
		[outlet.outlet_name, outlet.outlet_code, outlet.name]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword)),
	)
})

function buildItemKey(itemType, matchCode, itemName) {
	const cleanName = String(itemName || "").trim()
	if (itemType === "Package") {
		return `pkg:${cleanName.toLowerCase()}`
	}
	const cleanCode = String(matchCode || "").trim()
	if (cleanCode) {
		return `code:${cleanCode.toLowerCase()}`
	}
	return `name:${cleanName.toLowerCase()}`
}

function findMatchingCatalogKey(itemType, matchCode, itemName) {
	const cleanCode = String(matchCode || "").trim().toLowerCase()
	const cleanName = String(itemName || "").trim().toLowerCase()
	if (itemType === "Package") {
		const pkgKey = `pkg:${cleanName}`
		const found = catalogPackages.value.find(
			(pkg) => pkg.key === pkgKey || String(pkg.item_name || "").trim().toLowerCase() === cleanName,
		)
		return found ? found.key : pkgKey
	}
	if (cleanCode) {
		const byCode = catalogProducts.value.find((prod) => {
			const hq = String(prod.hq_item_code || "").trim().toLowerCase()
			const sku = String(prod.sku || "").trim().toLowerCase()
			const mc = String(prod.match_code || "").trim().toLowerCase()
			return hq === cleanCode || sku === cleanCode || mc === cleanCode
		})
		if (byCode) {
			return byCode.key
		}
	}
	if (cleanName) {
		const byName = catalogProducts.value.find(
			(prod) => String(prod.item_name || "").trim().toLowerCase() === cleanName,
		)
		if (byName && (!cleanCode || !byName.hq_item_code)) {
			return byName.key
		}
	}
	return buildItemKey("Product", matchCode, itemName)
}

const mergedEntries = computed(() => {
	const map = new Map()
	for (const prod of catalogProducts.value) {
		const key = prod.key || buildItemKey("Product", prod.match_code, prod.item_name)
		map.set(key, {
			key,
			item_type: "Product",
			match_code: prod.match_code || prod.hq_item_code || prod.sku || "",
			hq_item_code: prod.hq_item_code || "",
			sku: prod.sku || "",
			item_name: prod.item_name || prod.match_code || "",
			uom: prod.uom || "",
			outlet_count: Number(prod.outlet_count || 0),
			fromPriceGroup: false,
		})
	}
	for (const pkg of catalogPackages.value) {
		const key = pkg.key || buildItemKey("Package", "", pkg.item_name)
		map.set(key, {
			key,
			item_type: "Package",
			match_code: "",
			hq_item_code: "",
			sku: "",
			item_name: pkg.item_name || "",
			uom: pkg.uom || "Paket",
			outlet_count: Number(pkg.outlet_count || 0),
			fromPriceGroup: false,
		})
	}
	for (const extra of Object.values(extraItems)) {
		if (!extra?.key) continue
		const existing = map.get(extra.key)
		if (existing) {
			if (!existing.match_code && extra.match_code) {
				existing.match_code = extra.match_code
			}
			if (!existing.uom && extra.uom) {
				existing.uom = extra.uom
			}
		} else {
			map.set(extra.key, {
				key: extra.key,
				item_type: extra.item_type || "Product",
				match_code: extra.match_code || "",
				hq_item_code: extra.match_code || "",
				sku: "",
				item_name: extra.item_name || extra.match_code || "",
				uom: extra.uom || "",
				outlet_count: 0,
				fromPriceGroup: Boolean(extra.fromPriceGroup),
			})
		}
	}
	return Array.from(map.values()).sort((a, b) =>
		String(a.item_name || "").localeCompare(String(b.item_name || ""), "id", {
			sensitivity: "base",
		}),
	)
})

const pricedCount = computed(
	() => mergedEntries.value.filter((entry) => hasOverride(entry.key)).length,
)

const filteredEntries = computed(() => {
	const keyword = itemSearch.value.trim().toLowerCase()
	return mergedEntries.value.filter((entry) => {
		if (itemTypeFilter.value !== "ALL" && entry.item_type !== itemTypeFilter.value) {
			return false
		}
		if (pricedOnly.value && !hasOverride(entry.key)) {
			return false
		}
		if (!keyword) {
			return true
		}
		return [entry.item_name, entry.match_code, entry.hq_item_code, entry.sku, entry.uom]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword))
	})
})

function hasOverride(key) {
	const val = priceOverrides[key]
	return val !== "" && val !== null && val !== undefined
}

function clearOverride(key) {
	priceOverrides[key] = ""
}

function clearReactiveMap(target) {
	for (const key of Object.keys(target)) {
		delete target[key]
	}
}

function formatPriceGroupOption(pg) {
	const label = pg.price_group_name || pg.name
	const count = Number(pg.item_count)
	return Number.isFinite(count) && count > 0 ? `${label} (${count})` : label
}

function showFormError(message, focusName = false) {
	formError.value = message
	const sheetBody = formRef.value?.closest(".fps-body")
	if (sheetBody) {
		sheetBody.scrollTop = 0
	}
	if (focusName) {
		nameInputRef.value?.focus()
	}
}

function handleClose() {
	if (saving.value || deleting.value) return
	emit("close")
}

async function fetchMergedCatalog({ applyAll, outlets }) {
	const seq = ++catalogSeq
	const params = {
		apply_to_all_outlets: applyAll ? 1 : 0,
	}
	if (!applyAll && Array.isArray(outlets) && outlets.length > 0) {
		params.outlets = JSON.stringify(outlets)
	}
	const res = await callGetMethod("ropi_pos_2.api.catalog.list_global_price_list_catalog", params)
	if (!isMounted || seq !== catalogSeq) return false
	catalogProducts.value = Array.isArray(res?.products) ? res.products : []
	catalogPackages.value = Array.isArray(res?.packages) ? res.packages : []
	if (Array.isArray(res?.allowed_outlets)) {
		localAllowedOutlets.value = res.allowed_outlets
	}
	if (Array.isArray(res?.price_groups)) {
		localPriceGroups.value = res.price_groups
	}
	return true
}

async function refreshCatalogForTarget() {
	if (!initialized) return
	catalogLoading.value = true
	try {
		await fetchMergedCatalog({
			applyAll: effectiveIsGlobalAdmin.value && form.scope === "all",
			outlets: form.outlets,
		})
	} catch (error) {
		if (!isMounted) return
		showFormError(error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted) {
			catalogLoading.value = false
		}
	}
}

function setScope(nextScope) {
	if (nextScope === "all" && !effectiveIsGlobalAdmin.value) return
	if (form.scope === nextScope) return
	form.scope = nextScope
	refreshCatalogForTarget()
}

function selectAllVisibleOutlets() {
	const merged = new Set(form.outlets)
	for (const outlet of filteredOutletOptions.value) {
		if (outlet?.name) {
			merged.add(outlet.name)
		}
	}
	form.outlets = Array.from(merged)
}

function clearSelectedOutlets() {
	form.outlets = []
}

function hydrateExistingItems(items, hasSourceGroup) {
	for (const row of items || []) {
		const itemType = row.item_type === "Package" ? "Package" : "Product"
		const matchCode = itemType === "Product" ? String(row.match_code || "").trim() : ""
		const itemName = String(row.item_name || matchCode || "").trim()
		if (!itemName) continue
		const key = findMatchingCatalogKey(itemType, matchCode, itemName)
		extraItems[key] = {
			key,
			item_type: itemType,
			match_code: matchCode,
			item_name: itemName,
			uom: String(row.uom || "").trim(),
			fromPriceGroup: Boolean(hasSourceGroup),
		}
		priceOverrides[key] = Number(row.price ?? 0)
	}
}

async function loadSheetData() {
	const seq = ++initSeq
	initialized = false
	formError.value = ""
	copyNotice.value = ""
	outletSearch.value = ""
	selectedPriceGroup.value = ""
	itemTypeFilter.value = "ALL"
	itemSearch.value = ""
	pricedOnly.value = false
	clearReactiveMap(extraItems)
	clearReactiveMap(priceOverrides)

	loading.value = true
	try {
		if (isEditing.value) {
			const detail = await callGetMethod("ropi_pos_2.api.catalog.get_global_price_list", {
				name: props.editName,
			})
			if (!isMounted || seq !== initSeq) return
			const applyAll = Boolean(Number(detail?.apply_to_all_outlets ?? 0)) && effectiveIsGlobalAdmin.value
			Object.assign(form, {
				name: detail?.name || props.editName,
				price_list_name: detail?.price_list_name || "",
				scope: applyAll ? "all" : "selected",
				priority: detail?.priority ?? 10,
				source_price_group: detail?.source_price_group || "",
				notes: detail?.notes || "",
				is_active: Boolean(Number(detail?.is_active ?? 1)),
				outlets: Array.isArray(detail?.outlets) ? [...detail.outlets] : [],
			})
			await fetchMergedCatalog({ applyAll, outlets: form.outlets })
			if (!isMounted || seq !== initSeq) return
			hydrateExistingItems(detail?.items, Boolean(form.source_price_group))
		} else {
			const defaultAll = effectiveIsGlobalAdmin.value
			Object.assign(form, {
				name: "",
				price_list_name: "",
				scope: defaultAll ? "all" : "selected",
				priority: 10,
				source_price_group: "",
				notes: "",
				is_active: true,
				outlets: [],
			})
			await fetchMergedCatalog({ applyAll: defaultAll, outlets: [] })
			if (!isMounted || seq !== initSeq) return
		}
		initialized = true
	} catch (error) {
		if (!isMounted || seq !== initSeq) return
		showFormError(error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted && seq === initSeq) {
			loading.value = false
		}
	}
}

async function applyPriceGroup() {
	const groupName = selectedPriceGroup.value
	if (!groupName || applyingPriceGroup.value) return
	applyingPriceGroup.value = true
	formError.value = ""
	copyNotice.value = ""
	try {
		const res = await callGetMethod("ropi_pos_2.api.catalog.get_price_group_items", {
			price_group: groupName,
		})
		if (!isMounted) return
		const resolvedGroupName = res?.price_group_name || res?.name || groupName
		form.source_price_group = res?.name || groupName
		if (!form.price_list_name.trim()) {
			form.price_list_name = resolvedGroupName
		}
		const groupItems = Array.isArray(res?.items) ? res.items : []
		for (const item of groupItems) {
			const code = String(item.item_code || "").trim()
			const name = String(item.item_name || code || "").trim()
			if (!name) continue
			const key = findMatchingCatalogKey("Product", code, name)
			extraItems[key] = {
				key,
				item_type: "Product",
				match_code: code,
				item_name: name,
				uom: String(item.uom || "").trim(),
				fromPriceGroup: true,
			}
			priceOverrides[key] = Number(item.rate ?? 0)
		}
		copyNotice.value = t("priceLists.globalCopyPriceGroupLoaded", {
			count: groupItems.length,
			name: resolvedGroupName,
		})
	} catch (error) {
		if (!isMounted) return
		showFormError(error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted) {
			applyingPriceGroup.value = false
		}
	}
}

async function submitForm() {
	const cleanName = form.price_list_name.trim()
	if (!cleanName) {
		showFormError(t("priceLists.nameRequired"), true)
		return
	}

	const applyAll = effectiveIsGlobalAdmin.value && form.scope === "all"
	const uniqueOutlets = [...new Set(form.outlets.filter(Boolean))]
	if (!applyAll && !uniqueOutlets.length) {
		showFormError(t("priceLists.globalOutletsEmpty"))
		return
	}

	const rawPriority = form.priority
	const parsedPriority =
		rawPriority === "" || rawPriority === null || rawPriority === undefined
			? 10
			: Math.floor(Number(rawPriority))
	const priority = Number.isFinite(parsedPriority) ? Math.max(0, parsedPriority) : 10

	const items = []
	for (const entry of mergedEntries.value) {
		if (!hasOverride(entry.key)) {
			continue
		}
		const price = Number(priceOverrides[entry.key])
		if (!Number.isFinite(price) || price < 0) {
			showFormError(t("priceLists.negativePriceError", { name: entry.item_name }))
			return
		}
		items.push({
			item_type: entry.item_type,
			match_code: entry.item_type === "Product" ? entry.match_code || "" : "",
			item_name: entry.item_name,
			uom: entry.uom || "",
			price,
		})
	}

	saving.value = true
	formError.value = ""
	try {
		const payload = {
			price_list_name: cleanName,
			apply_to_all_outlets: applyAll ? 1 : 0,
			priority,
			source_price_group: form.source_price_group.trim(),
			notes: form.notes.trim(),
			is_active: form.is_active ? 1 : 0,
			outlets: applyAll ? [] : uniqueOutlets,
			items,
		}
		if (form.name) {
			payload.name = form.name
		}
		const saved = await callMethod("ropi_pos_2.api.catalog.save_global_price_list", {
			data: payload,
		})
		if (!isMounted) return
		emit("saved", saved)
	} catch (error) {
		if (!isMounted) return
		showFormError(error?.message || t("common.saveFailed"))
	} finally {
		if (isMounted) {
			saving.value = false
		}
	}
}

async function confirmDelete() {
	if (!form.name || deleting.value) return
	deleting.value = true
	formError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.delete_global_price_list", {
			name: form.name,
		})
		if (!isMounted) return
		confirmDeleteOpen.value = false
		emit("deleted", res)
	} catch (error) {
		if (!isMounted) return
		confirmDeleteOpen.value = false
		showFormError(error?.message || t("common.deleteFailed"))
	} finally {
		if (isMounted) {
			deleting.value = false
		}
	}
}

watch(
	() => form.outlets.join("|"),
	() => {
		if (initialized && form.scope === "selected") {
			refreshCatalogForTarget()
		}
	},
)

onMounted(() => {
	loadSheetData()
})
</script>

<style scoped>
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.sticky-form-error {
	position: sticky;
	top: 0;
	z-index: 3;
}
.action-btn {
	min-height: 40px;
}
.meta-grid {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
	gap: 12px;
}
.meta-row {
	display: flex;
	align-items: flex-end;
	gap: 14px;
	flex-wrap: wrap;
}
.notes-field {
	flex: 1 1 220px;
	min-width: 0;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.form-label {
	font-size: 13px;
	font-weight: 600;
	color: #0f172a;
}
.field-hint {
	font-size: 12px;
	color: #475569;
	line-height: 1.4;
}
.field-control {
	min-height: 42px;
}
.required {
	color: #dc2626;
}
.active-check {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	padding: 0 4px;
	font-size: 13.5px;
	font-weight: 500;
	color: #0f172a;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.active-check input[type="checkbox"],
.priced-only-check input[type="checkbox"],
.outlet-option input[type="checkbox"] {
	width: 18px;
	height: 18px;
	margin: 0;
	flex-shrink: 0;
	accent-color: var(--primary, #0070cc);
	cursor: pointer;
}
.source-tag-row {
	display: flex;
	align-items: center;
	flex-wrap: wrap;
}
.source-tag-pill {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px 10px;
	border-radius: 999px;
	background: #eff6ff;
	color: #1d4ed8;
	font-size: 12px;
	font-weight: 600;
}
.source-tag-pill .ms {
	font-size: 15px;
}
.flat-section {
	border-top: 1px solid #e2e8f0;
	padding-top: 14px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.section-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.section-heading {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: #0f172a;
}
.section-hint {
	margin: 2px 0 0;
	font-size: 12px;
	color: #475569;
}
.count-pill {
	font-size: 12px;
	font-weight: 600;
	color: #334155;
	background: #f1f5f9;
	border: 1px solid #e2e8f0;
	border-radius: 999px;
	padding: 3px 10px;
	white-space: nowrap;
}
.scope-toggle {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	align-self: flex-start;
	max-width: 100%;
}
.scope-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.scope-btn .ms {
	font-size: 17px;
}
.scope-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.outlet-picker {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.outlet-picker-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.search-input-wrap {
	position: relative;
	display: flex;
	align-items: center;
	min-width: 0;
}
.outlet-search-wrap {
	flex: 1 1 220px;
}
.search-icon {
	position: absolute;
	left: 12px;
	font-size: 18px;
	color: #64748b;
	pointer-events: none;
}
.search-input {
	width: 100%;
	padding-left: 38px;
	background: #ffffff;
}
.outlet-quick-links {
	display: inline-flex;
	align-items: center;
	gap: 12px;
	flex-wrap: wrap;
}
.quick-link-btn {
	border: 0;
	background: transparent;
	color: var(--primary, #0070cc);
	font-size: 12.5px;
	font-weight: 600;
	padding: 6px 2px;
	cursor: pointer;
	touch-action: manipulation;
}
.quick-link-btn:disabled {
	color: #94a3b8;
	cursor: not-allowed;
}
.outlet-list {
	max-height: 200px;
	overflow-y: auto;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	background: #ffffff;
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(220px, 1fr));
}
.outlet-option {
	display: flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	padding: 8px 12px;
	border-bottom: 1px solid #f1f5f9;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	min-width: 0;
}
.outlet-option-text {
	display: flex;
	flex-direction: column;
	min-width: 0;
}
.outlet-option-name {
	font-size: 13px;
	font-weight: 600;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.outlet-option-code {
	font-size: 11.5px;
	color: #64748b;
}
.price-group-bar {
	gap: 10px;
}
.price-group-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.price-group-title {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13.5px;
	font-weight: 700;
	color: #0f172a;
}
.price-group-title .ms {
	font-size: 18px;
	color: var(--primary, #0070cc);
}
.price-group-controls {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.price-group-select {
	flex: 1 1 240px;
	min-width: 0;
}
.apply-pg-btn {
	flex-shrink: 0;
}
.editor-section {
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	padding: 14px;
	display: flex;
	flex-direction: column;
	gap: 12px;
	background: #f8fafc;
}
.editor-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.editor-heading {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: #0f172a;
}
.editor-hint {
	margin: 2px 0 0;
	font-size: 12px;
	color: #475569;
}
.override-counter {
	font-size: 12px;
	font-weight: 600;
	color: #334155;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 999px;
	padding: 4px 10px;
}
.editor-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.editor-filter-right {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
	flex: 1 1 280px;
	justify-content: flex-end;
}
.priced-only-check {
	display: inline-flex;
	align-items: center;
	gap: 7px;
	font-size: 12.5px;
	font-weight: 500;
	color: #334155;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	white-space: nowrap;
}
.type-pills {
	display: inline-flex;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
}
.type-pill {
	border: 0;
	background: transparent;
	color: #475569;
	border-radius: 7px;
	min-height: 34px;
	padding: 0 12px;
	font-size: 12.5px;
	font-weight: 500;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
}
.type-pill.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.editor-search-wrap {
	width: 240px;
	max-width: 100%;
}
.editor-search {
	min-height: 40px;
}
.editor-empty {
	padding: 24px 12px;
	text-align: center;
	font-size: 13px;
	color: #475569;
	background: #ffffff;
	border-radius: 10px;
	border: 1px dashed #cbd5e1;
}
.editor-list {
	display: flex;
	flex-direction: column;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	overflow: hidden;
}
.editor-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 14px;
	border-bottom: 1px solid #f1f5f9;
}
.editor-row:last-child {
	border-bottom: 0;
}
.item-cell {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
	flex: 1;
}
.item-title-line {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.item-name {
	font-size: 13.5px;
	font-weight: 600;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.item-type-pill {
	font-size: 11px;
	font-weight: 700;
	padding: 1px 7px;
	border-radius: 999px;
	flex-shrink: 0;
}
.item-type-pill.is-prod {
	background: #eff6ff;
	color: #1d4ed8;
}
.item-type-pill.is-pkg {
	background: #fef3c7;
	color: #b45309;
}
.item-meta-line {
	display: flex;
	align-items: center;
	gap: 6px 10px;
	flex-wrap: wrap;
	font-size: 12px;
	color: #64748b;
}
.item-code {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-size: 11.5px;
	color: #475569;
}
.item-uom {
	color: #64748b;
}
.item-coverage {
	color: #475569;
}
.item-group-tag {
	font-size: 11px;
	font-weight: 600;
	padding: 1px 7px;
	border-radius: 999px;
	background: #f0f9ff;
	color: #0369a1;
	border: 1px solid #bae6fd;
}
.editor-price-controls {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-shrink: 0;
}
.sr-only-mobile {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
	white-space: nowrap;
}
.price-input-group {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.price-input {
	width: 150px;
	min-height: 40px;
	text-align: right;
}
.clear-price-btn {
	width: 44px;
	height: 44px;
	min-width: 44px;
	min-height: 44px;
	border: 0;
	background: transparent;
	color: #475569;
	cursor: pointer;
	padding: 0;
	border-radius: 8px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
	touch-action: manipulation;
}
.clear-price-btn .ms {
	font-size: 18px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (hover: hover) and (pointer: fine) {
	.clear-price-btn:hover {
		background: #f1f5f9;
		color: #0f172a;
	}
	.outlet-option:hover {
		background: #f8fafc;
	}
}
@media (max-width: 640px) {
	.action-btn,
	.field-control,
	.editor-search,
	.active-check,
	.priced-only-check,
	.outlet-option {
		min-height: 44px;
	}
	.scope-toggle {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.scope-btn {
		min-height: 44px;
		padding: 0 8px;
		font-size: 12.5px;
	}
	.outlet-list {
		grid-template-columns: minmax(0, 1fr);
	}
	.price-group-controls {
		flex-direction: column;
		align-items: stretch;
	}
	.price-group-select {
		flex: 0 0 auto;
		width: 100%;
	}
	.apply-pg-btn {
		width: 100%;
	}
	.type-pills {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
	}
	.type-pill {
		min-height: 40px;
		padding: 0 6px;
		text-align: center;
	}
	.editor-filter-right {
		width: 100%;
		flex-direction: column;
		align-items: stretch;
	}
	.editor-search-wrap {
		width: 100%;
	}
	.editor-row {
		flex-direction: column;
		align-items: stretch;
		gap: 8px;
		padding: 12px;
	}
	.editor-price-controls {
		width: 100%;
		min-width: 0;
	}
	.price-input-group {
		flex: 1 1 100%;
		width: 100%;
		min-width: 0;
		max-width: 100%;
	}
	.price-input {
		flex: 1 1 0;
		min-width: 0;
		width: 0;
		max-width: 100%;
		min-height: 44px;
	}
}
@media (pointer: coarse) {
	.field-control,
	.editor-search,
	.price-input {
		font-size: 16px;
	}
}
</style>
