<template>
	<div
		class="shell-root has-bottom-nav"
		:class="{
			'template-application': route.name === 'Cashier',
			'is-cashier-route': route.name === 'Cashier',
			'is-sidebar-collapsed': sidebarCollapsed,
			'is-keyboard-open': isKeyboardOpen,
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
			:class="{ open: drawerOpen, collapsed: sidebarCollapsed }"
			:inert="isMobileDrawerClosed || undefined"
			:aria-label="t('shell.mainNav')"
		>
			<div class="shell-sheet-handle" aria-hidden="true" />
			<div class="shell-brand">
				<router-link to="/" class="shell-brand-link" :title="appName" @click="closeDrawer">
					<img
						v-if="auth.settings.app_logo"
						:src="auth.settings.app_logo"
						:alt="appName"
						class="shell-brand-logo"
					/>
					<div v-else class="shell-brand-fallback" aria-hidden="true">
						<span class="ms">point_of_sale</span>
					</div>
					<div class="shell-brand-copy sidebar-label">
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
					<template v-for="entry in group.items" :key="entry.key">
						<router-link
							v-if="entry.type === 'link'"
							:to="entry.path"
							class="nav-item shell-nav-link"
							:class="{ active: isActivePath(entry.path) }"
							:title="entry.title"
							@click="closeDrawer"
						>
							<span class="ms nav-ico" aria-hidden="true">{{ entry.icon }}</span>
							<span class="shell-nav-text sidebar-label">{{ entry.title }}</span>
						</router-link>

						<div v-else class="shell-nav-tree">
							<button
								type="button"
								class="nav-item shell-nav-link shell-nav-parent-btn"
								:class="{ 'is-parent-active': isParentActive(entry) }"
								:data-nav-parent="entry.key"
								:title="entry.title"
								:aria-expanded="String(isParentExpanded(entry))"
								:aria-controls="`submenu-${entry.key}`"
								@click="toggleNavParent(entry.key)"
							>
								<span class="ms nav-ico" aria-hidden="true">{{ entry.icon }}</span>
								<span class="shell-nav-text sidebar-label">{{ entry.title }}</span>
								<span class="nav-toggle-icon" aria-hidden="true">
									<span class="ms">{{ isParentExpanded(entry) ? "remove" : "add" }}</span>
								</span>
							</button>
							<div
								:id="`submenu-${entry.key}`"
								class="submenu shell-submenu"
								:class="{ open: isParentExpanded(entry) }"
								:data-nav-submenu="entry.key"
							>
								<router-link
									v-for="child in entry.children"
									:key="child.path"
									:to="child.path"
									class="submenu-item shell-submenu-item"
									:class="{ active: isActivePath(child.path) }"
									:title="child.title"
									@click="closeDrawer"
								>
									<span class="ms shell-submenu-ico" aria-hidden="true">{{ child.icon }}</span>
									<span class="shell-nav-text sidebar-label">{{ child.title }}</span>
								</router-link>
							</div>
						</div>
					</template>
				</div>
			</nav>

			<div class="shell-sidebar-footer">
				<button
					type="button"
					class="shell-sidebar-shift"
					:class="auth.activeShift ? 'is-open' : 'is-closed'"
					data-shift-pill
					:disabled="!auth.activeOutlet"
					:aria-label="shiftPillAriaLabel"
					:title="shiftPillText"
					@click="openShiftDialog"
				>
					<template v-if="auth.activeShift">
						<span
							v-if="shiftElapsedText"
							class="shell-shift-clock tabular-nums"
							data-shift-clock
						>
							{{ shiftElapsedText }}
						</span>
						<span class="shell-shift-meta">
							<span class="shell-shift-dot" aria-hidden="true" />
							<span class="shell-shift-sub">{{ shiftPillText }}</span>
						</span>
					</template>
					<template v-else>
						<span class="ms" aria-hidden="true">schedule</span>
						<span class="shell-shift-closed-text">{{ shiftPillText }}</span>
					</template>
				</button>
			</div>
		</aside>

		<div
			id="main-wrapper"
			class="shell-main-wrapper"
			:class="{ 'sidebar-collapsed': sidebarCollapsed }"
		>
			<header id="app-header" class="shell-header">
				<div class="shell-header-left">
					<button
						type="button"
						class="btn btn-ghost btn-icon shell-menu-btn"
						data-sidebar-toggle
						:aria-expanded="String(!sidebarCollapsed)"
						aria-controls="sidebar"
						:aria-label="sidebarToggleLabel"
						:title="sidebarToggleLabel"
						@click="toggleSidebar"
					>
						<span class="ms" aria-hidden="true">menu</span>
					</button>

					<router-link
						to="/"
						class="shell-mobile-brand"
						:class="{ 'has-switcher': showOutletSwitcher }"
						:title="appName"
						@click="closeDrawer"
					>
						<img
							v-if="auth.settings.app_logo"
							:src="auth.settings.app_logo"
							:alt="appName"
							class="shell-mobile-brand-logo"
						/>
						<span v-else class="shell-mobile-brand-fallback" aria-hidden="true">
							<span class="ms">point_of_sale</span>
						</span>
						<strong class="shell-mobile-brand-name">{{ appName }}</strong>
					</router-link>

					<select
						v-if="showOutletSwitcher"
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
					<div ref="userMenuWrap" class="shell-user-wrap">
						<button
							type="button"
							class="btn btn-ghost shell-user-btn"
							data-user-menu-toggle
							:aria-expanded="String(userMenuOpen)"
							aria-haspopup="menu"
							:aria-label="t('shell.userMenu')"
							:title="userDisplayName"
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
							<a
								v-if="auth.allowDeskAccess"
								href="/desk/ropi-pos-2"
								class="shell-desk-link-btn"
								role="menuitem"
								data-user-menu-desk
							>
								<span class="ms" aria-hidden="true">admin_panel_settings</span>
								<span>{{ t("shell.openDesk") }}</span>
							</a>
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

		<nav
			class="pn-bottom-nav shell-bottom-nav"
			data-bottom-nav
			:aria-label="t('shell.bottomNav')"
		>
			<div class="shell-bottom-nav-inner">
				<router-link
					v-for="item in bottomNavItems"
					:key="item.key"
					:to="item.path"
					class="pn-bottom-nav-item"
					:class="{
						active: !drawerOpen && isBottomNavItemActive(item),
						'is-primary-tab': Boolean(item.primary),
					}"
					:data-bottom-nav-item="item.key"
					@click="closeDrawer"
				>
					<span class="ms" aria-hidden="true">{{ item.icon }}</span>
					<span>{{ item.label }}</span>
				</router-link>
			</div>
		</nav>

		<ShiftActionDialogs
			v-model:open="shiftDialogOpen"
			:mode="shiftDialogMode"
			:outlet="selectedOutlet"
			:shift="shiftDialogTarget"
			:load-opening-context="true"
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

