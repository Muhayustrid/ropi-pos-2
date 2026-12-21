<template>
	<div
		class="shell-root"
		:class="{
			'template-application': route.name === 'Cashier',
			'is-cashier-route': route.name === 'Cashier',
		}"
	>
		<div
			v-if="drawerOpen"
			class="shell-overlay"
			aria-hidden="true"
			@click="closeDrawer"
		/>

		<aside
			id="sidebar"
			class="shell-sidebar"
			:class="{ open: drawerOpen }"
			:inert="isMobileDrawerClosed || undefined"
			:aria-label="t('shell.mainNav')"
		>
			<div class="shell-brand">
				<router-link to="/" class="shell-brand-link" @click="closeDrawer">
					<img
						v-if="auth.settings.app_logo"
						:src="auth.settings.app_logo"
						:alt="appName"
						class="shell-brand-logo"
					/>
					<div v-else class="shell-brand-fallback" aria-hidden="true">
						<span class="ms">point_of_sale</span>
					</div>
					<div class="shell-brand-copy">
						<strong class="shell-brand-name">{{ appName }}</strong>
						<span class="shell-brand-sub">{{ t("shell.brandSubtitle") }}</span>
					</div>
				</router-link>
				<button
					type="button"
					class="btn btn-ghost btn-icon shell-drawer-close"
					:aria-label="t('shell.closeMenu')"
					@click="closeDrawer"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>

			<nav id="sidebar-nav" class="shell-nav">
				<div
					v-for="group in visibleNavGroups"
					:key="group.key"
					class="shell-nav-group"
				>
					<div class="sidebar-section-label">{{ group.label }}</div>
					<router-link
						v-for="item in group.items"
						:key="item.path"
						:to="item.path"
						class="nav-item shell-nav-link"
						:class="{ active: isActivePath(item.path) }"
						@click="closeDrawer"
					>
						<span class="ms nav-ico" aria-hidden="true">{{ item.icon }}</span>
						<span class="shell-nav-text">{{ item.title }}</span>
					</router-link>
				</div>
			</nav>
		</aside>

		<div id="main-wrapper" class="shell-main-wrapper">
			<header id="app-header" class="shell-header">
				<div class="shell-header-left">
					<button
						type="button"
						class="btn btn-ghost btn-icon shell-menu-btn"
						data-mobile-menu-toggle
						:aria-expanded="String(drawerOpen)"
						aria-controls="sidebar"
						:aria-label="drawerOpen ? t('shell.closeMenu') : t('shell.openMenu')"
						@click="toggleDrawer"
					>
						<span class="ms" aria-hidden="true">menu</span>
					</button>

					<select
						v-if="auth.outlets.length"
						class="form-input form-select shell-outlet-select"
						data-outlet-switcher
						:value="selectedOutlet"
						:disabled="switchingOutlet"
						:aria-label="t('shell.outletSwitcher')"
						@change="handleOutletChange"
					>
						<option
							v-for="outlet in auth.outlets"
							:key="outlet.name"
							:value="outlet.name"
						>
							{{ formatOutletLabel(outlet) }}
						</option>
					</select>

					<span
						v-if="isTrainingOutlet"
						class="shell-training-badge"
						role="status"
						data-training-badge
						:aria-label="t('shell.trainingBadge')"
					>
						<span class="ms" aria-hidden="true">warning</span>
						<span class="shell-training-text-full">{{ t("shell.trainingBadge") }}</span>
						<span class="shell-training-text-short" aria-hidden="true">{{
							t("shell.trainingBadgeShort")
						}}</span>
					</span>
				</div>

				<div class="shell-header-right">
					<button
						type="button"
						class="shell-shift-pill"
						:class="auth.activeShift ? 'is-open' : 'is-closed'"
						data-shift-pill
						:disabled="!auth.activeOutlet"
						:aria-label="shiftPillAriaLabel"
						@click="openShiftDialog"
					>
						<span class="ms" aria-hidden="true">schedule</span>
						<span class="shell-shift-label-full">{{ shiftPillText }}</span>
						<span class="shell-shift-label-short">{{ shiftPillShortText }}</span>
					</button>

					<div ref="userMenuWrap" class="shell-user-wrap">
						<button
							type="button"
							class="btn btn-ghost shell-user-btn"
							data-user-menu-toggle
							:aria-expanded="String(userMenuOpen)"
							aria-haspopup="menu"
							:aria-label="t('shell.userMenu')"
							@click="userMenuOpen = !userMenuOpen"
						>
							<img
								v-if="auth.user?.user_image"
								:src="auth.user.user_image"
								:alt="userDisplayName"
								class="shell-user-avatar-img"
							/>
							<span v-else class="shell-user-avatar" aria-hidden="true">
								{{ userInitials }}
							</span>
							<span class="shell-user-meta">
								<strong>{{ userDisplayName }}</strong>
								<small>{{ roleLabel }}</small>
							</span>
							<span class="ms shell-user-chevron" aria-hidden="true">
								expand_more
							</span>
						</button>

						<div
							v-if="userMenuOpen"
							class="shell-user-dropdown"
							role="menu"
							data-user-menu
						>
							<div class="shell-user-dropdown-head">
								<strong>{{ userDisplayName }}</strong>
								<small>{{ auth.user?.email || auth.user?.name }}</small>
								<span class="badge badge-info">{{ roleLabel }}</span>
							</div>
							<button
								type="button"
								class="shell-logout-btn"
								role="menuitem"
								data-logout-btn
								:disabled="loggingOut"
								@click="handleLogout"
							>
								<span class="ms" aria-hidden="true">logout</span>
								<span>{{
									loggingOut ? t("shell.loggingOut") : t("shell.logout")
								}}</span>
							</button>
						</div>
					</div>
				</div>
			</header>

			<div v-if="shellError" class="shell-notice-bar">
				<NoticeBanner
					type="error"
					:inline="true"
					:message="shellError"
					@close="shellError = ''"
				/>
			</div>

			<main class="shell-content">
				<slot />
			</main>
		</div>

		<ShiftActionDialogs
			v-model:open="shiftDialogOpen"
			:mode="shiftDialogMode"
			:outlet="selectedOutlet"
			:shift="shiftDialogTarget"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { appRoutes } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, t } from "@/utils/i18n"

