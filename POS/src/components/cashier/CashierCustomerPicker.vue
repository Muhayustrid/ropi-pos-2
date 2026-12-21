<template>
	<div class="cust-picker">
		<div class="cust-row">
			<div class="cust-selected" data-selected-customer>
				<span class="ms cust-icon" aria-hidden="true">person</span>
				<span class="cust-name">{{ displayCustomerName }}</span>
				<button
					v-if="cart.customer"
					type="button"
					class="cust-clear-btn"
					data-clear-customer
					:aria-label="t('cashier.clearCustomer')"
					@click="clearCustomer"
				>
					<span class="ms" aria-hidden="true">close</span>
				</button>
			</div>
			<button
				type="button"
				class="btn btn-secondary cust-pick-btn"
				data-open-customer-picker
				:disabled="!outlet"
				@click="openPicker"
			>
				{{ cart.customer ? t("cashier.changeCustomer") : t("cashier.pickCustomer") }}
			</button>
		</div>

		<input
			v-model="cart.buyerName"
			type="text"
			class="form-input cust-buyer-input"
			data-buyer-name-input
			:aria-label="t('cashier.buyerNameLabel')"
			:placeholder="t('cashier.buyerNamePlaceholder')"
		/>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="compact"
			:title="t('cashier.customerDialogTitle')"
			:busy="saving"
			@close="closePicker"
		>
			<div class="cust-dialog-body">
				<NoticeBanner
					v-if="errorMessage"
					type="error"
					:inline="true"
					:message="errorMessage"
					@close="errorMessage = ''"
				/>

				<template v-if="createMode">
					<form class="cust-create-form" @submit.prevent="submitNewCustomer">
						<div class="cust-field">
							<label :for="nameId" class="form-label">
								{{ t("cashier.customerNameLabel") }} *
							</label>
							<input
								:id="nameId"
								v-model="newName"
								type="text"
								class="form-input cust-control"
								data-new-customer-name
								:placeholder="t('cashier.customerNamePlaceholder')"
								:disabled="saving"
							/>
						</div>
						<div class="cust-field">
							<label :for="phoneId" class="form-label">
								{{ t("cashier.customerPhoneLabel") }}
							</label>
							<input
								:id="phoneId"
								v-model="newPhone"
								type="tel"
								class="form-input cust-control"
								data-new-customer-phone
								:placeholder="t('cashier.customerPhonePlaceholder')"
								:disabled="saving"
							/>
						</div>
						<div class="cust-create-actions">
							<button
								type="button"
								class="btn btn-secondary cust-control"
								:disabled="saving"
								@click="backToList"
							>
								{{ t("cashier.customerBackToList") }}
							</button>
							<button
								type="submit"
								class="btn btn-primary cust-control"
								data-save-new-customer
								:disabled="saving"
							>
								{{ saving ? t("common.saving") : t("cashier.customerCreateSubmit") }}
							</button>
						</div>
					</form>
				</template>

				<template v-else>
					<div class="cust-search-row">
						<input
							v-model="searchQuery"
							type="search"
							class="form-input cust-control"
							data-customer-search-input
							:aria-label="t('cashier.customerSearchPlaceholder')"
							:placeholder="t('cashier.customerSearchPlaceholder')"
							@input="scheduleSearch"
						/>
						<button
							type="button"
							class="btn btn-secondary cust-control cust-new-btn"
							data-toggle-create-customer
							@click="openCreateForm"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("cashier.customerCreateToggle") }}</span>
						</button>
					</div>

					<div v-if="loading" class="cust-state">{{ t("common.loading") }}</div>
					<div v-else-if="!customers.length" class="cust-state">
						{{ t("cashier.customerListEmpty") }}
					</div>
					<ul v-else class="cust-list">
						<li v-for="cust in customers" :key="cust.name">
							<button
								type="button"
								class="cust-option"
								:class="{ 'is-selected': cart.customer === cust.name }"
								:data-customer-option="cust.name"
								@click="selectCustomer(cust)"
							>
								<strong class="cust-option-name">{{ cust.customer_name }}</strong>
								<span v-if="cust.phone" class="cust-option-phone tabular-nums">
									{{ cust.phone }}
								</span>
							</button>
						</li>
					</ul>
				</template>
			</div>
		</CashierDialog>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, useId, watch } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useCartStore } from "@/stores/cart"
import { t } from "@/utils/i18n"

const props = defineProps({
	outlet: { type: String, default: "" },
})

const cart = useCartStore()
const uid = useId()
const nameId = `${uid}-cust-name`
const phoneId = `${uid}-cust-phone`

const dialogOpen = ref(false)
const createMode = ref(false)
const searchQuery = ref("")
const customers = ref([])
const loading = ref(false)
const saving = ref(false)
const errorMessage = ref("")
const newName = ref("")
const newPhone = ref("")

let loadSeq = 0
let saveSeq = 0
let searchTimer = null

const displayCustomerName = computed(() =>
	cart.customer ? cart.customerName || cart.customer : t("cashier.walkIn"),
)

function openPicker() {
	if (!props.outlet) {
		return
	}
	createMode.value = false
	errorMessage.value = ""
	searchQuery.value = ""
	dialogOpen.value = true
	fetchCustomers("")
}

function closePicker() {
	if (saving.value) {
		return
	}
	clearSearchTimer()
	loadSeq += 1
	dialogOpen.value = false
	createMode.value = false
	errorMessage.value = ""
}

function openCreateForm() {
	clearSearchTimer()
	loadSeq += 1
	loading.value = false
	errorMessage.value = ""
	newName.value = searchQuery.value.trim()
	newPhone.value = ""
	createMode.value = true
}

