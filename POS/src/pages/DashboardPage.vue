<template>
	<section class="dashboard-page">
		<header class="dash-hero">
			<div class="dash-hero-copy">
				<span class="dash-date">{{ formattedToday }}</span>
				<h1 class="dash-title">{{ greetingText }}</h1>
				<p v-if="activeOutletLabel" class="dash-subtitle">
					{{ activeOutletLabel }}
					<span v-if="roleDisplayName" class="dash-role-pill">{{ roleDisplayName }}</span>
				</p>
			</div>

			<div class="dash-hero-actions">
				<select
					v-if="auth.outlets.length > 1"
					class="form-input form-select dash-outlet-select"
					data-dashboard-outlet-switcher
					:value="activeOutletCode"
					:disabled="switchingOutlet"
					:aria-label="t('shell.outletSwitcher')"
					@change="handleOutletSwitch"
				>
					<option
						v-for="outlet in auth.outlets"
						:key="outlet.name"
						:value="outlet.name"
					>
						{{ outlet.outlet_name || outlet.name }}
					</option>
				</select>

				<router-link
					v-if="auth.hasCapability('can_sell')"
					to="/cashier"
					class="btn btn-primary dash-primary-cta"
					data-dashboard-open-cashier
				>
					<span class="ms" aria-hidden="true">point_of_sale</span>
					<span>{{ t("dashboard.openCashier") }}</span>
				</router-link>
			</div>
		</header>

		<NoticeBanner
			v-if="errorMessage"
			type="error"
			:inline="true"
			:message="errorMessage"
			class="dash-notice"
			@close="errorMessage = ''"
		/>

		<div v-if="!activeOutletCode" class="dash-surface dash-empty">
			<EmptyState
				icon="storefront"
				:title="t('dashboard.noOutletTitle')"
				:message="t('common.noOutlet')"
			/>
		</div>

		<template v-else>
			<section
				v-if="readiness && !readiness.ready"
				class="dash-readiness"
				data-readiness-card
			>
				<div class="dash-readiness-head">
					<div>
						<h2 class="dash-section-title">{{ t("dashboard.readinessTitle") }}</h2>
						<p class="dash-section-sub">{{ t("dashboard.readinessSubtitle") }}</p>
					</div>
					<StatusBadge :label="t('dashboard.readinessPending')" tone="warning" />
				</div>
				<ul class="dash-check-list">
					<li
						v-for="check in readiness.checks"
						:key="check.key"
						class="dash-check-row"
						:class="{ 'is-done': check.done }"
						:data-readiness-check="check.key"
					>
						<span class="dash-check-icon" aria-hidden="true">
							<span class="ms">{{ check.done ? "check_circle" : "radio_button_unchecked" }}</span>
						</span>
						<span class="dash-check-label">{{ check.label }}</span>
						<router-link
							v-if="!check.done && canNavigateAction(check.action)"
							:to="check.action"
							class="dash-inline-link"
						>
							{{ t("dashboard.readinessFix") }}
						</router-link>
					</li>
				</ul>
			</section>

			<section class="dash-shift-strip" data-dashboard-shift-card>
				<div class="dash-shift-info">
					<span
						class="dash-shift-indicator"
						:class="shiftStatusTone"
						aria-hidden="true"
					/>
					<div class="dash-shift-copy">
						<strong class="dash-shift-title">{{ shiftCardTitle }}</strong>
						<span class="dash-shift-meta">{{ shiftCardSubtitle }}</span>
					</div>
				</div>
				<div class="dash-shift-actions">
					<button
						v-if="auth.activeShift"
						type="button"
						class="btn btn-secondary dash-btn"
						data-dashboard-close-shift
						@click="openShiftModal('close')"
					>
						<span class="ms" aria-hidden="true">lock_clock</span>
						<span>{{ t("dashboard.manageShift") }}</span>
					</button>
					<button
						v-else-if="otherCashierOpenShift && auth.hasCapability('can_join_shift')"
						type="button"
						class="btn btn-secondary dash-btn"
						data-dashboard-join-shift
						@click="openShiftModal('open')"
					>
						<span class="ms" aria-hidden="true">group_add</span>
						<span>{{ t("dashboard.joinShift") }}</span>
					</button>
					<button
						v-else-if="auth.hasCapability('can_sell')"
						type="button"
						class="btn btn-secondary dash-btn"
						data-dashboard-start-shift
						@click="openShiftModal('open')"
					>
						<span class="ms" aria-hidden="true">play_arrow</span>
						<span>{{ t("dashboard.startShift") }}</span>
					</button>
				</div>
			</section>

			<div class="dash-kpi-grid" data-dashboard-kpis>
				<router-link to="/transactions" class="dash-kpi-card" data-kpi-sales>
					<span class="dash-kpi-label">{{ t("dashboard.kpiSales") }}</span>
					<strong class="dash-kpi-value tabular-nums">{{ formatRupiah(kpis.today_sales) }}</strong>
					<span class="dash-kpi-sub">{{ t("dashboard.kpiTodaySub") }}</span>
				</router-link>

				<router-link to="/transactions" class="dash-kpi-card" data-kpi-orders>
					<span class="dash-kpi-label">{{ t("dashboard.kpiOrders") }}</span>
					<strong class="dash-kpi-value tabular-nums">{{ kpis.today_orders }}</strong>
					<span class="dash-kpi-sub">{{ t("dashboard.kpiOrdersSub") }}</span>
				</router-link>

				<component
					:is="auth.hasCapability('can_manage_expenses') ? 'router-link' : 'div'"
					:to="auth.hasCapability('can_manage_expenses') ? '/finance/expenses' : undefined"
					class="dash-kpi-card"
					data-kpi-expenses
				>
					<span class="dash-kpi-label">{{ t("dashboard.kpiExpenses") }}</span>
					<strong class="dash-kpi-value tabular-nums">{{ formatRupiah(kpis.today_expenses) }}</strong>
					<span class="dash-kpi-sub">{{ t("dashboard.kpiTodaySub") }}</span>
				</component>

				<router-link
					:to="kpis.pending_drafts > 0 && auth.hasCapability('can_sell') ? '/cashier' : '/transactions'"
					class="dash-kpi-card"
					data-kpi-drafts
				>
					<span class="dash-kpi-label">{{ t("dashboard.kpiDrafts") }}</span>
					<strong class="dash-kpi-value tabular-nums">{{ kpis.pending_drafts }}</strong>
					<span class="dash-kpi-sub">{{ t("dashboard.kpiDraftsSub") }}</span>
				</router-link>
			</div>

			<div class="dash-two-col">
				<section class="dash-surface" data-dashboard-recent-orders>
					<div class="dash-surface-head">
						<h2 class="dash-section-title">{{ t("dashboard.recentOrdersTitle") }}</h2>
						<router-link
							v-if="auth.hasAnyCapability(['can_sell', 'can_view_reports'])"
							to="/transactions"
							class="dash-inline-link"
						>
							{{ t("dashboard.viewAll") }}
						</router-link>
					</div>

					<div v-if="loading" class="dash-loading">{{ t("common.loading") }}</div>
					<EmptyState
						v-else-if="!recentOrders.length"
						icon="receipt_long"
						:title="t('dashboard.noOrdersTitle')"
						:message="t('dashboard.noOrdersBody')"
					/>
					<ul v-else class="dash-list">
						<li
							v-for="order in recentOrders"
							:key="order.name"
							class="dash-list-row"
							:data-recent-order="order.name"
							@click="openOrder(order)"
						>
							<div class="dash-row-main">
								<div class="dash-row-title-line">
									<strong class="dash-row-title">{{ order.order_no || order.name }}</strong>
									<StatusBadge
										:label="orderStatusLabel(order.status)"
										:tone="orderStatusTone(order.status)"
									/>
								</div>
								<span class="dash-row-sub">
									{{ orderMetaLine(order) }}
								</span>
							</div>
							<strong class="dash-row-amount tabular-nums">
								{{ formatRupiah(order.grand_total) }}
							</strong>
						</li>
					</ul>
				</section>

				<section class="dash-surface" data-dashboard-low-stock>
					<div class="dash-surface-head">
						<h2 class="dash-section-title">{{ t("dashboard.lowStockTitle") }}</h2>
						<router-link
							v-if="restockPath"
							:to="restockPath"
							class="dash-inline-link"
						>
							{{ t("dashboard.restockAction") }}
						</router-link>
					</div>

					<div v-if="loading" class="dash-loading">{{ t("common.loading") }}</div>
					<EmptyState
						v-else-if="!lowStockProducts.length"
						icon="inventory_2"
						:title="t('dashboard.stockHealthyTitle')"
						:message="t('dashboard.stockHealthyBody')"
					/>
					<ul v-else class="dash-list">
						<li
							v-for="prod in lowStockProducts"
							:key="prod.name"
							class="dash-list-row"
							:data-low-stock-product="prod.name"
						>
							<div class="dash-row-main">
								<strong class="dash-row-title">{{ prod.product_name }}</strong>
								<span v-if="prod.sku" class="dash-row-sub">{{ prod.sku }}</span>
							</div>
							<StatusBadge
								:label="`${prod.current_stock}${prod.unit_name ? ` ${prod.unit_name}` : ''}`"
								:tone="Number(prod.current_stock) <= 0 ? 'danger' : 'warning'"
							/>
						</li>
					</ul>
				</section>
			</div>
		</template>

		<ShiftActionDialogs
			v-model:open="shiftDialogOpen"
			:mode="shiftDialogMode"
			:outlet="activeOutletCode"
			:shift="shiftDialogTarget"
			:load-opening-context="true"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { callGetMethod } from "@/api/client"
