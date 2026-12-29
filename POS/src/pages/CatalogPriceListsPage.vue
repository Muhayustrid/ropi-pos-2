<template>
	<section class="catalog-page">
		<PageHeader title="priceLists.title">
			<template #actions>
				<button
					v-if="activeTab === 'global' && canManageGlobalPriceLists"
					type="button"
					class="btn btn-primary action-btn"
					data-add-global-price-list
					@click="openGlobalCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("priceLists.globalAdd") }}</span>
				</button>
				<button
					v-else
					type="button"
					class="btn btn-primary action-btn"
					data-add-price-list
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("priceLists.add") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div
			v-if="canManageGlobalPriceLists"
			class="pl-tabs"
			role="tablist"
			:aria-label="t('priceLists.tabsLabel')"
		>
			<button
				type="button"
				role="tab"
				class="pl-tab-btn"
				:class="{ active: activeTab === 'outlet' }"
				:aria-selected="String(activeTab === 'outlet')"
				data-price-list-tab="outlet"
				@click="selectTab('outlet')"
			>
				<span class="ms" aria-hidden="true">sell</span>
				<span>{{ t("priceLists.tabOutlet") }}</span>
			</button>
			<button
				type="button"
				role="tab"
				class="pl-tab-btn"
				:class="{ active: activeTab === 'global' }"
				:aria-selected="String(activeTab === 'global')"
				data-price-list-tab="global"
				@click="selectTab('global')"
			>
				<span class="ms" aria-hidden="true">local_offer</span>
				<span>{{ t("priceLists.tabGlobal") }}</span>
			</button>
		</div>

		<GlobalPriceListsPanel
			v-if="activeTab === 'global' && canManageGlobalPriceLists"
			ref="globalPanelRef"
			@notice="setNotice($event.type, $event.message)"
			@changed="loadPriceLists"
		/>

		<div v-else-if="!activeOutlet" class="panel-card">
			<EmptyState icon="storefront" :message="t('common.noOutlet')" />
		</div>

		<template v-else>
			<div class="active-banner panel-card" data-active-price-list-banner>
				<div class="active-banner-info">
					<span class="active-banner-kicker">{{ t("priceLists.activeBannerLabel") }}</span>
					<div class="active-banner-title-row">
						<strong class="active-banner-title">
							{{
								activePriceList
									? activePriceList.price_list_name
									: t("priceLists.noActiveTitle")
							}}
						</strong>
						<StatusBadge
							:tone="activePriceList ? 'success' : 'gray'"
							:label="
								activePriceList
									? t('priceLists.activePill')
									: t('priceLists.noActiveBadge')
							"
						/>
					</div>
					<p class="active-banner-desc">
						{{
							activePriceList
								? t("priceLists.customPriceDesc")
								: t("priceLists.noActiveDesc")
						}}
					</p>
				</div>
				<div v-if="activePriceList" class="active-banner-actions">
					<button
						type="button"
						class="btn btn-secondary action-btn"
						data-deactivate-price-list
						:disabled="switchingName !== ''"
						@click="activatePriceList('')"
					>
						{{ t("priceLists.deactivateNow") }}
					</button>
				</div>
			</div>

			<section
				v-if="applicableGlobalPriceLists.length"
				class="panel-card global-applied-section"
				data-applicable-global-price-lists
			>
				<div class="global-applied-head">
					<span class="ms global-applied-icon" aria-hidden="true">local_offer</span>
					<div class="global-applied-copy">
						<strong class="global-applied-title">
							{{ t("priceLists.globalAppliedTitle") }}
						</strong>
						<p class="global-applied-desc">
							{{ t("priceLists.globalAppliedDesc") }}
						</p>
					</div>
				</div>
				<div class="global-applied-list">
					<div
						v-for="gpl in applicableGlobalPriceLists"
						:key="gpl.name"
						class="global-applied-row"
						:data-applicable-global-row="gpl.name"
					>
						<div class="global-applied-row-head">
							<strong class="global-applied-name">{{ gpl.price_list_name }}</strong>
							<StatusBadge
								:tone="gpl.apply_to_all_outlets ? 'primary' : 'info'"
								:label="
									gpl.apply_to_all_outlets
										? t('priceLists.globalScopeAll')
										: t('priceLists.globalScopeSelectedOption')
								"
							/>
						</div>
						<div class="global-applied-row-meta">
							<span class="muted-text tabular-nums">
								{{ t("priceLists.globalPriorityShort", { priority: Number(gpl.priority ?? 0) }) }}
							</span>
							<span class="muted-text tabular-nums">
								{{
									t("priceLists.globalMatchedCount", {
										matched: Number(gpl.matched_item_count || 0),
										total: Number(gpl.item_count || 0),
									})
								}}
							</span>
							<span v-if="gpl.source_price_group" class="muted-text">
								{{ t("priceLists.globalSourceTag", { name: gpl.source_price_group }) }}
							</span>
						</div>
					</div>
				</div>
			</section>

			<div class="search-toolbar">
				<div class="search-input-wrap">
					<span class="ms search-icon" aria-hidden="true">search</span>
					<input
						v-model="searchQuery"
						type="search"
						class="form-input search-input"
						data-price-list-search
						:placeholder="t('priceLists.searchPlaceholder')"
					/>
				</div>
				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadPriceLists"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</div>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<div v-else-if="!filteredPriceLists.length" class="panel-card">
				<EmptyState
					icon="sell"
					:title="t('priceLists.emptyTitle')"
					:message="t('priceLists.emptyBody')"
				/>
			</div>

			<div v-else class="card-list">
				<article
					v-for="row in filteredPriceLists"
					:key="row.name"
					class="panel-card pl-card"
					:data-price-list-row="row.name"
					tabindex="0"
					role="button"
					@click="openEditDialog(row)"
					@keydown.enter.prevent="openEditDialog(row)"
					@keydown.space.prevent="openEditDialog(row)"
				>
					<div class="pl-main">
						<div class="pl-head">
							<strong class="pl-name">{{ row.price_list_name }}</strong>
							<StatusBadge
								:tone="Number(row.is_current) ? 'success' : 'gray'"
								:label="
									Number(row.is_current)
										? t('priceLists.activePill')
										: t('priceLists.statusSaved')
								"
							/>
						</div>
						<div class="pl-meta">
							<span class="muted-text tabular-nums">
								{{ t("priceLists.itemCountText", { count: Number(row.item_count || 0) }) }}
							</span>
							<span v-if="row.notes" class="muted-text pl-notes">
								{{ row.notes }}
							</span>
						</div>
					</div>
					<div class="pl-side" @click.stop>
						<span v-if="Number(row.is_current)" class="in-use-tag">
							<span class="ms" aria-hidden="true">check_circle</span>
							<span>{{ t("priceLists.inUseLabel") }}</span>
						</span>
						<button
							v-else
							type="button"
							class="btn btn-secondary shortcut-btn"
							:data-activate-price-list="row.name"
							:disabled="switchingName !== ''"
							@click.stop="activatePriceList(row.name)"
						>
							{{
								switchingName === row.name
									? t("common.saving")
									: t("priceLists.useNow")
							}}
						</button>
						<span class="row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</div>
				</article>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			:title="form.name ? t('priceLists.editTitle') : t('priceLists.createTitle')"
			max-width="960px"
			:busy="saving || deleting"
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
						attrs: { 'data-pl-delete': '' },
						onClick: () => { confirmDeleteOpen = true },
					}]"
					:disabled="saving || deleting"
				/>
				<button
					type="submit"
					form="price-list-form"
					class="btn btn-primary action-btn"
					data-pl-save
					:disabled="saving || deleting || editorLoading"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				id="price-list-form"
				ref="formRef"
				class="dialog-form"
				data-price-list-form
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

				<div class="meta-grid">
					<div class="form-field">
						<label for="pl-name-input" class="form-label">
							{{ t("priceLists.nameLabel") }}
							<span class="required">*</span>
						</label>
						<input
							id="pl-name-input"
							ref="nameInputRef"
							v-model="form.price_list_name"
							type="text"
							class="form-input field-control"
							data-pl-name
							:placeholder="t('priceLists.namePlaceholder')"
							required
						/>
					</div>

					<div v-if="!form.name && copyablePriceLists.length" class="form-field">
						<label for="pl-copy-from" class="form-label">
							{{ t("priceLists.copyFromLabel") }}
						</label>
						<select
							id="pl-copy-from"
							v-model="copySourceName"
							class="form-input form-select field-control"
							data-pl-copy-from
							:disabled="copying || editorLoading"
							@change="handleCopyFromSource"
						>
							<option value="">{{ t("priceLists.copyFromEmpty") }}</option>
							<option
								v-for="pl in copyablePriceLists"
								:key="pl.name"
								:value="pl.name"
							>
								{{ pl.price_list_name }}
							</option>
						</select>
					</div>
				</div>

				<div class="meta-row">
					<div class="form-field notes-field">
						<label for="pl-notes-input" class="form-label">
							{{ t("priceLists.notesLabel") }}
						</label>
						<input
							id="pl-notes-input"
							v-model="form.notes"
							type="text"
							class="form-input field-control"
							data-pl-notes
							:placeholder="t('priceLists.notesPlaceholder')"
						/>
					</div>

					<label class="checkbox-control active-check">
						<input
							v-model="form.activateInCashier"
							type="checkbox"
							data-pl-activate-check
						/>
						<span>{{ t("priceLists.activateCheckLabel") }}</span>
					</label>
				</div>

				<div class="editor-section">
					<div class="editor-head">
						<div>
							<h3 class="editor-heading">{{ t("priceLists.editorHeading") }}</h3>
							<p class="editor-hint">{{ t("priceLists.editorHint") }}</p>
						</div>
						<span class="override-counter tabular-nums">
							{{
								t("priceLists.overrideSummary", {
									custom: customPriceCount,
									total: catalogEntries.length,
								})
							}}
						</span>
					</div>

					<div class="editor-toolbar">
						<div class="type-pills" role="group">
							<button
								type="button"
								class="type-pill"
								:class="{ active: editorTypeFilter === 'ALL' }"
								@click="editorTypeFilter = 'ALL'"
							>
								{{ t("priceLists.filterAll") }}
							</button>
							<button
								type="button"
								class="type-pill"
								:class="{ active: editorTypeFilter === 'Product' }"
								@click="editorTypeFilter = 'Product'"
							>
								{{ t("priceLists.filterProducts") }}
							</button>
							<button
								type="button"
								class="type-pill"
								:class="{ active: editorTypeFilter === 'Package' }"
								@click="editorTypeFilter = 'Package'"
							>
								{{ t("priceLists.filterPackages") }}
							</button>
						</div>
						<input
							v-model="editorSearch"
							type="search"
							class="form-input editor-search"
							data-pl-item-search
							:placeholder="t('priceLists.itemSearchPlaceholder')"
						/>
					</div>

					<div v-if="editorLoading || copying" class="editor-empty">
						{{ copying ? t("priceLists.copyFromLoading") : t("common.loading") }}
					</div>
					<div v-else-if="!catalogEntries.length" class="editor-empty">
						{{ t("priceLists.noCatalogItems") }}
					</div>
					<div v-else-if="!filteredEditorEntries.length" class="editor-empty">
						{{ t("priceLists.noMatchingItems") }}
					</div>
					<div v-else class="editor-list">
						<div
							v-for="entry in filteredEditorEntries"
							:key="entry.key"
							class="editor-row"
						>
							<div class="item-cell">
								<span class="item-name">{{ entry.displayName }}</span>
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
							<div class="editor-price-controls">
								<span class="prev-price-wrap">
									<span class="prev-price-label">{{ t("priceLists.colPrevPrice") }}:</span>
									<span
										class="prev-price-cell tabular-nums"
										:data-pl-prev-price="entry.key"
									>
										{{
											hasPreviousPrice(entry.key)
												? formatRupiah(previousPrices[entry.key])
												: "-"
										}}
									</span>
								</span>
								<label class="price-input-group">
									<span class="sr-only-mobile">{{ t("priceLists.colCustomPrice") }}</span>
									<IndonesianNumberInput
										v-model="priceOverrides[entry.key]"
										class="field-control price-input"
										:placeholder="t('priceLists.pricePlaceholder')"
										:data-pl-item-price="entry.key"
									/>
									<button
										v-if="hasOverride(entry.key)"
										type="button"
										class="clear-price-btn"
										:aria-label="
											t('priceLists.clearRowAria', {
												name: entry.displayName,
											})
										"
										@click="clearOverride(entry.key)"
									>
										<span class="ms" aria-hidden="true">close</span>
									</button>
								</label>
							</div>
						</div>
					</div>
				</div>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="confirmDeleteOpen"
			:title="t('priceLists.deleteConfirmTitle')"
			:message="t('priceLists.deleteConfirmBody', { name: form.price_list_name })"
			:confirm-label="t('common.delete')"
			tone="danger"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="confirmDeleteOpen = false"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import GlobalPriceListsPanel from "@/components/catalog/GlobalPriceListsPanel.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ActionMenu from "@/components/ui/ActionMenu.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"

