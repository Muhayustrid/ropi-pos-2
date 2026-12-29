<template>
	<div class="roles-panel" data-role-profiles-panel>
		<div class="roles-toolbar">
			<span class="roles-count tabular-nums">
				{{ profiles.length }} {{ t("users.tabRoles") }}
			</span>
			<button
				type="button"
				class="btn btn-secondary btn-icon control-btn"
				data-refresh-roles
				:aria-label="t('common.refresh')"
				:disabled="loading"
				@click="loadProfiles"
			>
				<span class="ms" aria-hidden="true">refresh</span>
			</button>
		</div>

		<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
		<div v-else-if="!profiles.length" class="panel-card">
			<EmptyState
				icon="admin_panel_settings"
				:title="t('roles.emptyTitle')"
				:message="t('roles.emptyBody')"
			/>
		</div>
		<div v-else class="card-list">
			<article
				v-for="row in profiles"
				:key="row.name"
				:data-role-profile-row="row.name"
				class="panel-card role-card"
				tabindex="0"
				role="button"
				@click="openEditSheet(row)"
				@keydown.enter.prevent="openEditSheet(row)"
				@keydown.space.prevent="openEditSheet(row)"
			>
				<div class="role-main">
					<div class="role-name-row">
						<strong class="cell-primary">{{ row.role_name || row.name }}</strong>
						<StatusBadge
							:label="row.is_default_role ? t('roles.defaultBadge') : t('roles.customBadge')"
							:tone="row.is_default_role ? 'primary' : 'gray'"
						/>
					</div>
					<span v-if="row.description" class="cell-meta">{{ row.description }}</span>
					<div class="role-chips">
						<span class="meta-pill tabular-nums">
							{{ t("roles.userCount", { count: Number(row.assigned_user_count || 0) }) }}
						</span>
						<span class="meta-pill tabular-nums">
							{{
								t("roles.capCount", {
									count: activeCapabilityCount(row),
									total: CAPABILITY_KEYS.length,
								})
							}}
						</span>
						<span v-if="row.all_outlets" class="meta-pill meta-pill-primary">
							{{ t("roles.allOutletsBadge") }}
						</span>
						<span v-if="row.allow_desk_access" class="meta-pill">
							{{ t("roles.deskBadge") }}
						</span>
					</div>
				</div>
				<span class="row-chevron" aria-hidden="true">
					<span class="ms">chevron_right</span>
				</span>
			</article>
		</div>

		<FormPageSheet
			v-if="sheetOpen"
			data-role-profile-sheet
			max-width="720px"
			:title="isEditing ? t('roles.editTitle') : t('roles.createTitle')"
			:busy="saving || deleting"
			@close="closeSheet"
		>
			<template v-if="isEditing" #title-meta>
				<StatusBadge
					:label="isDefaultRole ? t('roles.defaultBadge') : t('roles.customBadge')"
					:tone="isDefaultRole ? 'primary' : 'gray'"
				/>
			</template>

			<template #actions>
				<ActionMenu
					v-if="isEditing && !isDefaultRole"
					:items="[
						{
							key: 'delete',
							label: t('common.delete'),
							icon: 'delete',
							tone: 'danger',
							disabled: deleting,
							attrs: { 'data-delete-role-profile': form.name },
							onClick: openDeleteConfirm,
						},
					]"
					:disabled="saving || deleting"
				/>
				<button
					type="submit"
					form="role-profile-form"
					class="btn btn-primary action-btn"
					data-save-role-profile
					:disabled="saving || deleting"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				id="role-profile-form"
				data-role-profile-form
				class="role-form"
				@submit.prevent="submitForm"
			>
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-field">
					<label for="role-profile-name" class="form-label">
						{{ t("roles.nameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="role-profile-name"
						v-model="form.role_name"
						type="text"
						autocomplete="off"
						class="form-input field-control"
						data-role-name
						:disabled="isEditing || saving"
						:placeholder="t('roles.namePlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="role-profile-notes" class="form-label">
						{{ t("roles.notesLabel") }}
					</label>
					<textarea
						id="role-profile-notes"
						v-model="form.notes"
						rows="2"
						class="form-input field-control form-textarea"
						data-role-notes
						:disabled="saving"
						:placeholder="t('roles.notesPlaceholder')"
					/>
				</div>

				<p class="role-info-note" :class="{ 'is-locked': isAdminProfile }">
					<span class="ms role-info-icon" aria-hidden="true">
						{{ isAdminProfile ? "lock" : "info" }}
					</span>
					<span>{{ isAdminProfile ? t("roles.adminLockedNote") : t("roles.syncNote") }}</span>
				</p>

				<div class="form-section" data-role-capabilities>
					<div class="section-head">
						<h3 class="section-title">{{ t("roles.capabilitiesTitle") }}</h3>
						<span class="section-meta tabular-nums">
							{{
								t("roles.capCount", {
									count: formActiveCapabilityCount,
									total: CAPABILITY_KEYS.length,
								})
							}}
						</span>
					</div>

					<div class="cap-grid">
						<label
							v-for="cap in CAPABILITY_KEYS"
							:key="cap"
							:for="`role-cap-${cap}`"
							class="cap-row"
							:class="{
								'is-checked': Boolean(form.capabilities[cap]),
								'is-disabled': isCapabilityDisabled(cap),
							}"
						>
							<input
								:id="`role-cap-${cap}`"
								type="checkbox"
								:checked="Boolean(form.capabilities[cap])"
								:disabled="isCapabilityDisabled(cap)"
								:data-role-cap="cap"
								@change="onCapabilityToggle(cap, $event)"
							/>
							<span class="cap-label">{{ t(`roles.cap.${cap}`) }}</span>
						</label>
					</div>
				</div>

				<div class="form-section">
					<h3 class="section-title">{{ t("roles.accessFlagsTitle") }}</h3>
					<div class="flags-stack">
						<label
							for="role-allow-desk"
							class="flag-row"
							:class="{ 'is-disabled': isAllowDeskDisabled }"
						>
							<input
								id="role-allow-desk"
								type="checkbox"
								:checked="Boolean(form.allow_desk_access)"
								:disabled="isAllowDeskDisabled"
								data-role-allow-desk
								@change="onAllowDeskToggle($event)"
							/>
							<span class="cap-label">{{ t("roles.allowDeskLabel") }}</span>
						</label>

						<label
							for="role-is-cashier"
							class="flag-row"
							:class="{ 'is-disabled': isCashierRoleDisabled }"
						>
							<input
								id="role-is-cashier"
								type="checkbox"
								:checked="Boolean(form.is_cashier_role)"
								:disabled="isCashierRoleDisabled"
								data-role-is-cashier
								@change="onCashierRoleToggle($event)"
							/>
							<span class="cap-label">{{ t("roles.cashierRoleLabel") }}</span>
						</label>
					</div>
				</div>
			</form>
		</FormPageSheet>

		<ConfirmDialog
			v-if="deleteConfirmOpen"
			data-confirm-delete-role
			:title="t('roles.deleteTitle')"
			:message="t('roles.deleteMessage', { name: form.role_name || form.name })"
			:confirm-label="t('common.delete')"
			tone="danger"
			:loading="deleting"
			@confirm="confirmDelete"
			@close="closeDeleteConfirm"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue"
import { callGetMethod, callMethod } from "@/api/client"
import ActionMenu from "@/components/ui/ActionMenu.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { t } from "@/utils/i18n"

const CAPABILITY_KEYS = Object.freeze([
	"can_sell",
	"can_join_shift",
	"can_view_hpp",
	"can_manage_catalog",
	"can_copy_erpnext_items",
	"can_manage_global_price_lists",
	"can_manage_inventory",
	"can_manage_purchasing",
	"can_manage_expenses",
	"can_view_reports",
	"can_manage_outlet_settings",
	"can_manage_outlet_users",
	"can_manage_global_admin",
])

const PROTECTED_DEFAULT_PROFILES = new Set(["Admin", "Admin Outlet", "Cashier"])

const emit = defineEmits(["changed", "notice"])

const profiles = ref([])
const loading = ref(false)
const saving = ref(false)
const deleting = ref(false)
const sheetOpen = ref(false)
const deleteConfirmOpen = ref(false)
const formError = ref("")
const form = reactive(emptyForm())

let isMounted = true
let loadSeq = 0
let sheetSeq = 0

const isEditing = computed(() => Boolean(form.name))
const isAdminProfile = computed(() => isEditing.value && form.name === "Admin")
const isCashierProfile = computed(() => isEditing.value && form.name === "Cashier")
const isDefaultRole = computed(() =>
	Boolean(form.is_default_role || (isEditing.value && PROTECTED_DEFAULT_PROFILES.has(form.name))),
)
const isGlobalAdminEnabled = computed(
	() => isAdminProfile.value || Boolean(form.capabilities.can_manage_global_admin),
)
const isAllowDeskDisabled = computed(
	() => saving.value || deleting.value || isGlobalAdminEnabled.value,
)
const isCashierRoleDisabled = computed(
	() => saving.value || deleting.value || isAdminProfile.value || isCashierProfile.value,
)
const formActiveCapabilityCount = computed(() =>
	CAPABILITY_KEYS.reduce((total, key) => total + (form.capabilities[key] ? 1 : 0), 0),
)

function emptyCapabilities(defaultCanSell = true) {
	const caps = {}
	for (const key of CAPABILITY_KEYS) {
		caps[key] = key === "can_sell" ? defaultCanSell : false
	}
	return caps
}

function emptyForm() {
	return {
		name: "",
		role_name: "",
		notes: "",
		is_default_role: false,
		is_cashier_role: false,
		allow_desk_access: false,
		all_outlets: false,
		capabilities: emptyCapabilities(true),
	}
}

function activeCapabilityCount(row) {
	const caps = row?.capabilities || {}
	return CAPABILITY_KEYS.reduce((total, key) => total + (caps[key] ? 1 : 0), 0)
}

function isCapabilityDisabled(capKey) {
	if (saving.value || deleting.value) {
		return true
	}
	if (isAdminProfile.value) {
		return true
	}
	if (isCashierProfile.value && capKey === "can_manage_global_admin") {
		return true
	}
	if (form.capabilities.can_manage_global_admin && capKey !== "can_manage_global_admin") {
		return true
	}
	return false
}

function enableAllGlobalAdminFlags() {
	for (const key of CAPABILITY_KEYS) {
		form.capabilities[key] = true
	}
	form.allow_desk_access = true
	form.all_outlets = true
}

function onCapabilityToggle(capKey, event) {
	const checked = Boolean(event?.target?.checked)
	if (isCapabilityDisabled(capKey)) {
		if (event?.target) {
			event.target.checked = Boolean(form.capabilities[capKey])
		}
		return
	}
	if (capKey === "can_manage_global_admin") {
		if (checked) {
			enableAllGlobalAdminFlags()
		} else {
			form.capabilities.can_manage_global_admin = false
			form.all_outlets = false
		}
		return
	}
	form.capabilities[capKey] = checked
}

function onAllowDeskToggle(event) {
	const checked = Boolean(event?.target?.checked)
	if (isAllowDeskDisabled.value) {
		if (event?.target) {
			event.target.checked = Boolean(form.allow_desk_access)
		}
		return
	}
	form.allow_desk_access = checked
}

function onCashierRoleToggle(event) {
	const checked = Boolean(event?.target?.checked)
	if (isCashierRoleDisabled.value) {
		if (event?.target) {
			event.target.checked = Boolean(form.is_cashier_role)
		}
		return
	}
	form.is_cashier_role = checked
}

function sortProfiles(list) {
	return [...list].sort((a, b) => {
		const defDiff = Number(Boolean(b.is_default_role)) - Number(Boolean(a.is_default_role))
		if (defDiff !== 0) {
			return defDiff
		}
		return String(a.role_name || a.name || "").localeCompare(
			String(b.role_name || b.name || ""),
		)
	})
}

function upsertProfile(saved) {
	if (!saved?.name) {
		return false
	}
	const next = profiles.value.filter((row) => row.name !== saved.name)
	next.push(saved)
	profiles.value = sortProfiles(next)
	return true
}

async function loadProfiles() {
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callGetMethod("ropi_pos_2.api.admin.list_all_role_profiles")
		if (!isMounted || seq !== loadSeq) {
			return
		}
		profiles.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (!isMounted || seq !== loadSeq) {
			return
		}
		emit("notice", { type: "error", message: error?.message || t("common.loadFailed") })
	} finally {
		if (isMounted && seq === loadSeq) {
			loading.value = false
		}
	}
}

function openCreateSheet() {
	sheetSeq += 1
	formError.value = ""
	deleteConfirmOpen.value = false
	Object.assign(form, emptyForm())
	sheetOpen.value = true
}

function openEditSheet(row) {
	if (!row?.name) {
		return
	}
	sheetSeq += 1
	formError.value = ""
	deleteConfirmOpen.value = false
	const caps = emptyCapabilities(false)
	for (const key of CAPABILITY_KEYS) {
		caps[key] = Boolean(row.capabilities?.[key])
	}
	Object.assign(form, {
		name: row.name,
		role_name: row.role_name || row.name,
		notes: row.description ?? row.notes ?? "",
		is_default_role: Boolean(row.is_default_role),
		is_cashier_role: Boolean(row.is_cashier_role),
		allow_desk_access: Boolean(row.allow_desk_access),
		all_outlets: Boolean(row.all_outlets),
		capabilities: caps,
	})
	if (form.name === "Admin" || form.capabilities.can_manage_global_admin) {
		enableAllGlobalAdminFlags()
		if (form.name === "Admin") {
			form.is_cashier_role = false
		}
	} else if (form.name === "Cashier") {
		form.capabilities.can_manage_global_admin = false
		form.all_outlets = false
		form.is_cashier_role = true
	}
	sheetOpen.value = true
}

function closeSheet() {
	if (saving.value || deleting.value) {
		return
	}
	sheetSeq += 1
	sheetOpen.value = false
	deleteConfirmOpen.value = false
	formError.value = ""
}

function openDeleteConfirm() {
	if (!isEditing.value || isDefaultRole.value || saving.value || deleting.value) {
		return
	}
	deleteConfirmOpen.value = true
}

function closeDeleteConfirm() {
	if (!deleting.value) {
		deleteConfirmOpen.value = false
	}
}

async function submitForm() {
	if (saving.value || deleting.value) {
		return
	}
	formError.value = ""
	const editing = isEditing.value
	const cleanRoleName = String(form.role_name || "").trim()
	if (!editing && !cleanRoleName) {
		formError.value = t("roles.nameRequired")
		return
	}

	const isGlobal = isAdminProfile.value || Boolean(form.capabilities.can_manage_global_admin)
	const capabilitiesPayload = {}
	for (const key of CAPABILITY_KEYS) {
		if (isGlobal) {
			capabilitiesPayload[key] = 1
		} else if (isCashierProfile.value && key === "can_manage_global_admin") {
			capabilitiesPayload[key] = 0
		} else {
			capabilitiesPayload[key] = form.capabilities[key] ? 1 : 0
		}
	}

	const data = {
		role_name: editing ? form.role_name : cleanRoleName,
		notes: String(form.notes || "").trim(),
		is_cashier_role: isAdminProfile.value
			? 0
			: isCashierProfile.value
				? 1
				: form.is_cashier_role
					? 1
					: 0,
		allow_desk_access: isGlobal ? 1 : form.allow_desk_access ? 1 : 0,
		all_outlets: isGlobal ? 1 : 0,
		capabilities: capabilitiesPayload,
	}
	if (editing) {
		data.name = form.name
	}

	const reqSeq = sheetSeq
	const isCurrent = () => isMounted && sheetSeq === reqSeq
	saving.value = true
	try {
		const saved = await callMethod("ropi_pos_2.api.admin.save_role_profile", { data })
		if (!isCurrent()) {
			return
		}
		saving.value = false
		sheetSeq += 1
		sheetOpen.value = false
		if (!upsertProfile(saved)) {
			await loadProfiles()
		}
		emit("notice", { type: "success", message: t("roles.saved") })
		emit("changed", { action: editing ? "updated" : "created", profile: saved })
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrent()) {
			saving.value = false
		}
	}
}

