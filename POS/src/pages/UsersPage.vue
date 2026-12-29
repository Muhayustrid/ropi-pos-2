<template>
	<section class="master-page">
		<PageHeader title="users.title">
			<template #actions>
				<button
					v-if="isGlobalAdmin && activeTab === 'roles'"
					type="button"
					class="btn btn-primary action-btn"
					data-add-role
					@click="openCreateRoleSheet"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("roles.add") }}</span>
				</button>
				<button
					v-else
					type="button"
					class="btn btn-primary action-btn"
					data-add-user
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("users.add") }}</span>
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
			v-if="isGlobalAdmin"
			class="users-tabs"
			role="tablist"
			:aria-label="t('users.tabsLabel')"
		>
			<button
				type="button"
				role="tab"
				class="users-tab-btn"
				:class="{ active: activeTab === 'users' }"
				:aria-selected="String(activeTab === 'users')"
				data-users-tab="users"
				@click="selectTab('users')"
			>
				<span class="ms" aria-hidden="true">people</span>
				<span>{{ t("users.tabUsers") }}</span>
			</button>
			<button
				type="button"
				role="tab"
				class="users-tab-btn"
				:class="{ active: activeTab === 'roles' }"
				:aria-selected="String(activeTab === 'roles')"
				data-users-tab="roles"
				@click="selectTab('roles')"
			>
				<span class="ms" aria-hidden="true">admin_panel_settings</span>
				<span>{{ t("users.tabRoles") }}</span>
			</button>
		</div>

		<template v-if="activeTab === 'users' || !isGlobalAdmin">
		<FilterBar
			v-model:search="searchQuery"
			v-model:open="filterOpen"
			:placeholder="t('users.searchPlaceholder')"
			:filter-count="activeFilterCount"
			@apply="applyFilters"
			@reset="resetFilters"
		>
			<template #filters>
				<div class="filter-fields">
					<div class="form-field">
						<label for="users-filter-outlet" class="form-label">
							{{ t("users.filterOutlet") }}
						</label>
						<select
							id="users-filter-outlet"
							v-model="filterOutlet"
							class="form-input form-select field-control"
							data-filter-outlet
						>
							<option value="">{{ t("users.allOutletsFilter") }}</option>
							<option
								v-for="opt in availableOutlets"
								:key="opt.name"
								:value="opt.name"
							>
								{{ formatOptionLabel(`${opt.outlet_name} (${opt.outlet_code || opt.name})`, opt.is_active ?? 1) }}
							</option>
						</select>
					</div>
					<label for="users-filter-inactive" class="checkbox-control">
						<input
							id="users-filter-inactive"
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
					@click="loadUsers"
				>
					<span class="ms" aria-hidden="true">refresh</span>
				</button>
			</template>
		</FilterBar>

		<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
		<div v-else-if="!filteredUsers.length" class="panel-card">
			<EmptyState
				icon="people"
				:title="t('users.emptyTitle')"
				:message="t('users.emptyBody')"
			/>
		</div>
		<div v-else class="card-list">
			<article
				v-for="row in filteredUsers"
				:key="row.user"
				v-bind="userRowAttributes(row)"
				class="panel-card user-card"
				:class="{ 'is-inactive': !row.is_active }"
				tabindex="0"
				role="button"
				@click="openDetailDrawer(row)"
				@keydown.enter.prevent="openDetailDrawer(row)"
				@keydown.space.prevent="openDetailDrawer(row)"
			>
				<div class="user-main">
					<div class="user-name-row">
						<strong class="cell-primary">{{ row.full_name || row.user }}</strong>
						<StatusBadge
							v-if="row.is_self"
							:label="t('users.selfBadge')"
							tone="primary"
						/>
						<StatusBadge
							:label="row.is_active ? t('common.active') : t('common.inactive')"
							:tone="row.is_active ? 'success' : 'gray'"
						/>
					</div>
					<span class="cell-meta">{{ row.email || row.user }}</span>
					<div class="user-chips">
						<span class="meta-pill">{{ formatUserRole(row) }}</span>
						<StatusBadge
							v-if="row.all_outlets"
							:label="t('users.allOutletsBadge')"
							tone="primary"
						/>
						<span v-else-if="(row.outlets || []).length" class="meta-pill">
							{{ (row.outlets || []).join(", ") }}
						</span>
					</div>
				</div>
				<span class="row-chevron" aria-hidden="true">
					<span class="ms">chevron_right</span>
				</span>
			</article>
		</div>

		<SlideOverDrawer
			v-if="detailUser"
			data-user-detail-drawer
			size="medium"
			:title="t('users.detailTitle')"
			@close="closeDetailDrawer"
		>
			<div class="info-card">
				<div class="info-row">
					<span class="info-label">{{ t("common.status") }}</span>
					<span
						class="info-val info-status"
						:class="detailUser.is_active ? 'tone-success' : 'tone-muted'"
					>
						{{ detailUser.is_active ? t("common.active") : t("common.inactive") }}
					</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("users.fullNameLabel") }}</span>
					<span class="info-val info-val-inline">
						<span>{{ detailUser.full_name || detailUser.user }}</span>
						<StatusBadge
							v-if="detailUser.is_self"
							:label="t('users.selfBadge')"
							tone="primary"
						/>
					</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("users.emailLabel") }}</span>
					<span class="info-val">{{ detailUser.email || detailUser.user }}</span>
				</div>
				<div class="info-row">
					<span class="info-label">{{ t("users.roleLabel") }}</span>
					<span class="info-val">{{ formatUserRole(detailUser) }}</span>
				</div>
			</div>

			<div class="detail-section">
				<h3 class="detail-section-label">{{ t("users.colOutlets") }}</h3>
				<div v-if="detailUser.all_outlets">
					<StatusBadge :label="t('users.allOutletsBadge')" tone="primary" />
				</div>
				<ul v-else-if="(detailUser.outlets || []).length" class="outlet-chip-list">
					<li
						v-for="code in detailUser.outlets"
						:key="code"
						class="outlet-chip"
					>
						{{ formatOutletDisplay(code) }}
					</li>
				</ul>
				<p v-else class="field-hint">-</p>
			</div>

			<p v-if="!canManageRow(detailUser)" class="field-hint" data-user-readonly-hint>
				{{ t("users.readOnlyHint") }}
			</p>

			<template v-if="canManageRow(detailUser)" #footer>
				<button
					type="button"
					class="btn btn-primary drawer-action-btn"
					:data-edit-user="detailUser.user"
					@click="openEditDialog(detailUser)"
				>
					<span class="ms" aria-hidden="true">edit</span>
					<span>{{ t("users.edit") }}</span>
				</button>
				<button
					type="button"
					class="btn btn-secondary drawer-action-btn"
					:data-reset-user="detailUser.user"
					@click="openResetPasswordDialog(detailUser)"
				>
					<span class="ms" aria-hidden="true">key</span>
					<span>{{ t("users.resetPasswordAction") }}</span>
				</button>
			</template>
		</SlideOverDrawer>

		<SlideOverDrawer
			v-if="dialogOpen"
			data-user-form-drawer
			size="medium"
			:title="isEditing ? t('users.edit') : t('users.add')"
			:busy="saving"
			@close="closeDialog"
		>
			<form
				id="user-form"
				data-user-form
				class="dialog-form"
				@submit.prevent="submitUserForm"
			>
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-field">
					<label for="user-email" class="form-label">
						{{ t("users.emailLabel") }} <span class="required">*</span>
					</label>
					<input
						id="user-email"
						v-model="form.email"
						type="email"
						autocomplete="off"
						class="form-input field-control"
						data-user-email
						:disabled="isEditing"
						:placeholder="t('users.emailPlaceholder')"
					/>
				</div>

				<div class="form-field">
					<label for="user-full-name" class="form-label">
						{{ t("users.fullNameLabel") }} <span class="required">*</span>
					</label>
					<input
						id="user-full-name"
						v-model="form.full_name"
						type="text"
						class="form-input field-control"
						data-user-full-name
						:placeholder="t('users.fullNamePlaceholder')"
					/>
				</div>

				<template v-if="!isEditing">
					<div class="form-field">
						<label for="user-password" class="form-label">
							{{ t("users.passwordLabel") }} <span class="required">*</span>
						</label>
						<div class="password-field-wrap">
							<input
								id="user-password"
								v-model="form.password"
								:type="showCreatePassword ? 'text' : 'password'"
								autocomplete="new-password"
								class="form-input field-control password-input"
								data-user-password
								:placeholder="t('users.passwordPlaceholder')"
							/>
							<button
								type="button"
								class="btn btn-ghost btn-icon password-toggle-btn"
								data-toggle-create-password
								:aria-label="
									showCreatePassword
										? t('users.hidePassword')
										: t('users.showPassword')
								"
								:aria-pressed="showCreatePassword"
								:disabled="saving"
								@click="showCreatePassword = !showCreatePassword"
							>
								<span class="ms" aria-hidden="true">{{
									showCreatePassword ? "visibility_off" : "visibility"
								}}</span>
							</button>
						</div>
					</div>

					<div class="form-field">
						<label for="user-confirm-password" class="form-label">
							{{ t("users.confirmCreatePasswordLabel") }} <span class="required">*</span>
						</label>
						<div class="password-field-wrap">
							<input
								id="user-confirm-password"
								v-model="form.confirm_password"
								:type="showCreateConfirmPassword ? 'text' : 'password'"
								autocomplete="new-password"
								class="form-input field-control password-input"
								data-user-confirm-password
								:placeholder="t('users.confirmCreatePasswordPlaceholder')"
							/>
							<button
								type="button"
								class="btn btn-ghost btn-icon password-toggle-btn"
								data-toggle-create-confirm-password
								:aria-label="
									showCreateConfirmPassword
										? t('users.hidePassword')
										: t('users.showPassword')
								"
								:aria-pressed="showCreateConfirmPassword"
								:disabled="saving"
								@click="showCreateConfirmPassword = !showCreateConfirmPassword"
							>
								<span class="ms" aria-hidden="true">{{
									showCreateConfirmPassword ? "visibility_off" : "visibility"
								}}</span>
							</button>
						</div>
					</div>
				</template>

				<div v-else class="form-field">
					<label for="user-edit-password" class="form-label">
						{{ t("users.editPasswordOptionalLabel") }}
					</label>
					<div class="password-field-wrap">
						<input
							id="user-edit-password"
							v-model="form.password"
							:type="showEditPassword ? 'text' : 'password'"
							autocomplete="new-password"
							class="form-input field-control password-input"
							data-user-edit-password
							:placeholder="t('users.editPasswordOptionalPlaceholder')"
						/>
						<button
							type="button"
							class="btn btn-ghost btn-icon password-toggle-btn"
							data-toggle-edit-password
							:aria-label="
								showEditPassword
									? t('users.hidePassword')
									: t('users.showPassword')
							"
							:aria-pressed="showEditPassword"
							:disabled="saving"
							@click="showEditPassword = !showEditPassword"
						>
							<span class="ms" aria-hidden="true">{{
								showEditPassword ? "visibility_off" : "visibility"
							}}</span>
						</button>
					</div>
				</div>

				<div class="form-field">
					<label for="user-role" class="form-label">
						{{ t("users.roleLabel") }} <span class="required">*</span>
					</label>
					<select
						id="user-role"
						v-model="form.role_profile"
						class="form-input form-select field-control"
						data-user-role
						@change="handleRoleChange"
					>
						<option
							v-for="profile in allowedRoleProfiles"
							:key="profile.name"
							:value="profile.name"
						>
							{{ roleLabel(profile.role_name || profile.name) }}
						</option>
					</select>
					<span class="field-hint">{{ t("users.roleProfileHint") }}</span>
				</div>

				<div v-if="isEditing" class="form-field">
					<label
						for="user-is-active"
						class="checkbox-control"
						:class="{ 'is-disabled': cannotDeactivateSelf }"
					>
						<input
							id="user-is-active"
							v-model="form.is_active"
							type="checkbox"
							data-user-is-active
							:disabled="cannotDeactivateSelf"
						/>
						<span>{{ t("common.active") }}</span>
					</label>
				</div>

				<div
					v-if="isGlobalAdmin && selectedProfile?.all_outlets"
					class="form-field"
				>
					<label for="user-all-outlets" class="checkbox-control">
						<input
							id="user-all-outlets"
							v-model="form.all_outlets"
							type="checkbox"
							data-user-all-outlets
						/>
						<span>{{ t("users.allOutletsLabel") }}</span>
					</label>
				</div>

				<fieldset v-if="!form.all_outlets" class="outlet-fieldset">
					<legend class="form-label">
						{{ t("users.outletsLabel") }} <span class="required">*</span>
					</legend>
					<div v-if="availableOutlets.length" class="outlet-checkbox-list">
						<label
							v-for="opt in availableOutlets"
							:key="opt.name"
							:for="`user-outlet-${opt.name}`"
							class="checkbox-control outlet-checkbox-item"
						>
							<input
								:id="`user-outlet-${opt.name}`"
								v-model="form.outlets"
								type="checkbox"
								:value="opt.name"
								:data-user-outlet="opt.name"
							/>
							<span>{{ formatOptionLabel(`${opt.outlet_name} (${opt.outlet_code || opt.name})`, opt.is_active ?? 1) }}</span>
						</label>
					</div>
					<p v-else class="field-hint">{{ t("users.noOutletsAvailable") }}</p>
				</fieldset>
			</form>

			<template #footer>
				<div class="drawer-footer-row">
					<button
						type="button"
						class="btn btn-secondary drawer-action-btn"
						data-cancel-user
						:disabled="saving"
						@click="closeDialog"
					>
						{{ t("common.cancel") }}
					</button>
					<button
						type="submit"
						form="user-form"
						class="btn btn-primary drawer-action-btn"
						data-save-user
						:disabled="saving"
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
					</button>
				</div>
			</template>
		</SlideOverDrawer>

		<SlideOverDrawer
			v-if="resetTarget"
			data-reset-password-drawer
			size="medium"
			:title="t('users.resetPasswordTitle', { name: resetTarget.full_name || resetTarget.user })"
			:busy="resetting"
			@close="closeResetPasswordDialog"
		>
			<form
				id="reset-password-form"
				data-reset-password-form
				class="dialog-form"
				@submit.prevent="submitResetPassword"
			>
				<NoticeBanner
					type="info"
					:inline="true"
					:dismissible="false"
					:message="
						isResettingSelf
							? t('users.resetPasswordSelfHint')
							: t('users.resetPasswordHint')
					"
				/>
				<NoticeBanner
					v-if="resetError"
					type="error"
					:inline="true"
					:message="resetError"
					@close="resetError = ''"
				/>

				<div class="form-field">
					<label for="reset-new-password" class="form-label">
						{{ t("users.newPasswordLabel") }} <span class="required">*</span>
					</label>
					<div class="password-field-wrap">
						<input
							id="reset-new-password"
							v-model="resetForm.new_password"
							:type="showResetPassword ? 'text' : 'password'"
							autocomplete="new-password"
							class="form-input field-control password-input"
							data-reset-password-new
							:placeholder="t('users.passwordPlaceholder')"
						/>
						<button
							type="button"
							class="btn btn-ghost btn-icon password-toggle-btn"
							data-toggle-reset-password
							:aria-label="
								showResetPassword
									? t('users.hidePassword')
									: t('users.showPassword')
							"
							:aria-pressed="showResetPassword"
							:disabled="resetting"
							@click="showResetPassword = !showResetPassword"
						>
							<span class="ms" aria-hidden="true">{{
								showResetPassword ? "visibility_off" : "visibility"
							}}</span>
						</button>
					</div>
				</div>

				<div class="form-field">
					<label for="reset-confirm-password" class="form-label">
						{{ t("users.confirmPasswordLabel") }} <span class="required">*</span>
					</label>
					<div class="password-field-wrap">
						<input
							id="reset-confirm-password"
							v-model="resetForm.confirm_password"
							:type="showResetConfirmPassword ? 'text' : 'password'"
							autocomplete="new-password"
							class="form-input field-control password-input"
							data-reset-password-confirm
							:placeholder="t('users.passwordPlaceholder')"
						/>
						<button
							type="button"
							class="btn btn-ghost btn-icon password-toggle-btn"
							data-toggle-reset-confirm-password
							:aria-label="
								showResetConfirmPassword
									? t('users.hidePassword')
									: t('users.showPassword')
							"
							:aria-pressed="showResetConfirmPassword"
							:disabled="resetting"
							@click="showResetConfirmPassword = !showResetConfirmPassword"
						>
							<span class="ms" aria-hidden="true">{{
								showResetConfirmPassword ? "visibility_off" : "visibility"
							}}</span>
						</button>
					</div>
				</div>
			</form>

			<template #footer>
				<div class="drawer-footer-row">
					<button
						type="button"
						class="btn btn-secondary drawer-action-btn"
						:disabled="resetting"
						@click="closeResetPasswordDialog"
					>
						{{ t("common.cancel") }}
					</button>
					<button
						type="submit"
						form="reset-password-form"
						class="btn btn-primary drawer-action-btn"
						data-submit-reset-password
						:disabled="resetting"
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ resetting ? t("common.saving") : t("users.resetPasswordSubmit") }}</span>
					</button>
				</div>
			</template>
		</SlideOverDrawer>
		</template>

		<RoleProfilesPanel
			v-else
			ref="roleProfilesPanelRef"
			@changed="handleRoleProfilesChanged"
			@notice="handleRolePanelNotice"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { callGetMethod, callMethod } from "@/api/client"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SlideOverDrawer from "@/components/ui/SlideOverDrawer.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import RoleProfilesPanel from "@/components/users/RoleProfilesPanel.vue"