const NAV_GROUP_ORDER = ["TRANSAKSI", "MANAJEMEN"]

const ROUTE_ICONS = {
	Dashboard: "home",
	Cashier: "point_of_sale",
	MoreSettings: "grid_view",
	DailyStock: "inventory_2",
	Transactions: "receipt_long",
	RefundCodes: "key",
	StockIn: "download",
	StockOut: "upload",
	StockOpname: "fact_check",
	StockReport: "bar_chart",
	InventoryStock: "inventory",
	InventoryProduction: "bakery_dining",
	InventoryLedger: "receipt_long",
	InventoryEntries: "swap_horiz",
	PurchasingOrders: "assignment",
	PurchasingReceipts: "local_shipping",
	PurchasingPayables: "payments",
	PurchasingSuppliers: "store",
	FinanceExpenses: "account_balance_wallet",
	ReportsSales: "monitoring",
	ReportsProfitLoss: "account_balance_wallet",
	ReportsStock: "trending_up",
	ReportsShifts: "history",
	CatalogProducts: "inventory",
	CatalogPriceLists: "sell",
	CatalogTaxonomy: "category",
	CatalogPackages: "shopping_bag",
	CatalogPayments: "credit_card",
	Promotions: "sell",
	Outlets: "storefront",
	Users: "group",
	PrinterSettings: "print",
	Settings: "settings",
}
const PARENT_ICONS = {
	Penjualan: "receipt_long",
	"Manajemen Stok": "inventory_2",
	Belanja: "shopping_cart",
	Laporan: "analytics",
	Katalog: "category",
	Admin: "settings",
}

