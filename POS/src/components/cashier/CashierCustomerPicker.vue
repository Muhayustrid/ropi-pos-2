<template>
	<div class="cust-picker">
		<div class="cust-buyer-wrap">
			<span class="ms cust-buyer-icon" aria-hidden="true">person</span>
			<input
				v-model="cart.buyerName"
				type="text"
				class="form-input cust-buyer-input"
				data-buyer-name-input
				:aria-label="t('cashier.buyerNameLabel')"
				:placeholder="t('cashier.buyerNamePlaceholder')"
			/>
			<button
				v-if="cart.buyerName"
				type="button"
				class="cust-clear-btn"
				data-clear-buyer-name
				:aria-label="t('cashier.clearCustomer')"
				@click="cart.buyerName = ''"
			>
				<span class="ms" aria-hidden="true">close</span>
			</button>
		</div>
	</div>
</template>

<script setup>
import { useCartStore } from "@/stores/cart"
import { t } from "@/utils/i18n"

defineProps({
	outlet: { type: String, default: "" },
})

const cart = useCartStore()
</script>

<style scoped>
.cust-picker {
	display: flex;
	flex-direction: column;
}
.cust-buyer-wrap {
	position: relative;
	display: flex;
	align-items: center;
	width: 100%;
}
.cust-buyer-icon {
	position: absolute;
	left: 11px;
	font-size: 18px;
	color: #94a3b8;
	pointer-events: none;
}
.cust-buyer-input {
	width: 100%;
	min-height: 38px;
	padding: 0 34px 0 36px;
	font-size: 13px;
	border-radius: 10px;
	border-color: #e2e8f0;
	background: #f8fafc;
}
.cust-buyer-input:focus {
	background: #ffffff;
}
.cust-clear-btn {
	position: absolute;
	right: 6px;
	width: 26px;
	height: 26px;
	border: none;
	border-radius: 7px;
	background: transparent;
	color: #64748b;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.cust-clear-btn:hover {
	background: #e2e8f0;
	color: #0f172a;
}
.cust-clear-btn .ms {
	font-size: 16px;
}
</style>