const auth = useAuthStore()
const canManageGlobalPriceLists = computed(() =>
	auth.hasCapability("can_manage_global_price_lists"),
)
const activeTab = ref("outlet")
const globalPanelRef = ref(null)

const notice = reactive({ type: "info", message: "" })
function setNotice(type, message) {
	notice.type = type
	notice.message = message
}
function clearNotice() {
	notice.message = ""
}
function selectTab(tab) {
	if (tab === "global" && !canManageGlobalPriceLists.value) return
	if (activeTab.value === tab) return
	clearNotice()
	activeTab.value = tab
}
function openGlobalCreateDialog() {
	globalPanelRef.value?.openCreateDialog()
}

const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const priceLists = ref([])
const applicableGlobalPriceLists = ref([])
const activePriceList = ref(null)
const referencePriceList = ref(null)
const loading = ref(false)
const switchingName = ref("")
const searchQuery = ref("")

const dialogOpen = ref(false)
const editorLoading = ref(false)
const copying = ref(false)
const saving = ref(false)
const deleting = ref(false)
const confirmDeleteOpen = ref(false)
const formError = ref("")
const formRef = ref(null)
const nameInputRef = ref(null)
const copySourceName = ref("")
const editorTypeFilter = ref("ALL")
const editorSearch = ref("")

