<template>
	<section class="suppliers-page">
		<PageHeader title="suppliers.title">
			<template #actions>
				<button
					type="button"
					class="btn btn-primary action-btn"
					data-add-supplier
					:disabled="!activeOutlet"
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("suppliers.add") }}</span>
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
			<div class="list-toolbar">
				<div class="search-wrap">
					<span class="ms search-ico" aria-hidden="true">search</span>
					<input
						v-model="searchQuery"
						type="search"
						enterkeyhint="search"
						class="form-input search-input"
						data-suppliers-search
						:aria-label="t('suppliers.searchPlaceholder')"
						:placeholder="t('suppliers.searchPlaceholder')"
						@input="scheduleSearch"
					/>
					<button
						v-if="searchQuery"
						type="button"
						class="search-clear"
						:aria-label="t('suppliers.clearSearch')"
						@click="clearSearch"
					>
						<span class="ms" aria-hidden="true">close</span>
					</button>
				</div>

				<button
					type="button"
					class="btn btn-secondary btn-icon control-btn"
					:aria-label="t('common.refresh')"
					:disabled="loading"
					@click="loadSuppliers"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</div>

			<div class="list-meta-bar">
				<p class="count-caption tabular-nums" data-suppliers-count>
					{{ t("suppliers.count", { count: formatCount(suppliers.length) }) }}
				</p>
				<label class="inactive-toggle">
					<input
						v-model="includeInactive"
						type="checkbox"
						data-filter-inactive
						@change="loadSuppliers"
					/>
					<span>{{ t("common.showInactive") }}</span>
				</label>
			</div>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

			<div v-else-if="!suppliers.length" class="panel-card">
				<EmptyState
					icon="local_shipping"
					:title="t('suppliers.emptyTitle')"
					:message="t('suppliers.emptyBody')"
				/>
			</div>

			<div v-else class="card-list">
				<article
					v-for="row in renderedSuppliers"
					:key="row.name"
					class="panel-card supplier-card"
					:class="{ 'is-inactive': !Number(row.is_active ?? 1) }"
					:data-supplier-row="row.name"
					tabindex="0"
					role="button"
					@click="openEditDialog(row)"
					@keydown.enter.prevent="openEditDialog(row)"
					@keydown.space.prevent="openEditDialog(row)"
				>
					<div class="supplier-main">
						<div class="supplier-head">
							<strong class="supplier-name">{{ row.supplier_name }}</strong>
							<StatusBadge
								v-if="Number(row.is_hq_supplier)"
								data-hq-badge
								:label="t('suppliers.hqBadge')"
								tone="primary"
							/>
							<StatusBadge
								v-if="Number(row.is_global)"
								data-scope-badge
								:label="formatGlobalScope(row)"
								tone="primary"
							/>
							<StatusBadge
								v-else
								data-scope-badge
								:label="t('suppliers.scopeLocal')"
								tone="gray"
							/>
							<StatusBadge
								v-if="!Number(row.is_active ?? 1)"
								:label="t('common.inactive')"
								tone="gray"
							/>
						</div>

						<div v-if="row.phone || row.address" class="supplier-meta">
							<span v-if="row.phone" class="meta-item tabular-nums">
								<svg
									class="meta-ico"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
									aria-hidden="true"
								>
									<path
										d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.13.96.36 1.9.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.91.34 1.85.57 2.81.7A2 2 0 0 1 22 16.92z"
									/>
								</svg>
								<span>{{ row.phone }}</span>
							</span>
							<span v-if="row.address" class="meta-item meta-address">
								<svg
									class="meta-ico"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
									aria-hidden="true"
								>
									<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z" />
									<circle cx="12" cy="10" r="3" />
								</svg>
								<span>{{ row.address }}</span>
							</span>
						</div>
					</div>
					<span class="row-chevron" aria-hidden="true">
						<span class="ms">chevron_right</span>
					</span>
				</article>

				<button
					v-if="remainingCount > 0"
					type="button"
					class="btn btn-secondary show-more-btn"
					data-suppliers-show-more
					@click="renderLimit += PAGE_BATCH"
				>
					{{ t("suppliers.showMore", { count: formatCount(remainingCount) }) }}
				</button>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			data-supplier-sheet
			max-width="640px"
			:title="sheetTitle"
			:busy="saving || deleting"
			@close="closeDialog"
		>
			<template #actions>
				<template v-if="isReadOnly">
					<button
						type="button"
						class="btn btn-secondary action-btn"
						@click="closeDialog"
					>
						{{ t("common.close") }}
					</button>
				</template>
				<template v-else>
					<button
						v-if="form.name"
						type="button"
						class="btn btn-outline danger-outline action-btn"
						:data-delete-supplier="form.name"
						:disabled="saving || deleting"
						@click="requestDelete(form)"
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
						form="supplier-form"
						class="btn btn-primary action-btn"
						data-save-supplier
						:disabled="saving || deleting"
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
					</button>
				</template>
			</template>

			<form
				id="supplier-form"
				data-supplier-form
				class="dialog-form"
				@submit.prevent="submitForm"
			>
				<NoticeBanner
					v-if="isReadOnly"
					data-global-readonly-notice
					type="info"
					:inline="true"
					:message="t('suppliers.globalReadOnlyNotice')"
				/>

				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-field">
					<label for="sup-name" class="form-label">
						{{ t("suppliers.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="sup-name"
						v-model="form.supplier_name"
						type="text"
						maxlength="120"
						class="form-input field-control"
						data-supplier-name
						:disabled="isReadOnly"
						:placeholder="t('suppliers.namePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="sup-phone" class="form-label">
						{{ t("suppliers.phoneLabel") }}
					</label>
					<input
						id="sup-phone"
						v-model="form.phone"
						type="tel"
						maxlength="40"
						class="form-input field-control tabular-nums"
						data-supplier-phone
						:disabled="isReadOnly"
						:placeholder="t('suppliers.phonePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="sup-address" class="form-label">
						{{ t("suppliers.addressLabel") }}
					</label>
					<textarea
						id="sup-address"
						v-model="form.address"
						rows="2"
						maxlength="300"
						class="form-input form-textarea"
						:disabled="isReadOnly"
						:placeholder="t('suppliers.addressPlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="sup-notes" class="form-label">
						{{ t("suppliers.notesLabel") }}
					</label>
					<textarea
						id="sup-notes"
						v-model="form.notes"
						rows="2"
						maxlength="300"
						class="form-input form-textarea"
						:disabled="isReadOnly"
						:placeholder="t('suppliers.notesPlaceholder')"
					/>
				</div>

				<div class="form-grid-2">
					<label v-if="isGlobalAdmin || form.is_hq_supplier" class="checkbox-control">
						<input
							v-model="form.is_hq_supplier"
							type="checkbox"
							data-supplier-hq
							:disabled="isReadOnly || !isGlobalAdmin"
						/>
						<span>{{ t("suppliers.hqLabel") }}</span>
					</label>
					<label class="checkbox-control">
						<input
							v-model="form.is_active"
							type="checkbox"
							:disabled="isReadOnly"
						/>
						<span>{{ t("common.active") }}</span>
					</label>
				</div>

				<div v-if="isGlobalAdmin" class="scope-box">
					<label class="checkbox-control">
						<input
							v-model="form.is_global"
							type="checkbox"
							data-supplier-global
							:disabled="Boolean(form.name)"
						/>
						<span>{{ t("suppliers.globalLabel") }}</span>
					</label>
					<p class="scope-hint">{{ t("suppliers.globalHint") }}</p>

					<NoticeBanner
						v-if="form.is_global && form.is_hq_supplier"
						data-all-frc-auto-hint
						type="info"
						:inline="true"
						:message="t('suppliers.allFrcAutoHint')"
					/>

					<div
						v-if="form.is_global"
						data-allowed-outlets-panel
						class="allowed-outlets-panel"
					>
						<div class="allowed-outlets-head">
							<div class="allowed-outlets-title">
								<strong>{{ t("suppliers.allowedOutletsTitle") }}</strong>
								<span class="count-pill tabular-nums" data-allowed-outlets-count>
									{{ t("suppliers.allowedOutletsCount", { count: form.allowed_outlets.length }) }}
								</span>
							</div>
							<div class="allowed-outlets-quick">
								<button
									type="button"
									class="btn btn-secondary quick-btn"
									data-select-all-frc
									:disabled="loadingOutlets || saving"
									@click="selectAllFrcOutlets"
								>
									{{ t("suppliers.selectAllFrc") }}
								</button>
								<button
									type="button"
									class="btn btn-secondary quick-btn"
									data-clear-allowed-outlets
									:disabled="loadingOutlets || saving || !form.allowed_outlets.length"
									@click="clearAllowedOutlets"
								>
									{{ t("suppliers.clearAllowedOutlets") }}
								</button>
							</div>
						</div>

						<input
							v-model="outletSearch"
							type="search"
							class="form-input field-control"
							data-allowed-outlets-search
							:placeholder="t('suppliers.allowedOutletsSearch')"
						/>

						<div v-if="loadingOutlets" class="outlet-list-empty">
							{{ t("suppliers.loadingOutlets") }}
						</div>
						<div v-else-if="!filteredOutlets.length" class="outlet-list-empty">
							{{ t("suppliers.allowedOutletsEmpty") }}
						</div>
						<div v-else class="outlet-checklist">
							<label
								v-for="item in filteredOutlets"
								:key="item.name"
								class="outlet-check-row"
							>
								<input
									type="checkbox"
									:data-allowed-outlet="item.name"
									:checked="form.allowed_outlets.includes(item.name)"
									:disabled="saving"
									@change="toggleAllowedOutlet(item.name)"
								/>
								<span class="outlet-check-meta">
									<span class="outlet-check-name">{{ item.outlet_name || item.name }}</span>
									<span class="outlet-check-code tabular-nums">{{ item.outlet_code || item.name }}</span>
								</span>
								<span class="outlet-check-tags">
									<StatusBadge
										v-if="isFrcOutlet(item)"
										:label="t('suppliers.frcTag')"
										tone="primary"
									/>
									<StatusBadge
										v-if="!Number(item.is_active)"
										:label="t('common.inactive')"
										tone="gray"
									/>
								</span>
							</label>
						</div>
					</div>
				</div>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="pendingDelete"
			tone="danger"
			:title="t('suppliers.deleteTitle')"
			:message="t('suppliers.deleteMessage', { name: pendingDelete.supplier_name })"
			:confirm-label="t('common.delete')"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="cancelDelete"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const PAGE_BATCH = 60

const auth = useAuthStore()
const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const isGlobalAdmin = computed(() => auth.isGlobalAdmin)

const suppliers = ref([])
const allOutlets = ref([])
const loadingOutlets = ref(false)
const outletSearch = ref("")
const searchQuery = ref("")
const includeInactive = ref(false)
const renderLimit = ref(PAGE_BATCH)
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const pendingDelete = ref(null)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())

let loadSeq = 0
let dialogSeq = 0
let deleteSeq = 0
let searchTimer = null

const renderedSuppliers = computed(() => suppliers.value.slice(0, renderLimit.value))
const remainingCount = computed(() =>
	Math.max(0, suppliers.value.length - renderedSuppliers.value.length),
)
const isReadOnly = computed(() => Boolean(form.name) && !form.can_edit)

const sheetTitle = computed(() => {
	if (!form.name) return t("suppliers.add")
	return isReadOnly.value ? t("suppliers.detail") : t("suppliers.edit")
})

const filteredOutlets = computed(() => {
	const needle = outletSearch.value.trim().toLowerCase()
	if (!needle) return allOutlets.value
	return allOutlets.value.filter((row) => {
		const name = String(row.outlet_name || "").toLowerCase()
		const code = String(row.outlet_code || row.name || "").toLowerCase()
		return name.includes(needle) || code.includes(needle)
	})
})

function emptyForm() {
	return {
		name: "",
		supplier_name: "",
		phone: "",
		address: "",
		notes: "",
		is_hq_supplier: false,
		is_global: false,
		is_active: true,
		allowed_outlets: [],
		can_edit: true,
	}
}

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
}

function isFrcOutlet(row) {
	return Boolean(
		String(row?.hq_customer_name || "").trim() ||
			(row?.hq_bridge_mode && row.hq_bridge_mode !== "Off"),
	)
}

function formatGlobalScope(row) {
	if (Number(row.applies_to_all_frc) || (Number(row.is_global) && Number(row.is_hq_supplier))) {
		return t("suppliers.scopeAllFrc")
	}
	if (!isGlobalAdmin.value) return t("suppliers.scopeGlobal")
	const count = Number(row.allowed_outlet_count ?? row.allowed_outlets?.length ?? 0)
	return t("suppliers.scopeGlobalCount", { count })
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
		loadSuppliers()
	}, 250)
}