import { ROLE_ADMIN, ROLE_CASHIER, ROLE_MANAGER, ROLE_OUTLET_ADMIN } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { formatOptionLabel } from "@/utils/masterHelpers"

const MIN_PASSWORD_LEN = 8
const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/

const DEFAULT_ROLE_PROFILES = Object.freeze([
	{
		name: "Cashier",
		role_name: "Cashier",
		role_level: ROLE_CASHIER,
		all_outlets: false,
		allow_desk_access: false,
		is_default_role: true,
	},
	{
		name: "Admin Outlet",
		role_name: "Admin Outlet",
		role_level: ROLE_OUTLET_ADMIN,
		all_outlets: false,
		allow_desk_access: true,
		is_default_role: true,
	},
	{
		name: "Admin",
		role_name: "Admin",
		role_level: ROLE_ADMIN,
		all_outlets: true,
		allow_desk_access: true,
		is_default_role: true,
	},
])

const auth = useAuthStore()
const isGlobalAdmin = computed(() => Boolean(auth.isGlobalAdmin))
const canManageOutletUsers = computed(() => auth.hasCapability("can_manage_outlet_users"))

const activeTab = ref("users")
const roleProfilesPanelRef = ref(null)
const roleProfiles = ref([])

watch(isGlobalAdmin, (allowed) => {
	if (!allowed && activeTab.value !== "users") {
		activeTab.value = "users"
	}
})

