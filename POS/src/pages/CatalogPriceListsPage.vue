<template>
	<section class="catalog-page">
		<PageHeader title="priceLists.title">
			<template #actions>
				<button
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
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="!activeOutlet" class="panel-card">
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

			<div class="search-toolbar panel-card">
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

			<div class="panel-card table-card">
				<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>

				<DataTable
					v-else
					:columns="columns"
					:rows="filteredPriceLists"
					row-key="name"
					:clickable="true"
					:row-attributes="(row) => ({ 'data-price-list-row': row.name })"
					@row-click="openEditDialog"
				>
					<template #cell-price_list_name="{ row }">
						<div class="pl-name-cell">
							<strong class="pl-name">{{ row.price_list_name }}</strong>
						</div>
					</template>

					<template #cell-item_count="{ row }">
						<span class="muted-text tabular-nums">
							{{ t("priceLists.itemCountText", { count: Number(row.item_count || 0) }) }}
						</span>
					</template>

					<template #cell-notes="{ row }">
						<span class="muted-text">{{ row.notes || "-" }}</span>
					</template>

					<template #cell-status="{ row }">
						<StatusBadge
							:tone="Number(row.is_current) ? 'success' : 'gray'"
							:label="
								Number(row.is_current)
									? t('priceLists.activePill')
									: t('priceLists.statusSaved')
							"
						/>
					</template>

					<template #cell-shortcut="{ row }">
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
					</template>

					<template #empty>
						<EmptyState
							icon="sell"
							:title="t('priceLists.emptyTitle')"
							:message="t('priceLists.emptyBody')"
						/>
					</template>
				</DataTable>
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
				<button
					v-if="form.name"
					type="button"
					class="btn btn-outline action-btn danger-outline sheet-delete-btn"
					data-pl-delete
					:disabled="saving || deleting"
					@click="confirmDeleteOpen = true"
				>
					<span class="ms" aria-hidden="true">delete</span>
					<span>{{ t("common.delete") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-pl-cancel
					:disabled="saving || deleting"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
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
					<div v-else class="editor-table-wrap">
						<table class="editor-table">
							<thead>
								<tr>
									<th>{{ t("priceLists.colItem") }}</th>
									<th class="text-right prev-price-col">
										{{ t("priceLists.colPrevPrice") }}
									</th>
									<th class="text-right price-col-header">
										{{ t("priceLists.colCustomPrice") }}
									</th>
									<th class="clear-col" aria-hidden="true"></th>
								</tr>
							</thead>
							<tbody>
								<tr v-for="entry in filteredEditorEntries" :key="entry.key">
									<td>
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
									</td>
									<td
										class="text-right tabular-nums prev-price-cell"
										:data-pl-prev-price="entry.key"
									>
										{{
											hasPreviousPrice(entry.key)
												? formatRupiah(previousPrices[entry.key])
												: "-"
										}}
									</td>
									<td class="price-input-cell">
										<IndonesianNumberInput
											v-model="priceOverrides[entry.key]"
											class="field-control price-input"
											:placeholder="t('priceLists.pricePlaceholder')"
											:data-pl-item-price="entry.key"
										/>
									</td>
									<td class="clear-cell">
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
									</td>
								</tr>
							</tbody>
						</table>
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
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import IndonesianNumberInput from "@/components/ui/IndonesianNumberInput.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatRupiah, t } from "@/utils/i18n"

const auth = useAuthStore()
const notice = reactive({ type: "info", message: "" })
function setNotice(type, message) {
	notice.type = type
	notice.message = message
}
function clearNotice() {
	notice.message = ""
}

const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const priceLists = ref([])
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

const columns = computed(() => [
	{ key: "price_list_name", label: t("priceLists.colName"), width: "24%" },
	{ key: "item_count", label: t("priceLists.colItemCount"), width: "160px" },
	{ key: "notes", label: t("priceLists.colNotes") },
	{ key: "status", label: t("common.status"), width: "160px" },
	{ key: "shortcut", label: t("priceLists.colShortcut"), width: "150px", class: "text-right" },
])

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
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.active-banner {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	padding: 16px 18px;
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 14px;
	background: #ffffff;
	flex-wrap: wrap;
}
.active-banner-info {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.active-banner-kicker {
	font-size: 11.5px;
	font-weight: 700;
	text-transform: uppercase;
	letter-spacing: 0.04em;
	color: #64748b;
}
.active-banner-title-row {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}
.active-banner-title {
	font-size: 17px;
	font-weight: 700;
	color: #0f172a;
}
.active-banner-desc {
	margin: 0;
	font-size: 12.5px;
	color: #64748b;
}
.search-toolbar {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 12px 14px;
}
.search-input-wrap {
	position: relative;
	flex: 1;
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
	height: 38px;
	padding-left: 38px;
}
.table-card :deep(th.text-right),
.table-card :deep(td.text-right) {
	text-align: right;
}
.pl-name {
	font-weight: 600;
	color: #0f172a;
}
.muted-text {
	color: #64748b;
	font-size: 13px;
}
.in-use-tag {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12.5px;
	font-weight: 600;
	color: #15803d;
}
.in-use-tag .ms {
	font-size: 16px;
}
.shortcut-btn {
	height: 32px;
	padding: 0 14px;
	font-size: 12.5px;
	font-weight: 600;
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
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
	border-color: #fca5a5;
}
.meta-grid {
	display: grid;
	grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
	gap: 12px;
}
.meta-row {
	display: flex;
	align-items: flex-end;
	gap: 18px;
	flex-wrap: wrap;
}
.notes-field {
	flex: 1;
	min-width: 240px;
}
.active-check {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	height: 40px;
	padding: 0 4px;
	white-space: nowrap;
	font-size: 13.5px;
	font-weight: 500;
	color: #0f172a;
	cursor: pointer;
}
.active-check input[type="checkbox"] {
	width: 16px;
	height: 16px;
	margin: 0;
	flex-shrink: 0;
	accent-color: var(--v2-primary, #0070cc);
	cursor: pointer;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.required {
	color: #dc2626;
}
.editor-section {
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	padding: 16px;
	display: flex;
	flex-direction: column;
	gap: 12px;
	background: #f8fafc;
}
.editor-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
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
	color: #64748b;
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
	gap: 6px;
	flex-wrap: wrap;
}
.type-pill {
	border: 1px solid #cbd5e1;
	background: #ffffff;
	color: #334155;
	border-radius: 999px;
	padding: 5px 12px;
	font-size: 12.5px;
	font-weight: 600;
	cursor: pointer;
}
.type-pill.active {
	background: #0f172a;
	border-color: #0f172a;
	color: #ffffff;
}
.editor-search {
	width: 240px;
	max-width: 100%;
	height: 36px;
}
.editor-empty {
	padding: 24px 12px;
	text-align: center;
	font-size: 13px;
	color: #64748b;
	background: #ffffff;
	border-radius: 10px;
	border: 1px dashed #cbd5e1;
}
.editor-table-wrap {
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	overflow-x: auto;
}
.editor-table {
	width: 100%;
	border-collapse: collapse;
	font-size: 13px;
}
.editor-table th,
.editor-table td {
	padding: 10px 14px;
	border-bottom: 1px solid #f1f5f9;
	vertical-align: middle;
}
.editor-table tbody tr:last-child td {
	border-bottom: 0;
}
.editor-table thead th {
	background: #f8fafc;
	font-size: 11.5px;
	font-weight: 700;
	color: #475569;
	text-align: left;
	white-space: nowrap;
}
.editor-table th.text-right,
.editor-table td.text-right {
	text-align: right;
}
.editor-table th.prev-price-col,
.editor-table td.prev-price-cell {
	width: 170px;
	padding-right: 20px;
}
.editor-table th.price-col-header,
.editor-table td.price-input-cell {
	width: 190px;
	padding-left: 10px;
	padding-right: 6px;
}
.editor-table th.clear-col,
.editor-table td.clear-cell {
	width: 44px;
	padding: 10px 10px 10px 4px;
	text-align: center;
}
.item-cell {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.item-name {
	font-weight: 600;
	color: #0f172a;
}
.item-type-pill {
	font-size: 11px;
	font-weight: 700;
	padding: 1px 7px;
	border-radius: 999px;
}
.item-type-pill.is-prod {
	background: #eff6ff;
	color: #1d4ed8;
}
.item-type-pill.is-pkg {
	background: #fef3c7;
	color: #b45309;
}
.prev-price-cell {
	color: #64748b;
	white-space: nowrap;
}
.price-input {
	width: 100%;
	min-width: 130px;
	height: 36px;
	text-align: right;
}
.clear-price-btn {
	width: 28px;
	height: 28px;
	border: 0;
	background: transparent;
	color: #64748b;
	cursor: pointer;
	padding: 0;
	border-radius: 6px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.clear-price-btn:hover {
	background: #f1f5f9;
	color: #0f172a;
}
.clear-price-btn .ms {
	font-size: 16px;
}
.sheet-delete-btn {
	margin-right: auto;
	display: inline-flex;
	align-items: center;
	gap: 4px;
}
</style>