function clearSearch() {
	clearSearchTimer()
	searchQuery.value = ""
	loadSuppliers()
}

async function ensureOutletsLoaded() {
	if (!isGlobalAdmin.value || loadingOutlets.value) return
	loadingOutlets.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.admin.list_outlets", {
			include_inactive: 1,
		})
		allOutlets.value = Array.isArray(rows) ? rows : []
	} catch {
		allOutlets.value = auth.outlets || []
	} finally {
		loadingOutlets.value = false
	}
}

function toggleAllowedOutlet(outletCode) {
	const idx = form.allowed_outlets.indexOf(outletCode)
	if (idx >= 0) form.allowed_outlets.splice(idx, 1)
	else form.allowed_outlets.push(outletCode)
}

function selectAllFrcOutlets() {
	const frcCodes = allOutlets.value
		.filter((row) => Number(row.is_active) && isFrcOutlet(row))
		.map((row) => row.name)
	form.allowed_outlets = Array.from(new Set([...form.allowed_outlets, ...frcCodes]))
}

function clearAllowedOutlets() {
	form.allowed_outlets = []
}

async function loadSuppliers() {
	const outlet = activeOutlet.value
	if (!outlet) {
		loadSeq += 1
		loading.value = false
		suppliers.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	renderLimit.value = PAGE_BATCH
	try {
		const rows = await callMethod("ropi_pos_2.api.purchasing.list_suppliers", {
			outlet,
			search: searchQuery.value.trim() || null,
			include_inactive: includeInactive.value ? 1 : 0,
			include_all_global: isGlobalAdmin.value ? 1 : 0,
		})
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		suppliers.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== loadSeq || activeOutlet.value !== outlet) return
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (seq === loadSeq) loading.value = false
	}
}

