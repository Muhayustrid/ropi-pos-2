<template>
	<slot name="shortcuts" />
	<div ref="rootEl" v-bind="$attrs" :id="toolbarId" class="filter-bar relative mb-5">
		<slot name="search">
			<div class="search-box flex-1 min-w-[200px]">
				<svg
					class="search-icon"
					width="15"
					height="15"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2"
					aria-hidden="true"
				>
					<circle cx="11" cy="11" r="8" />
					<path d="m21 21-4.35-4.35" />
				</svg>
				<input
					:value="search"
					type="text"
					class="form-input filter-search-input"
					:placeholder="resolvedPlaceholder"
					:aria-label="ariaLabel || resolvedPlaceholder"
					@input="$emit('update:search', $event.target.value)"
				/>
			</div>
		</slot>

		<button
			ref="toggleBtn"
			type="button"
			class="btn btn-secondary btn-sm pn-filter-toggle"
			data-pn-filter-toggle
			:aria-expanded="open"
			:aria-controls="panelId || undefined"
			:aria-label="resolvedLabels.filter"
			@click="toggle"
		>
			<span class="ms pn-filter-toggle-icon" aria-hidden="true">filter_list</span>
			<span class="pn-filter-toggle-label">{{ resolvedLabels.filter }}</span>
			<StatusBadge v-if="filterCount" :label="String(filterCount)" tone="primary" />
		</button>

		<CashierDialog
			v-if="open && touchLayout"
			:id="panelId || undefined"
			form-sheet
			:title="resolvedLabels.filter"
			:close-label="resolvedLabels.close"
			@close="close"
		>
			<slot name="filters" />
			<template #footer>
				<slot name="footer">
					<button
						type="button"
						class="btn btn-secondary btn-sm filter-action-btn"
						data-pn-filter-reset
						@click="$emit('reset')"
					>
						{{ resolvedLabels.reset }}
					</button>
					<button
						type="button"
						class="btn btn-primary btn-sm filter-action-btn"
						data-pn-filter-apply
						@click="$emit('apply')"
					>
						{{ resolvedLabels.apply }}
					</button>
				</slot>
			</template>
		</CashierDialog>

		<template v-else-if="open">
			<div class="pn-filter-backdrop" aria-hidden="true" @click="close" />
			<div
				:id="panelId || undefined"
				ref="panel"
				class="pn-filter-panel"
				role="dialog"
				:aria-label="resolvedLabels.filter"
				tabindex="-1"
			>
				<div class="pn-filter-sheet-head">
					<strong>{{ resolvedLabels.filter }}</strong>
					<button
						type="button"
						class="btn btn-secondary btn-icon filter-close-btn"
						:aria-label="resolvedLabels.close"
						@click="close"
					>
						<span class="ms" aria-hidden="true">close</span>
					</button>
				</div>
				<slot name="filters" />
				<slot name="footer">
					<div class="flex justify-end gap-2 mt-3">
						<button
							type="button"
							class="btn btn-secondary btn-sm filter-action-btn"
							data-pn-filter-reset
							@click="$emit('reset')"
						>
							{{ resolvedLabels.reset }}
						</button>
						<button
							type="button"
							class="btn btn-primary btn-sm filter-action-btn"
							data-pn-filter-apply
							@click="$emit('apply')"
						>
							{{ resolvedLabels.apply }}
						</button>
					</div>
				</slot>
			</div>
		</template>

		<slot name="actions" />
	</div>
</template>

<script setup>
import {
	computed,
	nextTick,
	onBeforeUnmount,
	onMounted,
	ref,
	useId,
	watch,
} from "vue"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useFormSheetLayout } from "@/composables/useFormSheetLayout"
import { t } from "@/utils/i18n"

defineOptions({ inheritAttrs: false })

const props = defineProps({
	labels: { type: Object, default: () => ({}) },
	search: { type: String, default: "" },
	placeholder: { type: String, default: "" },
	ariaLabel: { type: String, default: "" },
	open: Boolean,
	panelId: { type: String, default: "" },
	filterCount: { type: Number, default: 0 },
})

const emit = defineEmits([
	"update:search",
	"update:open",
	"toggle",
	"reset",
	"apply",
])

const toolbarId = useId()
const rootEl = ref(null)
const panel = ref(null)
const toggleBtn = ref(null)
const touchLayout = useFormSheetLayout()

const resolvedPlaceholder = computed(
	() => props.placeholder || t("common.searchPlaceholder"),
)
const resolvedLabels = computed(() => ({
	filter: props.labels.filter || t("common.filter"),
	reset: props.labels.reset || t("common.reset"),
	apply: props.labels.apply || t("common.apply"),
	close: props.labels.close || t("common.close"),
}))

function toggle() {
	emit("toggle")
	emit("update:open", !props.open)
}

function close() {
	emit("update:open", false)
}

function onPointerDown(event) {
	if (!props.open || touchLayout.value) {
		return
	}
	if (rootEl.value && !rootEl.value.contains(event.target)) {
		close()
	}
}

function onKeydown(event) {
	if (
		touchLayout.value ||
		event.key !== "Escape" ||
		!props.open ||
		event.defaultPrevented
	) {
		return
	}
	event.stopPropagation()
	close()
}

watch(
	() => props.open,
	async (isOpen) => {
		await nextTick()
		if (isOpen) {
			panel.value?.focus()
		} else {
			toggleBtn.value?.focus()
		}
	},
)

onMounted(() => {
	document.addEventListener("pointerdown", onPointerDown)
	document.addEventListener("keydown", onKeydown)
})

onBeforeUnmount(() => {
	document.removeEventListener("pointerdown", onPointerDown)
	document.removeEventListener("keydown", onKeydown)
})
</script>

<style scoped>
.filter-search-input,
.pn-filter-toggle,
.filter-action-btn,
.filter-close-btn {
	min-height: 40px !important;
	height: 40px !important;
}
.filter-close-btn {
	min-width: 40px;
	justify-content: center;
}
.pn-filter-sheet-head {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	margin-bottom: 14px;
}
.pn-filter-sheet-head strong {
	font-size: 15px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.pn-filter-toggle {
	position: relative;
}
.pn-filter-toggle-icon {
	display: none;
	font-size: 20px;
}
@media (max-width: 767px) {
	.filter-search-input,
	.filter-action-btn,
	.filter-close-btn {
		min-height: 44px !important;
		height: 44px !important;
	}
	.pn-filter-toggle {
		width: 44px;
		min-width: 44px;
		height: 44px !important;
		min-height: 44px !important;
		padding: 0;
		justify-content: center;
	}
	.pn-filter-toggle-label {
		display: none;
	}
	.pn-filter-toggle-icon {
		display: inline-flex;
	}
}
</style>
