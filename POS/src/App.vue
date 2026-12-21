<template>
	<router-view v-if="isPublicRoute" />
	<AppShell v-else>
		<router-view />
	</AppShell>
</template>

<script setup>
import { computed } from "vue"
import { useRoute } from "vue-router"
import AppShell from "@/components/layout/AppShell.vue"

const route = useRoute()
const isPublicRoute = computed(
	() => !route.name || route.name === "Login",
)
</script>