const catalogProducts = ref([])
const catalogPackages = ref([])
const priceOverrides = reactive({})
const previousPrices = reactive({})

const form = reactive({
	name: "",
	price_list_name: "",
	notes: "",
	activateInCashier: false,
})

let listSeq = 0
let editorSeq = 0
let isMounted = true

onBeforeUnmount(() => {
	isMounted = false
})

const filteredPriceLists = computed(() => {
	const keyword = searchQuery.value.trim().toLowerCase()
	if (!keyword) {
		return priceLists.value
	}
	return priceLists.value.filter((row) =>
		[row.price_list_name, row.notes]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword)),
	)
})

const copyablePriceLists = computed(() =>
	priceLists.value.filter((row) => Number(row.is_active ?? 1)),
)

const catalogEntries = computed(() => {
	const prods = catalogProducts.value.map((prod) => ({
		key: `Product:${prod.name}`,
		item_type: "Product",
		targetId: prod.name,
		displayName: prod.product_name || prod.name,
	}))
	const pkgs = catalogPackages.value.map((pkg) => ({
		key: `Package:${pkg.name}`,
		item_type: "Package",
		targetId: pkg.name,
		displayName: pkg.package_name || pkg.name,
	}))
	return [...prods, ...pkgs]
})

const filteredEditorEntries = computed(() => {
	const keyword = editorSearch.value.trim().toLowerCase()
	return catalogEntries.value.filter((entry) => {
		if (editorTypeFilter.value !== "ALL" && entry.item_type !== editorTypeFilter.value) {
			return false
		}
		if (!keyword) {
			return true
		}
		return entry.displayName.toLowerCase().includes(keyword)
	})
})

