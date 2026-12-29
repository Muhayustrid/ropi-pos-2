<template>
	<div class="auth-body login-shell">
		<div class="auth-bg-shape auth-bg-shape-1" aria-hidden="true" />
		<div class="auth-bg-shape auth-bg-shape-2" aria-hidden="true" />
		<div class="auth-bg-shape auth-bg-shape-3" aria-hidden="true" />
		<div class="auth-form-wrap">
			<div class="auth-card">
				<h1 class="auth-title">{{ t("login.title", { app: appName }) }}</h1>
				<p class="auth-subtitle">{{ t("login.subtitle") }}</p>

				<div v-if="notice" class="login-alert" role="alert">
					{{ notice }}
				</div>

				<form novalidate class="login-form" @submit.prevent="handleSubmit">
					<div v-if="nativeApp">
						<label class="form-label" for="login-server">
							{{ t("login.serverLabel") }}
						</label>
						<div
							class="login-server-group"
							:class="{ error: errors.server }"
						>
							<span class="login-server-scheme" aria-hidden="true">{{
								serverSchemePrefix
							}}</span>
							<input
								id="login-server"
								ref="serverInput"
								v-model="serverHost"
								class="login-server-input"
								type="text"
								name="server"
								inputmode="url"
								autocomplete="url"
								autocapitalize="none"
								spellcheck="false"
								data-login-server
								:placeholder="t('login.serverPlaceholder')"
								:disabled="submitting"
								:aria-invalid="Boolean(errors.server)"
								:aria-describedby="
									errors.server ? 'login-server-error' : undefined
								"
								@input="errors.server = ''"
							/>
						</div>
						<p
							v-if="errors.server"
							id="login-server-error"
							class="login-error"
						>
							{{ errors.server }}
						</p>
					</div>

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
import {
	getNativeOrigin,
	isNativeAndroid,
	setNativeOrigin,
} from "@/utils/native/nativeApp"

const REMEMBER_KEY = "ropi-pos-2-remember-username"

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const nativeApp = isNativeAndroid()
const serverHost = ref("")
const username = ref("")
const password = ref("")
const remember = ref(true)
const showPassword = ref(false)
const submitting = ref(false)
const notice = ref("")
const errors = reactive({ server: "", username: "", password: "" })
const serverInput = ref(null)
const usernameInput = ref(null)

const appName = computed(() => auth.settings.app_name || t("app.defaultName"))
const serverSchemePrefix = computed(() =>
	/^http:\/\//i.test(serverHost.value.trim()) ? "http://" : "https://",
)

watch([serverHost, username, password], () => {
	notice.value = ""
})

function normalizeServerOrigin(rawInput) {
	const raw = String(rawInput || "").trim()
	if (!raw) {
		return null
	}
	const explicitHttp = /^http:\/\//i.test(raw)
	const scheme = explicitHttp ? "http" : "https"
	const withoutScheme = raw.replace(/^https?:\/\//i, "").replace(/\/+$/, "")
	if (!withoutScheme || /[/?#]/.test(withoutScheme)) {
		return null
	}
	try {
		const parsed = new URL(`${scheme}://${withoutScheme}`)
		if (!parsed.hostname || (parsed.port && !/^\d+$/.test(parsed.port))) {
			return null
		}
		return `${scheme}://${parsed.host}`
	} catch {
		return null
	}
}

function validate() {
	errors.server = ""
	if (nativeApp) {
		if (!serverHost.value.trim()) {
			errors.server = t("login.serverRequired")
		} else if (!normalizeServerOrigin(serverHost.value)) {
			errors.server = t("login.serverInvalid")
		}
	}
	errors.username = username.value.trim() ? "" : t("login.usernameRequired")
	errors.password = password.value ? "" : t("login.passwordRequired")
	if (errors.server) {
		serverInput.value?.focus()
	} else if (errors.username) {
		usernameInput.value?.focus()
	}
	return !errors.server && !errors.username && !errors.password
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
		if (nativeApp) {
			const normalized = normalizeServerOrigin(serverHost.value)
			await setNativeOrigin(normalized)
		}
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
		const rawMessage = String(error?.message || "").trim()
		if (/^invalid login credentials$/i.test(rawMessage)) {
			notice.value = t("login.invalidCredentials")
		} else {
			notice.value = rawMessage || t("login.failed")
		}
	} finally {
		submitting.value = false
	}
}

onMounted(async () => {
	let initialOrigin = ""
	if (nativeApp) {
		initialOrigin = await getNativeOrigin()
		if (initialOrigin) {
			serverHost.value = initialOrigin.startsWith("http://")
				? initialOrigin.replace(/\/+$/, "")
				: initialOrigin.replace(/^https:\/\//i, "").replace(/\/+$/, "")
		}
	}

	try {
		const saved = globalThis.localStorage?.getItem(REMEMBER_KEY)
		if (saved) {
			username.value = saved
		}
	} catch {
		// Ignore storage read errors.
	}

	if (!nativeApp || initialOrigin) {
		try {
			await auth.loadBranding()
		} catch {
			// Keep default branding if server metadata cannot be loaded.
		}
	}

	await nextTick()
	const target =
		nativeApp && !serverHost.value ? serverInput.value : usernameInput.value
	target?.focus()
})
</script>

<style scoped>
.login-shell {
	position: relative;
	overflow-x: clip;
	overflow-y: auto;
	align-items: flex-start;
	min-height: 100vh;
	min-height: 100dvh;
	-webkit-overflow-scrolling: touch;
}
.auth-form-wrap {
	position: relative;
	z-index: 1;
	width: 100%;
	max-width: 420px;
	margin: auto;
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
.login-server-group {
	display: flex;
	align-items: stretch;
	min-height: 44px;
	border: 1px solid var(--v2-border, #cbd5e1);
	border-radius: 10px;
	background: var(--v2-surface, #ffffff);
	overflow: hidden;
}
.login-server-group.error {
	border-color: var(--danger, #ef4444);
}
.login-server-group:focus-within {
	border-color: var(--primary, #0070cc);
	box-shadow: 0 0 0 3px rgba(0, 112, 204, 0.14);
}
.login-server-scheme {
	display: flex;
	align-items: center;
	padding: 0 12px;
	border-right: 1px solid var(--v2-border, #e2e8f0);
	background: var(--v2-bg, #f8fafc);
	color: #475569;
	font-size: 13.5px;
	font-weight: 500;
	white-space: nowrap;
}
.login-server-input {
	flex: 1;
	min-width: 0;
	border: 0;
	background: transparent;
	padding: 10px 12px;
	font: inherit;
	font-size: 14px;
	color: var(--v2-ink, #0f172a);
}
.login-server-input:focus {
	outline: none;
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
@media (pointer: coarse) {
	.login-input,
	.login-server-input {
		font-size: 16px;
	}
}
</style>
