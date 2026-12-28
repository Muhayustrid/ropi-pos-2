<template>
	<header
		class="page-topbar"
		:class="{ 'has-actions': Boolean($slots.actions) }"
	>
		<div class="page-topbar-leading">
			<RouterLink
				v-if="effectiveBackTo"
				:id="backId || undefined"
				:to="effectiveBackTo"
				class="btn btn-secondary btn-icon page-back"
				data-page-back
				:aria-label="resolvedBackLabel"
			>
				<span class="ms" aria-hidden="true">arrow_back</span>
			</RouterLink>
			<button
				v-else-if="back"
				:id="backId || undefined"
				type="button"
				class="btn btn-secondary btn-icon page-back"
				data-page-back
				:aria-label="resolvedBackLabel"
				@click="$emit('back')"
			>
				<span class="ms" aria-hidden="true">arrow_back</span>
			</button>
			<div class="page-title-group" :class="{ 'has-badge': badge }">
				<span v-if="parentLabel" class="page-title-parent">
					{{ t(parentLabel) }} <span class="sep" aria-hidden="true">/</span>
				</span>
				<h1 class="page-title" :title="t(title)">{{ t(title) }}</h1>
				<span v-if="badge" class="badge page-title-badge" :class="badgeClass">
					{{ badge }}
				</span>
			</div>
		</div>
		<div v-if="$slots.actions" class="page-topbar-actions">
			<slot name="actions" />
		</div>
	</header>
</template>

<script setup>
import { computed, inject } from "vue"
import { RouterLink, routeLocationKey, routerKey } from "vue-router"
import { t } from "@/utils/i18n"

const ACTION_CRUMBS = new Set(["Tambah", "Baru", "Edit", "Buat"])
const PRIMARY_NAV_PATHS = new Set([
	"/",
	"/login",
	"/cashier",
	"/transactions",
	"/more",
	"/catalog/products",
	"/inventory/in",
	"/inventory/out",
])

const props = defineProps({
	title: { type: String, required: true },
	crumbs: { type: Array, default: () => [] },
	parent: { type: String, default: "" },
	backTo: { type: String, default: "" },
	back: Boolean,
	backLabel: { type: String, default: "" },
	backId: { type: String, default: "" },
	badge: { type: String, default: "" },
	badgeClass: { type: String, default: "badge-gray" },
})

defineEmits(["back"])

const currentRoute = inject(routeLocationKey, null)
const router = inject(routerKey, null)

const effectiveBackTo = computed(() => {
	if (props.backTo) {
		return props.backTo
	}
	if (props.back) {
		return ""
	}
	const path = currentRoute?.path
	if (!path || PRIMARY_NAV_PATHS.has(path)) {
		return ""
	}
	if (router && typeof router.hasRoute === "function" && !router.hasRoute("MoreSettings")) {
		return ""
	}
	return "/more"
})

const resolvedBackLabel = computed(() => props.backLabel || t("common.back"))

// Sub-pages with a back action display "Parent / Title" instead of a separate breadcrumb row.
const parentLabel = computed(() => {
	if (props.parent) {
		return props.parent
	}
	if (!props.back && !props.backTo) {
		return ""
	}
	const remaining = [...props.crumbs]
	while (remaining.length) {
		const last = remaining.pop()
		if (last === props.title || ACTION_CRUMBS.has(last)) {
			continue
		}
		return last
	}
	return ""
})
</script>

<style scoped>
.page-topbar {
	display: flex;
	align-items: center;
	gap: 12px;
	flex-wrap: nowrap;
	min-width: 0;
	margin-bottom: 16px;
}
.page-topbar-leading {
	display: flex;
	align-items: center;
	gap: 10px;
	flex: 1 1 auto;
	min-width: 0;
}
.page-back {
	flex: 0 0 auto;
	min-width: 40px;
	min-height: 40px;
	justify-content: center;
}
.page-title-group {
	display: flex;
	align-items: center;
	gap: 8px;
	flex: 1 1 auto;
	min-width: 0;
}
.page-title {
	min-width: 0;
	margin: 0;
	overflow: hidden;
	color: var(--heading-color, var(--v2-ink, #0f172a));
	font-size: 18px;
	font-weight: 700;
	line-height: 1.3;
	letter-spacing: -0.02em;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.page-title-group > .badge {
	flex-shrink: 0;
}
.page-title-parent {
	min-width: 0;
	flex-shrink: 1;
	overflow: hidden;
	color: var(--v2-muted, #64748b);
	font-size: 12px;
	font-weight: 500;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.page-title-parent .sep {
	margin: 0 2px;
	color: var(--v2-border, #e8eef6);
}
.page-topbar-actions {
	display: flex;
	align-items: center;
	justify-content: flex-end;
	flex: 0 1 auto;
	flex-wrap: wrap;
	gap: 8px;
	min-width: 0;
	margin-left: auto;
}
@media (max-width: 1023px) {
	.page-topbar {
		flex-wrap: wrap;
	}
	.page-title-group.has-badge {
		display: grid;
		grid-template-columns: minmax(0, 1fr);
		row-gap: 3px;
	}
	.page-title-badge {
		justify-self: start;
		max-width: 100%;
		white-space: normal;
		overflow-wrap: anywhere;
	}
}
@media (max-width: 767px) {
	.page-topbar {
		gap: 8px;
		margin-bottom: 12px;
	}
	.page-back {
		min-width: 44px;
		min-height: 44px;
	}
	.page-title {
		font-size: 16px;
	}
	.page-title-parent {
		display: none;
	}
	.page-topbar-actions {
		gap: 6px;
	}
}
</style>
