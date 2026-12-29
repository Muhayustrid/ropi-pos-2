<template>
	<div
		class="shell-root has-bottom-nav"
		:class="{
			'template-application': route.name === 'Cashier',
			'is-cashier-route': route.name === 'Cashier',
			'is-keyboard-open': isKeyboardOpen,
		}"
	>
		<div id="main-wrapper" class="shell-main-wrapper">
			<header id="app-header" class="shell-header">
				<div class="shell-header-inner">
					<div class="shell-header-left">
						<router-link
							to="/"
							class="shell-brand"
							:class="{ 'has-switcher': showOutletSwitcher }"
							:title="appName"
						>
							<strong class="shell-brand-name">{{ appName }}</strong>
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
						<button
							type="button"
							class="shell-shift-pill"
							:class="shiftPillToneClass"
							data-shift-pill
							:disabled="!auth.activeOutlet"
							:aria-label="shiftPillAriaLabel"
							:title="shiftPillTitle"
							@click="openShiftDialog"
						>
							<span class="shell-shift-dot" aria-hidden="true" />
							<span class="shell-shift-label">{{ shiftPillShortLabel }}</span>
							<span
								v-if="auth.activeShift && shiftElapsedText"
								class="shell-shift-clock tabular-nums"
								data-shift-clock
							>
								{{ shiftElapsedText }}
							</span>
						</button>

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
									v-if="auth.user?.user_image && !avatarFailed"
									:src="auth.user.user_image"
									:alt="userDisplayName"
									class="shell-user-avatar-img"
									@error="avatarFailed = true"
								/>
								<span v-else class="shell-user-avatar" aria-hidden="true">
									{{ userInitials }}
								</span>
							</button>

							<Transition name="pn-popover">
								<div
									v-if="userMenuOpen"
									class="shell-user-dropdown"
									role="menu"
									data-user-menu
								>
									<div class="shell-user-dropdown-head">
										<strong>{{ userDisplayName }}</strong>
										<small>{{ auth.user?.email || auth.user?.name }}</small>
										<span v-if="roleLabel" class="badge badge-info">{{ roleLabel }}</span>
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
							</Transition>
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

			<div
				ref="ptrIndicatorRef"
				class="shell-ptr-indicator"
				:class="{
					'is-pulling': ptr.isPulling.value,
					'is-armed': ptr.isArmed.value,
					'is-refreshing': ptr.isRefreshing.value,
				}"
				data-ptr-indicator
				role="status"
				aria-live="polite"
			>
				<span
					ref="ptrIconRef"
					class="ms shell-ptr-icon"
					aria-hidden="true"
				>refresh</span>
				<span class="sr-only">{{ ptrStatusText }}</span>
			</div>

			<main ref="shellContentRef" class="shell-content">
				<slot />
			</main>
		</div>

		<nav
			class="pn-bottom-nav shell-bottom-nav"
			data-bottom-nav
			:aria-label="t('shell.bottomNav')"
		>
			<div
				ref="bottomNavInnerRef"
				class="shell-bottom-nav-inner"
				:class="{ 'has-indicator': navIndicator.visible.value }"
			>
				<span
					v-show="navIndicator.visible.value"
					class="pn-bottom-nav-indicator"
					:class="{ 'is-ready': navIndicator.ready.value }"
					:style="navIndicator.style.value"
					aria-hidden="true"
				/>
				<router-link
					v-for="item in bottomNavItems"
					:key="item.key"
					:to="item.path"
					class="pn-bottom-nav-item"
					:class="{
						active: isBottomNavItemActive(item),
						'is-primary-tab': Boolean(item.primary),
					}"
					:data-bottom-nav-item="item.key"
				>
					<span class="shell-nav-icon-wrap" aria-hidden="true">
						<span class="ms">{{ item.icon }}</span>
					</span>
					<span class="shell-nav-label">{{ item.label }}</span>
				</router-link>
			</div>
		</nav>

		<ShiftActionDialogs
			:open="auth.shiftDialog.open"
			:mode="auth.shiftDialog.mode"
			:outlet="selectedOutlet"
			:shift="auth.shiftDialog.shift"
			:load-opening-context="true"
			@update:open="handleShiftDialogOpenChange"
			@completed="handleShiftCompleted"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { usePullToRefresh } from "@/composables/usePullToRefresh"
import { useSlidingIndicator } from "@/composables/useSlidingIndicator"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, t } from "@/utils/i18n"

const props = defineProps({
	onRefresh: { type: Function, default: null },
})