const customPriceCount = computed(() =>
	catalogEntries.value.filter((entry) => hasOverride(entry.key)).length,
)

function hasOverride(key) {
	const val = priceOverrides[key]
	return val !== "" && val !== null && val !== undefined
}

function hasPreviousPrice(key) {
	const val = previousPrices[key]
	return val !== "" && val !== null && val !== undefined && Number.isFinite(Number(val))
}

function clearOverride(key) {
	priceOverrides[key] = ""
}

function clearReactiveMap(target) {
	for (const key of Object.keys(target)) {
		delete target[key]
	}
}

function applyRowsToMap(target, rows) {
	clearReactiveMap(target)
	for (const row of rows || []) {
		if (row.item_type === "Product" && row.product) {
			target[`Product:${row.product}`] = Number(row.price ?? 0)
		} else if (row.item_type === "Package" && row.package) {
			target[`Package:${row.package}`] = Number(row.price ?? 0)
		}
	}
}

async function loadPriceLists() {
	const outlet = activeOutlet.value
	const seq = ++listSeq
	if (!outlet) {
		priceLists.value = []
		applicableGlobalPriceLists.value = []
		activePriceList.value = null
		referencePriceList.value = null
		return
	}
	loading.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.list_price_lists", {
			outlet,
			include_inactive: 0,
		})
		if (!isMounted || seq !== listSeq) return
		activePriceList.value = res?.active_price_list || null
		referencePriceList.value = res?.reference_price_list || res?.active_price_list || null
		applicableGlobalPriceLists.value = Array.isArray(res?.applicable_global_price_lists)
			? res.applicable_global_price_lists
			: []
		priceLists.value = Array.isArray(res?.items) ? res.items : []
	} catch (error) {
		if (!isMounted || seq !== listSeq) return
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted && seq === listSeq) {
			loading.value = false
		}
	}
}