import ShiftActionDialogs from "@/components/shifts/ShiftActionDialogs.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { formatDateTime, formatRupiah, t } from "@/utils/i18n"

const DATE_LONG_FORMATTER = new Intl.DateTimeFormat("id-ID", {
	weekday: "long",
	day: "numeric",
	month: "long",
	year: "numeric",
})

const auth = useAuthStore()
const router = useRouter()

const loading = ref(false)
const switchingOutlet = ref(false)
const errorMessage = ref("")
const readiness = ref(auth.readiness)
const recentOrders = ref([])
const lowStockProducts = ref([])
const kpis = reactive({
	today_sales: 0,
	today_orders: 0,
	today_expenses: 0,
	pending_drafts: 0,
})
const shiftDialogOpen = ref(false)
const shiftDialogMode = ref("open")
const shiftDialogTarget = ref(null)

let isMounted = true
let loadSeq = 0

const activeOutletCode = computed(() => auth.activeOutlet?.name || "")
const activeOutletLabel = computed(
	() => auth.activeOutlet?.outlet_name || auth.activeOutlet?.name || "",
)
const roleDisplayName = computed(() => {
	if (auth.roleProfile) {
		const key = `role.${auth.roleProfile}`
		const translated = t(key)
		return translated === key ? auth.roleProfile : translated
	}
	if (auth.roleLevel) {
		const key = `role.${auth.roleLevel}`
		const translated = t(key)
		return translated === key ? auth.roleLevel : translated
	}
	return ""
})
const greetingText = computed(() => {
	const name = (auth.user?.full_name || auth.user?.name || "").trim().split(/\s+/)[0] || ""
	return name ? t("dashboard.greetingNamed", { name }) : t("dashboard.greetingDefault")
})
const formattedToday = computed(() => DATE_LONG_FORMATTER.format(new Date(auth.serverNowMs())))
const otherCashierOpenShift = computed(() => {
	if (auth.activeShift || !auth.outletOpenShift) {
		return null
	}
	return auth.outletOpenShift
})
const shiftStatusTone = computed(() => {
	if (auth.activeShift) {
		return "is-open"
	}
	if (otherCashierOpenShift.value) {
		return "is-other"
	}
	return "is-closed"
})
const shiftCardTitle = computed(() => {
	if (auth.activeShift) {
		const label = auth.activeShift.shift_label || t("shell.shiftDefaultLabel")
		return t("dashboard.shiftActiveTitle", { label })
	}
	if (otherCashierOpenShift.value) {
		return t("dashboard.shiftOtherOpenTitle", {
			cashier:
				otherCashierOpenShift.value.cashier_name ||
				otherCashierOpenShift.value.cashier ||
				"-",
		})
	}
	return t("dashboard.shiftClosedTitle")
})
const shiftCardSubtitle = computed(() => {
	if (auth.activeShift) {
		const opened = formatDateTime(auth.activeShift.opened_at)
		return opened ? t("dashboard.shiftOpenedAt", { time: opened }) : t("dashboard.shiftReadyBody")
	}
	if (otherCashierOpenShift.value) {
		return t("dashboard.shiftOtherOpenBody")
	}
	return t("dashboard.shiftClosedBody")
})
const restockPath = computed(() => {
	if (auth.hasCapability("can_manage_inventory")) {
		return "/inventory/in"
	}
	if (!auth.isInventoryEnabled && auth.hasCapability("can_sell")) {
		return "/daily-stock"
	}
	return ""
})