const allowedRoleProfiles = computed(() => {
	if (roleProfiles.value.length > 0) {
		return roleProfiles.value
	}
	if (isGlobalAdmin.value) {
		return [...DEFAULT_ROLE_PROFILES]
	}
	return [DEFAULT_ROLE_PROFILES[0]]
})

const selectedProfile = computed(
	() =>
		allowedRoleProfiles.value.find((profile) => profile.name === form.role_profile) || null,
)

const users = ref([])
const outletOptions = ref([])
const searchQuery = ref("")
const filterOutlet = ref("")
const includeInactive = ref(false)
const filterOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const resetting = ref(false)
const dialogOpen = ref(false)
const formError = ref("")
const detailUser = ref(null)
const resetTarget = ref(null)
const resetError = ref("")
const showCreatePassword = ref(false)
const showCreateConfirmPassword = ref(false)
const showEditPassword = ref(false)
const showResetPassword = ref(false)
const showResetConfirmPassword = ref(false)
const notice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())
const resetForm = reactive({
	new_password: "",
	confirm_password: "",
})

let isMounted = true
let loadSeq = 0
let outletsLoadSeq = 0
let profilesLoadSeq = 0
let dialogSeq = 0
let resetSeq = 0

const isEditing = computed(() => Boolean(form.editingUser))
const isResettingSelf = computed(() => {
	if (!resetTarget.value) {
		return false
	}
	if (resetTarget.value.is_self) {
		return true
	}
	const currentUser = String(auth.user?.name || "").trim().toLowerCase()
	const targetUser = String(resetTarget.value.user || "").trim().toLowerCase()
	return Boolean(currentUser && targetUser && currentUser === targetUser)
})
const cannotDeactivateSelf = computed(
	() => Boolean(isEditing.value && form.editingIsSelf && !auth.user?.is_system_manager),
)
const availableOutlets = computed(() =>
	outletOptions.value.length ? outletOptions.value : auth.outlets || [],
)
const activeFilterCount = computed(
	() => (filterOutlet.value ? 1 : 0) + (includeInactive.value ? 1 : 0),
)

