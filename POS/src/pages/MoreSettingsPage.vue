<template>
	<section class="more-page">
		<PageHeader title="more.title" />

		<div v-if="showSearch" class="more-search-wrap">
			<span class="ms more-search-ico" aria-hidden="true">search</span>
			<input
				v-model="searchQuery"
				type="search"
				enterkeyhint="search"
				class="form-input more-search-input"
				data-more-search
				:aria-label="t('more.searchPlaceholder')"
				:placeholder="t('more.searchPlaceholder')"
			/>
			<button
				v-if="searchQuery"
				type="button"
				class="more-search-clear"
				:aria-label="t('more.clearSearch')"
				@click="searchQuery = ''"
			>
				<span class="ms" aria-hidden="true">close</span>
			</button>
		</div>

		<a
			v-if="auth.allowDeskAccess && !searchQuery.trim()"
			href="/desk/ropi-pos-2"
			class="desk-admin-card"
			data-desk-admin-card
			data-open-frappe-desk
		>
			<span class="desk-admin-icon" aria-hidden="true">
				<span class="ms">admin_panel_settings</span>
			</span>
			<span class="desk-admin-copy">
				<strong class="desk-admin-title">{{ t("more.deskAdminTitle") }}</strong>
				<span class="desk-admin-desc">{{ t("more.deskAdminDesc") }}</span>
			</span>
			<span class="desk-admin-cta" aria-hidden="true">
				<span class="desk-admin-cta-label">{{ t("more.openFrappeDeskShort") }}</span>
				<span class="ms">open_in_new</span>
			</span>
		</a>

		<div v-if="!filteredSections.length" class="more-empty-card">
			<EmptyState
				icon="search_off"
				:title="t('more.noSearchResults')"
				:message="t('more.noSearchResultsBody')"
			/>
		</div>

		<div v-else class="more-sections">
			<section
				v-for="section in filteredSections"
				:key="section.key"
				class="more-section"
				:data-more-section="section.key"
			>
				<h2 class="more-section-label">{{ t(section.labelKey) }}</h2>
				<div class="more-list">
					<router-link
						v-for="item in section.items"
						:key="item.path"
						:to="item.path"
						class="more-row"
						:data-more-link="item.path"
					>
						<span class="more-row-icon" aria-hidden="true">
							<span class="ms">{{ item.icon }}</span>
						</span>
						<span class="more-row-body">
							<strong class="more-row-title">{{ item.title }}</strong>
							<span v-if="item.subtitle" class="more-row-sub">
								{{ item.subtitle }}
							</span>
						</span>
						<span class="more-row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</router-link>
				</div>
			</section>
		</div>

		<section
			v-if="auth.user && !searchQuery.trim()"
			class="account-card"
			data-more-account
		>
			<div class="account-info">
				<strong class="account-name">{{ userDisplayName }}</strong>
				<div class="account-meta">
					<span v-if="roleLabel" class="account-role">{{ roleLabel }}</span>
					<span v-if="outletLabel" class="account-outlet">{{ outletLabel }}</span>
				</div>
			</div>
			<button
				type="button"
				class="btn btn-outline account-logout-btn"
				data-more-logout
				:disabled="loggingOut"
				@click="handleLogout"
			>
				<span class="ms" aria-hidden="true">logout</span>
				<span>{{ loggingOut ? t("shell.loggingOut") : t("shell.logout") }}</span>
			</button>
		</section>
	</section>
</template>

<script setup>
import { computed, ref } from "vue"
import { useRouter } from "vue-router"
import EmptyState from "@/components/ui/EmptyState.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { appRoutes } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const auth = useAuthStore()
const router = useRouter()

const searchQuery = ref("")
const loggingOut = ref(false)

