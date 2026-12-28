<template>
	<CashierDialog
		v-if="open && pkg"
		form-sheet
		class="pkg-dialog-shell"
		size="large"
		:title="pkg.package_name || t('packageBuilder.title')"
		@close="closeDialog"
	>
		<div class="cashier-pkg-layout">
			<div class="pkg-left-col">
				<p v-if="pkg.description" class="pkg-description">{{ pkg.description }}</p>

				<section v-if="fixedItems.length" class="cashier-pkg-fixed-section">
					<h3 class="pkg-box-title">{{ t("packageBuilder.fixedItems") }}</h3>
					<div class="pkg-fixed-items">
						<div
							v-for="(item, index) in fixedItems"
							:key="item.name || `${item.product}-${index}`"
							class="cashier-pkg-fixed-item"
						>
							<span class="ms pkg-fixed-ico" aria-hidden="true">shopping_bag</span>
							<span class="pkg-fixed-label">
								<strong class="tabular-nums">{{ formatQty(item.qty) }}×</strong>
								{{ item.product_name || item.product }}
							</span>
						</div>
					</div>
				</section>

				<section
					v-for="group in groups"
					:key="group.name || group.group_title"
					class="pkg-group-section"
					role="group"
					:aria-label="group.group_title"
					:aria-describedby="groupValidationError(group) ? groupErrorId(group) : undefined"
					:data-pkg-group="group.group_title"
				>
					<div class="pkg-group-head">
						<div class="pkg-group-head-copy">
							<h3 class="pkg-group-title">{{ group.group_title }}</h3>
							<span class="pkg-group-rule">{{ groupRuleCaption(group) }}</span>
						</div>
						<span
							class="cashier-pkg-progress-pill tabular-nums"
							:class="groupProgressTone(group)"
						>
							{{ formatGroupBadge(group) }}
						</span>
					</div>

					<div class="pkg-options-list">
						<div
							v-for="entry in optionsForGroup(group)"
							:key="entry.key"
							class="cashier-pkg-stepper-card"
							:class="{
								'has-qty': optionCount(group, entry.key) > 0,
								'is-inactive': entry.inactive,
							}"
						>
							<img
								v-if="entry.opt.image && !failedImages[entry.key]"
								:src="entry.opt.image"
								:alt="entry.opt.product_name || entry.opt.product"
								width="40"
								height="40"
								class="pkg-option-thumb"
								@error="failedImages[entry.key] = true"
							/>
							<span v-else class="pkg-option-thumb-fallback" aria-hidden="true">
								<span class="ms">bakery_dining</span>
							</span>

							<div class="pkg-option-copy">
								<div class="pkg-option-name">
									{{ entry.opt.product_name || entry.opt.product }}
								</div>
								<div class="pkg-option-meta">
									<span
										v-if="Number(entry.opt.extra_price) > 0"
										class="pkg-option-extra tabular-nums"
									>
										+{{ formatRupiah(entry.opt.extra_price) }}
									</span>
									<span v-if="entry.inactive" class="pkg-option-inactive">
										{{ t("common.inactive") }}
									</span>
								</div>
							</div>

							<div v-if="isSingleSelect(group)" class="pkg-option-controls">
								<button
									type="button"
									class="btn btn-sm pkg-pick-btn"
									:class="optionCount(group, entry.key) > 0 ? 'btn-primary' : 'btn-secondary'"
									:aria-pressed="String(optionCount(group, entry.key) > 0)"
									:disabled="isOptionAddDisabled(group, entry)"
									:data-pkg-option="entry.testKey"
									@click="toggleSingleOption(group, entry)"
								>
									{{
										optionCount(group, entry.key) > 0
											? t("packageBuilder.picked")
											: t("packageBuilder.pick")
									}}
								</button>
							</div>

							<div v-else class="pkg-option-controls">
								<button
									type="button"
									class="cashier-step-btn"
									:data-pkg-option-dec="entry.testKey"
									:disabled="optionCount(group, entry.key) <= 0"
									:aria-label="t('packageBuilder.decreaseOption', { name: entry.opt.product_name || entry.opt.product })"
									@click="decrementOption(group, entry)"
								>
									<span class="ms" aria-hidden="true">remove</span>
								</button>
								<span
									class="cashier-step-qty tabular-nums"
									:data-pkg-option-qty="entry.testKey"
								>
									{{ optionCount(group, entry.key) }}
								</span>
								<button
									type="button"
									class="btn btn-sm pkg-add-btn"
									:class="optionCount(group, entry.key) > 0 ? 'btn-primary' : 'btn-secondary'"
									:aria-pressed="String(optionCount(group, entry.key) > 0)"
									:aria-label="t('packageBuilder.increaseOption', { name: entry.opt.product_name || entry.opt.product })"
									:disabled="isOptionAddDisabled(group, entry)"
									:data-pkg-option="entry.testKey"
									@click="incrementOption(group, entry)"
								>
									+
								</button>
							</div>
						</div>
					</div>

					<p
						v-if="groupValidationError(group)"
						:id="groupErrorId(group)"
						class="pkg-group-error"
						role="alert"
					>
						{{ groupValidationError(group) }}
					</p>
				</section>
			</div>

			<aside class="cashier-pkg-summary-card">
				<div class="pkg-summary-head">
					<h3 class="pkg-box-title">{{ t("packageBuilder.summaryTitle") }}</h3>
					<span class="pkg-base-caption tabular-nums">
						{{ t("packageBuilder.basePrice") }}: {{ formatRupiah(basePrice) }}
					</span>
				</div>

				<div v-if="summarySelectedRows.length" class="pkg-summary-list">
					<div
						v-for="row in summarySelectedRows"
						:key="row.key"
						class="pkg-summary-row"
					>
						<span class="pkg-summary-name">{{ row.label }}</span>
						<strong class="pkg-summary-count tabular-nums">{{ row.count }}×</strong>
					</div>
				</div>
				<p v-else-if="groups.length" class="pkg-summary-empty">
					{{ t("packageBuilder.noSelectionYet") }}
				</p>

				<div v-if="groups.length" class="pkg-summary-pills">
					<span
						v-for="group in groups"
						:key="`pill-${group.name || group.group_title}`"
						class="cashier-pkg-progress-pill tabular-nums"
						:class="groupProgressTone(group)"
					>
						{{ group.group_title }}: {{ formatGroupBadge(group) }}
					</span>
				</div>

				<div class="pkg-summary-controls">
					<div class="pkg-qty-row">
						<span :id="qtyLabelId" class="pkg-control-label">
							{{ t("packageBuilder.qtyLabel") }}
						</span>
						<div class="pkg-stepper" role="group" :aria-labelledby="qtyLabelId">
							<button
								type="button"
								class="cashier-step-btn"
								data-pkg-qty-dec
								:disabled="qty <= 1"
								:aria-label="t('packageBuilder.decreaseQty')"
								@click="changeQty(-1)"
							>
								<span class="ms" aria-hidden="true">remove</span>
							</button>
							<span class="pkg-qty-value tabular-nums" aria-live="polite" data-pkg-qty-value>
								{{ qty }}
							</span>
							<button
								type="button"
								class="cashier-step-btn"
								data-pkg-qty-inc
								:aria-label="t('packageBuilder.increaseQty')"
								@click="changeQty(1)"
							>
								<span class="ms" aria-hidden="true">add</span>
							</button>
						</div>
					</div>

					<div class="pkg-note-block">
						<label :for="noteId" class="pkg-control-label">
							{{ t("packageBuilder.noteLabel") }}
						</label>
						<textarea
							:id="noteId"
							v-model="itemNote"
							rows="2"
							class="form-input pkg-note-input"
							data-pkg-note
							:placeholder="t('packageBuilder.notePlaceholder')"
						/>
					</div>
				</div>

				<div class="pkg-summary-total-box">
					<div class="pkg-summary-unit-row">
						<span>{{ t("packageBuilder.unitPrice") }}</span>
						<span class="tabular-nums" data-pkg-unit-price>
							{{ formatRupiah(unitPrice) }}
						</span>
					</div>
					<div class="pkg-summary-grand-row">
						<span>{{ t("packageBuilder.lineTotal") }}</span>
						<strong class="pkg-summary-grand-val tabular-nums" data-pkg-line-total>
							<AnimatedNumber
								:text="formatRupiah(lineTotal)"
								:value="lineTotal"
							/>
						</strong>
					</div>
				</div>
			</aside>
		</div>

		<template #footer>
			<button
				type="button"
				class="btn btn-secondary action-btn"
				@click="closeDialog"
			>
				{{ t("common.cancel") }}
			</button>
			<button
				type="button"
				class="btn btn-primary action-btn pkg-confirm-btn"
				data-pkg-confirm
				:disabled="!canConfirm"
				@click="confirmSelection"
			>
				<span class="ms" aria-hidden="true">add_shopping_cart</span>
				<span>{{ t("packageBuilder.addToCart") }}</span>
			</button>
		</template>
	</CashierDialog>
