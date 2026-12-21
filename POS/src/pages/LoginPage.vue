<template>
	<div class="auth-body login-shell">
		<div class="auth-bg-shape auth-bg-shape-1" aria-hidden="true"></div>
		<div class="auth-bg-shape auth-bg-shape-2" aria-hidden="true"></div>
		<div class="auth-bg-shape auth-bg-shape-3" aria-hidden="true"></div>

		<div class="auth-form-wrap">
			<div class="auth-card">
				<div class="login-brand">
					<img
						v-if="auth.settings.app_logo"
						:src="auth.settings.app_logo"
						:alt="appName"
						class="auth-logo-img"
					/>
					<div v-else class="login-logo-fallback" aria-hidden="true">
						<span class="ms">point_of_sale</span>
					</div>
					<span class="login-tagline">{{ t("app.tagline") }}</span>
				</div>

				<h1 class="auth-title">{{ t("login.title", { app: appName }) }}</h1>
				<p class="auth-subtitle">{{ t("login.subtitle") }}</p>

				<div v-if="notice" class="login-alert" role="alert">
					{{ notice }}
				</div>

				<form novalidate class="login-form" @submit.prevent="handleSubmit">
					<div>
						<label class="form-label" for="login-username">
							{{ t("login.usernameLabel") }}
						</label>
						<input
							id="login-username"
							ref="usernameInput"
							v-model="username"
							class="form-input login-input"
							:class="{ error: errors.username }"
							type="text"
							name="username"
							autocomplete="username"
							autocapitalize="none"
							spellcheck="false"
							:placeholder="t('login.usernamePlaceholder')"
							:disabled="submitting"
							:aria-invalid="Boolean(errors.username)"
							:aria-describedby="
								errors.username ? 'login-username-error' : undefined
							"
							@input="errors.username = ''"
						/>
						<p
							v-if="errors.username"
							id="login-username-error"
							class="login-error"
						>
							{{ errors.username }}
						</p>
					</div>

					<div>
						<label class="form-label" for="login-password">
							{{ t("login.passwordLabel") }}
						</label>
						<div class="login-password-wrap">
							<input
								id="login-password"
								v-model="password"
								class="form-input login-input login-password-input"
								:class="{ error: errors.password }"
								:type="showPassword ? 'text' : 'password'"
								name="password"
								autocomplete="current-password"
								:placeholder="t('login.passwordPlaceholder')"
								:disabled="submitting"
								:aria-invalid="Boolean(errors.password)"
								:aria-describedby="
									errors.password ? 'login-password-error' : undefined
								"
								@input="errors.password = ''"
							/>
							<button
								type="button"
								class="btn btn-ghost btn-icon login-password-toggle"
								:aria-label="
									showPassword ? t('login.hidePassword') : t('login.showPassword')
								"
								:aria-pressed="showPassword"
								:disabled="submitting"
								@click="showPassword = !showPassword"
							>
								<svg
									v-if="showPassword"
									width="18"
									height="18"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
									aria-hidden="true"
								>
									<path
										d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24"
									/>
									<line x1="1" y1="1" x2="23" y2="23" />
								</svg>
								<svg
									v-else
									width="18"
									height="18"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
									aria-hidden="true"
								>
									<path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
									<circle cx="12" cy="12" r="3" />
								</svg>
							</button>
						</div>
						<p
							v-if="errors.password"
							id="login-password-error"
							class="login-error"
						>
							{{ errors.password }}
						</p>
					</div>

					<label class="login-remember" for="login-remember">
						<input
							id="login-remember"
							v-model="remember"
							type="checkbox"
							:disabled="submitting"
						/>
						<span>{{ t("login.rememberMe") }}</span>
					</label>

					<button
						type="submit"
						class="btn btn-primary btn-lg login-submit"
						:disabled="submitting"
					>
						{{ submitting ? t("login.submitting") : t("login.submit") }}
					</button>
				</form>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, nextTick, onMounted, reactive, ref, watch } from "vue"
import { useRoute, useRouter } from "vue-router"
import { sanitizeRedirect } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"

const REMEMBER_KEY = "ropi-pos-2-remember-username"

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const username = ref("")
const password = ref("")
const remember = ref(true)
const showPassword = ref(false)
const submitting = ref(false)
const notice = ref("")
const errors = reactive({ username: "", password: "" })
const usernameInput = ref(null)

const appName = computed(() => auth.settings.app_name || t("app.defaultName"))

