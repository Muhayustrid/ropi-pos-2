<template>
	<div class="global-pl-panel">
		<div class="search-toolbar">
			<div class="search-input-wrap">
				<span class="ms search-icon" aria-hidden="true">search</span>
				<input
					v-model="searchQuery"
					type="search"
					class="form-input search-input"
					data-global-pl-search
					:placeholder="t('priceLists.globalSearchPlaceholder')"
				/>
			</div>
			<label class="checkbox-control inactive-check">
				<input
					v-model="includeInactive"
					type="checkbox"
					data-global-pl-inactive
					@change="loadGlobalPriceLists"
				/>
				<span>{{ t("common.showInactive") }}</span>
			</label>
			<button
				type="button"
				class="btn btn-secondary btn-icon control-btn"
				:aria-label="t('common.refresh')"
				:disabled="loading"
				@click="loadGlobalPriceLists"
			>
				<span class="ms" aria-hidden="true">refresh</span>
			</button>
		</div>

		<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>

		<div v-else-if="!filteredItems.length" class="panel-card">
			<EmptyState
				icon="local_offer"
				:title="t('priceLists.globalEmptyTitle')"
				:message="t('priceLists.globalEmptyBody')"
			/>
		</div>

		<div v-else class="card-list">
			<article
				v-for="row in filteredItems"
				:key="row.name"
				class="panel-card gpl-card"
				:class="{ 'is-inactive': !Number(row.is_active) }"
				:data-global-pl-row="row.name"
				tabindex="0"
				role="button"
				@click="openEditDialog(row)"
				@keydown.enter.prevent="openEditDialog(row)"
				@keydown.space.prevent="openEditDialog(row)"
			>
				<div class="gpl-main">
					<div class="gpl-head">
						<strong class="gpl-name">{{ row.price_list_name }}</strong>
						<StatusBadge
							:tone="Number(row.is_active) ? 'success' : 'gray'"
							:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
						/>
						<StatusBadge
							:tone="Number(row.apply_to_all_outlets) ? 'primary' : 'info'"
							:label="formatScopeBadge(row)"
						/>
					</div>
					<div class="gpl-meta">
						<span class="muted-text tabular-nums">
							{{ t("priceLists.itemCountText", { count: Number(row.item_count || 0) }) }}
						</span>
						<span class="muted-text tabular-nums">
							{{ t("priceLists.globalPriorityShort", { priority: Number(row.priority ?? 0) }) }}
						</span>
						<span v-if="row.source_price_group" class="muted-text gpl-source">
							{{ t("priceLists.globalSourceTag", { name: row.source_price_group }) }}
						</span>
						<span v-if="row.notes" class="muted-text gpl-notes">
							{{ row.notes }}
						</span>
					</div>
				</div>
				<span class="row-chevron" aria-hidden="true">
					<span class="ms">chevron_right</span>
				</span>
			</article>
		</div>

		<GlobalPriceListSheet
			v-if="sheetOpen"
			:edit-name="editingName"
			:is-global-admin="isGlobalAdmin"
			:allowed-outlets="allowedOutlets"
			:price-groups="priceGroups"
			@close="closeSheet"
			@saved="handleSaved"
			@deleted="handleDeleted"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"
import { callGetMethod } from "@/api/client"
import GlobalPriceListSheet from "@/components/catalog/GlobalPriceListSheet.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const emit = defineEmits(["notice", "changed"])

const auth = useAuthStore()
const items = ref([])
const isGlobalAdmin = ref(Boolean(auth.isGlobalAdmin))
const allowedOutlets = ref([])
const priceGroups = ref([])
const loading = ref(false)
const searchQuery = ref("")
const includeInactive = ref(false)

const sheetOpen = ref(false)
const editingName = ref("")

let loadSeq = 0
let isMounted = true

onBeforeUnmount(() => {
	isMounted = false
})

const filteredItems = computed(() => {
	const keyword = searchQuery.value.trim().toLowerCase()
	if (!keyword) {
		return items.value
	}
	return items.value.filter((row) =>
		[row.price_list_name, row.source_price_group, row.notes]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword)),
	)
})