const filteredUsers = computed(() => {
	const keyword = searchQuery.value.trim().toLowerCase()
	if (!keyword) {
		return users.value
	}
	return users.value.filter((row) =>
		[row.full_name, row.email, row.user]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword)),
	)
})

const columns = computed(() => [
	{ key: "user", label: t("users.colUser") },
	{ key: "role_level", label: t("users.colRole"), width: "140px" },
	{ key: "outlets", label: t("users.colOutlets"), width: "240px" },
	{ key: "status", label: t("common.status"), width: "110px" },
])

function userRowAttributes(row) {
	return { "data-user-row": row.user }
}

function formatOutletDisplay(code) {
	const match = availableOutlets.value.find(
		(opt) => opt.name === code || opt.outlet_code === code,
	)
	if (!match) {
		return code
	}
	return `${match.outlet_name} (${match.outlet_code || match.name})`
}

function openDetailDrawer(row) {
	if (!row) {
		return
	}
	detailUser.value = row
}

function closeDetailDrawer() {
	detailUser.value = null
}

function emptyForm() {
	return {
		editingUser: "",
		editingIsSelf: false,
		email: "",
		full_name: "",
		password: "",
		confirm_password: "",
		role_profile: "Cashier",
		role_level: ROLE_CASHIER,
		all_outlets: false,
		outlets: [],
		is_active: true,
	}
}

