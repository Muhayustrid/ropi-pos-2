<template>
	<section class="more-page">
		<PageHeader title="more.title" />

		<div
			v-if="auth.allowDeskAccess"
			class="desk-admin-card"
			data-desk-admin-card
		>
			<div class="desk-admin-icon" aria-hidden="true">
				<span class="ms">admin_panel_settings</span>
			</div>
			<div class="desk-admin-copy">
				<strong class="desk-admin-title">{{ t("more.deskAdminTitle") }}</strong>
				<p class="desk-admin-desc">{{ t("more.deskAdminDesc") }}</p>
			</div>
			<a
				href="/desk/ropi-pos-2"
				class="btn btn-primary desk-admin-btn"
				data-open-frappe-desk
			>
				<span>{{ t("more.openFrappeDesk") }}</span>
				<span class="ms" aria-hidden="true">open_in_new</span>
			</a>
		</div>

		<div class="more-sections">
			<section
				v-for="section in visibleSections"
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
							<span v-if="item.subtitle" class="more-row-sub">{{ item.subtitle }}</span>
						</span>
						<span class="more-row-chevron" aria-hidden="true">
							<span class="ms">chevron_right</span>
						</span>
					</router-link>
				</div>
			</section>
		</div>
	</section>
</template>

<script setup>
import { computed } from "vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { appRoutes } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const auth = useAuthStore()

const SECTION_DEFS = [
	{
		key: "operations",
		labelKey: "more.sectionOperations",
		items: [
			{ path: "/cashier", icon: "point_of_sale", subtitleKey: "more.subCashier" },
			{ path: "/transactions", icon: "receipt_long", subtitleKey: "more.subTransactions" },
			{ path: "/sales/refund-codes", icon: "key", subtitleKey: "more.subRefundCodes" },
			{ path: "/promotions", icon: "sell", subtitleKey: "more.subPromotions" },
			{ path: "/daily-stock", icon: "inventory_2", subtitleKey: "more.subDailyStock" },
		],
	},
	{
		key: "catalog",
		labelKey: "more.sectionCatalog",
		items: [
			{ path: "/catalog/products", icon: "inventory", subtitleKey: "more.subProducts" },
			{ path: "/catalog/price-lists", icon: "sell", subtitleKey: "more.subPriceLists" },
			{ path: "/catalog/taxonomy", icon: "category", subtitleKey: "more.subTaxonomy" },
			{ path: "/catalog/packages", icon: "shopping_bag", subtitleKey: "more.subPackages" },
			{ path: "/catalog/payments", icon: "credit_card", subtitleKey: "more.subPayments" },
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

function isRouteVisible(path) {
	const route = routeByPath.get(path)
	if (!route || route.meta?.public) {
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
	if (route.meta?.requiresSimpleMode && auth.isInventoryEnabled) {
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
</script>

<style scoped>
.more-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 18px;
}
.desk-admin-card {
	background: var(--primary-light, #eaf2fb);
	border: 1px solid #bfdbfe;
	border-radius: 16px;
	padding: 16px 20px;
	display: flex;
	align-items: center;
	gap: 14px;
	flex-wrap: wrap;
}
.desk-admin-icon {
	width: 42px;
	height: 42px;
	border-radius: 12px;
	background: #ffffff;
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.desk-admin-copy {
	flex: 1;
	min-width: 220px;
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.desk-admin-title {
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.desk-admin-desc {
	margin: 0;
	font-size: 13px;
	color: #334155;
}
.desk-admin-btn {
	min-height: 42px;
	gap: 8px;
	text-decoration: none;
	flex-shrink: 0;
}
.more-sections {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 16px;
	align-items: start;
}
.more-section {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 16px 18px;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.more-section-label {
	margin: 0;
	font-size: 12px;
	font-weight: 700;
	letter-spacing: 0.04em;
	text-transform: uppercase;
	color: var(--v2-muted, #64748b);
}
.more-list {
	display: flex;
	flex-direction: column;
}
.more-row {
	display: flex;
	align-items: center;
	gap: 12px;
	padding: 10px 6px;
	border-radius: 10px;
	text-decoration: none;
	color: inherit;
	transition: background-color 0.12s ease;
}
.more-row:hover {
	background: #f8fafc;
}
.more-row-icon {
	width: 34px;
	height: 34px;
	border-radius: 10px;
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
}
.more-row-sub {
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.more-row-chevron {
	width: 24px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #94a3b8;
}
@media (max-width: 820px) {
	.more-sections {
		grid-template-columns: minmax(0, 1fr);
	}
	.desk-admin-btn {
		width: 100%;
		justify-content: center;
	}
}
</style>
