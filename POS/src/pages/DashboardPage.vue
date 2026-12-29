<template>
	<section class="dashboard-page">
		<header class="dash-header">
			<div class="dash-header-copy">
				<h1 class="dash-title">{{ pageTitle }}</h1>
				<p class="dash-date">{{ formattedToday }}</p>
			</div>

			<router-link
				v-if="auth.hasCapability('can_sell')"
				to="/cashier"
				class="btn btn-primary dash-primary-cta"
				data-dashboard-open-cashier
			>
				<span class="ms" aria-hidden="true">point_of_sale</span>
				<span>{{ t("dashboard.openCashier") }}</span>
			</router-link>
		</header>

		<NoticeBanner
			v-if="errorMessage"
			type="error"
			:message="errorMessage"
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
				v-if="readiness && readinessChecks.length"
				class="dash-readiness"
				:class="{
					'is-ready': readiness.ready && !readinessAllDone,
					'is-complete': readinessAllDone,
					'is-collapsed': !setupExpanded,
				}"
				data-readiness-card
			>
				<button
					type="button"
					class="dash-readiness-head"
					data-readiness-toggle
					:aria-expanded="String(setupExpanded)"
					@click="toggleSetupExpanded"
				>
					<div class="dash-readiness-copy">
						<div class="dash-readiness-title-row">
							<span class="dash-readiness-lead-icon" aria-hidden="true">
								<span class="ms">
									{{ readinessAllDone ? "verified" : readiness.ready ? "task_alt" : "fact_check" }}
								</span>
							</span>
							<h2 class="dash-section-title">{{ t("dashboard.readinessTitle") }}</h2>
							<span class="dash-readiness-count tabular-nums" data-readiness-progress>
								{{
									t("dashboard.readinessProgress", {
										done: readinessCompletedCount,
										total: readinessTotalCount,
									})
								}}
							</span>
						</div>
						<p v-if="setupExpanded" class="dash-readiness-sub">
							{{ readinessSubtitle }}
						</p>
					</div>
					<div class="dash-readiness-right">
						<StatusBadge :label="readinessBadgeLabel" :tone="readinessBadgeTone" />
						<span class="dash-readiness-chevron ms" aria-hidden="true">
							{{ setupExpanded ? "expand_less" : "expand_more" }}
						</span>
					</div>
				</button>

				<div class="dash-progress-track" aria-hidden="true">
					<div
						class="dash-progress-fill"
						:style="{ width: `${readinessProgressPct}%` }"
					/>
				</div>

				<ul v-if="setupExpanded" class="dash-check-list">
					<li
						v-for="check in readinessChecks"
						:key="check.key"
						class="dash-check-row"
						:class="{ 'is-done': check.done }"
						:data-readiness-check="check.key"
					>
						<span class="dash-check-icon" aria-hidden="true">
							<span class="ms">{{ check.done ? "check_circle" : "pending" }}</span>
						</span>
						<span class="dash-check-main">
							<span class="dash-check-label">{{ check.label }}</span>
							<span
								class="dash-check-tag"
								:class="
									check.done
										? 'is-done'
										: check.required !== false
											? 'is-required'
											: 'is-optional'
								"
							>
								{{
									check.done
										? t("dashboard.readinessTagDone")
										: check.required !== false
											? t("dashboard.readinessTagRequired")
											: t("dashboard.readinessTagOptional")
								}}
							</span>
						</span>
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
				<div v-if="shiftActionLabel" class="dash-shift-actions">
					<button
						type="button"
						class="btn btn-secondary dash-shift-btn"
						:data-dashboard-close-shift="auth.activeShift ? '' : undefined"
						:data-dashboard-join-shift="
							!auth.activeShift && otherCashierOpenShift ? '' : undefined
						"
						:data-dashboard-start-shift="
							!auth.activeShift && !otherCashierOpenShift ? '' : undefined
						"
						@click="triggerShiftDialog"
					>
						<span class="ms" aria-hidden="true">{{ shiftActionIcon }}</span>
						<span>{{ shiftActionLabel }}</span>
					</button>
				</div>
			</section>

			<div
				class="dash-kpi-grid"
				:class="{
					'is-single': !canSeeExpenses && !canSeeProfit,
					'is-four': canSeeExpenses && canSeeProfit,
				}"
				data-dashboard-kpis
			>
				<router-link
					to="/transactions"
					class="dash-kpi-card is-primary"
					data-kpi-sales
				>
					<span class="dash-kpi-label">{{ t("dashboard.kpiSales") }}</span>
					<strong class="dash-kpi-value tabular-nums">
						{{ formatRupiah(kpis.today_sales) }}
					</strong>
					<span class="dash-kpi-sub tabular-nums" data-kpi-orders>
						{{ t("dashboard.kpiPaidCount", { count: formatCount(kpis.today_orders) }) }}
					</span>
				</router-link>

				<component
					:is="auth.hasCapability('can_manage_expenses') ? 'router-link' : 'div'"
					v-if="canSeeExpenses"
					:to="auth.hasCapability('can_manage_expenses') ? '/finance/expenses' : undefined"
					class="dash-kpi-card"
					data-kpi-expenses
				>
					<span class="dash-kpi-label">{{ t("dashboard.kpiExpenses") }}</span>
					<strong class="dash-kpi-value tabular-nums">
						{{ formatRupiah(kpis.today_expenses) }}
					</strong>
					<span class="dash-kpi-sub">{{ t("dashboard.kpiExpensesSub") }}</span>
				</component>

				<component
					:is="auth.hasCapability('can_view_reports') ? 'router-link' : 'div'"
					v-if="canSeeProfit"
					:to="auth.hasCapability('can_view_reports') ? '/reports/profit-loss' : undefined"
					class="dash-kpi-card"
					data-kpi-gross-profit
				>
					<span class="dash-kpi-label">{{ t("dashboard.kpiGrossProfit") }}</span>
					<strong
						class="dash-kpi-value tabular-nums"
						:class="profitToneClass(kpis.today_gross_profit)"
					>
						{{ formatRupiah(kpis.today_gross_profit) }}
					</strong>
					<span class="dash-kpi-sub tabular-nums">
						{{ t("dashboard.kpiMarginSub", { pct: formatPercent(kpis.gross_margin_pct) }) }}
					</span>
				</component>

				<component
					:is="auth.hasCapability('can_view_reports') ? 'router-link' : 'div'"
					v-if="canSeeProfit"
					:to="auth.hasCapability('can_view_reports') ? '/reports/profit-loss' : undefined"
					class="dash-kpi-card"
					data-kpi-net-profit
				>
					<span class="dash-kpi-label">{{ t("dashboard.kpiNetProfit") }}</span>
					<strong
						class="dash-kpi-value tabular-nums"
						:class="profitToneClass(kpis.today_net_profit)"
					>
						{{ formatRupiah(kpis.today_net_profit) }}
					</strong>
					<span class="dash-kpi-sub tabular-nums">
						{{ t("dashboard.kpiMarginSub", { pct: formatPercent(kpis.net_margin_pct) }) }}
					</span>
				</component>
			</div>

			<router-link
				v-if="kpis.pending_drafts > 0"
				:to="auth.hasCapability('can_sell') ? '/cashier' : '/transactions'"
				class="dash-drafts-banner"
				data-kpi-drafts
			>
				<span class="dash-drafts-icon" aria-hidden="true">
					<span class="ms">receipt_long</span>
				</span>
				<span class="dash-drafts-copy">
					<strong class="dash-drafts-title tabular-nums">
						{{ t("dashboard.draftsBannerTitle", { count: formatCount(kpis.pending_drafts) }) }}
					</strong>
					<span class="dash-drafts-sub">{{ t("dashboard.draftsBannerBody") }}</span>
				</span>
				<span class="dash-drafts-chevron ms" aria-hidden="true">chevron_right</span>
			</router-link>

			<div
				class="dash-lists-grid"
				:class="{ 'has-low-stock': lowStockProducts.length > 0 }"
			>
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

					<p v-if="loading" class="dash-quiet-state">{{ t("common.loading") }}</p>
					<p v-else-if="!recentOrders.length" class="dash-quiet-state" data-recent-orders-empty>
						{{ t("dashboard.noOrdersTitle") }}
					</p>
					<ul v-else class="dash-list">
						<li v-for="order in recentOrders" :key="order.name" class="dash-list-item">
							<button
								type="button"
								class="dash-list-row"
								:data-recent-order="order.name"
								@click="openOrder(order)"
							>
								<span class="dash-row-main">
									<span class="dash-row-title-line">
										<strong class="dash-row-title">{{ order.order_no || order.name }}</strong>
										<StatusBadge
											:label="orderStatusLabel(order.status)"
											:tone="orderStatusTone(order.status)"
										/>
									</span>
									<span class="dash-row-sub">
										{{ orderMetaLine(order) }}
									</span>
								</span>
								<strong class="dash-row-amount tabular-nums">
									{{ formatRupiah(order.grand_total) }}
								</strong>
							</button>
						</li>
					</ul>
				</section>

				<section
					v-if="lowStockProducts.length > 0"
					class="dash-surface"
					data-dashboard-low-stock
				>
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

					<ul class="dash-list">
						<li
							v-for="prod in lowStockProducts"
							:key="prod.name"
							class="dash-list-item dash-stock-row"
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
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"
import { useRouter } from "vue-router"
import { callGetMethod } from "@/api/client"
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
const errorMessage = ref("")
const readiness = ref(auth.readiness)
const setupUserToggled = ref(false)
const setupManualExpanded = ref(false)
const recentOrders = ref([])
const lowStockProducts = ref([])
const kpis = reactive({
	today_sales: 0,
	today_orders: 0,
	today_expenses: 0,
	today_gross_profit: 0,
	today_net_profit: 0,
	gross_margin_pct: 0,
	net_margin_pct: 0,
	pending_drafts: 0,
})