</template>

<script setup>
import { computed, reactive, ref, useId, watch } from "vue"
import AnimatedNumber from "@/components/ui/AnimatedNumber.vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import { formatRupiah, t } from "@/utils/i18n"

const props = defineProps({
	open: { type: Boolean, default: false },
	pkg: { type: Object, default: null },
})

const emit = defineEmits(["update:open", "confirm"])

const uid = useId()
const qtyLabelId = `${uid}-qty-label`
const noteId = `${uid}-note`

// Map of { [group_title]: { [optionKey]: count } } so multi-select groups
// support repeated flavors (e.g. 6x Ropi Butter in Paket Goodiebag 6 Roti).
const countsByGroup = ref({})
const failedImages = reactive({})
const qty = ref(1)
const itemNote = ref("")
let confirmed = false

const fixedItems = computed(() =>
	Array.isArray(props.pkg?.items) ? props.pkg.items : [],
)
const groups = computed(() =>
	Array.isArray(props.pkg?.groups) ? props.pkg.groups : [],
)
const allOptions = computed(() =>
	Array.isArray(props.pkg?.options) ? props.pkg.options : [],
)
const basePrice = computed(() => Math.max(0, Number(props.pkg?.base_price) || 0))

const selectedOptions = computed(() => {
	const result = []
	for (const group of groups.value) {
		const groupCounts = countsByGroup.value[group.group_title] || {}
		for (const entry of optionsForGroup(group)) {
			if (entry.inactive) continue
			const count = Math.max(0, Math.floor(Number(groupCounts[entry.key]) || 0))
			for (let i = 0; i < count; i += 1) {
				result.push({
					name: entry.opt.name || "",
					group_title: entry.opt.group_title,
					product: entry.opt.product,
					product_name: entry.opt.product_name || entry.opt.product,
					extra_price: Number(entry.opt.extra_price) || 0,
				})
			}
		}
	}
	return result
})