watch([username, password], () => {
	notice.value = ""
})

function validate() {
	errors.username = username.value.trim() ? "" : t("login.usernameRequired")
	errors.password = password.value ? "" : t("login.passwordRequired")
	return !errors.username && !errors.password
}

function persistRememberedUsername(cleanUsername) {
	try {
		if (remember.value) {
			globalThis.localStorage?.setItem(REMEMBER_KEY, cleanUsername)
		} else {
			globalThis.localStorage?.removeItem(REMEMBER_KEY)
		}
	} catch {
		// Ignore storage restrictions in private browsing modes.
	}
}

async function handleSubmit() {
	if (submitting.value || !validate()) {
		return
	}
	submitting.value = true
	notice.value = ""
	const cleanUsername = username.value.trim()
	const requestedRedirect = sanitizeRedirect(route.query["redirect-to"])

	try {
		const response = await auth.login(
			cleanUsername,
			password.value,
			requestedRedirect || undefined,
		)
		if (!response?.context?.user) {
			notice.value = t("login.contextFailed")
			return
		}
		persistRememberedUsername(cleanUsername)
		password.value = ""
		const target =
			requestedRedirect || sanitizeRedirect(response?.redirect_to) || "/"
		await router.replace(target)
	} catch (error) {
		notice.value = error?.message || t("login.failed")
	} finally {
		submitting.value = false
	}
}

onMounted(async () => {
	try {
		const saved = globalThis.localStorage?.getItem(REMEMBER_KEY)
		if (saved) {
			username.value = saved
		}
	} catch {
		// Ignore storage read errors.
	}

	try {
		await auth.loadBranding()
	} catch {
		// Keep default branding if server metadata cannot be loaded.
	}

	await nextTick()
	usernameInput.value?.focus()
})
</script>

<style scoped>
.login-shell {
	position: relative;
	overflow: hidden;
}
.auth-form-wrap {
	position: relative;
	z-index: 1;
	width: 100%;
	max-width: 420px;
}
.login-brand {
	display: flex;
	align-items: center;
	gap: 12px;
	margin-bottom: 20px;
}
.auth-logo-img {
	width: 44px;
	height: 44px;
	border-radius: 12px;
	object-fit: contain;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	padding: 4px;
}
.login-logo-fallback {
	width: 44px;
	height: 44px;
	border-radius: 12px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	flex-shrink: 0;
}
.login-logo-fallback .ms {
	font-size: 24px;
}
.login-tagline {
	font-size: 12px;
	font-weight: 600;
	color: var(--v2-muted, #64748b);
	line-height: 1.3;
}
.login-alert {
	margin-top: 16px;
	padding: 12px 14px;
	border-radius: 12px;
	background: #fef2f2;
	border: 1px solid #fecaca;
	color: #b91c1c;
	font-size: 13px;
	font-weight: 500;
}
.login-form {
	margin-top: 22px;
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.login-input {
	min-height: 44px;
}
.login-password-wrap {
	position: relative;
}
.login-password-input {
	padding-right: 48px;
}
.login-password-toggle {
	position: absolute;
	right: 2px;
	top: 50%;
	transform: translateY(-50%);
	color: var(--v2-muted, #64748b);
	width: 40px;
	height: 40px;
	padding: 0;
	justify-content: center;
}
.login-error {
	font-size: 12px;
	color: var(--danger, #ef4444);
	margin-top: 4px;
}
.login-remember {
	display: flex;
	align-items: center;
	gap: 10px;
	min-height: 40px;
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.login-remember input {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
	cursor: pointer;
}
.login-submit {
	justify-content: center;
	width: 100%;
	min-height: 48px;
}
@media (max-width: 767px) {
	.auth-body {
		padding: 0;
		align-items: stretch;
	}
	.auth-form-wrap {
		max-width: none;
		width: 100%;
	}
	.auth-card {
		min-height: 100dvh;
		display: flex;
		flex-direction: column;
		justify-content: center;
		padding: 32px 20px calc(32px + env(safe-area-inset-bottom));
		border: 0;
		border-radius: 0;
		box-shadow: none;
	}
	.auth-bg-shape {
		display: none;
	}
	.login-password-toggle {
		width: 44px;
		height: 44px;
	}
	.login-remember {
		min-height: 44px;
	}
}
@media (min-width: 768px) and (max-width: 1023px) {
	.auth-form-wrap {
		max-width: 480px;
	}
}
</style>
