<template>
	<section class="placeholder-page">
		<div class="placeholder-card">
			<p v-if="route.meta?.group" class="placeholder-group">
				{{ route.meta.group }}
			</p>
			<h1 class="placeholder-title">
				{{ route.meta?.title || t("app.defaultName") }}
			</h1>
			<p v-if="auth.activeOutlet?.outlet_name" class="placeholder-outlet">
				Outlet aktif: {{ auth.activeOutlet.outlet_name }}
			</p>
			<p class="placeholder-body">
				{{ t("placeholder.body") }}
			</p>
			<router-link
				v-if="route.path !== '/'"
				to="/"
				class="btn btn-primary"
				style="min-height: 40px"
			>
				{{ t("placeholder.backToCashier") }}
			</router-link>
		</div>
	</section>
</template>

<script setup>
import { useRoute } from "vue-router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const route = useRoute()
const auth = useAuthStore()
</script>

<style scoped>
.placeholder-page {
	min-height: 100vh;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	background: var(--v2-bg, #f7f9fc);
}
.placeholder-card {
	width: 100%;
	max-width: 480px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: var(--v2-radius, 16px);
	padding: 32px;
}
.placeholder-group {
	font-size: 11px;
	font-weight: 700;
	letter-spacing: 0.08em;
	text-transform: uppercase;
	color: var(--primary, #0070cc);
	margin-bottom: 8px;
}
.placeholder-title {
	font-size: 22px;
	font-weight: 800;
	color: var(--v2-ink, #0f172a);
	margin-bottom: 8px;
}
.placeholder-outlet {
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
	margin-bottom: 12px;
}
.placeholder-body {
	font-size: 14px;
	color: var(--v2-muted, #64748b);
	margin-bottom: 20px;
}
</style>