const summarySelectedRows = computed(() => {
	const rows = []
	for (const group of groups.value) {
		const groupCounts = countsByGroup.value[group.group_title] || {}
		for (const entry of optionsForGroup(group)) {
			if (entry.inactive) continue
			const count = Math.max(0, Math.floor(Number(groupCounts[entry.key]) || 0))
			if (count > 0) {
				rows.push({
					key: entry.key,
					label: entry.opt.product_name || entry.opt.product,
					count,
				})
			}
		}
	}
	return rows
})

const unitPrice = computed(
	() =>
		basePrice.value +
		selectedOptions.value.reduce((sum, opt) => sum + opt.extra_price, 0),
)
const lineTotal = computed(() => unitPrice.value * qty.value)
const canConfirm = computed(
	() =>
		Boolean(props.pkg) &&
		qty.value >= 1 &&
		groups.value.every((group) => !groupValidationError(group)),
)

function resetState() {
	countsByGroup.value = {}
	qty.value = 1
	itemNote.value = ""
	confirmed = false
}

function pruneStaleSelections() {
	const next = {}
	for (const group of groups.value) {
		const current = countsByGroup.value[group.group_title]
		if (!current || typeof current !== "object") continue
		const validKeys = new Set(
			optionsForGroup(group)
				.filter((entry) => !entry.inactive)
				.map((entry) => entry.key),
		)
		const kept = {}
		for (const [key, count] of Object.entries(current)) {
			const cleanCount = Math.max(0, Math.floor(Number(count) || 0))
			if (validKeys.has(key) && cleanCount > 0) {
				kept[key] = cleanCount
			}
		}
		if (Object.keys(kept).length) {
			next[group.group_title] = kept
		}
	}
	countsByGroup.value = next
}

function toggleSingleOption(group, entry) {
	if (entry.inactive) return
	const title = group.group_title
	const min = Math.max(0, Number(group.min_select) || 0)
	const current = optionCount(group, entry.key)
	if (current > 0) {
		if (min === 0) {
			const next = { ...countsByGroup.value }
			delete next[title]
			countsByGroup.value = next
		}
		return
	}
	countsByGroup.value = {
		...countsByGroup.value,
		[title]: { [entry.key]: 1 },
	}
}

