<template>
	<section class="placeholder-page">
		<PageHeader
			:title="route.meta?.title || t('app.defaultName')"
			:badge="route.meta?.group || ''"
		/>
		<div class="placeholder-card">
			<p v-if="auth.activeOutlet?.outlet_name" class="placeholder-outlet">
				{{
					t("placeholder.activeOutlet", {
						outlet: auth.activeOutlet.outlet_name,
					})
				}}
			</p>
			<EmptyState :message="t('placeholder.body')" icon="inventory_2">
				<template v-if="route.path !== '/cashier'" #action>
					<router-link to="/cashier" class="btn btn-primary placeholder-back-btn">
						{{ t("placeholder.backToCashier") }}
					</router-link>
				</template>
			</EmptyState>
		</div>
	</section>
</template>

<script setup>
import { useRoute } from "vue-router"
import EmptyState from "@/components/ui/EmptyState.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const route = useRoute()
const auth = useAuthStore()
</script>

<style scoped>
.placeholder-page {
	width: 100%;
	max-width: 960px;
	margin: 0 auto;
}
.placeholder-card {
	width: 100%;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: var(--v2-radius, 16px);
	padding: 36px 24px;
}
.placeholder-outlet {
	text-align: center;
	font-size: 13px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
	margin-bottom: 12px;
}
.placeholder-back-btn {
	min-height: 40px;
}
@media (max-width: 767px) {
	.placeholder-card {
		padding: 28px 18px;
	}
	.placeholder-back-btn {
		min-height: 44px;
	}
}
</style>
