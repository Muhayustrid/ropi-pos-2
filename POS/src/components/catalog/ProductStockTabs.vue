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
	gap: 3px;
	padding: 3px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
}
.ps-tab {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 36px;
	padding: 0 10px;
	border-radius: 7px;
	text-decoration: none;
	color: #475569;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	touch-action: manipulation;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out,
		transform 100ms ease-out;
}
.ps-tab:active {
	transform: scale(0.98);
}
.ps-tab.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.ps-tab-ico {
	font-size: 17px;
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
		background: rgba(255, 255, 255, 0.55);
		color: #0f172a;
	}
}
@media (max-width: 640px) {
	.ps-tab {
		min-height: 40px;
		font-size: 12.5px;
		padding: 0 6px;
		gap: 4px;
	}
	.ps-tab-ico {
		font-size: 16px;
	}
}
@media (max-width: 360px) {
	.ps-tab-ico {
		display: none;
	}
}
</style>