const NAME_SUFFIXES = new Set(["JR", "JR.", "SR", "SR.", "II", "III", "IV"])

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const isKeyboardOpen = ref(false)
const userMenuOpen = ref(false)
const switchingOutlet = ref(false)
const loggingOut = ref(false)
const shellError = ref("")
const userMenuWrap = ref(null)
const bottomNavInnerRef = ref(null)
const shellContentRef = ref(null)
const ptrIndicatorRef = ref(null)
const ptrIconRef = ref(null)
const avatarFailed = ref(false)
const nowMs = ref(auth.serverNowMs())
let shiftClockTimer = null

const ptr = usePullToRefresh({
	containerRef: shellContentRef,
	indicatorRef: ptrIndicatorRef,
	iconRef: ptrIconRef,
	enabled: () =>
		typeof props.onRefresh === "function" &&
		!auth.shiftDialog.open &&
		!userMenuOpen.value &&
		!switchingOutlet.value &&
		!loggingOut.value,
	onRefresh: async () => {
		if (typeof props.onRefresh === "function") {
			await props.onRefresh()
		}
	},
})

const ptrStatusText = computed(() => {
	if (ptr.isRefreshing.value) {
		return t("common.refreshing")
	}
	if (ptr.isArmed.value) {
		return t("common.releaseToRefresh")
	}
	if (ptr.isPulling.value) {
		return t("common.pullToRefresh")
	}
	return ""
})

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
const userInitials = computed(() => extractInitials(userDisplayName.value))

