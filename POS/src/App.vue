<template>
	<div v-if="auth.contextError" class="context-error-shell">
		<div class="context-error-card" role="alert" data-context-error>
			<span class="ms context-error-icon" aria-hidden="true">cloud_off</span>
			<h1 class="context-error-title">{{ t("context.errorTitle") }}</h1>
			<p class="context-error-body">{{ auth.contextError }}</p>
			<button
				type="button"
				class="btn btn-primary context-error-retry"
				data-context-retry
				:disabled="retrying"
				@click="retryContext"
			>
				{{ retrying ? t("common.sending") : t("context.retry") }}
			</button>
		</div>
	</div>
	<router-view v-else-if="isPublicRoute" />
	<AppShell v-else>
		<router-view />
	</AppShell>
</template>

<script setup>
import { computed, ref } from "vue"
import { useRoute, useRouter } from "vue-router"
import AppShell from "@/components/layout/AppShell.vue"
import { sanitizeRedirect } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const retrying = ref(false)
const isPublicRoute = computed(
	() => !route.name || route.name === "Login",
)

async function retryContext() {
	if (retrying.value) {
		return
	}
	retrying.value = true
	try {
		const payload = await auth.loadContext()
		if (!payload && !auth.user && route.name !== "Login") {
			await router.replace({
				name: "Login",
				query: { "redirect-to": route.fullPath },
			})
		} else if (payload && route.name === "Login") {
			await router.replace(sanitizeRedirect(route.query["redirect-to"]) || "/")
		} else if (payload && route.meta?.roles && !auth.canAccess(route.meta.roles)) {
			await router.replace("/")
		}
	} catch (error) {
		auth.contextError = error?.message || t("context.loadFailed")
	} finally {
		retrying.value = false
	}
}
</script>

<style scoped>
.context-error-shell {
	min-height: 100vh;
	min-height: 100dvh;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
}
.context-error-card {
	width: min(440px, 100%);
	padding: 32px 24px;
	border-radius: 16px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	box-shadow: 0 12px 32px rgba(15, 23, 42, 0.08);
	text-align: center;
	display: flex;
	flex-direction: column;
	align-items: center;
	gap: 12px;
}
.context-error-icon {
	font-size: 40px;
	color: var(--danger, #ef4444);
}
.context-error-title {
	margin: 0;
	font-size: 20px;
	font-weight: 700;
}
.context-error-body {
	margin: 0;
	font-size: 14px;
	color: var(--v2-muted, #64748b);
	line-height: 1.5;
}
.context-error-retry {
	margin-top: 8px;
	min-height: 44px;
	padding: 0 24px;
}
</style>