let isMounted = true
let loadSeq = 0

const activeOutletCode = computed(() => auth.activeOutlet?.name || "")
const pageTitle = computed(
	() => auth.activeOutlet?.outlet_name || auth.activeOutlet?.name || t("dashboard.greetingDefault"),
)
const formattedToday = computed(() =>
	DATE_LONG_FORMATTER.format(new Date(auth.serverNowMs())),
)
const canSeeExpenses = computed(() =>
	auth.hasAnyCapability(["can_manage_expenses", "can_view_reports"]),
)
const canSeeProfit = computed(() => auth.hasCapability("can_view_hpp"))
const readinessChecks = computed(() =>
	Array.isArray(readiness.value?.checks) ? readiness.value.checks : [],
)
const readinessTotalCount = computed(
	() => Number(readiness.value?.total_count ?? readinessChecks.value.length) || 0,
)
const readinessCompletedCount = computed(() => {
	if (readiness.value?.completed_count !== undefined && readiness.value?.completed_count !== null) {
		return Number(readiness.value.completed_count) || 0
	}
	return readinessChecks.value.filter((item) => item.done).length
})
const readinessProgressPct = computed(() => {
	if (!readinessTotalCount.value) return 0
	return Math.min(100, Math.round((readinessCompletedCount.value / readinessTotalCount.value) * 100))
})
const readinessAllDone = computed(
	() =>
		Boolean(readiness.value?.ready) &&
		readinessTotalCount.value > 0 &&
		readinessCompletedCount.value >= readinessTotalCount.value,
)
const setupExpanded = computed(() =>
	setupUserToggled.value ? setupManualExpanded.value : !readiness.value?.ready,
)
const readinessBadgeLabel = computed(() => {
	if (readinessAllDone.value) return t("dashboard.readinessCompleteBadge")
	if (readiness.value?.ready) return t("dashboard.readinessReadyBadge")
	return t("dashboard.readinessPending")
})
const readinessBadgeTone = computed(() => {
	if (readinessAllDone.value) return "success"
	if (readiness.value?.ready) return "info"
	return "warning"
})
const readinessSubtitle = computed(() => {
	if (readinessAllDone.value) return t("dashboard.readinessAllDoneSub")
	if (readiness.value?.ready) return t("dashboard.readinessReadySub")
	return t("dashboard.readinessSubtitle")
})
const otherCashierOpenShift = computed(() =>
	!auth.activeShift && auth.outletOpenShift ? auth.outletOpenShift : null,
)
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
		return auth.hasCapability("can_join_shift")
			? t("dashboard.shiftOtherOpenBody")
			: t("dashboard.shiftOtherOpenWaitBody")
	}
	return t("dashboard.shiftClosedBody")
})
const shiftActionLabel = computed(() => {
	if (auth.activeShift) {
		return t("dashboard.manageShift")
	}
	if (otherCashierOpenShift.value && auth.hasCapability("can_join_shift")) {
		return t("dashboard.joinShift")
	}
	if (auth.hasCapability("can_sell")) {
		return t("dashboard.startShift")
	}
	return ""
})
const shiftActionIcon = computed(() => {
	if (auth.activeShift) {
		return "lock_clock"
	}
	if (otherCashierOpenShift.value) {
		return "people"
	}
	return "play_arrow"
})
const restockPath = computed(() => {
	if (auth.hasCapability("can_manage_inventory")) {
		return "/inventory/in"
	}
	if (auth.hasAnyCapability(["can_sell", "can_manage_catalog"])) {
		return "/catalog/products"
	}
	return ""
})