function formatScopeBadge(row) {
	if (Number(row.apply_to_all_outlets)) {
		return t("priceLists.globalScopeAll")
	}
	const count = Number(row.outlet_count ?? (Array.isArray(row.outlets) ? row.outlets.length : 0))
	return t("priceLists.globalScopeSelected", { count })
}

async function loadGlobalPriceLists() {
	const seq = ++loadSeq
	loading.value = true
	try {
		const res = await callGetMethod("ropi_pos_2.api.catalog.list_global_price_lists", {
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (!isMounted || seq !== loadSeq) return
		items.value = Array.isArray(res?.items) ? res.items : []
		if (res && Object.hasOwn(res, "is_global_admin")) {
			isGlobalAdmin.value = Boolean(res.is_global_admin)
		}
		allowedOutlets.value = Array.isArray(res?.allowed_outlets) ? res.allowed_outlets : []
		priceGroups.value = Array.isArray(res?.price_groups) ? res.price_groups : []
	} catch (error) {
		if (!isMounted || seq !== loadSeq) return
		emit("notice", { type: "error", message: error?.message || t("common.loadFailed") })
	} finally {
		if (isMounted && seq === loadSeq) {
			loading.value = false
		}
	}
}

function openCreateDialog() {
	editingName.value = ""
	sheetOpen.value = true
}

function openEditDialog(row) {
	if (!row?.name) return
	editingName.value = row.name
	sheetOpen.value = true
}

function closeSheet() {
	sheetOpen.value = false
	editingName.value = ""
}

async function handleSaved() {
	closeSheet()
	emit("notice", { type: "success", message: t("priceLists.globalSaved") })
	await loadGlobalPriceLists()
	emit("changed")
}

async function handleDeleted() {
	closeSheet()
	emit("notice", { type: "success", message: t("priceLists.globalDeleted") })
	await loadGlobalPriceLists()
	emit("changed")
}

onMounted(() => {
	loadGlobalPriceLists()
})

defineExpose({ openCreateDialog, loadGlobalPriceLists })
</script>

<style scoped>
.global-pl-panel {
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.search-toolbar {
	display: flex;
	align-items: center;
	gap: 10px;
	flex-wrap: wrap;
}
.search-input-wrap {
	position: relative;
	flex: 1 1 220px;
	min-width: 0;
	display: flex;
	align-items: center;
}
.search-icon {
	position: absolute;
	left: 12px;
	font-size: 18px;
	color: #64748b;
	pointer-events: none;
}
.search-input {
	width: 100%;
	min-height: 42px;
	padding-left: 38px;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
}
.inactive-check {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 42px;
	padding: 0 4px;
	font-size: 13px;
	font-weight: 500;
	color: #334155;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	white-space: nowrap;
}
.inactive-check input[type="checkbox"] {
	width: 18px;
	height: 18px;
	margin: 0;
	flex-shrink: 0;
	accent-color: var(--primary, #0070cc);
	cursor: pointer;
}
.control-btn {
	min-width: 42px;
	min-height: 42px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.gpl-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 14px 16px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.gpl-card.is-inactive {
	opacity: 0.72;
}
.gpl-card:active {
	background: #f8fafc;
}
.gpl-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.gpl-main {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
	flex: 1;
}
.gpl-head {
	display: flex;
	align-items: center;
	gap: 6px 8px;
	flex-wrap: wrap;
}
.gpl-name {
	font-size: 14.5px;
	font-weight: 700;
	color: #0f172a;
	overflow-wrap: anywhere;
}
.gpl-meta {
	display: flex;
	align-items: center;
	gap: 4px 12px;
	flex-wrap: wrap;
}
.gpl-source,
.gpl-notes {
	overflow-wrap: anywhere;
}
.muted-text {
	color: #475569;
	font-size: 12.5px;
}
.row-chevron {
	width: 22px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #64748b;
}
.row-chevron .ms {
	font-size: 20px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (hover: hover) and (pointer: fine) {
	.gpl-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
}
@media (max-width: 640px) {
	.search-input,
	.control-btn,
	.inactive-check {
		min-height: 44px;
	}
	.control-btn {
		min-width: 44px;
	}
}
@media (pointer: coarse) {
	.search-input {
		font-size: 16px;
	}
}
</style>