// Exclude primary bottom-nav destinations (/cashier, /transactions, /catalog/products)
// so Lainnya stays focused on secondary operational, inventory, report, and admin tools.
const SECTION_DEFS = [
	{
		key: "operations",
		labelKey: "more.sectionOperations",
		items: [
			{ path: "/sales/refund-codes", icon: "key", subtitleKey: "more.subRefundCodes" },
			{ path: "/promotions", icon: "sell", subtitleKey: "more.subPromotions" },
		],
	},
	{
		key: "inventory",
		labelKey: "more.sectionInventory",
		items: [
			{ path: "/inventory/in", icon: "download", subtitleKey: "more.subStockIn" },
			{ path: "/inventory/out", icon: "upload", subtitleKey: "more.subStockOut" },
			{ path: "/inventory/opname", icon: "fact_check", subtitleKey: "more.subStockOpname" },
			{ path: "/inventory/report", icon: "bar_chart", subtitleKey: "more.subStockReport" },
			{ path: "/inventory/production", icon: "bakery_dining", subtitleKey: "more.subProduction" },
			{ path: "/inventory/stock", icon: "inventory", subtitleKey: "more.subInventoryStock" },
			{ path: "/inventory/ledger", icon: "receipt_long", subtitleKey: "more.subInventoryLedger" },
			{ path: "/inventory/entries", icon: "swap_horiz", subtitleKey: "more.subInventoryEntries" },
		],
	},
	{
		key: "catalog",
		labelKey: "more.sectionCatalog",
		items: [
			{ path: "/catalog/price-lists", icon: "sell", subtitleKey: "more.subPriceLists" },
			{ path: "/catalog/taxonomy", icon: "category", subtitleKey: "more.subTaxonomy" },
			{ path: "/catalog/packages", icon: "shopping_bag", subtitleKey: "more.subPackages" },
			{ path: "/catalog/payments", icon: "credit_card", subtitleKey: "more.subPayments" },
		],
	},
	{
		key: "purchasing_finance",
		labelKey: "more.sectionPurchasingFinance",
		items: [
			{ path: "/purchasing/orders", icon: "assignment", subtitleKey: "more.subPurchaseOrders" },
			{ path: "/purchasing/receipts", icon: "local_shipping", subtitleKey: "more.subPurchaseReceipts" },
			{ path: "/purchasing/payables", icon: "payments", subtitleKey: "more.subPayables" },
			{ path: "/finance/expenses", icon: "account_balance_wallet", subtitleKey: "more.subExpenses" },
		],
	},
	{
		key: "reports",
		labelKey: "more.sectionReports",
		items: [
			{ path: "/reports/sales", icon: "monitoring", subtitleKey: "more.subReportSales" },
			{ path: "/reports/profit-loss", icon: "account_balance_wallet", subtitleKey: "more.subReportPnl" },
			{ path: "/reports/stock", icon: "trending_up", subtitleKey: "more.subReportStock" },
			{ path: "/reports/shifts", icon: "history", subtitleKey: "more.subReportShifts" },
		],
	},
	{
		key: "admin_settings",
		labelKey: "more.sectionSettings",
		items: [
			{ path: "/printer", icon: "print", subtitleKey: "more.subPrinter" },
			{ path: "/outlets", icon: "storefront", subtitleKey: "more.subOutlets" },
			{ path: "/users", icon: "group", subtitleKey: "more.subUsers" },
			{ path: "/purchasing/suppliers", icon: "store", subtitleKey: "more.subSuppliers" },
			{ path: "/settings", icon: "settings", subtitleKey: "more.subSiteSettings" },
		],
	},
]

const routeByPath = new Map(appRoutes.map((route) => [route.path, route]))

const userDisplayName = computed(
	() => auth.user?.full_name || auth.user?.name || "",
)
const outletLabel = computed(
	() => auth.activeOutlet?.outlet_name || auth.activeOutlet?.name || "",
)
const roleLabel = computed(() => {
	const role = auth.roleProfile || auth.roleLevel
	if (!role) return ""
	const key = `role.${role}`
	const translated = t(key)
	return translated === key ? role : translated
})

function isRouteVisible(path) {
	const route = routeByPath.get(path)
	if (!route || route.meta?.public || route.redirect) {
		return false
	}
	if (!auth.canAccessRoute(route.meta)) {
		return false
	}
	if (route.meta?.requiresInventory && !auth.isInventoryEnabled) {
		return false
	}
	if (route.meta?.requiresProductionBom && !auth.isProductionBomEnabled) {
		return false
	}
	if (route.meta?.requiresSupplierPayables && !auth.isSupplierPayablesEnabled) {
		return false
	}
	return true
}

const visibleSections = computed(() =>
	SECTION_DEFS.map((section) => {
		const items = section.items
			.filter((item) => isRouteVisible(item.path))
			.map((item) => {
				const route = routeByPath.get(item.path)
				return {
					...item,
					title: route?.meta?.title || item.path,
					subtitle: item.subtitleKey ? t(item.subtitleKey) : "",
				}
			})
		return { ...section, items }
	}).filter((section) => section.items.length > 0),
)

const totalVisibleItems = computed(() =>
	visibleSections.value.reduce((sum, s) => sum + s.items.length, 0),
)
const showSearch = computed(() => totalVisibleItems.value >= 8)