const NAV_GROUP_ORDER = [
	"TRANSAKSI",
	"STOK & BELANJA",
	"KEUANGAN & LAPORAN",
	"KATALOG",
	"ADMIN",
]

const ROUTE_ICONS = {
	Cashier: "point_of_sale",
	Transactions: "receipt_long",
	Customers: "people",
	InventoryStock: "inventory_2",
	InventoryEntries: "swap_horiz",
	PurchasingOrders: "assignment",
	PurchasingReceipts: "local_shipping",
	PurchasingPayables: "payments",
	PurchasingSuppliers: "store",
	FinanceExpenses: "account_balance_wallet",
	ReportsSales: "monitoring",
	ReportsStock: "analytics",
	ReportsShifts: "history",
	ReportsOutlets: "dashboard",
	CatalogProducts: "inventory",
	CatalogTaxonomy: "category",
	CatalogPackages: "shopping_bag",
	CatalogPayments: "credit_card",
	Promotions: "sell",
	Outlets: "storefront",
	Users: "group",
	Settings: "settings",
}

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const drawerMedia = globalThis.matchMedia?.("(max-width: 1023px)")
const isMobileViewport = ref(Boolean(drawerMedia?.matches))
const isMobileDrawerClosed = computed(
	() => isMobileViewport.value && !drawerOpen.value,
)
const drawerOpen = ref(false)
const userMenuOpen = ref(false)
const shiftDialogOpen = ref(false)
const shiftDialogMode = ref("open")
const shiftDialogTarget = ref(null)
const switchingOutlet = ref(false)
const loggingOut = ref(false)
const shellError = ref("")
const userMenuWrap = ref(null)