function roleLabel(role) {
	if (!role) {
		return "-"
	}
	const key = `role.${role}`
	const translated = t(key)
	return translated === key ? role : translated
}

function formatUserRole(row) {
	if (!row) {
		return "-"
	}
	return roleLabel(row.role_profile || row.role_level)
}

function inferProfileNameFromRow(row) {
	if (row?.role_profile) {
		const exact = allowedRoleProfiles.value.find((p) => p.name === row.role_profile)
		if (exact) {
			return exact.name
		}
	}
	if (row?.role_level === ROLE_ADMIN && row?.all_outlets) {
		return "Admin"
	}
	if (row?.role_level === ROLE_OUTLET_ADMIN || row?.role_level === ROLE_ADMIN) {
		return "Admin Outlet"
	}
	if (row?.role_level === ROLE_CASHIER) {
		return "Cashier"
	}
	const byLevel = allowedRoleProfiles.value.find((p) => p.role_level === row?.role_level)
	return byLevel?.name || allowedRoleProfiles.value[0]?.name || "Cashier"
}

function canManageRow(row) {
	if (!row) {
		return false
	}
	const targetLower = String(row.user || "").trim().toLowerCase()
	if (
		!auth.user?.is_system_manager &&
		(targetLower === "administrator" || Boolean(row.is_system_manager))
	) {
		return false
	}
	if (isGlobalAdmin.value) {
		return true
	}
	if (!canManageOutletUsers.value || row.is_self || row.all_outlets) {
		return false
	}
	if (row.role_profile) {
		return allowedRoleProfiles.value.some((profile) => profile.name === row.role_profile)
	}
	return row.role_level === ROLE_CASHIER || row.role_level === ROLE_MANAGER
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function selectTab(tab) {
	if (tab === "roles" && !isGlobalAdmin.value) {
		return
	}
	if (activeTab.value === tab) {
		return
	}
	activeTab.value = tab
	if (tab === "roles") {
		detailUser.value = null
	}
}

function openCreateRoleSheet() {
	roleProfilesPanelRef.value?.openCreateSheet()
}

function handleRolePanelNotice(payload) {
	if (payload?.message) {
		setNotice(payload.type || "info", payload.message)
	}
}

async function handleRoleProfilesChanged() {
	await loadRoleProfiles()
}

function resetPasswordVisibility() {
	showCreatePassword.value = false
	showCreateConfirmPassword.value = false
	showEditPassword.value = false
	showResetPassword.value = false
	showResetConfirmPassword.value = false
}

function clearFormPassword() {
	form.password = ""
	form.confirm_password = ""
}

function clearResetPasswords() {
	resetForm.new_password = ""
	resetForm.confirm_password = ""
}

function handleRoleChange() {
	const profile = selectedProfile.value
	if (!profile) {
		form.all_outlets = false
		return
	}
	form.role_level = profile.role_level || ROLE_CASHIER
	if (isGlobalAdmin.value && profile.all_outlets) {
		form.all_outlets = true
	} else {
		form.all_outlets = false
	}
}

async function loadRoleProfiles() {
	const seq = ++profilesLoadSeq
	try {
		const rows = await callGetMethod("ropi_pos_2.api.admin.list_role_profiles")
		if (!isMounted || seq !== profilesLoadSeq) {
			return
		}
		roleProfiles.value = Array.isArray(rows) ? rows : []
	} catch {
		if (!isMounted || seq !== profilesLoadSeq) {
			return
		}
		roleProfiles.value = []
	}
}

function applyFilters() {
	filterOpen.value = false
	loadUsers()
}

function resetFilters() {
	searchQuery.value = ""
	filterOutlet.value = ""
	includeInactive.value = false
	filterOpen.value = false
	loadUsers()
}

async function loadOutlets() {
	const seq = ++outletsLoadSeq
	try {
		const rows = await callMethod("ropi_pos_2.api.admin.list_outlets", {
			include_inactive: 1,
		})
		if (!isMounted || seq !== outletsLoadSeq) {
			return
		}
		outletOptions.value = Array.isArray(rows) ? rows : []
	} catch {
		if (!isMounted || seq !== outletsLoadSeq) {
			return
		}
		outletOptions.value = []
	}
}

async function loadUsers() {
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.admin.list_users", {
			outlet: filterOutlet.value || null,
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (!isMounted || seq !== loadSeq) {
			return
		}
		users.value = Array.isArray(rows) ? rows : []
		if (detailUser.value) {
			detailUser.value =
				users.value.find((row) => row.user === detailUser.value.user) || null
		}
	} catch (error) {
		if (!isMounted || seq !== loadSeq) {
			return
		}
		setNotice("error", error?.message || t("common.loadFailed"))
	} finally {
		if (isMounted && seq === loadSeq) {
			loading.value = false
		}
	}
}