function openCreateDialog() {
	dialogSeq += 1
	formError.value = ""
	outletSearch.value = ""
	Object.assign(form, emptyForm())
	dialogOpen.value = true
	if (isGlobalAdmin.value) ensureOutletsLoaded()
}

function openEditDialog(row) {
	dialogSeq += 1
	formError.value = ""
	outletSearch.value = ""
	const isGlobal = Boolean(Number(row.is_global))
	const canEdit =
		row.can_edit !== undefined
			? Boolean(Number(row.can_edit))
			: isGlobalAdmin.value || !isGlobal
	Object.assign(form, {
		name: row.name,
		supplier_name: row.supplier_name || "",
		phone: row.phone || "",
		address: row.address || "",
		notes: row.notes || "",
		is_hq_supplier: Boolean(Number(row.is_hq_supplier)),
		is_global: isGlobal,
		is_active: Boolean(Number(row.is_active ?? 1)),
		allowed_outlets: Array.isArray(row.allowed_outlets) ? [...row.allowed_outlets] : [],
		can_edit: canEdit,
	})
	dialogOpen.value = true
	if (isGlobalAdmin.value && isGlobal) ensureOutletsLoaded()
}

function closeDialog() {
	if (!saving.value && !deleting.value) {
		dialogSeq += 1
		dialogOpen.value = false
		formError.value = ""
	}
}