const appName = computed(() => auth.settings.app_name || t("app.defaultName"))
const selectedOutlet = computed(() => auth.activeOutlet?.name || "")
const isTrainingOutlet = computed(() =>
	Boolean(Number(auth.activeOutlet?.is_training)),
)
const userDisplayName = computed(
	() => auth.user?.full_name || auth.user?.name || "",
)
const roleLabel = computed(() => {
	const role = auth.roleLevel
	if (!role) {
		return ""
	}
	const key = `role.${role}`
	const translated = t(key)
	return translated === key ? role : translated
})
const userInitials = computed(() => {
	const parts = userDisplayName.value.trim().split(/\s+/).filter(Boolean)
	if (!parts.length) {
		return "U"
	}
	return parts
		.slice(0, 2)
		.map((part) => part[0].toUpperCase())
		.join("")
})
const shiftPillText = computed(() => {
	const shift = auth.activeShift
	if (!shift) {
		return t("shell.shiftClosed")
	}
	const label = shift.shift_label || t("shell.shiftDefaultLabel")
	const openedAt = formatDateTime(shift.opened_at)
	return openedAt
		? t("shell.shiftOpenWithTime", { label, time: openedAt })
		: t("shell.shiftOpen", { label })
})
const shiftPillShortText = computed(() =>
	auth.activeShift ? t("shell.shiftActiveShort") : t("shell.shiftOpenShort"),
)
const shiftPillAriaLabel = computed(() => {
	if (!auth.activeShift) {
		return t("shell.shiftOpenActionAria")
	}
	const label = auth.activeShift.shift_label || t("shell.shiftDefaultLabel")
	return t("shell.shiftCloseActionAria", { label })
})

// Derive navigation directly from router definitions to keep paths, labels, and role gates in sync.
const visibleNavGroups = computed(() =>
	NAV_GROUP_ORDER.map((groupKey) => {
		const items = appRoutes
			.filter(
				(entry) =>
					!entry.meta?.public &&
					entry.meta?.group === groupKey &&
					auth.canAccess(entry.meta?.roles),
			)
			.map((entry) => ({
				path: entry.path,
				title: entry.meta.title,
				icon: ROUTE_ICONS[entry.name] || "dashboard",
			}))
		return { key: groupKey, label: groupKey, items }
	}).filter((group) => group.items.length > 0),
)

watch(
	() => route.fullPath,
	() => {
		drawerOpen.value = false
		userMenuOpen.value = false
	},
)

watch(shiftDialogOpen, (isOpen) => {
	if (!isOpen) {
		shiftDialogTarget.value = null
	}
})

watch(selectedOutlet, () => {
	closeShiftDialog()
})

function openShiftDialog() {
	if (!auth.activeOutlet) {
		return
	}
	// Snapshot target shift so clearing auth.activeShift on close does not collapse props mid-dialog.
	shiftDialogTarget.value = auth.activeShift ? { ...auth.activeShift } : null
	shiftDialogMode.value = auth.activeShift ? "close" : "open"
	shiftDialogOpen.value = true
}

function closeShiftDialog() {
	shiftDialogOpen.value = false
	shiftDialogTarget.value = null
}

function isActivePath(path) {
	if (path === "/") {
		return route.path === "/"
	}
	return route.path === path || route.path.startsWith(`${path}/`)
}

function formatOutletLabel(outlet) {
	const base = outlet.outlet_name || outlet.name
	return Number(outlet.is_training)
		? `${base} ${t("shell.outletTrainingSuffix")}`
		: base
}

function toggleDrawer() {
	drawerOpen.value = !drawerOpen.value
}

function closeDrawer() {
	drawerOpen.value = false
}

async function handleOutletChange(event) {
	const nextOutlet = event.target.value
	if (!nextOutlet || nextOutlet === selectedOutlet.value) {
		return
	}
	switchingOutlet.value = true
	shellError.value = ""
	try {
		await auth.switchOutlet(nextOutlet)
	} catch (error) {
		shellError.value = error?.message || t("shell.switchOutletError")
		event.target.value = selectedOutlet.value
	} finally {
		switchingOutlet.value = false
	}
}

async function handleLogout() {
	if (loggingOut.value) {
		return
	}
	loggingOut.value = true
	userMenuOpen.value = false
	closeShiftDialog()
	try {
		await auth.logout()
	} catch {
		// Session state is already cleared by auth.logout() finally block.
	} finally {
		loggingOut.value = false
		await router.replace("/login")
	}
}