function canNavigateAction(path) {
	if (path === "/catalog/payments" || path === "/catalog/products") {
		return auth.hasCapability("can_manage_catalog")
	}
	return true
}

function orderStatusLabel(status) {
	if (status === "Draft") return t("transactions.statusDraft")
	if (status === "Voided") return t("transactions.statusVoided")
	if (status === "Returned") return t("transactions.statusReturned")
	return t("transactions.statusPaid")
}

function orderStatusTone(status) {
	if (status === "Draft") return "warning"
	if (status === "Voided") return "danger"
	if (status === "Returned") return "gray"
	return "success"
}

function orderMetaLine(order) {
	const parts = []
	if (order.table_label) parts.push(order.table_label)
	if (order.customer_name) parts.push(order.customer_name)
	if (order.payment_method_name) parts.push(order.payment_method_name)
	const timeStr = formatDateTime(order.order_datetime)
	if (timeStr) parts.push(timeStr)
	return parts.join(" · ") || "-"
}

function openOrder(order) {
	if (order.status === "Draft" && auth.hasCapability("can_sell")) {
		router.push({ path: "/cashier", query: { draft: order.name } })
		return
	}
	if (auth.hasAnyCapability(["can_sell", "can_view_reports"])) {
		router.push("/transactions")
	}
}