async function submitForm() {
	if (saving.value || isReadOnly.value) return
	formError.value = ""
	const outlet = activeOutlet.value
	if (!outlet) {
		formError.value = t("common.noOutlet")
		return
	}
	const supplierName = String(form.supplier_name || "").trim()
	if (!supplierName) {
		formError.value = t("suppliers.nameRequired")
		return
	}

	const data = {
		...(form.name ? { name: form.name } : {}),
		supplier_name: supplierName,
		phone: String(form.phone || "").trim(),
		address: String(form.address || "").trim(),
		notes: String(form.notes || "").trim(),
		is_active: form.is_active ? 1 : 0,
	}
	if (isGlobalAdmin.value) {
		data.is_hq_supplier = form.is_hq_supplier ? 1 : 0
		if (!form.name) data.is_global = form.is_global ? 1 : 0
		if (form.is_global) data.allowed_outlets = [...form.allowed_outlets]
	}

	const reqOutlet = outlet
	const reqDialogSeq = dialogSeq
	const isCurrentSave = () =>
		activeOutlet.value === reqOutlet && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		await callMethod("ropi_pos_2.api.purchasing.save_supplier", {
			outlet: reqOutlet,
			data,
		})
		if (!isCurrentSave()) return
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice("success", t("suppliers.saved", { name: supplierName }))
		await loadSuppliers()
	} catch (error) {
		if (!isCurrentSave()) return
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrentSave()) saving.value = false
	}
}