function toggleSetupExpanded() {
	setupManualExpanded.value = !setupExpanded.value
	setupUserToggled.value = true
}

function triggerShiftDialog() {
	auth.requestShiftDialog(auth.activeShift ? "close" : "open")
}

function canNavigateAction(path) {
	if (path === "/catalog/payments" || path === "/catalog/products" || path === "/catalog/taxonomy") {
		return auth.hasCapability("can_manage_catalog")
	}
	if (path === "/inventory/in") {
		return auth.hasCapability("can_manage_inventory")
	}
	if (path === "/outlets") {
		return auth.hasCapability("can_manage_outlet_settings")
	}
	if (path === "/users") {
		return auth.hasCapability("can_manage_outlet_users")
	}
	return true
}

function formatPercent(value) {
	const num = Number(value)
	if (!Number.isFinite(num)) return "0"
	return num.toFixed(1).replace(/\.0$/, "").replace(".", ",")
}

function profitToneClass(value) {
	const num = Number(value) || 0
	if (num < 0) return "is-negative"
	if (num > 0) return "is-positive"
	return ""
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

function formatCount(value) {
	return Math.max(0, Math.round(Number(value) || 0)).toLocaleString("id-ID")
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
		kpis.today_gross_profit = Number(res?.kpis?.today_gross_profit || 0)
		kpis.today_net_profit = Number(res?.kpis?.today_net_profit || 0)
		kpis.gross_margin_pct = Number(res?.kpis?.gross_margin_pct || 0)
		kpis.net_margin_pct = Number(res?.kpis?.net_margin_pct || 0)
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
	setupUserToggled.value = false
	setupManualExpanded.value = false
	loadSummary()
})