function backToList() {
	errorMessage.value = ""
	createMode.value = false
}

function scheduleSearch() {
	clearSearchTimer()
	searchTimer = setTimeout(() => {
		fetchCustomers(searchQuery.value)
	}, 180)
}

async function fetchCustomers(query) {
	const targetOutlet = props.outlet
	if (!targetOutlet) {
		customers.value = []
		return
	}
	const seq = ++loadSeq
	loading.value = true
	errorMessage.value = ""
	try {
		const args = { outlet: targetOutlet, include_inactive: 0 }
		const clean = typeof query === "string" ? query.trim() : ""
		if (clean) {
			args.search = clean
		}
		const rows = await callMethod("ropi_pos_2.api.catalog.list_customers", args)
		if (seq !== loadSeq) {
			return
		}
		customers.value = Array.isArray(rows) ? rows : []
	} catch (error) {
		if (seq !== loadSeq) {
			return
		}
		customers.value = []
		errorMessage.value = error?.message || t("cashier.customerLoadFailed")
	} finally {
		if (seq === loadSeq) {
			loading.value = false
		}
	}
}

async function submitNewCustomer() {
	if (saving.value || !props.outlet) {
		return
	}
	const cleanName = newName.value.trim()
	if (!cleanName) {
		errorMessage.value = t("cashier.customerNameRequired")
		return
	}
	const targetOutlet = props.outlet
	const seq = ++saveSeq
	saving.value = true
	errorMessage.value = ""
	try {
		const data = { customer_name: cleanName }
		const cleanPhone = newPhone.value.trim()
		if (cleanPhone) {
			data.phone = cleanPhone
		}
		const created = await callMethod("ropi_pos_2.api.catalog.save_customer", {
			outlet: targetOutlet,
			data,
		})
		if (seq !== saveSeq) {
			return
		}
		if (!created?.name) {
			errorMessage.value = t("cashier.customerCreateFailed")
			return
		}
		cart.customer = created.name
		cart.customerName = created.customer_name || cleanName
		dialogOpen.value = false
		createMode.value = false
	} catch (error) {
		if (seq !== saveSeq) {
			return
		}
		errorMessage.value = error?.message || t("cashier.customerCreateFailed")
	} finally {
		if (seq === saveSeq) {
			saving.value = false
		}
	}
}

function selectCustomer(customer) {
	cart.customer = customer.name
	cart.customerName = customer.customer_name || customer.name
	closePicker()
}

function clearCustomer() {
	cart.customer = null
	cart.customerName = ""
}

function clearSearchTimer() {
	if (searchTimer !== null) {
		clearTimeout(searchTimer)
		searchTimer = null
	}
}

watch(
	() => props.outlet,
	() => {
		clearSearchTimer()
		loadSeq += 1
		saveSeq += 1
		loading.value = false
		saving.value = false
		dialogOpen.value = false
		createMode.value = false
		customers.value = []
		searchQuery.value = ""
		newName.value = ""
		newPhone.value = ""
		errorMessage.value = ""
	},
)

onBeforeUnmount(() => {
	clearSearchTimer()
	loadSeq += 1
	saveSeq += 1
})
</script>

<style scoped>
.cust-picker {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.cust-row {
	display: flex;
	align-items: center;
	gap: 8px;
}
.cust-selected {
	flex: 1;
	min-width: 0;
	min-height: 40px;
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 0 10px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
	font-size: 13px;
	font-weight: 600;
}
.cust-icon {
	font-size: 18px;
	color: var(--v2-muted, #64748b);
	flex-shrink: 0;
}
.cust-name {
	flex: 1;
	min-width: 0;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.cust-clear-btn {
	min-width: 40px;
	min-height: 40px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.cust-clear-btn:hover {
	background: #e2e8f0;
	color: var(--v2-ink, #0f172a);
}
.cust-pick-btn {
	min-height: 40px;
	padding: 0 12px;
	font-size: 12.5px;
	flex-shrink: 0;
}
.cust-buyer-input {
	min-height: 40px;
	font-size: 13px;
}
.cust-dialog-body {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.cust-search-row {
	display: flex;
	gap: 8px;
	flex-wrap: wrap;
}
.cust-search-row > input {
	flex: 1;
	min-width: 160px;
}
.cust-control {
	min-height: 40px;
}
.cust-new-btn {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	flex-shrink: 0;
}
.cust-list {
	list-style: none;
	margin: 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 6px;
	max-height: 320px;
	overflow-y: auto;
}
.cust-option {
	width: 100%;
	min-height: 44px;
	padding: 8px 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 10px;
	background: #ffffff;
	color: var(--v2-ink, #0f172a);
	display: flex;
	flex-direction: column;
	align-items: flex-start;
	gap: 2px;
	font: inherit;
	text-align: left;
	cursor: pointer;
}
.cust-option:hover {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eef6ff);
}
.cust-option.is-selected {
	border-color: var(--primary, #0070cc);
	background: var(--primary-light, #eef6ff);
}
.cust-option-name {
	font-size: 13.5px;
}
.cust-option-phone {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.cust-state {
	padding: 20px 12px;
	text-align: center;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.cust-create-form {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.cust-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.cust-create-actions {
	display: flex;
	gap: 8px;
	justify-content: flex-end;
}
@media (max-width: 1023px) {
	.cust-selected,
	.cust-pick-btn,
	.cust-buyer-input,
	.cust-control,
	.cust-clear-btn {
		min-height: 44px;
	}
	.cust-clear-btn {
		min-width: 44px;
	}
}
</style>