function openShiftModal(mode) {
	if (!activeOutletCode.value) {
		return
	}
	shiftDialogTarget.value = auth.activeShift ? { ...auth.activeShift } : null
	shiftDialogMode.value = mode
	shiftDialogOpen.value = true
}

async function handleOutletSwitch(event) {
	const nextOutlet = event.target.value
	if (!nextOutlet || nextOutlet === activeOutletCode.value) {
		return
	}
	switchingOutlet.value = true
	errorMessage.value = ""
	try {
		await auth.switchOutlet(nextOutlet)
	} catch (error) {
		errorMessage.value = error?.message || t("shell.switchOutletError")
		event.target.value = activeOutletCode.value
	} finally {
		switchingOutlet.value = false
	}
}

async function loadSummary() {
	if (!activeOutletCode.value) {
		return
	}
	const seq = ++loadSeq
	loading.value = true
	errorMessage.value = ""
	try {
		const res = await callGetMethod("ropi_pos_2.api.auth.get_dashboard_summary", {
			outlet: activeOutletCode.value,
		})
		if (!isMounted || seq !== loadSeq) {
			return
		}
		readiness.value = res?.readiness ?? auth.readiness
		auth.readiness = readiness.value
		if (res && Object.hasOwn(res, "active_shift")) {
			auth.activeShift = res.active_shift ?? null
		}
		if (res && Object.hasOwn(res, "outlet_open_shift")) {
			auth.outletOpenShift = res.outlet_open_shift ?? null
		}
		if (res?.server_now) {
			auth.syncServerTime(res.server_now)
		}
		kpis.today_sales = Number(res?.kpis?.today_sales || 0)
		kpis.today_orders = Number(res?.kpis?.today_orders || 0)
		kpis.today_expenses = Number(res?.kpis?.today_expenses || 0)
		kpis.pending_drafts = Number(res?.kpis?.pending_drafts || 0)
		recentOrders.value = Array.isArray(res?.recent_orders) ? res.recent_orders : []
		lowStockProducts.value = Array.isArray(res?.low_stock_products) ? res.low_stock_products : []
	} catch (error) {
		if (!isMounted || seq !== loadSeq) {
			return
		}
		errorMessage.value = error?.message || t("common.loadFailed")
	} finally {
		if (isMounted && seq === loadSeq) {
			loading.value = false
		}
	}
}

watch(activeOutletCode, () => {
	loadSummary()
})

watch(shiftDialogOpen, (isOpen, wasOpen) => {
	if (wasOpen && !isOpen) {
		shiftDialogTarget.value = null
		loadSummary()
	}
})

onMounted(() => {
	loadSummary()
})

onBeforeUnmount(() => {
	isMounted = false
	loadSeq += 1
})
</script>