function openCreateDialog() {
	dialogSeq += 1
	detailUser.value = null
	resetTarget.value = null
	formError.value = ""
	resetPasswordVisibility()
	Object.assign(form, emptyForm())
	const defaultProfile =
		allowedRoleProfiles.value.find((p) => p.name === "Cashier") || allowedRoleProfiles.value[0]
	form.role_profile = defaultProfile?.name || "Cashier"
	form.role_level = defaultProfile?.role_level || ROLE_CASHIER
	form.all_outlets = Boolean(isGlobalAdmin.value && defaultProfile?.all_outlets)
	if (availableOutlets.value.length === 1) {
		form.outlets = [availableOutlets.value[0].name]
	}
	dialogOpen.value = true
}

function openEditDialog(row) {
	if (!canManageRow(row)) {
		return
	}
	dialogSeq += 1
	detailUser.value = null
	resetTarget.value = null
	formError.value = ""
	resetPasswordVisibility()
	const profileName = inferProfileNameFromRow(row)
	const matched = allowedRoleProfiles.value.find((p) => p.name === profileName)
	Object.assign(form, {
		editingUser: row.user,
		editingIsSelf: Boolean(row.is_self),
		email: row.email || row.user,
		full_name: row.full_name || "",
		password: "",
		confirm_password: "",
		role_profile: profileName,
		role_level: matched?.role_level || row.role_level || ROLE_CASHIER,
		all_outlets: Boolean(isGlobalAdmin.value && row.all_outlets && matched?.all_outlets),
		outlets: Array.isArray(row.outlets) ? [...row.outlets] : [],
		is_active: Boolean(row.is_active),
	})
	dialogOpen.value = true
}