function incrementOption(group, entry) {
	if (isOptionAddDisabled(group, entry)) return
	const title = group.group_title
	const currentGroup = { ...(countsByGroup.value[title] || {}) }
	currentGroup[entry.key] = (Number(currentGroup[entry.key]) || 0) + 1
	countsByGroup.value = { ...countsByGroup.value, [title]: currentGroup }
}

function decrementOption(group, entry) {
	const title = group.group_title
	const current = optionCount(group, entry.key)
	if (current <= 0) return
	const currentGroup = { ...(countsByGroup.value[title] || {}) }
	if (current <= 1) {
		delete currentGroup[entry.key]
	} else {
		currentGroup[entry.key] = current - 1
	}
	countsByGroup.value = { ...countsByGroup.value, [title]: currentGroup }
}

function changeQty(delta) {
	qty.value = Math.max(1, qty.value + delta)
}

function confirmSelection() {
	if (confirmed || !canConfirm.value) return
	confirmed = true
	emit("confirm", {
		pkg: props.pkg,
		selectedOptions: selectedOptions.value,
		qty: qty.value,
		itemNote: itemNote.value.trim(),
	})
	emit("update:open", false)
}

function closeDialog() {
	emit("update:open", false)
}

function optionsForGroup(group) {
	const entries = []
	allOptions.value.forEach((opt, idx) => {
		if (opt.group_title !== group.group_title) return
		const key = optionKey(opt, idx)
		entries.push({
			opt,
			key,
			testKey: opt.name || key,
			inactive: isOptionInactive(opt),
		})
	})
	return entries
}

function optionKey(opt, idx) {
	return opt.name
		? `id:${opt.name}`
		: `idx:${opt.group_title}:${idx}:${opt.product}`
}

function isOptionInactive(opt) {
	return opt.is_active !== undefined && Number(opt.is_active) === 0
}

function effectiveMaxSelect(group) {
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = Math.max(0, Number(group.max_select) || 0)
	if (max > 0) return max
	// Mandatory groups without an explicit upper cap (min > 0, max = 0) default to exact min
	// so fixed-price packages cannot overflow past their quota.
	return min > 0 ? min : 0
}

function isSingleSelect(group) {
	return effectiveMaxSelect(group) === 1
}

function optionCount(group, key) {
	const groupCounts = countsByGroup.value[group.group_title]
	if (!groupCounts) return 0
	const entry = optionsForGroup(group).find((item) => item.key === key)
	if (!entry || entry.inactive) return 0
	return Math.max(0, Math.floor(Number(groupCounts[key]) || 0))
}

function selectedCount(group) {
	return optionsForGroup(group).reduce(
		(sum, entry) => sum + (entry.inactive ? 0 : optionCount(group, entry.key)),
		0,
	)
}

function isOptionAddDisabled(group, entry) {
	if (entry.inactive) return true
	if (isSingleSelect(group)) return false
	const max = effectiveMaxSelect(group)
	if (max === 0) return false
	return selectedCount(group) >= max
}

function groupValidationError(group) {
	const count = selectedCount(group)
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = effectiveMaxSelect(group)
	const selectableCount = optionsForGroup(group).filter(
		(entry) => !entry.inactive,
	).length
	if (min > 0 && selectableCount === 0) {
		return t("packageBuilder.insufficientOptions", {
			group: group.group_title,
			min,
			available: selectableCount,
		})
	}
	if (count < min) {
		return t("packageBuilder.unmetMin", { min })
	}
	if (max > 0 && count > max) {
		return t("packageBuilder.exceededMax", { max })
	}
	return ""
}

function groupProgressTone(group) {
	const count = selectedCount(group)
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = effectiveMaxSelect(group)
	if (max > 0 && count > max) return "over"
	if (count >= min && (min > 0 || count > 0)) return "complete"
	if (min > 0) return "incomplete"
	return "optional"
}

function groupRuleCaption(group) {
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = effectiveMaxSelect(group)
	if (min > 0 && max === min) {
		return t("packageBuilder.ruleExact", { count: max })
	}
	if (min > 0 && max > min) {
		return t("packageBuilder.ruleRange", { min, max })
	}
	if (max > 0) {
		return t("packageBuilder.ruleMax", { max })
	}
	return t("packageBuilder.ruleOptional")
}