async function loadEditorCatalog(outlet) {
	const [prodRes, pkgRes] = await Promise.all([
		callMethod("ropi_pos_2.api.catalog.list_products", {
			outlet,
			show_in_pos: 1,
			include_inactive: 0,
		}),
		callMethod("ropi_pos_2.api.catalog.list_packages", {
			outlet,
			include_inactive: 0,
		}),
	])
	return {
		products: Array.isArray(prodRes) ? prodRes : [],
		packages: Array.isArray(pkgRes) ? pkgRes : [],
	}
}

function closeDialog() {
	if (saving.value || deleting.value) return
	editorSeq += 1
	dialogOpen.value = false
	confirmDeleteOpen.value = false
	formError.value = ""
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

async function openCreateDialog() {
	const outlet = activeOutlet.value
	if (!outlet) return
	const seq = ++editorSeq
	formError.value = ""
	copySourceName.value = ""
	editorTypeFilter.value = "ALL"
	editorSearch.value = ""
	Object.assign(form, {
		name: "",
		price_list_name: "",
		notes: "",
		activateInCashier: false,
	})
	clearReactiveMap(priceOverrides)
	clearReactiveMap(previousPrices)
	dialogOpen.value = true
	editorLoading.value = true
	try {
		const refName = activePriceList.value?.name || referencePriceList.value?.name || ""
		const [cat, refDetail] = await Promise.all([
			loadEditorCatalog(outlet),
			refName
				? callMethod("ropi_pos_2.api.catalog.get_price_list", { outlet, name: refName })
				: Promise.resolve(null),
		])
		if (!isMounted || seq !== editorSeq) return
		catalogProducts.value = cat.products
		catalogPackages.value = cat.packages
		if (refDetail?.items) {
			applyRowsToMap(previousPrices, refDetail.items)
		}
	} catch (error) {
		if (!isMounted || seq !== editorSeq) return
		showFormError(error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted && seq === editorSeq) {
			editorLoading.value = false
		}
	}
}

async function openEditDialog(row) {
	const outlet = activeOutlet.value
	if (!outlet || !row?.name) return
	const seq = ++editorSeq
	formError.value = ""
	copySourceName.value = ""
	editorTypeFilter.value = "ALL"
	editorSearch.value = ""
	Object.assign(form, {
		name: row.name,
		price_list_name: row.price_list_name || "",
		notes: row.notes || "",
		activateInCashier: Boolean(Number(row.is_current ?? 0)),
	})
	clearReactiveMap(priceOverrides)
	clearReactiveMap(previousPrices)
	dialogOpen.value = true
	editorLoading.value = true
	try {
		const activeOtherName =
			activePriceList.value?.name && activePriceList.value.name !== row.name
				? activePriceList.value.name
				: ""
		const [cat, detail, activeOtherDetail] = await Promise.all([
			loadEditorCatalog(outlet),
			callMethod("ropi_pos_2.api.catalog.get_price_list", {
				outlet,
				name: row.name,
			}),
			activeOtherName
				? callMethod("ropi_pos_2.api.catalog.get_price_list", {
						outlet,
						name: activeOtherName,
					})
				: Promise.resolve(null),
		])
		if (!isMounted || seq !== editorSeq) return
		catalogProducts.value = cat.products
		catalogPackages.value = cat.packages
		form.price_list_name = detail?.price_list_name || form.price_list_name
		form.notes = detail?.notes || ""
		form.activateInCashier = Boolean(Number(detail?.is_current ?? 0))
		applyRowsToMap(priceOverrides, detail?.items)
		// Compare non-active PL against currently active PL; compare active PL against its own saved snapshot.
		applyRowsToMap(previousPrices, activeOtherDetail?.items || detail?.items)
	} catch (error) {
		if (!isMounted || seq !== editorSeq) return
		showFormError(error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted && seq === editorSeq) {
			editorLoading.value = false
		}
	}
}

async function handleCopyFromSource() {
	const outlet = activeOutlet.value
	const sourceName = copySourceName.value
	if (!sourceName) {
		clearReactiveMap(priceOverrides)
		return
	}
	copying.value = true
	formError.value = ""
	try {
		const detail = await callMethod("ropi_pos_2.api.catalog.get_price_list", {
			outlet,
			name: sourceName,
		})
		if (!isMounted) return
		applyRowsToMap(priceOverrides, detail?.items)
	} catch (error) {
		if (!isMounted) return
		showFormError(error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted) {
			copying.value = false
		}
	}
}

async function activatePriceList(targetName) {
	const outlet = activeOutlet.value
	if (!outlet) return
	switchingName.value = targetName || "__DEACTIVATE__"
	clearNotice()
	try {
		const res = await callMethod("ropi_pos_2.api.catalog.set_active_price_list", {
			outlet,
			price_list: targetName || "",
		})
		if (!isMounted) return
		const active = res?.active_price_list || null
		activePriceList.value = active
		if (active) {
			referencePriceList.value = active
		}
		priceLists.value = priceLists.value.map((row) => ({
			...row,
			is_current: active && row.name === active.name ? 1 : 0,
		}))
		setNotice(
			"success",
			active
				? t("priceLists.activated", { name: active.price_list_name })
				: t("priceLists.deactivatedDone"),
		)
	} catch (error) {
		if (!isMounted) return
		setNotice("error", error?.message || t("common.saveFailed"))
	} finally {
		if (isMounted) {
			switchingName.value = ""
		}
	}
}

async function submitForm() {
	const outlet = activeOutlet.value
	const cleanName = form.price_list_name.trim()
	if (!cleanName) {
		showFormError(t("priceLists.nameRequired"), true)
		return
	}

	const items = []
	for (const entry of catalogEntries.value) {
		if (!hasOverride(entry.key)) {
			continue
		}
		const price = Number(priceOverrides[entry.key])
		if (!Number.isFinite(price) || price < 0) {
			showFormError(t("priceLists.negativePriceError", { name: entry.displayName }))
			return
		}
		if (entry.item_type === "Product") {
			items.push({ item_type: "Product", product: entry.targetId, price })
		} else {
			items.push({ item_type: "Package", package: entry.targetId, price })
		}
	}

	const activateAfterSave = Boolean(form.activateInCashier)
	saving.value = true
	formError.value = ""
	try {
		const payload = {
			price_list_name: cleanName,
			notes: form.notes.trim(),
			is_active: 1,
			activate: activateAfterSave ? 1 : 0,
			items,
		}
		if (form.name) {
			payload.name = form.name
		}
		await callMethod("ropi_pos_2.api.catalog.save_price_list", {
			outlet,
			data: payload,
		})
		if (!isMounted) return
		dialogOpen.value = false
		setNotice(
			"success",
			activateAfterSave ? t("priceLists.savedAndActivated") : t("priceLists.saved"),
		)
		await loadPriceLists()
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
	const outlet = activeOutlet.value
	if (!outlet || !form.name) return
	deleting.value = true
	formError.value = ""
	try {
		await callMethod("ropi_pos_2.api.catalog.delete_price_list", {
			outlet,
			name: form.name,
		})
		if (!isMounted) return
		confirmDeleteOpen.value = false
		dialogOpen.value = false
		setNotice("success", t("priceLists.deleted"))
		await loadPriceLists()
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

watch(canManageGlobalPriceLists, (allowed) => {
	if (!allowed && activeTab.value === "global") {
		activeTab.value = "outlet"
	}
})

watch(
	activeOutlet,
	() => {
		dialogOpen.value = false
		confirmDeleteOpen.value = false
		clearNotice()
		loadPriceLists()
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
.pl-tabs {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	align-self: flex-start;
	max-width: 100%;
}
.pl-tab-btn {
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
	font: inherit;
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
.pl-tab-btn .ms {
	font-size: 17px;
}
.pl-tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.pl-tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
}
.global-applied-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding: 14px 16px;
	background: #f8fafc;
}
.global-applied-head {
	display: flex;
	align-items: flex-start;
	gap: 10px;
}
.global-applied-icon {
	font-size: 20px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
	margin-top: 1px;
}
.global-applied-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.global-applied-title {
	font-size: 13.5px;
	font-weight: 700;
	color: #0f172a;
}
.global-applied-desc {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
}
.global-applied-list {
	display: flex;
	flex-direction: column;
	border-top: 1px solid #e2e8f0;
}
.global-applied-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 6px 12px;
	flex-wrap: wrap;
	padding: 9px 0;
	border-bottom: 1px solid #e2e8f0;
}
.global-applied-row:last-child {
	border-bottom: 0;
	padding-bottom: 0;
}
.global-applied-row-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
	min-width: 0;
}
.global-applied-name {
	font-size: 13.5px;
	font-weight: 600;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.global-applied-row-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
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
.active-banner {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 14px 16px;
	flex-wrap: wrap;
}
.active-banner-info {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
}
.active-banner-kicker {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
}
.active-banner-title-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.active-banner-title {
	font-size: 16px;
	font-weight: 700;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.active-banner-desc {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
}
.search-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
}
.search-input-wrap {
	position: relative;
	flex: 1;
	min-width: 0;
	display: flex;
	align-items: center;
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
	min-height: 42px;
	padding-left: 38px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
}
.control-btn {
	min-width: 42px;
	min-height: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.pl-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 14px 16px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.pl-card:active {
	background: #f8fafc;
}
.pl-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.pl-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.pl-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.pl-name {
	font-size: 14.5px;
	font-weight: 700;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.pl-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
}
.pl-notes {
	overflow-wrap: anywhere;
}
.pl-side {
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
.muted-text {
	color: #475569;
	font-size: 12.5px;
}
.in-use-tag {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12.5px;
	font-weight: 600;
	color: #15803d;
	white-space: nowrap;
}
.in-use-tag .ms {
	font-size: 16px;
}
.shortcut-btn {
	min-height: 36px;
	padding: 0 12px;
	font-size: 12.5px;
	font-weight: 600;
	white-space: nowrap;
}
.action-btn {
	min-height: 40px;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.sticky-form-error {
	position: sticky;
	top: 0;
	z-index: 3;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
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
.active-check input[type="checkbox"] {
	width: 18px;
	height: 18px;
	margin: 0;
	flex-shrink: 0;
	accent-color: var(--primary, #0070cc);
	cursor: pointer;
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
.field-control {
	min-height: 42px;
}
.required {
	color: #dc2626;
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
.editor-search {
	width: 240px;
	max-width: 100%;
	min-height: 40px;
	background: #ffffff;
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
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	min-width: 0;
	flex: 1;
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
.editor-price-controls {
	display: flex;
	align-items: center;
	gap: 12px;
	flex-shrink: 0;
}
.prev-price-wrap {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12.5px;
	color: #475569;
	white-space: nowrap;
}
.prev-price-label {
	color: #475569;
}
.prev-price-cell {
	font-size: 12.5px;
	color: #334155;
	font-weight: 600;
	white-space: nowrap;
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
	min-height: 38px;
	text-align: right;
}
.clear-price-btn {
	width: 32px;
	height: 32px;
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
}
.clear-price-btn .ms {
	font-size: 18px;
}
.sheet-delete-btn {
	display: inline-flex;
	align-items: center;
	gap: 4px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (hover: hover) and (pointer: fine) {
	.pl-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
		border-color: #fca5a5;
	}
	.clear-price-btn:hover {
		background: #f1f5f9;
		color: #0f172a;
	}
}
@media (max-width: 640px) {
	.pl-tabs {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.pl-tab-btn {
		min-height: 44px;
		padding: 0 8px;
		font-size: 12.5px;
	}
	.search-input,
	.control-btn,
	.action-btn,
	.shortcut-btn,
	.field-control,
	.editor-search,
	.active-check {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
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
	.editor-search {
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
		justify-content: space-between;
		flex-wrap: wrap;
		gap: 8px;
	}
	.price-input-group {
		flex: 1 1 100%;
		width: 100%;
		min-width: 0;
		max-width: 100%;
		justify-content: flex-end;
	}
	.price-input {
		flex: 1 1 0;
		min-width: 0;
		width: 0;
		max-width: 100%;
		min-height: 44px;
	}
	.clear-price-btn {
		width: 44px;
		height: 44px;
	}
}
@media (max-width: 520px) {
	.pl-card {
		flex-direction: column;
		align-items: stretch;
		gap: 10px;
	}
	.pl-side {
		justify-content: space-between;
		padding-top: 8px;
		border-top: 1px solid #f1f5f9;
	}
}
@media (pointer: coarse) {
	.search-input,
	.field-control,
	.editor-search,
	.price-input {
		font-size: 16px;
	}
}
</style>