function requestDelete(row) {
	deleteSeq += 1
	pendingDelete.value = { name: row.name, supplier_name: row.supplier_name }
}

function cancelDelete() {
	if (!deleting.value) {
		deleteSeq += 1
		pendingDelete.value = null
	}
}

async function confirmDelete() {
	if (!pendingDelete.value || !activeOutlet.value || deleting.value) return
	const reqOutlet = activeOutlet.value
	const reqDeleteSeq = deleteSeq
	const target = pendingDelete.value
	const isCurrentDelete = () =>
		activeOutlet.value === reqOutlet && deleteSeq === reqDeleteSeq

	deleting.value = true
	try {
		const result = await callMethod("ropi_pos_2.api.purchasing.delete_supplier", {
			outlet: reqOutlet,
			name: target.name,
		})
		if (!isCurrentDelete()) return
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		dialogSeq += 1
		dialogOpen.value = false
		if (result?.action === "archived") {
			setNotice("warning", t("common.archivedNotice", { name: target.supplier_name }))
		} else {
			setNotice("success", t("common.deletedNotice", { name: target.supplier_name }))
		}
		await loadSuppliers()
	} catch (error) {
		if (!isCurrentDelete()) return
		deleting.value = false
		deleteSeq += 1
		pendingDelete.value = null
		setNotice("error", error?.message || t("common.deleteFailed"))
	} finally {
		if (isCurrentDelete()) deleting.value = false
	}
}

watch(
	() => form.is_global,
	(enabled) => {
		if (enabled && isGlobalAdmin.value && !allOutlets.value.length) {
			ensureOutletsLoaded()
		}
	},
)

watch(
	activeOutlet,
	() => {
		clearSearchTimer()
		dialogSeq += 1
		deleteSeq += 1
		saving.value = false
		deleting.value = false
		dialogOpen.value = false
		pendingDelete.value = null
		formError.value = ""
		renderLimit.value = PAGE_BATCH
		clearNotice()
		loadSuppliers()
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	clearSearchTimer()
})
</script>