watch(
	() => auth.shiftDialog.open,
	(isOpen, wasOpen) => {
		if (wasOpen && !isOpen) {
			loadSummary()
		}
	},
)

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
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.dash-header {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.dash-header-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
	flex: 1 1 200px;
}
.dash-title {
	margin: 0;
	font-size: 20px;
	line-height: 1.25;
	font-weight: 600;
	letter-spacing: -0.015em;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.dash-date {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.dash-primary-cta {
	min-height: 44px;
	padding: 0 18px;
	gap: 8px;
	font-weight: 600;
	text-decoration: none;
	flex-shrink: 0;
}
.dash-readiness {
	background: #fffbeb;
	border: 1px solid #fde68a;
	border-radius: 16px;
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.dash-readiness.is-ready {
	background: var(--v2-surface, #ffffff);
	border-color: #bfdbfe;
}
.dash-readiness.is-complete {
	background: var(--v2-surface, #ffffff);
	border-color: #bbf7d0;
}
.dash-readiness.is-collapsed {
	gap: 8px;
}
.dash-readiness-head {
	width: 100%;
	min-height: 36px;
	padding: 2px 0;
	border: 0;
	background: transparent;
	text-align: left;
	font: inherit;
	color: inherit;
	cursor: pointer;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	touch-action: manipulation;
}
.dash-readiness-copy {
	min-width: 0;
	flex: 1;
}
.dash-readiness-title-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.dash-readiness-lead-icon {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #d97706;
}
.dash-readiness.is-ready .dash-readiness-lead-icon {
	color: var(--primary, #0070cc);
}
.dash-readiness.is-complete .dash-readiness-lead-icon {
	color: #16a34a;
}
.dash-readiness-lead-icon .ms {
	font-size: 20px;
}
.dash-readiness-count {
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
}
.dash-readiness-right {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
.dash-readiness-chevron {
	font-size: 20px;
	color: #475569;
}
.dash-progress-track {
	width: 100%;
	height: 6px;
	border-radius: 999px;
	background: rgba(15, 23, 42, 0.08);
	overflow: hidden;
}
.dash-progress-fill {
	height: 100%;
	border-radius: 999px;
	background: #d97706;
	transition: width 200ms ease-out;
}
.dash-readiness.is-ready .dash-progress-fill {
	background: var(--primary, #0070cc);
}
.dash-readiness.is-complete .dash-progress-fill {
	background: #16a34a;
}
.dash-section-title {
	margin: 0;
	font-size: 15px;
	line-height: 1.3;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.dash-readiness-sub {
	margin: 4px 0 0;
	font-size: 13px;
	color: #78350f;
}
.dash-readiness.is-ready .dash-readiness-sub,
.dash-readiness.is-complete .dash-readiness-sub {
	color: #475569;
}
.dash-check-list {
	list-style: none;
	margin: 2px 0 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.dash-check-row {
	display: flex;
	align-items: center;
	gap: 8px;
	font-size: 13.5px;
	color: var(--v2-ink, #0f172a);
}
.dash-check-row.is-done {
	color: #475569;
}
.dash-check-icon {
	width: 20px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #d97706;
}
.dash-check-row.is-done .dash-check-icon {
	color: #16a34a;
}
.dash-check-main {
	flex: 1;
	min-width: 0;
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.dash-check-label {
	overflow-wrap: anywhere;
}
.dash-check-tag {
	display: inline-flex;
	align-items: center;
	padding: 1px 7px;
	border-radius: 999px;
	font-size: 11px;
	font-weight: 600;
	white-space: nowrap;
}
.dash-check-tag.is-required {
	background: #fef3c7;
	color: #92400e;
}
.dash-check-tag.is-optional {
	background: #f1f5f9;
	color: #475569;
}
.dash-check-tag.is-done {
	background: #ecfdf3;
	color: #15803d;
}
.dash-shift-strip {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 14px 16px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.dash-shift-info {
	display: flex;
	align-items: flex-start;
	gap: 10px;
	min-width: 0;
	flex: 1 1 200px;
}
.dash-shift-indicator {
	width: 10px;
	height: 10px;
	margin-top: 5px;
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
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.dash-shift-meta {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	overflow-wrap: anywhere;
}
.dash-shift-actions {
	flex-shrink: 0;
}
.dash-shift-btn {
	min-height: 40px;
	gap: 6px;
}
.dash-kpi-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.dash-kpi-grid.is-four {
	grid-template-columns: repeat(4, minmax(0, 1fr));
}
.dash-kpi-grid.is-single {
	grid-template-columns: minmax(0, 1fr);
}
.dash-kpi-card {
	min-width: 0;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 16px;
	display: flex;
	flex-direction: column;
	gap: 4px;
	text-decoration: none;
	color: var(--v2-ink, #0f172a);
	transition:
		border-color 120ms ease-out,
		transform 100ms ease-out;
}
.dash-kpi-card.is-primary {
	background: var(--primary, #0070cc);
	border-color: var(--primary, #0070cc);
	color: #ffffff;
}
.dash-kpi-card:active {
	transform: scale(0.99);
}
.dash-kpi-label {
	font-size: 12.5px;
	font-weight: 600;
	color: #475569;
}
.dash-kpi-card.is-primary .dash-kpi-label {
	color: rgba(255, 255, 255, 0.88);
}
.dash-kpi-value {
	font-size: clamp(16px, 2.3vw, 22px);
	line-height: 1.25;
	font-weight: 700;
	letter-spacing: -0.015em;
	overflow-wrap: break-word;
}
.dash-kpi-value.is-positive {
	color: #15803d;
}
.dash-kpi-value.is-negative {
	color: #b91c1c;
}
.dash-kpi-sub {
	font-size: 12px;
	color: #475569;
}
.dash-kpi-card.is-primary .dash-kpi-sub {
	color: rgba(255, 255, 255, 0.84);
}
.dash-drafts-banner {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 12px 16px;
	border-radius: 14px;
	background: #fffbeb;
	border: 1px solid #fde68a;
	color: var(--v2-ink, #0f172a);
	text-decoration: none;
	transition:
		background-color 120ms ease-out,
		transform 100ms ease-out;
}
.dash-drafts-banner:active {
	transform: scale(0.99);
}
.dash-drafts-icon {
	width: 36px;
	height: 36px;
	border-radius: 10px;
	background: #fef3c7;
	color: #b45309;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.dash-drafts-copy {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 1px;
}
.dash-drafts-title {
	font-size: 14px;
	font-weight: 600;
	color: #78350f;
}
.dash-drafts-sub {
	font-size: 12.5px;
	color: #92400e;
}
.dash-drafts-chevron {
	color: #b45309;
	flex-shrink: 0;
}
.dash-lists-grid {
	display: grid;
	grid-template-columns: minmax(0, 1fr);
	gap: 16px;
	align-items: start;
}
.dash-lists-grid.has-low-stock {
	grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
}
.dash-surface {
	min-width: 0;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.dash-surface-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
}
.dash-inline-link {
	display: inline-flex;
	align-items: center;
	min-height: 36px;
	padding: 4px 2px;
	font-size: 13px;
	font-weight: 600;
	color: var(--primary, #0070cc);
	text-decoration: none;
	flex-shrink: 0;
	white-space: nowrap;
}
.dash-quiet-state {
	margin: 0;
	padding: 8px 0 4px;
	font-size: 13.5px;
	color: var(--v2-muted, #64748b);
}
.dash-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
}
.dash-list-item {
	border-bottom: 1px solid #f1f5f9;
}
.dash-list-item:last-child {
	border-bottom: 0;
}
.dash-list-row {
	width: 100%;
	padding: 12px 4px;
	border: 0;
	border-radius: 10px;
	background: transparent;
	font: inherit;
	color: inherit;
	text-align: left;
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	cursor: pointer;
	transition: background-color 120ms ease-out;
}
.dash-list-row:active {
	background: #f1f5f9;
}
.dash-stock-row {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	padding: 10px 4px;
}
.dash-row-main {
	display: flex;
	flex-direction: column;
	gap: 3px;
	min-width: 0;
	flex: 1 1 auto;
}
.dash-row-title-line {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	min-width: 0;
}
.dash-row-title {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.dash-row-sub {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
	overflow-wrap: anywhere;
}
.dash-row-amount {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	flex-shrink: 0;
	white-space: nowrap;
}

@media (hover: hover) and (pointer: fine) {
	a.dash-kpi-card:not(.is-primary):hover {
		border-color: var(--primary, #0070cc);
	}
	a.dash-kpi-card.is-primary:hover {
		background: var(--primary-dark, #005ba6);
		border-color: var(--primary-dark, #005ba6);
	}
	.dash-drafts-banner:hover {
		background: #fef3c7;
	}
	.dash-inline-link:hover {
		text-decoration: underline;
	}
	.dash-list-row:hover {
		background: #f8fafc;
	}
}

@media (pointer: coarse) {
	.dash-readiness-head,
	.dash-inline-link {
		min-height: 44px;
	}
}

@media (max-width: 900px) {
	.dash-kpi-grid.is-four {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}

@media (max-width: 767px) {
	.dash-inline-link {
		min-height: 44px;
		padding: 6px 4px;
	}
	.dash-lists-grid.has-low-stock {
		grid-template-columns: minmax(0, 1fr);
	}
	.dash-kpi-grid,
	.dash-kpi-grid.is-four {
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 10px;
	}
	.dash-kpi-card {
		padding: 13px 14px;
	}
}

@media (max-width: 420px) {
	.dash-primary-cta {
		width: 100%;
		justify-content: center;
	}
	.dash-shift-actions {
		width: 100%;
	}
	.dash-shift-btn {
		width: 100%;
		justify-content: center;
	}
}

@media (max-width: 340px) {
	.dash-kpi-grid,
	.dash-kpi-grid.is-four {
		grid-template-columns: minmax(0, 1fr);
	}
}
</style>
