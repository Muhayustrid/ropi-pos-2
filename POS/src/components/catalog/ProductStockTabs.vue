<template>
	<nav
		v-if="showTabs"
		class="ps-tabs"
		:aria-label="t('products.tabsNavLabel')"
		data-product-stock-tabs
	>
		<router-link
			v-for="tab in tabs"
			:key="tab.key"
			:to="tab.path"
			class="ps-tab"
			:class="{ active: active === tab.key }"
			:aria-current="active === tab.key ? 'page' : undefined"
			:data-section-tab="tab.key"
		>
			<span class="ms ps-tab-ico" aria-hidden="true">{{ tab.icon }}</span>
			<span class="ps-tab-label">{{ t(tab.labelKey) }}</span>
		</router-link>
	</nav>
</template>

<script setup>
import { computed } from "vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

defineProps({
	active: {
		type: String,
		required: true,
		validator: (val) => ["products", "in", "out"].includes(val),
	},
})

const auth = useAuthStore()
const showTabs = computed(() => auth.hasCapability("can_manage_inventory"))

const tabs = [
	{
		key: "products",
		path: "/catalog/products",
		icon: "inventory_2",
		labelKey: "products.tabProducts",
	},
	{
		key: "in",
		path: "/inventory/in",
		icon: "download",
		labelKey: "products.tabStockIn",
	},
	{
		key: "out",
		path: "/inventory/out",
		icon: "upload",
		labelKey: "products.tabStockOut",
	},
]
</script>

<style scoped>
.ps-tabs {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 4px;
	padding: 4px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 12px;
}
.ps-tab {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 40px;
	padding: 6px 10px;
	border-radius: 9px;
	text-decoration: none;
	color: #475569;
	font-size: 13px;
	font-weight: 600;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		transform 100ms ease-out;
}
.ps-tab:active {
	transform: scale(0.98);
}
.ps-tab.active {
	background: var(--primary, #0070cc);
	color: #ffffff;
}
.ps-tab-ico {
	font-size: 18px;
	flex-shrink: 0;
}
.ps-tab-label {
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
@media (hover: hover) and (pointer: fine) {
	.ps-tab:hover:not(.active) {
		background: #f1f5f9;
		color: var(--v2-ink, #0f172a);
	}
}
@media (max-width: 640px) {
	.ps-tab {
		min-height: 44px;
		font-size: 12.5px;
		padding: 6px 6px;
		gap: 4px;
	}
	.ps-tab-ico {
		font-size: 17px;
	}
}
@media (max-width: 360px) {
	.ps-tab-ico {
		display: none;
	}
}
</style>