const otherCashierShift = computed(() =>
	!auth.activeShift && auth.outletOpenShift ? auth.outletOpenShift : null,
)
const shiftPillToneClass = computed(() => {
	if (auth.activeShift) {
		return "is-open"
	}
	if (otherCashierShift.value) {
		return "is-other"
	}
	return "is-closed"
})
const shiftPillShortLabel = computed(() => {
	if (auth.activeShift) {
		return auth.activeShift.shift_label || t("shell.shiftActiveShort")
	}
	if (otherCashierShift.value) {
		return auth.hasCapability("can_join_shift")
			? t("dashboard.joinShift")
			: t("shell.shiftOtherActiveShort")
	}
	return t("shell.shiftOpenShort")
})
const shiftPillTitle = computed(() => {
	const shift = auth.activeShift
	if (shift) {
		const label = shift.shift_label || t("shell.shiftDefaultLabel")
		const openedAt = formatDateTime(shift.opened_at)
		return openedAt
			? t("shell.shiftOpenWithTime", { label, time: openedAt })
			: t("shell.shiftOpen", { label })
	}
	if (otherCashierShift.value) {
		return t("dashboard.shiftOtherOpenTitle", {
			cashier:
				otherCashierShift.value.cashier_name ||
				otherCashierShift.value.cashier ||
				"-",
		})
	}
	return t("shell.shiftClosed")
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

	if (
		auth.hasAnyCapability([
			"can_sell",
			"can_manage_catalog",
			"can_manage_inventory",
		])
	) {
		items.push({
			key: "products",
			path: "/catalog/products",
			label: t("shell.navProducts"),
			icon: "inventory_2",
			matchPrefixes: ["/catalog/products", "/inventory/in", "/inventory/out"],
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
			matchPrefixes: ["/transactions"],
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

const navIndicator = useSlidingIndicator(
	bottomNavInnerRef,
	".pn-bottom-nav-item.active:not(.is-primary-tab)",
	[() => route.path, bottomNavItems],
	{ insetX: 4 },
)

function openShiftDialog() {
	auth.requestShiftDialog(auth.activeShift ? "close" : "open")
}

function handleShiftDialogOpenChange(isOpen) {
	if (!isOpen) {
		auth.closeShiftDialog()
	}
}

function handleShiftCompleted(shift) {
	if (auth.shiftDialog.mode === "open" && shift && !auth.activeShift) {
		auth.activeShift = shift
		auth.outletOpenShift = shift
	} else if (auth.shiftDialog.mode === "force-close") {
		auth.outletOpenShift = null
	}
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
		if (route.meta?.requiresInventory && !auth.isInventoryEnabled) {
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
	auth.closeShiftDialog()
	try {
		await auth.logout()
	} catch {
		// Session state is already cleared by auth.logout() finally block.
	} finally {
		loggingOut.value = false
		await router.replace("/login")
	}
}

function isActivePath(path) {
	if (path === "/") {
		return route.path === "/"
	}
	return route.path === path || route.path.startsWith(`${path}/`)
}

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

function formatOutletLabel(outlet) {
	const base = outlet.outlet_name || outlet.name
	return Number(outlet.is_training)
		? `${base} ${t("shell.outletTrainingSuffix")}`
		: base
}

function extractInitials(rawName) {
	const words = String(rawName || "")
		.trim()
		.split(/\s+/)
		.filter((w) => w && !NAME_SUFFIXES.has(w.toUpperCase()))
	if (!words.length) {
		return "U"
	}
	const picked = words.length === 1 ? [words[0]] : [words[0], words[words.length - 1]]
	const chars = picked
		.map((word) => firstGrapheme(word))
		.filter(Boolean)
		.join("")
	return chars ? chars.toUpperCase() : "U"
}

function firstGrapheme(text) {
	if (typeof Intl !== "undefined" && typeof Intl.Segmenter === "function") {
		const segmenter = new Intl.Segmenter(undefined, { granularity: "grapheme" })
		for (const seg of segmenter.segment(text)) {
			return seg.segment
		}
		return ""
	}
	return Array.from(text)[0] || ""
}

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

function syncKeyboardState() {
	if (!globalThis.visualViewport) {
		isKeyboardOpen.value = false
		return
	}
	const heightDiff = globalThis.innerHeight - globalThis.visualViewport.height
	isKeyboardOpen.value = heightDiff > 150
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
	if (event.key === "Escape" && userMenuOpen.value) {
		userMenuOpen.value = false
	}
}

watch(
	() => route.fullPath,
	() => {
		userMenuOpen.value = false
	},
)

watch(selectedOutlet, () => {
	auth.closeShiftDialog()
})

watch(
	() => auth.user?.user_image,
	() => {
		avatarFailed.value = false
	},
)

watch(
	() => auth.activeShift?.opened_at,
	() => {
		syncShiftClock()
	},
)

onMounted(() => {
	syncShiftClock()
	globalThis.visualViewport?.addEventListener?.("resize", syncKeyboardState)
	document.addEventListener("pointerdown", onPointerDown)
	document.addEventListener("keydown", onKeydown)
})

onBeforeUnmount(() => {
	stopShiftClock()
	globalThis.visualViewport?.removeEventListener?.("resize", syncKeyboardState)
	document.removeEventListener("pointerdown", onPointerDown)
	document.removeEventListener("keydown", onKeydown)
})
</script>

<style scoped>
.shell-root {
	min-height: 100vh;
	min-height: 100dvh;
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
}
.shell-main-wrapper {
	margin-left: 0;
	min-height: 100vh;
	min-height: 100dvh;
	display: flex;
	flex-direction: column;
	padding-top: calc(var(--header-height, 56px) + env(safe-area-inset-top, 0px));
}
#app-header.shell-header {
	position: fixed;
	top: 0;
	left: 0;
	right: 0;
	z-index: 90;
	height: calc(var(--header-height, 56px) + env(safe-area-inset-top, 0px));
	padding: env(safe-area-inset-top, 0px) 16px 0;
	background: var(--v2-surface, #ffffff);
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	display: flex;
	align-items: center;
}
.shell-header-inner {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	min-width: 0;
}
.shell-root.is-cashier-route .shell-header-inner {
	max-width: none;
}
.shell-header-left,
.shell-header-right {
	display: flex;
	align-items: center;
	gap: 8px;
	min-width: 0;
}
.shell-header-left {
	flex: 1 1 auto;
	overflow: hidden;
}
.shell-header-right {
	flex-shrink: 0;
}
#app-header .shell-brand {
	display: inline-flex;
	align-items: center;
	min-width: 0;
	min-height: 38px;
	text-decoration: none;
	color: var(--v2-ink, #0f172a);
	flex-shrink: 0;
}
.shell-brand-name {
	font-size: 15.5px;
	font-weight: 800;
	letter-spacing: -0.02em;
	white-space: nowrap;
	overflow: hidden;
	text-overflow: ellipsis;
}
#app-header .shell-outlet-select {
	width: auto;
	min-width: 120px;
	max-width: 240px;
	min-height: 38px;
	height: 38px;
	padding: 0 30px 0 10px;
	font-size: 13px;
	font-weight: 600;
	border-color: var(--v2-border, #e8eef6);
	background-color: #f8fafc;
	background-position: right 10px center;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.shell-training-badge {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	padding: 4px 8px;
	border-radius: 999px;
	background: #fef3c7;
	border: 1px solid #fcd34d;
	color: #92400e;
	font-size: 11px;
	font-weight: 700;
	white-space: nowrap;
	flex-shrink: 0;
}
.shell-training-badge .ms {
	font-size: 14px;
}
.shell-training-text-short {
	display: none;
}
#app-header .shell-shift-pill {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	height: 38px;
	min-height: 38px;
	max-width: 200px;
	padding: 0 12px;
	border-radius: 999px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: #f8fafc;
	color: #475569;
	font: inherit;
	font-size: 12.5px;
	font-weight: 600;
	cursor: pointer;
	transition:
		background-color 120ms ease-out,
		border-color 120ms ease-out,
		transform 100ms ease-out;
}
.shell-shift-pill:active:not(:disabled) {
	transform: scale(0.97);
}
.shell-shift-pill:disabled {
	opacity: 0.5;
	cursor: not-allowed;
}
.shell-shift-pill.is-open {
	background: #ecfdf3;
	border-color: #bbf7d0;
	color: #15803d;
}
.shell-shift-pill.is-other {
	background: #fffbeb;
	border-color: #fde68a;
	color: #b45309;
}
.shell-shift-dot {
	width: 7px;
	height: 7px;
	border-radius: 999px;
	background: #94a3b8;
	flex-shrink: 0;
}
.shell-shift-pill.is-open .shell-shift-dot {
	background: #16a34a;
}
.shell-shift-pill.is-other .shell-shift-dot {
	background: #d97706;
}
.shell-shift-label {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.shell-shift-clock {
	font-size: 11.5px;
	font-weight: 600;
	opacity: 0.85;
	white-space: nowrap;
	flex-shrink: 0;
}
.shell-user-wrap {
	position: relative;
}
#app-header .shell-user-btn {
	min-width: 40px;
	min-height: 40px;
	height: 40px;
	padding: 3px;
	border-radius: 999px;
	justify-content: center;
	color: var(--v2-ink, #0f172a);
	transition: transform 100ms ease-out;
}
.shell-user-btn:active {
	transform: scale(0.95);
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
	font-weight: 700;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.shell-user-avatar-img {
	object-fit: cover;
}
.shell-user-dropdown {
	position: absolute;
	right: 0;
	top: calc(100% + 8px);
	width: min(260px, calc(100vw - 24px));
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
	font-size: 13.5px;
	overflow-wrap: anywhere;
}
.shell-user-dropdown-head small {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	overflow-wrap: anywhere;
}
.shell-desk-link-btn,
.shell-logout-btn {
	width: 100%;
	min-height: 44px;
	padding: 0 10px;
	border: 0;
	border-radius: 10px;
	background: transparent;
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	display: flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
	text-decoration: none;
	transition: background-color 120ms ease-out;
}
.shell-desk-link-btn {
	color: var(--primary, #0070cc);
}
.shell-logout-btn {
	color: #b91c1c;
}
.shell-notice-bar {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	padding: 12px 16px 0;
}
.shell-content {
	flex: 1;
	min-width: 0;
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	padding: 16px 16px calc(28px + var(--bottom-nav-space, 76px));
}
.shell-root.is-cashier-route .shell-content {
	max-width: none;
	padding: 0 !important;
}
.shell-bottom-nav-inner {
	display: flex;
	align-items: flex-end;
	justify-content: space-around;
	width: 100%;
	max-width: 720px;
	margin: 0 auto;
	gap: 4px;
}
.shell-nav-icon-wrap {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	width: 40px;
	height: 28px;
	border-radius: 999px;
	transition: background-color 120ms ease-out;
}
.shell-nav-label {
	max-width: 100%;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
	font-size: 11px;
	font-weight: 600;
	line-height: 1.15;
}
.shell-bottom-nav-inner .pn-bottom-nav-item.active {
	background: transparent;
}
.shell-bottom-nav-inner .pn-bottom-nav-item.active .shell-nav-icon-wrap {
	background: var(--primary-light, #eaf2fb);
}
.shell-bottom-nav-inner .pn-bottom-nav-item.is-primary-tab {
	color: var(--primary, #0070cc);
	font-weight: 700;
}
.shell-bottom-nav-inner .pn-bottom-nav-item.is-primary-tab .shell-nav-icon-wrap {
	width: 46px;
	height: 36px;
	border-radius: 14px;
	background: var(--primary, #0070cc);
	color: #ffffff;
	box-shadow: 0 4px 12px rgba(0, 112, 204, 0.28);
}
.shell-bottom-nav-inner .pn-bottom-nav-item.is-primary-tab.active .shell-nav-icon-wrap {
	box-shadow: 0 0 0 3px rgba(0, 112, 204, 0.2), 0 4px 12px rgba(0, 112, 204, 0.28);
}
.shell-root.is-keyboard-open .shell-bottom-nav,
.shell-root:has(.form-page-sheet, .form-sheet-backdrop, .entry-sheet-overlay, .promo-sheet-overlay) .shell-bottom-nav {
	display: none;
}

@media (hover: hover) and (pointer: fine) {
	.shell-shift-pill:hover:not(:disabled) {
		border-color: var(--primary, #0070cc);
	}
	.shell-desk-link-btn:hover {
		background: var(--primary-light, #eaf2fb);
	}
	.shell-logout-btn:hover {
		background: #fef2f2;
	}
}

@media (pointer: coarse) {
	#app-header .shell-outlet-select,
	#app-header .shell-shift-pill {
		min-height: 44px;
		height: 44px;
	}
	#app-header .shell-user-btn {
		min-width: 44px;
		min-height: 44px;
		height: 44px;
	}
}

@media (max-width: 767px) {
	#app-header.shell-header {
		padding: env(safe-area-inset-top, 0px) 12px 0;
	}
	#app-header .shell-outlet-select {
		flex: 1 1 0;
		min-width: 0;
		max-width: 190px;
	}
	.shell-content {
		padding: 12px 12px calc(28px + var(--bottom-nav-space, 76px));
	}
}

@media (max-height: 460px) and (min-width: 640px) {
	#app-header .shell-outlet-select,
	#app-header .shell-shift-pill {
		min-height: 40px;
		height: 40px;
	}
	#app-header .shell-user-btn {
		min-width: 40px;
		min-height: 40px;
		height: 40px;
	}
	.shell-bottom-nav-inner .pn-bottom-nav-item.is-primary-tab .shell-nav-icon-wrap {
		width: 40px;
		height: 28px;
		border-radius: 10px;
	}
}

@media (max-width: 520px) {
	#app-header .shell-brand.has-switcher {
		display: none;
	}
	.shell-shift-clock {
		display: none;
	}
	#app-header .shell-outlet-select {
		flex: 1 1 auto;
		min-width: 0;
		max-width: none;
	}
	#app-header .shell-shift-pill {
		max-width: 142px;
		padding: 0 10px;
		font-size: 12px;
	}
}

@media (max-width: 420px) {
	.shell-training-text-full {
		display: none;
	}
	.shell-training-text-short {
		display: inline;
	}
}

@media (max-width: 380px) {
	.shell-header-left,
	.shell-header-right {
		gap: 6px;
	}
	.shell-training-text-short {
		display: none;
	}
	.shell-training-badge {
		padding: 5px 6px;
	}
	#app-header .shell-shift-pill {
		max-width: 108px;
		padding: 0 8px;
		font-size: 11.5px;
	}
}

.shell-ptr-indicator {
	position: fixed;
	top: calc(var(--header-height, 56px) + env(safe-area-inset-top, 0px));
	left: 50%;
	z-index: 60;
	width: 40px;
	height: 40px;
	border-radius: 999px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e2e8f0);
	box-shadow: 0 6px 18px rgba(15, 23, 42, 0.12);
	display: flex;
	align-items: center;
	justify-content: center;
	color: var(--v2-muted, #64748b);
	pointer-events: none;
	opacity: 0;
	transform: translate3d(-50%, -56px, 0);
	will-change: transform, opacity;
}
.shell-ptr-indicator.is-armed,
.shell-ptr-indicator.is-refreshing {
	color: var(--primary, #0070cc);
	border-color: rgba(0, 112, 204, 0.28);
}
.shell-ptr-icon {
	font-size: 20px;
	line-height: 1;
}
.shell-ptr-indicator.is-refreshing .shell-ptr-icon {
	animation: shell-ptr-spin 700ms linear infinite;
}
@keyframes shell-ptr-spin {
	from {
		transform: rotate(0deg);
	}
	to {
		transform: rotate(360deg);
	}
}
@media (prefers-reduced-motion: reduce) {
	.shell-ptr-indicator.is-refreshing .shell-ptr-icon {
		animation: none;
	}
}
.sr-only {
	position: absolute;
	width: 1px;
	height: 1px;
	padding: 0;
	margin: -1px;
	overflow: hidden;
	clip: rect(0, 0, 0, 0);
	white-space: nowrap;
	border: 0;
}
</style>