const filteredSections = computed(() => {
	const needle = searchQuery.value.trim().toLowerCase()
	if (!needle) return visibleSections.value
	return visibleSections.value
		.map((section) => {
			const sectionMatch = t(section.labelKey).toLowerCase().includes(needle)
			const items = sectionMatch
				? section.items
				: section.items.filter(
						(item) =>
							item.title.toLowerCase().includes(needle) ||
							item.subtitle.toLowerCase().includes(needle),
					)
			return { ...section, items }
		})
		.filter((section) => section.items.length > 0)
})

async function handleLogout() {
	if (loggingOut.value) return
	loggingOut.value = true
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
</script>

<style scoped>
.more-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.more-search-wrap {
	position: relative;
	display: flex;
	align-items: center;
}
.more-search-ico {
	position: absolute;
	left: 12px;
	font-size: 19px;
	color: #475569;
	pointer-events: none;
}
.more-search-input {
	width: 100%;
	min-height: 42px;
	padding-left: 38px;
	padding-right: 36px;
}
.more-search-clear {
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
.more-search-clear .ms {
	font-size: 18px;
}
.desk-admin-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid #bfdbfe;
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	align-items: center;
	gap: 12px;
	text-decoration: none;
	color: inherit;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out,
		transform 100ms ease-out;
}
.desk-admin-card:active {
	transform: scale(0.99);
	background: #f8fafc;
}
.desk-admin-icon {
	width: 40px;
	height: 40px;
	border-radius: 10px;
	background: #eaf2fb;
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.desk-admin-icon .ms {
	font-size: 21px;
}
.desk-admin-copy {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.desk-admin-title {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.desk-admin-desc {
	font-size: 12.5px;
	color: #475569;
	line-height: 1.4;
	overflow-wrap: anywhere;
}
.desk-admin-cta {
	display: inline-flex;
	align-items: center;
	gap: 5px;
	padding: 7px 12px;
	border-radius: 10px;
	background: var(--primary, #0070cc);
	color: #ffffff;
	font-size: 12.5px;
	font-weight: 600;
	white-space: nowrap;
	flex-shrink: 0;
}
.desk-admin-cta .ms {
	font-size: 16px;
}
.more-empty-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 20px;
}
.more-sections {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
	align-items: start;
}
.more-section {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px 8px;
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.more-section-label {
	margin: 0 0 4px;
	font-size: 13px;
	font-weight: 700;
	color: #334155;
}
.more-list {
	display: flex;
	flex-direction: column;
}
.more-row {
	display: flex;
	align-items: center;
	gap: 12px;
	min-height: 52px;
	padding: 9px 6px;
	margin: 0 -6px;
	border-radius: 10px;
	border-bottom: 1px solid #f1f5f9;
	text-decoration: none;
	color: inherit;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition: background-color 120ms ease-out;
}
.more-row:last-child {
	border-bottom: none;
}
.more-row:active {
	background: #f1f5f9;
}
.more-row-icon {
	width: 34px;
	height: 34px;
	border-radius: 9px;
	background: #f1f5f9;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.more-row-icon .ms {
	font-size: 19px;
}
.more-row-body {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 1px;
}
.more-row-title {
	font-size: 14px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.more-row-sub {
	font-size: 12px;
	color: #475569;
	line-height: 1.35;
	overflow-wrap: anywhere;
}
.more-row-chevron {
	width: 22px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #64748b;
}
.more-row-chevron .ms {
	font-size: 20px;
}
.account-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 14px 16px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.account-info {
	display: flex;
	flex-direction: column;
	gap: 4px;
	min-width: 0;
	flex: 1;
}
.account-name {
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.account-meta {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
}
.account-role {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #eaf2fb;
	color: #0369a1;
	font-size: 11.5px;
	font-weight: 600;
}
.account-outlet {
	overflow-wrap: anywhere;
}
.account-logout-btn {
	min-height: 40px;
	color: #b91c1c;
	border-color: #fecaca;
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
@media (hover: hover) and (pointer: fine) {
	.desk-admin-card:hover {
		border-color: var(--primary, #0070cc);
		background: #fbfdff;
	}
	.more-row:hover {
		background: #f8fafc;
	}
	.account-logout-btn:hover:not(:disabled) {
		background: #fef2f2;
	}
}
@media (pointer: coarse) {
	.more-search-input {
		font-size: 16px;
	}
}
@media (max-width: 820px) {
	.more-sections {
		grid-template-columns: minmax(0, 1fr);
	}
}
@media (max-width: 640px) {
	.more-search-input,
	.account-logout-btn {
		min-height: 44px;
	}
	.desk-admin-card {
		flex-wrap: wrap;
	}
	.desk-admin-cta {
		width: 100%;
		justify-content: center;
		min-height: 40px;
	}
	.more-row {
		min-height: 56px;
	}
}
</style>