function formatGroupBadge(group) {
	const count = selectedCount(group)
	const min = Math.max(0, Number(group.min_select) || 0)
	const max = effectiveMaxSelect(group)
	if (min > 0 && max === min) {
		return t("packageBuilder.progressCount", { picked: count, required: max })
	}
	if (min > 0 && max > min) {
		return `${count} / ${min}–${max}`
	}
	if (max > 0) {
		return count > 0
			? `${count} / ${max}`
			: t("packageBuilder.ruleMax", { max })
	}
	return count > 0
		? t("packageBuilder.selectedCount", { count })
		: t("packageBuilder.ruleOptional")
}

function groupErrorId(group) {
	const raw = String(group.name || group.group_title || "group")
	return `${uid}-err-${raw.replace(/[^a-zA-Z0-9_-]/g, "-")}`
}

function formatQty(value) {
	const num = Number(value)
	return Number.isFinite(num) ? num.toLocaleString("id-ID") : "0"
}

watch(
	() => [props.open, props.pkg],
	([isOpen, nextPkg], prev = []) => {
		const [wasOpen, prevPkg] = prev
		if (isOpen && wasOpen && nextPkg?.name === prevPkg?.name) {
			pruneStaleSelections()
			return
		}
		resetState()
	},
	{ immediate: true },
)
</script>

<style>
.pkg-dialog-shell .cashier-modal-window.large {
	width: min(800px, calc(100vw - 32px));
	max-width: 800px;
}
</style>