const SIDEBAR_COLLAPSED_STORAGE_KEY = "ropi_pos2_sidebar_collapsed"

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const drawerMedia = globalThis.matchMedia?.("(max-width: 1023px)")
const isMobileViewport = ref(Boolean(drawerMedia?.matches))
const isMobileDrawerClosed = computed(
	() => isMobileViewport.value && !drawerOpen.value,
)
const drawerOpen = ref(false)
const isKeyboardOpen = ref(false)
const sidebarCollapsed = ref(readSidebarCollapsed())
const sidebarToggleLabel = computed(() =>
	sidebarCollapsed.value ? t("shell.openMenu") : t("shell.closeMenu"),
)
const userMenuOpen = ref(false)
const shiftDialogOpen = ref(false)
const shiftDialogMode = ref("open")
const shiftDialogTarget = ref(null)
const switchingOutlet = ref(false)
const loggingOut = ref(false)
const shellError = ref("")
const userMenuWrap = ref(null)
const expandedParents = ref({})
const nowMs = ref(auth.serverNowMs())
let shiftClockTimer = null

const appName = computed(() => auth.settings.app_name || t("app.defaultName"))
const selectedOutlet = computed(() => auth.activeOutlet?.name || "")
const showOutletSwitcher = computed(
	() => auth.outlets.length > 1 || (auth.outlets.length > 0 && auth.isGlobalAdmin),
)
const isTrainingOutlet = computed(() =>
	Boolean(Number(auth.activeOutlet?.is_training)),
)
const userDisplayName = computed(
	() => auth.user?.full_name || auth.user?.name || "",
)
const roleLabel = computed(() => {
	const role = auth.roleProfile || auth.roleLevel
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
const shiftElapsedText = computed(() => {
	const openedMs = parseShiftTimestamp(auth.activeShift?.opened_at)
	if (openedMs === null) {
		return ""
	}
	const totalSec = Math.max(0, Math.floor((nowMs.value - openedMs) / 1000))
	const hours = String(Math.floor(totalSec / 3600)).padStart(2, "0")
	const mins = String(Math.floor((totalSec % 3600) / 60)).padStart(2, "0")
	const secs = String(totalSec % 60).padStart(2, "0")
	return `${hours}:${mins}:${secs}`
})
const shiftPillAriaLabel = computed(() => {
	if (!auth.activeShift) {
		return t("shell.shiftOpenActionAria")
	}
	const label = auth.activeShift.shift_label || t("shell.shiftDefaultLabel")
	return t("shell.shiftCloseActionAria", { label })
})

// Derive navigation directly from router definitions to keep paths, labels, and capability gates in sync.
const visibleNavGroups = computed(() =>
	NAV_GROUP_ORDER.map((groupKey) => {
		const entries = appRoutes.filter(
			(entry) =>
				!entry.meta?.public &&
				entry.meta?.group === groupKey &&
				auth.canAccessRoute(entry.meta) &&
				(!entry.meta?.requiresInventory || auth.isInventoryEnabled) &&
				(!entry.meta?.requiresProductionBom || auth.isProductionBomEnabled) &&
				(!entry.meta?.requiresSupplierPayables || auth.isSupplierPayablesEnabled) &&
				(!entry.meta?.requiresSimpleMode || !auth.isInventoryEnabled),
		)
		const items = []
		const parentBuckets = new Map()
		for (const entry of entries) {
			const childItem = {
				type: "link",
				key: entry.path,
				path: entry.path,
				title: entry.meta.title,
				icon: ROUTE_ICONS[entry.name] || "dashboard",
			}
			const parentKey = entry.meta?.parent
			if (!parentKey) {
				items.push(childItem)
				continue
			}
			let bucket = parentBuckets.get(parentKey)
			if (!bucket) {
				bucket = {
					type: "group",
					key: parentKey,
					title: parentKey,
					icon: PARENT_ICONS[parentKey] || "folder",
					children: [],
				}
				parentBuckets.set(parentKey, bucket)
				items.push(bucket)
			}
			bucket.children.push(childItem)
		}
		return { key: groupKey, label: groupKey, items }
	}).filter((group) => group.items.length > 0),
)

watch(
	() => route.fullPath,
	() => {
		drawerOpen.value = false
		userMenuOpen.value = false
		syncActiveParentExpansion()
	},
	{ immediate: true },
)

watch(shiftDialogOpen, (isOpen) => {
	if (!isOpen) {
		shiftDialogTarget.value = null
	}
})

watch(selectedOutlet, () => {
	closeShiftDialog()
})

watch(
	() => auth.activeShift?.opened_at,
	() => {
		syncShiftClock()
	},
)

function parseShiftTimestamp(raw) {
	if (!raw) {
		return null
	}
	const parsed = new Date(String(raw).trim().replace(" ", "T")).getTime()
	return Number.isFinite(parsed) ? parsed : null
}

function stopShiftClock() {
	if (shiftClockTimer !== null) {
		clearInterval(shiftClockTimer)
		shiftClockTimer = null
	}
}

function syncShiftClock() {
	stopShiftClock()
	if (parseShiftTimestamp(auth.activeShift?.opened_at) === null) {
		return
	}
	nowMs.value = auth.serverNowMs()
	shiftClockTimer = setInterval(() => {
		nowMs.value = auth.serverNowMs()
	}, 1000)
}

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

function isParentActive(entry) {
	return entry.children.some((child) => isActivePath(child.path))
}

function isParentExpanded(entry) {
	if (Object.hasOwn(expandedParents.value, entry.key)) {
		return Boolean(expandedParents.value[entry.key])
	}
	return isParentActive(entry)
}

function toggleNavParent(parentKey) {
	if (!isMobileViewport.value && sidebarCollapsed.value) {
		setSidebarCollapsed(false)
		expandedParents.value = {
			...expandedParents.value,
			[parentKey]: true,
		}
		return
	}
	const current = Object.hasOwn(expandedParents.value, parentKey)
		? Boolean(expandedParents.value[parentKey])
		: visibleNavGroups.value
				.flatMap((group) => group.items)
				.some((item) => item.type === "group" && item.key === parentKey && isParentActive(item))
	expandedParents.value = {
		...expandedParents.value,
		[parentKey]: !current,
	}
}

function syncActiveParentExpansion() {
	for (const group of visibleNavGroups.value) {
		for (const item of group.items) {
			if (item.type === "group" && isParentActive(item)) {
				expandedParents.value = {
					...expandedParents.value,
					[item.key]: true,
				}
			}
		}
	}
}

function formatOutletLabel(outlet) {
	const base = outlet.outlet_name || outlet.name
	return Number(outlet.is_training)
		? `${base} ${t("shell.outletTrainingSuffix")}`
		: base
}

const bottomNavItems = computed(() => {
	const items = [
		{
			key: "home",
			path: "/",
			label: t("shell.navHome"),
			icon: "home",
			matchPrefixes: ["/"],
		},
	]

	if (auth.hasCapability("can_manage_inventory")) {
		items.push({
			key: "stock",
			path: "/inventory/in",
			label: t("shell.navStock"),
			icon: "inventory_2",
			matchPrefixes: ["/inventory"],
		})
	} else if (auth.hasCapability("can_manage_catalog")) {
		items.push({
			key: "products",
			path: "/catalog/products",
			label: t("shell.navProducts"),
			icon: "inventory",
			matchPrefixes: ["/catalog"],
		})
	} else if (!auth.isInventoryEnabled) {
		items.push({
			key: "daily-stock",
			path: "/daily-stock",
			label: t("shell.navDailyStock"),
			icon: "inventory_2",
			matchPrefixes: ["/daily-stock"],
		})
	} else {
		items.push({
			key: "printer",
			path: "/printer",
			label: t("shell.navPrinter"),
			icon: "print",
			matchPrefixes: ["/printer"],
		})
	}

	if (auth.hasCapability("can_sell")) {
		items.push({
			key: "cashier",
			path: "/cashier",
			label: t("shell.navCashier"),
			icon: "point_of_sale",
			primary: true,
			matchPrefixes: ["/cashier"],
		})
	} else if (auth.hasCapability("can_manage_inventory")) {
		items.push({
			key: "opname",
			path: "/inventory/opname",
			label: t("shell.navOpname"),
			icon: "fact_check",
			primary: true,
			matchPrefixes: ["/inventory/opname"],
		})
	}

	if (auth.hasAnyCapability(["can_sell", "can_view_reports"])) {
		items.push({
			key: "sales",
			path: "/transactions",
			label: t("shell.navInvoices"),
			icon: "receipt_long",
			matchPrefixes: ["/transactions", "/sales", "/promotions"],
		})
	} else if (auth.hasCapability("can_manage_inventory")) {
		items.push({
			key: "stock-report",
			path: "/inventory/report",
			label: t("shell.navReports"),
			icon: "bar_chart",
			matchPrefixes: ["/inventory/report"],
		})
	}

	items.push({
		key: "more",
		path: "/more",
		label: t("shell.navMore"),
		icon: "grid_view",
		isMore: true,
		matchPrefixes: ["/more"],
	})
	return items
})

const primaryBottomNavItems = computed(() =>
	bottomNavItems.value.filter((item) => !item.isMore),
)

function isBottomNavItemActive(item) {
	if (item.isMore) {
		return (
			isActivePath("/more") ||
			!primaryBottomNavItems.value.some((other) =>
				other.matchPrefixes.some((prefix) => isActivePath(prefix)),
			)
		)
	}
	return item.matchPrefixes.some((prefix) => isActivePath(prefix))
}

function syncKeyboardState() {
	if (!isMobileViewport.value || !globalThis.visualViewport) {
		isKeyboardOpen.value = false
		return
	}
	const heightDiff = globalThis.innerHeight - globalThis.visualViewport.height
	isKeyboardOpen.value = heightDiff > 150
}

function readSidebarCollapsed() {
	try {
		return globalThis.localStorage?.getItem(SIDEBAR_COLLAPSED_STORAGE_KEY) === "1"
	} catch {
		return false
	}
}

function setSidebarCollapsed(nextValue) {
	sidebarCollapsed.value = Boolean(nextValue)
	try {
		globalThis.localStorage?.setItem(
			SIDEBAR_COLLAPSED_STORAGE_KEY,
			sidebarCollapsed.value ? "1" : "0",
		)
	} catch {
		// Ignore storage failures in private browsing or restricted WebViews.
	}
}

function syncSidebarOffset() {
	const rootEl = globalThis.document?.documentElement
	if (!rootEl) {
		return
	}
	if (!isMobileViewport.value && sidebarCollapsed.value) {
		rootEl.style.setProperty("--shell-sidebar-offset", "var(--sidebar-collapsed-width, 72px)")
	} else {
		rootEl.style.removeProperty("--shell-sidebar-offset")
	}
}

function toggleSidebar() {
	if (isMobileViewport.value) {
		drawerOpen.value = !drawerOpen.value
		return
	}
	setSidebarCollapsed(!sidebarCollapsed.value)
}

function closeDrawer() {
	drawerOpen.value = false
}

watch([sidebarCollapsed, isMobileViewport], syncSidebarOffset, { immediate: true })

async function handleOutletChange(event) {
	const nextOutlet = event.target.value
	if (!nextOutlet || nextOutlet === selectedOutlet.value) {
		return
	}
	switchingOutlet.value = true
	shellError.value = ""
	try {
		await auth.switchOutlet(nextOutlet)
		if (
			(route.meta?.requiresInventory && !auth.isInventoryEnabled) ||
			(route.meta?.requiresSimpleMode && auth.isInventoryEnabled)
		) {
			await router.replace("/")
		}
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
	if (!event.matches) {
		drawerOpen.value = false
		isKeyboardOpen.value = false
	}
}

onMounted(() => {
	syncShiftClock()
	drawerMedia?.addEventListener?.("change", onDrawerViewportChange)
	globalThis.visualViewport?.addEventListener?.("resize", syncKeyboardState)
	document.addEventListener("pointerdown", onPointerDown)
	document.addEventListener("keydown", onKeydown)
})

onBeforeUnmount(() => {
	stopShiftClock()
	globalThis.document?.documentElement?.style.removeProperty("--shell-sidebar-offset")
	drawerMedia?.removeEventListener?.("change", onDrawerViewportChange)
	globalThis.visualViewport?.removeEventListener?.("resize", syncKeyboardState)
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
#sidebar .shell-drawer-close {
	display: none;
	min-width: 44px;
	min-height: 44px;
	justify-content: center;
}
#app-header .shell-menu-btn {
	display: inline-flex;
	min-width: 40px;
	min-height: 40px;
	justify-content: center;
	flex-shrink: 0;
}
.shell-nav {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	padding: 8px 12px 16px;
}
.shell-sidebar-footer {
	flex-shrink: 0;
	padding: 10px 12px;
	border-top: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
}
.shell-sidebar-shift {
	width: 100%;
	padding: 8px 10px;
	border-radius: 12px;
	border: 1px solid transparent;
	background: transparent;
	color: var(--v2-ink, #0f172a);
	font: inherit;
	display: flex;
	flex-direction: column;
	align-items: center;
	justify-content: center;
	gap: 3px;
	cursor: pointer;
	transition: background 120ms ease, border-color 120ms ease;
}
.shell-sidebar-shift:hover:not(:disabled) {
	background: #f4f7fb;
	border-color: var(--v2-border, #e8eef6);
}
.shell-sidebar-shift:disabled {
	opacity: 0.55;
	cursor: not-allowed;
}
.shell-sidebar-shift.is-closed {
	flex-direction: row;
	gap: 6px;
	padding: 9px 10px;
	background: #f4f7fb;
	border-color: var(--v2-border, #e8eef6);
	color: var(--v2-muted, #64748b);
	font-size: 12px;
	font-weight: 600;
}
.shell-sidebar-shift.is-closed .ms {
	font-size: 16px;
}
.shell-shift-clock {
	font-size: 20px;
	font-weight: 800;
	line-height: 1.15;
	letter-spacing: 0.04em;
	color: var(--v2-ink, #0f172a);
}
.shell-shift-meta {
	max-width: 100%;
	display: inline-flex;
	align-items: center;
	gap: 5px;
	font-size: 11px;
	font-weight: 600;
	color: #15803d;
}
.shell-shift-dot {
	width: 6px;
	height: 6px;
	border-radius: 999px;
	background: #16a34a;
	flex-shrink: 0;
}
.shell-shift-sub {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.shell-nav-link {
	min-height: 40px;
	margin-bottom: 2px;
}
.shell-nav-parent-btn {
	width: 100%;
	border: 0;
	background: transparent;
	text-align: left;
	cursor: pointer;
	font: inherit;
}
.shell-nav-parent-btn.is-parent-active {
	color: var(--v2-ink, #0f172a);
	font-weight: 600;
}
.shell-nav-parent-btn .nav-toggle-icon .ms {
	font-size: 18px;
	color: var(--v2-muted, #64748b);
}
.shell-submenu {
	margin-bottom: 4px;
}
.shell-submenu-item {
	min-height: 38px;
	margin-top: 2px;
	font-size: 13px;
}
.shell-submenu-ico {
	font-size: 18px;
	flex-shrink: 0;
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
.shell-user-wrap {
	position: relative;
}
.shell-user-btn {
	min-width: 40px;
	min-height: 40px;
	padding: 4px;
	border-radius: 999px;
	justify-content: center;
	color: var(--v2-ink, #0f172a);
}
.shell-user-avatar,
.shell-user-avatar-img {
	width: 34px;
	height: 34px;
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
.shell-profile-shift {
	display: none;
	width: 100%;
	min-height: 44px;
	padding: 8px 10px;
	margin-bottom: 6px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: #f8fafc;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 12px;
	text-align: left;
	align-items: center;
	gap: 8px;
	cursor: pointer;
}
.shell-profile-shift.is-open {
	background: #ecfdf3;
	border-color: #bbf7d0;
	color: #15803d;
}
.shell-profile-shift:disabled {
	opacity: 0.6;
	cursor: not-allowed;
}
.shell-profile-shift .ms {
	font-size: 18px;
	flex-shrink: 0;
}
.shell-profile-shift-copy {
	display: flex;
	flex-direction: column;
	gap: 1px;
	min-width: 0;
}
.shell-profile-shift-copy strong {
	font-size: 14px;
	font-weight: 800;
	line-height: 1.2;
}
.shell-profile-shift-copy span {
	font-size: 11.5px;
	font-weight: 600;
	line-height: 1.25;
	overflow-wrap: anywhere;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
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
.shell-sheet-handle,
.shell-mobile-brand,
.shell-bottom-nav {
	display: none;
}
.shell-mobile-brand {
	align-items: center;
	gap: 8px;
	min-width: 0;
	text-decoration: none;
	color: var(--v2-ink, #0f172a);
	flex-shrink: 0;
}
.shell-mobile-brand-logo,
.shell-mobile-brand-fallback {
	width: 34px;
	height: 34px;
	border-radius: 9px;
	flex-shrink: 0;
}
.shell-mobile-brand-logo {
	object-fit: contain;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	padding: 2px;
}
.shell-mobile-brand-fallback {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.shell-mobile-brand-fallback .ms {
	font-size: 20px;
}
.shell-mobile-brand-name {
	font-size: 14.5px;
	font-weight: 800;
	letter-spacing: -0.01em;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
.shell-bottom-nav-inner {
	display: flex;
	align-items: stretch;
	width: 100%;
	max-width: 720px;
	margin: 0 auto;
	gap: 2px;
}
.shell-bottom-nav-inner .pn-bottom-nav-item.is-primary-tab {
	color: var(--primary, #0070cc);
	font-weight: 700;
}
.shell-bottom-nav-inner .pn-bottom-nav-item.is-primary-tab .ms {
	background: var(--primary, #0070cc);
	color: #ffffff;
	border-radius: 12px;
	padding: 4px 12px;
	margin-bottom: 1px;
}
.shell-desk-link-btn {
	display: flex;
	align-items: center;
	gap: 8px;
	width: 100%;
	padding: 9px 12px;
	border-radius: 10px;
	font-size: 13.5px;
	font-weight: 600;
	color: var(--primary, #0070cc);
	text-decoration: none;
}
.shell-desk-link-btn:hover {
	background: var(--primary-light, #eaf2fb);
}
@media (min-width: 1024px) {
	#sidebar.collapsed .shell-brand {
		justify-content: center;
		padding: 0 10px;
	}
	#sidebar.collapsed .shell-brand-link {
		gap: 0;
	}
	#sidebar.collapsed .shell-nav {
		padding: 8px 8px 16px;
	}
	#sidebar.collapsed .shell-sidebar-footer {
		padding: 10px 8px;
	}
	#sidebar.collapsed .shell-sidebar-shift {
		padding: 8px 4px;
		min-height: 44px;
	}
	#sidebar.collapsed .shell-shift-clock {
		font-size: 10.5px;
		letter-spacing: 0;
	}
	#sidebar.collapsed .shell-shift-sub,
	#sidebar.collapsed .shell-shift-closed-text {
		display: none;
	}
}
@media (max-width: 1023px) {
	.shell-root.has-bottom-nav {
		--bottom-nav-space: calc(68px + env(safe-area-inset-bottom, 0px));
	}
	/* Transform sidebar into a bottom sheet triggered from the mobile/tablet bottom navbar. */
	#sidebar.shell-sidebar {
		position: fixed;
		top: auto;
		right: 0;
		bottom: 0;
		left: 0;
		width: 100% !important;
		height: auto;
		max-height: 82dvh;
		z-index: 100;
		border-right: 0;
		border-top: 1px solid var(--v2-border, #e8eef6);
		border-radius: 20px 20px 0 0;
		box-shadow: 0 -12px 36px rgba(15, 23, 42, 0.18);
		transform: translateY(100%);
		visibility: hidden;
		transition: transform 0.24s cubic-bezier(0.32, 0.72, 0, 1), visibility 0.24s ease;
	}
	#sidebar.shell-sidebar.open {
		transform: translateY(0);
		visibility: visible;
	}
	#sidebar.shell-sidebar::after {
		display: none;
	}
	.shell-sheet-handle {
		display: block;
		width: 36px;
		height: 4px;
		border-radius: 999px;
		background: #cbd5e1;
		margin: 10px auto 2px;
		flex-shrink: 0;
	}
	#sidebar.shell-sidebar .shell-brand {
		height: auto;
		padding: 8px 16px 12px;
	}
	#sidebar.shell-sidebar .shell-nav {
		padding: 8px 14px 12px;
		max-height: calc(82dvh - 156px);
	}
	#sidebar.shell-sidebar .shell-sidebar-footer {
		display: block;
		padding: 10px 14px calc(12px + env(safe-area-inset-bottom, 0px));
	}
	.shell-main-wrapper {
		margin-left: 0;
		padding-top: calc(var(--header-height, 64px) + env(safe-area-inset-top, 0px));
	}
	#app-header.shell-header {
		position: fixed;
		top: 0;
		left: 0;
		right: 0;
		z-index: 90;
		height: calc(var(--header-height, 64px) + env(safe-area-inset-top, 0px));
		padding: env(safe-area-inset-top, 0px) 12px 0;
	}
	#app-header .shell-menu-btn {
		display: none;
	}
	.shell-mobile-brand {
		display: inline-flex;
	}
	#sidebar .shell-drawer-close {
		display: inline-flex;
	}
	.shell-bottom-nav {
		display: flex;
	}
	.shell-root.is-keyboard-open .shell-bottom-nav,
	.shell-root:has(.form-page-sheet, .form-sheet-backdrop, .entry-sheet-overlay, .promo-sheet-overlay) .shell-bottom-nav {
		display: none;
	}
	.shell-root.has-bottom-nav:not(.is-cashier-route) #main-wrapper > .shell-content {
		padding: 16px 16px calc(24px + var(--bottom-nav-space)) !important;
	}
	.shell-root.is-cashier-route #main-wrapper > .shell-content {
		padding: 0 !important;
	}
}
@media (min-width: 768px) and (max-width: 1023px) {
	#sidebar.shell-sidebar {
		left: 50%;
		right: auto;
		width: min(640px, calc(100% - 32px)) !important;
		transform: translate(-50%, 100%);
	}
	#sidebar.shell-sidebar.open {
		transform: translate(-50%, 0);
	}
}
@media (max-width: 767px) {
	.shell-outlet-select {
		min-width: 0;
		max-width: 180px;
		height: 40px;
		min-height: 40px;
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
	.shell-root.has-bottom-nav:not(.is-cashier-route) #main-wrapper > .shell-content {
		padding: 12px 12px calc(20px + var(--bottom-nav-space)) !important;
	}
}
@media (max-width: 520px) {
	.shell-mobile-brand.has-switcher .shell-mobile-brand-name {
		display: none;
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