function onPointerDown(event) {
	if (
		userMenuOpen.value &&
		userMenuWrap.value &&
		!userMenuWrap.value.contains(event.target)
	) {
		userMenuOpen.value = false
	}
}

function onKeydown(event) {
	if (event.key !== "Escape") {
		return
	}
	if (userMenuOpen.value) {
		userMenuOpen.value = false
		return
	}
	if (drawerOpen.value) {
		drawerOpen.value = false
	}
}

function onDrawerViewportChange(event) {
	isMobileViewport.value = event.matches
}

onMounted(() => {
	drawerMedia?.addEventListener?.("change", onDrawerViewportChange)
	document.addEventListener("pointerdown", onPointerDown)
	document.addEventListener("keydown", onKeydown)
})

onBeforeUnmount(() => {
	drawerMedia?.removeEventListener?.("change", onDrawerViewportChange)
	document.removeEventListener("pointerdown", onPointerDown)
	document.removeEventListener("keydown", onKeydown)
})
</script>

<style scoped>
.shell-root {
	min-height: 100vh;
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
}
/* Keep mobile drawer above header (app.css:1506 sets #app-header to z-index 90 on <=1023px). */
.shell-overlay {
	position: fixed;
	inset: 0;
	z-index: 95;
	background: rgba(15, 23, 42, 0.45);
}
#sidebar.shell-sidebar {
	z-index: 100;
}
.shell-brand {
	height: var(--header-height, 64px);
	padding: 0 16px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	flex-shrink: 0;
}
.shell-brand-link {
	display: flex;
	align-items: center;
	gap: 10px;
	min-width: 0;
	text-decoration: none;
	color: inherit;
}
.shell-brand-logo,
.shell-brand-fallback {
	width: 38px;
	height: 38px;
	border-radius: 10px;
	flex-shrink: 0;
}
.shell-brand-logo {
	object-fit: contain;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	padding: 2px;
}
.shell-brand-fallback {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.shell-brand-copy {
	display: flex;
	flex-direction: column;
	min-width: 0;
}
.shell-brand-name {
	font-size: 15px;
	font-weight: 800;
	line-height: 1.15;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.shell-brand-sub {
	font-size: 9.5px;
	font-weight: 700;
	letter-spacing: 0.08em;
	color: var(--primary, #0070cc);
	white-space: nowrap;
}
/* Match #app-header button specificity in posnext.css so desktop hides the drawer toggle. */
#sidebar .shell-drawer-close,
#app-header .shell-menu-btn {
	display: none;
	min-width: 44px;
	min-height: 44px;
	justify-content: center;
}
.shell-nav {
	flex: 1;
	overflow-y: auto;
	padding: 8px 12px 24px;
}
.shell-nav-link {
	min-height: 40px;
	margin-bottom: 2px;
}
.shell-nav-text {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.shell-header {
	justify-content: space-between;
	gap: 12px;
	padding: 0 20px;
	border-color: var(--v2-border, #e8eef6);
}
.shell-header-left,
.shell-header-right {
	display: flex;
	align-items: center;
	gap: 10px;
	min-width: 0;
}
.shell-header-left {
	flex: 1 1 auto;
}
.shell-header-right {
	flex-shrink: 0;
}
.shell-outlet-select {
	width: auto;
	min-width: 170px;
	max-width: 280px;
	min-height: 40px;
	height: 40px;
	padding: 0 34px 0 12px;
	font-size: 13px;
	font-weight: 600;
	border-color: var(--v2-border, #e8eef6);
}
.shell-training-badge {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 6px 10px;
	border-radius: 999px;
	background: #fef3c7;
	border: 1px solid #fcd34d;
	color: #92400e;
	font-size: 11px;
	font-weight: 800;
	letter-spacing: 0.04em;
	white-space: nowrap;
}
.shell-training-badge .ms {
	font-size: 15px;
}
.shell-training-text-short {
	display: none;
}
.shell-shift-pill {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-height: 40px;
	padding: 0 12px;
	border-radius: 999px;
	font: inherit;
	font-size: 12px;
	font-weight: 600;
	white-space: nowrap;
	font-variant-numeric: tabular-nums;
	cursor: pointer;
}
.shell-shift-pill:disabled {
	opacity: 0.6;
	cursor: not-allowed;
}
.shell-shift-label-short {
	display: none;
}
.shell-shift-pill .ms {
	font-size: 16px;
}
.shell-shift-pill.is-open {
	background: #ecfdf3;
	border: 1px solid #bbf7d0;
	color: #15803d;
}
.shell-shift-pill.is-closed {
	background: #f1f5f9;
	border: 1px solid var(--v2-border, #e8eef6);
	color: var(--v2-muted, #64748b);
}
.shell-user-wrap {
	position: relative;
}
.shell-user-btn {
	min-height: 40px;
	padding: 4px 10px 4px 6px;
	gap: 8px;
	color: var(--v2-ink, #0f172a);
}
.shell-user-avatar,
.shell-user-avatar-img {
	width: 32px;
	height: 32px;
	border-radius: 999px;
	flex-shrink: 0;
}
.shell-user-avatar {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	font-size: 12px;
	font-weight: 800;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.shell-user-avatar-img {
	object-fit: cover;
}
.shell-user-meta {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	line-height: 1.15;
	text-align: left;
}
.shell-user-meta strong {
	font-size: 12.5px;
	font-weight: 700;
}
.shell-user-meta small {
	font-size: 11px;
	color: var(--v2-muted, #64748b);
}
.shell-user-chevron {
	font-size: 18px;
	color: var(--v2-muted, #64748b);
}
.shell-user-dropdown {
	position: absolute;
	right: 0;
	top: calc(100% + 8px);
	width: 240px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	box-shadow: 0 12px 32px rgba(15, 23, 42, 0.14);
	padding: 8px;
	z-index: 40;
}
.shell-user-dropdown-head {
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 4px;
	padding: 8px 10px 10px;
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	margin-bottom: 6px;
}
.shell-user-dropdown-head strong {
	font-size: 13px;
}
.shell-user-dropdown-head small {
	font-size: 11.5px;
	color: var(--v2-muted, #64748b);
	overflow-wrap: anywhere;
}
.shell-logout-btn {
	width: 100%;
	min-height: 40px;
	padding: 0 10px;
	border: 0;
	border-radius: 10px;
	background: transparent;
	color: #b91c1c;
	font: inherit;
	font-size: 13px;
	font-weight: 600;
	display: flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
}
.shell-logout-btn:hover {
	background: #fef2f2;
}
.shell-notice-bar {
	padding: 12px 20px 0;
}
.shell-content {
	flex: 1;
	min-width: 0;
	padding: 20px;
}
@media (max-width: 1023px) {
	#sidebar.shell-sidebar {
		top: 0;
		height: 100vh;
		height: 100dvh;
		z-index: 100;
		transform: translateX(-100%);
		visibility: hidden;
	}
	#sidebar.shell-sidebar.open {
		transform: translateX(0);
		visibility: visible;
	}
	.shell-main-wrapper {
		margin-left: 0;
	}
	#app-header .shell-menu-btn,
	#sidebar .shell-drawer-close {
		display: inline-flex;
	}
	.shell-header {
		padding: 0 12px;
	}
	.shell-shift-pill {
		padding: 0 10px;
	}
	.shell-shift-label-full {
		display: none;
	}
	.shell-shift-label-short {
		display: inline;
	}
}
@media (max-width: 767px) {
	.shell-shift-pill {
		min-height: 44px;
	}
	.shell-outlet-select {
		min-width: 0;
		max-width: 170px;
		height: 44px;
		min-height: 44px;
	}
	.shell-user-meta,
	.shell-user-chevron {
		display: none;
	}
	.shell-user-btn {
		min-width: 44px;
		min-height: 44px;
		padding: 4px;
		justify-content: center;
	}
	.shell-nav-link,
	.shell-logout-btn {
		min-height: 44px;
	}
	.shell-content {
		padding: 14px;
	}
}
@media (max-width: 480px) {
	.shell-training-text-full {
		display: none;
	}
	.shell-training-text-short {
		display: inline;
	}
}
</style>