<style scoped>
.suppliers-page {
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
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.list-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
}
.search-wrap {
	position: relative;
	flex: 1;
	min-width: 0;
	display: flex;
	align-items: center;
}
.search-ico {
	position: absolute;
	left: 12px;
	font-size: 19px;
	color: #475569;
	pointer-events: none;
}
.search-input {
	width: 100%;
	min-height: 42px;
	padding-left: 38px;
	padding-right: 36px;
}
.search-clear {
	position: absolute;
	right: 6px;
	width: 32px;
	height: 32px;
	border: none;
	border-radius: 8px;
	background: transparent;
	color: #475569;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.search-clear .ms {
	font-size: 18px;
}
.control-btn {
	min-height: 42px;
	min-width: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.list-meta-bar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.count-caption {
	margin: 0;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
}
.inactive-toggle {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	font-size: 13px;
	font-weight: 500;
	color: #475569;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
}
.inactive-toggle input[type="checkbox"] {
	width: 16px;
	height: 16px;
	accent-color: var(--primary, #0070cc);
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.supplier-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.supplier-card:active {
	background: #f8fafc;
}
.supplier-card.is-inactive {
	opacity: 0.72;
}
.supplier-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.supplier-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
	min-width: 0;
}
.supplier-name {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.supplier-meta {
	display: flex;
	align-items: flex-start;
	gap: 4px 14px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
}
.meta-item {
	display: inline-flex;
	align-items: flex-start;
	gap: 5px;
	min-width: 0;
}
.meta-address {
	overflow-wrap: anywhere;
}
.meta-ico {
	width: 14px;
	height: 14px;
	flex-shrink: 0;
	margin-top: 2px;
	color: #475569;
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
.show-more-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
}
.action-btn {
	min-height: 40px;
	padding: 0 14px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.danger-outline {
	border-color: #fecaca;
	color: #b91c1c;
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
	min-width: 0;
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
.form-textarea {
	padding: 10px 12px;
	min-height: 68px;
	resize: vertical;
	font-family: inherit;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 10px;
	min-height: 40px;
	font-size: 13.5px;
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
.scope-box {
	border-top: 1px solid var(--v2-border, #e8eef6);
	padding-top: 12px;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.scope-hint {
	margin: 0;
	font-size: 12px;
	color: #475569;
	line-height: 1.45;
}
.allowed-outlets-panel {
	margin-top: 4px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	padding: 12px;
	background: #f8fafc;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.allowed-outlets-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.allowed-outlets-title {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
}
.count-pill {
	font-size: 12px;
	font-weight: 600;
	padding: 2px 8px;
	border-radius: 999px;
	background: #eaf2fb;
	color: #0070cc;
}
.allowed-outlets-quick {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.quick-btn {
	min-height: 36px;
	padding: 0 10px;
	font-size: 12px;
}
.outlet-checklist {
	max-height: 240px;
	overflow-y: auto;
	overscroll-behavior: contain;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	background: #ffffff;
}
.outlet-check-row {
	display: flex;
	align-items: center;
	gap: 10px;
	padding: 10px 12px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	cursor: pointer;
}
.outlet-check-row:last-child {
	border-bottom: none;
}
.outlet-check-row input[type="checkbox"] {
	width: 18px;
	height: 18px;
	flex-shrink: 0;
	accent-color: var(--primary, #0070cc);
}
.outlet-check-meta {
	display: flex;
	flex-direction: column;
	min-width: 0;
	flex: 1;
}
.outlet-check-name {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.outlet-check-code {
	font-size: 12px;
	color: #475569;
}
.outlet-check-tags {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
.outlet-list-empty {
	padding: 18px;
	text-align: center;
	font-size: 13px;
	color: #475569;
	background: #ffffff;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
}
@media (hover: hover) and (pointer: fine) {
	.supplier-card:hover {
		border-color: #bfdbfe;
		background: #fbfdff;
	}
	.outlet-check-row:hover {
		background: #f8fafc;
	}
	.danger-outline:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.search-input,
	.field-control,
	.form-textarea {
		font-size: 16px;
	}
}
@media (max-width: 640px) {
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.action-btn,
	.control-btn,
	.search-input,
	.field-control,
	.checkbox-control {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
</style>