function closeDialog() {
	if (!saving.value) {
		dialogSeq += 1
		clearFormPassword()
		resetPasswordVisibility()
		dialogOpen.value = false
		formError.value = ""
	}
}

async function submitUserForm() {
	if (saving.value) {
		return
	}
	formError.value = ""
	const creating = !isEditing.value
	const cleanEmail = String(form.email || "").trim().toLowerCase()
	const cleanFullName = String(form.full_name || "").trim()
	const rawPassword = form.password
	const rawConfirmPassword = form.confirm_password

	if (creating && !cleanEmail) {
		formError.value = t("users.emailRequired")
		return
	}
	if (creating && !EMAIL_PATTERN.test(cleanEmail)) {
		formError.value = t("users.emailInvalid")
		return
	}
	if (!cleanFullName) {
		formError.value = t("users.fullNameRequired")
		return
	}
	if (creating && (!rawPassword.trim() || rawPassword.length < MIN_PASSWORD_LEN)) {
		formError.value = t("users.passwordMinLength")
		return
	}
	if (creating && rawPassword !== rawConfirmPassword) {
		formError.value = t("users.passwordMismatch")
		return
	}
	if (!creating && rawPassword !== "" && (!rawPassword.trim() || rawPassword.length < MIN_PASSWORD_LEN)) {
		formError.value = t("users.passwordMinLength")
		return
	}
	if (!creating && cannotDeactivateSelf.value && !form.is_active) {
		formError.value = t("users.cannotDeactivateSelf")
		return
	}
	const profile = selectedProfile.value
	if (!profile) {
		return
	}
	const useAllOutlets = Boolean(isGlobalAdmin.value && profile.all_outlets && form.all_outlets)
	const selectedOutlets = useAllOutlets ? [] : [...new Set(form.outlets.filter(Boolean))]
	if (!useAllOutlets && !selectedOutlets.length) {
		formError.value = t("users.outletsRequired")
		return
	}

	const reqDialogSeq = dialogSeq
	const targetUser = form.editingUser
	const isCurrent = () => isMounted && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		if (creating) {
			await callMethod("ropi_pos_2.api.admin.create_user", {
				email: cleanEmail,
				full_name: cleanFullName,
				password: rawPassword,
				role_profile: profile.name,
				role_level: profile.role_level,
				all_outlets: useAllOutlets ? 1 : 0,
				outlets: selectedOutlets,
			})
		} else {
			const payload = {
				user: targetUser,
				full_name: cleanFullName,
				role_profile: profile.name,
				role_level: profile.role_level,
				outlets: selectedOutlets,
				is_active: form.is_active ? 1 : 0,
			}
			if (isGlobalAdmin.value) {
				payload.all_outlets = useAllOutlets ? 1 : 0
			}
			if (rawPassword !== "") {
				payload.new_password = rawPassword
			}
			await callMethod("ropi_pos_2.api.admin.update_user", payload)
		}
		clearFormPassword()
		resetPasswordVisibility()
		if (!isCurrent()) {
			return
		}
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		setNotice(
			"success",
			creating
				? t("users.created", { name: cleanFullName })
				: t("users.updated", { name: cleanFullName }),
		)
		await loadUsers()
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

function openResetPasswordDialog(row) {
	if (!canManageRow(row)) {
		return
	}
	resetSeq += 1
	detailUser.value = null
	dialogOpen.value = false
	clearResetPasswords()
	resetPasswordVisibility()
	resetError.value = ""
	resetTarget.value = row
}

function closeResetPasswordDialog() {
	if (!resetting.value) {
		resetSeq += 1
		clearResetPasswords()
		resetPasswordVisibility()
		resetError.value = ""
		resetTarget.value = null
	}
}

async function submitResetPassword() {
	if (!resetTarget.value || resetting.value) {
		return
	}
	resetError.value = ""
	const newPassword = resetForm.new_password
	const confirmPassword = resetForm.confirm_password

	if (!newPassword.trim() || newPassword.length < MIN_PASSWORD_LEN) {
		resetError.value = t("users.passwordMinLength")
		return
	}
	if (newPassword !== confirmPassword) {
		resetError.value = t("users.passwordMismatch")
		return
	}

	const reqSeq = resetSeq
	const target = resetTarget.value
	const isCurrent = () => isMounted && resetSeq === reqSeq

	resetting.value = true
	try {
		await callMethod("ropi_pos_2.api.admin.reset_user_password", {
			user: target.user,
			new_password: newPassword,
		})
		clearResetPasswords()
		resetPasswordVisibility()
		if (!isCurrent()) {
			return
		}
		resetting.value = false
		resetSeq += 1
		resetTarget.value = null
		setNotice(
			"success",
			t("users.resetPasswordSuccess", { name: target.full_name || target.user }),
		)
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		resetError.value = error?.message || t("users.resetPasswordFailed")
	} finally {
		if (isCurrent()) {
			resetting.value = false
		}
	}
}

onMounted(() => {
	loadRoleProfiles()
	loadOutlets()
	loadUsers()
})

onBeforeUnmount(() => {
	isMounted = false
	loadSeq += 1
	outletsLoadSeq += 1
	profilesLoadSeq += 1
	dialogSeq += 1
	resetSeq += 1
	clearFormPassword()
	clearResetPasswords()
	resetPasswordVisibility()
})
</script>

<style scoped>
.master-page {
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
.users-tabs {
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
.users-tab-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 38px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	white-space: nowrap;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.users-tab-btn .ms {
	font-size: 18px;
	flex-shrink: 0;
}
.users-tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.users-tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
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
.filter-fields {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.user-card {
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
.user-card:active {
	background: #f8fafc;
}
.user-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.user-card.is-inactive {
	opacity: 0.72;
}
.user-main {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1;
}
.user-name-row {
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
.user-chips {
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
.checkbox-control,
.field-control {
	min-height: 40px;
}
.control-btn {
	min-width: 40px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.info-card {
	background: #f8fafc;
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.info-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	font-size: 13.5px;
}
.info-label {
	color: #475569;
	flex-shrink: 0;
}
.info-val {
	color: #0f172a;
	font-weight: 600;
	text-align: right;
	word-break: break-word;
}
.info-val-inline {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	gap: 6px;
	flex-wrap: wrap;
}
.info-status.tone-success {
	color: #15803d;
}
.info-status.tone-muted {
	color: #475569;
}
.detail-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.detail-section-label {
	margin: 0;
	font-size: 13px;
	font-weight: 600;
	color: #475569;
}
.outlet-chip-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
}
.outlet-chip {
	padding: 5px 10px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #0f172a;
	font-size: 12.5px;
	font-weight: 600;
}
.drawer-action-btn {
	width: 100%;
	min-height: 44px;
	justify-content: center;
	font-size: 14px;
	font-weight: 600;
	border-radius: 10px;
}
.drawer-action-btn .ms {
	font-size: 18px;
}
.drawer-footer-row {
	display: flex;
	align-items: center;
	gap: 10px;
}
.drawer-footer-row > .drawer-action-btn {
	flex: 1 1 0;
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
.password-field-wrap {
	position: relative;
	display: flex;
	align-items: center;
}
.password-input {
	width: 100%;
	padding-right: 48px;
}
.password-toggle-btn {
	position: absolute;
	right: 4px;
	top: 50%;
	transform: translateY(-50%);
	width: 36px;
	height: 36px;
	min-width: 36px;
	min-height: 36px;
	padding: 0;
	border: 0;
	background: transparent;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: var(--v2-muted, #64748b);
	touch-action: manipulation;
	border-radius: 6px;
}
.password-toggle-btn::before {
	content: "";
	position: absolute;
	inset: -4px;
}
.password-toggle-btn .ms {
	font-size: 20px;
}
.password-toggle-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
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
.checkbox-control.is-disabled {
	opacity: 0.6;
	cursor: not-allowed;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.outlet-fieldset {
	margin: 0;
	padding: 12px 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.outlet-checkbox-list {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.outlet-checkbox-item {
	min-width: 0;
}
.field-hint {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
}
@media (hover: hover) and (pointer: fine) {
	.user-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
	.password-toggle-btn:hover:not(:disabled) {
		color: var(--v2-ink, #0f172a);
	}
}
@media (max-width: 767px) {
	.users-tabs {
		width: 100%;
	}
	.users-tab-btn {
		flex: 1 1 0;
		min-width: 0;
		min-height: 44px;
		padding: 0 10px;
	}
	.action-btn,
	.control-btn,
	.checkbox-control,
	.field-control {
		min-height: 44px;
	}
	.field-control {
		font-size: 16px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