<style scoped>
.dashboard-page {
	width: 100%;
	max-width: 1120px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 18px;
}
.dash-hero {
	display: flex;
	align-items: flex-end;
	justify-content: space-between;
	gap: 16px;
	flex-wrap: wrap;
}
.dash-hero-copy {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
}
.dash-date {
	font-size: 13px;
	font-weight: 500;
	color: var(--v2-muted, #64748b);
}
.dash-title {
	margin: 0;
	font-size: 24px;
	line-height: 1.2;
	font-weight: 700;
	letter-spacing: -0.02em;
	color: var(--v2-ink, #0f172a);
}
.dash-subtitle {
	margin: 0;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	font-size: 14px;
	color: var(--v2-muted, #475569);
}
.dash-role-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 12px;
	font-weight: 600;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
.dash-hero-actions {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}
.dash-outlet-select {
	min-height: 42px;
	min-width: 180px;
	max-width: 240px;
}
.dash-primary-cta {
	min-height: 44px;
	padding: 0 20px;
	gap: 8px;
	font-weight: 600;
	text-decoration: none;
}
.dash-readiness {
	background: #fffbeb;
	border: 1px solid #fde68a;
	border-radius: 16px;
	padding: 16px 20px;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.dash-readiness-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
}
.dash-section-title {
	margin: 0;
	font-size: 15px;
	line-height: 1.3;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.dash-section-sub {
	margin: 2px 0 0;
	font-size: 13px;
	color: #78350f;
}
.dash-check-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.dash-check-row {
	display: flex;
	align-items: center;
	gap: 10px;
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.dash-check-row.is-done {
	color: var(--v2-muted, #64748b);
}
.dash-check-icon {
	width: 22px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #d97706;
}
.dash-check-row.is-done .dash-check-icon {
	color: #16a34a;
}
.dash-check-label {
	flex: 1;
	min-width: 0;
}
.dash-shift-strip {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 14px 18px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 14px;
	flex-wrap: wrap;
}
.dash-shift-info {
	display: flex;
	align-items: center;
	gap: 12px;
	min-width: 0;
}
.dash-shift-indicator {
	width: 10px;
	height: 10px;
	border-radius: 999px;
	flex-shrink: 0;
	background: #94a3b8;
}
.dash-shift-indicator.is-open {
	background: #16a34a;
}
.dash-shift-indicator.is-other {
	background: #d97706;
}
.dash-shift-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.dash-shift-title {
	font-size: 14.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.dash-shift-meta {
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.dash-btn {
	min-height: 40px;
	gap: 6px;
}
.dash-kpi-grid {
	display: grid;
	grid-template-columns: repeat(4, minmax(0, 1fr));
	gap: 12px;
}
.dash-kpi-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 16px 18px;
	display: flex;
	flex-direction: column;
	gap: 6px;
	text-decoration: none;
	color: inherit;
	transition: border-color 0.15s ease;
}
a.dash-kpi-card:hover {
	border-color: var(--primary, #0070cc);
}
.dash-kpi-label {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
}
.dash-kpi-value {
	font-size: 22px;
	line-height: 1.2;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.dash-kpi-sub {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.dash-two-col {
	display: grid;
	grid-template-columns: minmax(0, 1.3fr) minmax(0, 1fr);
	gap: 16px;
	align-items: start;
}
.dash-surface {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 18px 20px;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.dash-surface-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.dash-inline-link {
	font-size: 13px;
	font-weight: 600;
	color: var(--primary, #0070cc);
	text-decoration: none;
	flex-shrink: 0;
}
.dash-inline-link:hover {
	text-decoration: underline;
}
.dash-loading {
	padding: 20px 0;
	text-align: center;
	font-size: 14px;
	color: var(--v2-muted, #64748b);
}
.dash-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
}
.dash-list-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 4px;
	border-bottom: 1px solid var(--v2-border, #f1f5f9);
	cursor: pointer;
}
.dash-list-row:last-child {
	border-bottom: 0;
	padding-bottom: 2px;
}
.dash-row-main {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
}
.dash-row-title-line {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.dash-row-title {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.dash-row-sub {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.dash-row-amount {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	flex-shrink: 0;
}
@media (max-width: 900px) {
	.dash-kpi-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.dash-two-col {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 520px) {
	.dash-hero {
		align-items: stretch;
	}
	.dash-hero-actions {
		width: 100%;
	}
	.dash-primary-cta {
		flex: 1;
		justify-content: center;
	}
	.dash-kpi-value {
		font-size: 18px;
	}
}
</style>