async function confirmDelete() {
	if (!isEditing.value || isDefaultRole.value || saving.value || deleting.value) {
		return
	}
	const targetName = form.name
	const reqSeq = sheetSeq
	const isCurrent = () => isMounted && sheetSeq === reqSeq

	deleting.value = true
	formError.value = ""
	try {
		await callMethod("ropi_pos_2.api.admin.delete_role_profile", { name: targetName })
		if (!isCurrent()) {
			return
		}
		deleting.value = false
		deleteConfirmOpen.value = false
		sheetSeq += 1
		sheetOpen.value = false
		profiles.value = profiles.value.filter((row) => row.name !== targetName)
		emit("notice", { type: "success", message: t("roles.deleted") })
		emit("changed", { action: "deleted", name: targetName })
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		deleteConfirmOpen.value = false
		formError.value = error?.message || t("common.deleteFailed")
	} finally {
		if (isCurrent()) {
			deleting.value = false
		}
	}
}

defineExpose({
	openCreateSheet,
	reload: loadProfiles,
})

onMounted(() => {
	loadProfiles()
})

onBeforeUnmount(() => {
	isMounted = false
	loadSeq += 1
	sheetSeq += 1
})
</script>

<style scoped>
.roles-panel {
	display: flex;
	flex-direction: column;
	gap: 12px;
	min-width: 0;
}
.roles-toolbar {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	min-width: 0;
}
.roles-count {
	font-size: 13px;
	font-weight: 600;
	color: #475569;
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
.role-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.role-card:active {
	background: #f8fafc;
}
.role-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.role-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1;
}
.role-name-row {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.cell-primary {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.cell-meta {
	font-size: 12.5px;
	color: #475569;
	overflow-wrap: anywhere;
}
.role-chips {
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
	overflow-wrap: anywhere;
}
.meta-pill-primary {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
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
.action-btn,
.control-btn,
.field-control {
	min-height: 44px;
}
.control-btn {
	min-width: 44px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.role-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
	min-width: 0;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.form-textarea {
	min-height: 76px;
	resize: vertical;
	padding-top: 10px;
	padding-bottom: 10px;
}
.role-info-note {
	margin: 0;
	display: flex;
	align-items: flex-start;
	gap: 8px;
	padding: 10px 12px;
	border-radius: 10px;
	background: #f8fafc;
	color: #475569;
	font-size: 12.5px;
	line-height: 1.45;
}
.role-info-note.is-locked {
	background: #f0f7ff;
	color: #1e3a5f;
}
.role-info-icon {
	font-size: 18px;
	flex-shrink: 0;
	margin-top: 1px;
	color: #64748b;
}
.role-info-note.is-locked .role-info-icon {
	color: var(--primary, #0070cc);
}
.form-section {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-top: 16px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	min-width: 0;
}
.section-head {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
}
.section-title {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-meta {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
}
.cap-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 8px;
}
.cap-row,
.flag-row {
	display: flex;
	align-items: center;
	gap: 10px;
	min-height: 44px;
	padding: 8px 12px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	color: var(--v2-ink, #0f172a);
	font-size: 13.5px;
	font-weight: 500;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	min-width: 0;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.cap-row.is-checked {
	border-color: #bfdbfe;
	background: #f5f9ff;
}
.cap-row.is-disabled,
.flag-row.is-disabled {
	opacity: 0.68;
	cursor: not-allowed;
}
.cap-row input[type="checkbox"],
.flag-row input[type="checkbox"] {
	width: 18px;
	height: 18px;
	flex-shrink: 0;
	accent-color: var(--primary, #0070cc);
}
.cap-label {
	min-width: 0;
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.flags-stack {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (hover: hover) and (pointer: fine) {
	.role-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
	.cap-row:hover:not(.is-disabled),
	.flag-row:hover:not(.is-disabled) {
		border-color: #cbd5e1;
	}
}
@media (max-width: 640px) {
	.cap-grid {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 767px) {
	.field-control {
		font-size: 16px;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