<style scoped>
.cashier-pkg-layout {
	display: grid;
	grid-template-columns: minmax(0, 7fr) minmax(0, 5fr);
	gap: 16px;
	align-items: start;
}
.pkg-left-col {
	display: flex;
	flex-direction: column;
	gap: 14px;
	min-width: 0;
}
.pkg-description {
	margin: 0;
	font-size: 13px;
	line-height: 1.45;
	color: var(--v2-muted, #64748b);
}
.cashier-pkg-fixed-section,
.cashier-pkg-summary-card {
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	padding: 12px 14px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.cashier-pkg-summary-card {
	position: sticky;
	top: 0;
	gap: 12px;
}
.pkg-box-title {
	margin: 0;
	font-size: 12.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.pkg-fixed-items {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.cashier-pkg-fixed-item {
	display: flex;
	align-items: center;
	gap: 8px;
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
}
.pkg-fixed-ico {
	font-size: 18px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
}
.pkg-fixed-label {
	min-width: 0;
	overflow-wrap: anywhere;
}
.pkg-group-section {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.pkg-group-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.pkg-group-head-copy {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.pkg-group-title {
	margin: 0;
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.pkg-group-rule {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.cashier-pkg-progress-pill {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 3px 10px;
	border-radius: 9999px;
	font-size: 11.5px;
	font-weight: 700;
	white-space: nowrap;
}
.cashier-pkg-progress-pill.incomplete {
	background: #fef3c7;
	color: #92400e;
	border: 1px solid #fde68a;
}
.cashier-pkg-progress-pill.complete {
	background: #dcfce7;
	color: #166534;
	border: 1px solid #bbf7d0;
}
.cashier-pkg-progress-pill.over {
	background: #fee2e2;
	color: #991b1b;
	border: 1px solid #fecaca;
}
.cashier-pkg-progress-pill.optional {
	background: #f1f5f9;
	color: #475569;
	border: 1px solid #e2e8f0;
}
.pkg-options-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.cashier-pkg-stepper-card {
	border: 1px solid #e2e8f0;
	border-radius: 12px;
	padding: 9px 12px;
	display: flex;
	align-items: center;
	gap: 10px;
	background: #ffffff;
	transition:
		border-color 150ms ease,
		background-color 150ms ease;
}
.cashier-pkg-stepper-card.has-qty {
	border-color: var(--primary, #0070cc);
	background: #f0f7ff;
}
.cashier-pkg-stepper-card.is-inactive {
	opacity: 0.55;
	background: #f8fafc;
}
.pkg-option-thumb,
.pkg-option-thumb-fallback {
	width: 40px;
	height: 40px;
	border-radius: 9px;
	flex: 0 0 40px;
}
.pkg-option-thumb {
	object-fit: cover;
	border: 1px solid #e2e8f0;
}
.pkg-option-thumb-fallback {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.pkg-option-thumb-fallback .ms {
	font-size: 20px;
}
.pkg-option-copy {
	flex: 1;
	min-width: 0;
	display: flex;
	flex-direction: column;
	gap: 2px;
}
.pkg-option-name {
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	line-height: 1.3;
	overflow-wrap: anywhere;
}
.pkg-option-meta {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.pkg-option-extra {
	font-size: 12px;
	font-weight: 700;
	color: var(--primary-dark, #005ba6);
}
.pkg-option-inactive {
	font-size: 11.5px;
	color: #64748b;
}
.pkg-option-controls {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	flex-shrink: 0;
}
.cashier-step-btn {
	width: 34px;
	height: 34px;
	border-radius: 8px;
	border: 1px solid #cbd5e1;
	background: #ffffff;
	color: #334155;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		background-color 120ms ease,
		border-color 120ms ease,
		transform var(--dur-press, 120ms) var(--ease-out, cubic-bezier(0.23, 1, 0.32, 1));
}
.cashier-step-btn:active:not(:disabled) {
	transform: scale(0.94);
}
.cashier-step-btn:disabled {
	opacity: 0.4;
	cursor: not-allowed;
}
.cashier-step-btn .ms {
	font-size: 18px;
}
.cashier-step-qty {
	min-width: 24px;
	text-align: center;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.pkg-add-btn {
	min-width: 34px;
	min-height: 34px;
	padding: 0 10px;
	font-size: 16px;
	font-weight: 700;
	border-radius: 8px;
	justify-content: center;
}
.pkg-pick-btn {
	min-height: 34px;
	padding: 0 12px;
	font-size: 12.5px;
	font-weight: 600;
	border-radius: 8px;
}
.pkg-group-error {
	margin: 0;
	font-size: 12.5px;
	color: #b91c1c;
}
.pkg-summary-head {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
}
.pkg-base-caption {
	font-size: 12px;
	color: #64748b;
	font-weight: 500;
}
.pkg-summary-list {
	display: flex;
	flex-direction: column;
	gap: 6px;
	padding-bottom: 8px;
	border-bottom: 1px solid #e2e8f0;
}
.pkg-summary-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	font-size: 12.5px;
	color: #334155;
}
.pkg-summary-name {
	min-width: 0;
	overflow-wrap: anywhere;
}
.pkg-summary-count {
	color: var(--v2-ink, #0f172a);
	flex-shrink: 0;
}
.pkg-summary-empty {
	margin: 0;
	font-size: 12.5px;
	color: #64748b;
}
.pkg-summary-pills {
	display: flex;
	flex-wrap: wrap;
	gap: 6px;
}
.pkg-summary-controls {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-top: 8px;
	border-top: 1px solid #e2e8f0;
}
.pkg-qty-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
}
.pkg-control-label {
	font-size: 12.5px;
	font-weight: 600;
	color: #334155;
}
.pkg-stepper {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.pkg-qty-value {
	min-width: 28px;
	text-align: center;
	font-size: 15px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.pkg-note-block {
	display: flex;
	flex-direction: column;
	gap: 5px;
}
.pkg-note-input {
	resize: vertical;
	min-height: 40px;
	font-size: 13px;
	background: #ffffff;
}
.pkg-summary-total-box {
	padding: 12px 14px;
	border-radius: 10px;
	background: #eef6ff;
	border: 1px solid #d5e7fc;
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.pkg-summary-unit-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	font-size: 12px;
	color: #475569;
}
.pkg-summary-grand-row {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 8px;
	font-size: 13px;
	font-weight: 700;
	color: var(--primary, #0070cc);
}
.pkg-summary-grand-val {
	font-size: 22px;
	font-weight: 800;
	line-height: 1.15;
	letter-spacing: -0.02em;
	color: var(--primary, #0070cc);
}
.action-btn {
	min-height: 42px;
	padding: 0 18px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
}
.pkg-confirm-btn {
	min-width: 190px;
	font-weight: 700;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (hover: hover) and (pointer: fine) {
	.cashier-step-btn:hover:not(:disabled) {
		border-color: var(--primary, #0070cc);
		color: var(--primary, #0070cc);
	}
}
@media (max-width: 719px) {
	.cashier-pkg-layout {
		grid-template-columns: 1fr;
		gap: 14px;
	}
	.cashier-pkg-summary-card {
		position: static;
	}
	.cashier-step-btn,
	.pkg-add-btn,
	.pkg-pick-btn {
		min-width: 40px;
		min-height: 40px;
	}
	.action-btn {
		min-height: 44px;
	}
	.pkg-confirm-btn {
		flex: 1;
	}
}
@media (pointer: coarse) {
	.pkg-note-input {
		font-size: 16px;
	}
}
</style>
