<template>
	<section class="master-page">
		<PageHeader title="settings.title" />

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div class="page-toolbar">
			<div
				class="page-tabs"
				role="tablist"
				:aria-label="t('settings.tabsLabel')"
			>
				<button
					id="tab-settings-device"
					type="button"
					role="tab"
					data-tab="device"
					class="tab-btn"
					:class="{ active: activeTab === 'device' }"
					:aria-selected="String(activeTab === 'device')"
					aria-controls="panel-settings-device"
					@click="activeTab = 'device'"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ t("settings.tabDevice") }}</span>
				</button>
				<button
					v-if="isGlobalAdmin"
					id="tab-settings-branding"
					type="button"
					role="tab"
					data-tab="branding"
					class="tab-btn"
					:class="{ active: activeTab === 'branding' }"
					:aria-selected="String(activeTab === 'branding')"
					aria-controls="panel-settings-branding"
					@click="activeTab = 'branding'"
				>
					<span class="ms" aria-hidden="true">settings</span>
					<span>{{ t("settings.tabBranding") }}</span>
				</button>
				<button
					v-if="isGlobalAdmin"
					id="tab-settings-apk"
					type="button"
					role="tab"
					data-tab="apk"
					class="tab-btn"
					:class="{ active: activeTab === 'apk' }"
					:aria-selected="String(activeTab === 'apk')"
					aria-controls="panel-settings-apk"
					@click="activeTab = 'apk'"
				>
					<span class="ms" aria-hidden="true">install_mobile</span>
					<span>{{ t("settings.tabApk") }}</span>
				</button>
			</div>
		</div>

		<div
			id="panel-settings-device"
			v-show="activeTab === 'device'"
			role="tabpanel"
			aria-labelledby="tab-settings-device"
			class="panel-card"
		>
			<div class="section-header">
				<h2 class="section-heading">{{ t("settings.deviceTitle") }}</h2>
				<p class="section-subtitle">{{ t("settings.deviceHint") }}</p>
			</div>

			<form
				data-device-form
				class="settings-form"
				@submit.prevent="saveDeviceSettings"
			>
				<div class="form-grid-2">
					<div class="form-field">
						<label for="device-adapter" class="form-label">
							{{ t("settings.adapterLabel") }}
						</label>
						<select
							id="device-adapter"
							v-model="deviceForm.adapter"
							class="form-input form-select field-control"
							data-device-adapter
						>
							<option value="browser">{{ t("settings.adapterBrowser") }}</option>
							<option value="web-bluetooth">{{ t("settings.adapterWebBluetooth") }}</option>
							<option value="rawbt">{{ t("settings.adapterRawbt") }}</option>
							<option value="imin">{{ t("settings.adapterImin") }}</option>
							<option value="android-bt">{{ t("settings.adapterAndroidBt") }}</option>
							<option value="android-usb">{{ t("settings.adapterAndroidUsb") }}</option>
						</select>
					</div>
					<div class="form-field">
						<label for="device-paper-width" class="form-label">
							{{ t("settings.paperWidthLabel") }}
						</label>
						<select
							id="device-paper-width"
							v-model="deviceForm.paper_width"
							class="form-input form-select field-control"
							data-device-paper
						>
							<option value="58mm">58mm</option>
							<option value="80mm">80mm</option>
						</select>
					</div>
				</div>

				<div class="checkbox-stack">
					<label for="device-auto-receipt" class="checkbox-control">
						<input
							id="device-auto-receipt"
							v-model="deviceForm.auto_print_receipt"
							type="checkbox"
							data-device-auto-receipt
						/>
						<span>{{ t("settings.autoPrintReceiptLabel") }}</span>
					</label>
					<label for="device-auto-kitchen" class="checkbox-control">
						<input
							id="device-auto-kitchen"
							v-model="deviceForm.auto_print_kitchen_slip"
							type="checkbox"
							data-device-auto-kitchen
						/>
						<span>{{ t("settings.autoPrintKitchenLabel") }}</span>
					</label>
					<label for="device-show-queue" class="checkbox-control">
						<input
							id="device-show-queue"
							v-model="deviceForm.show_queue_on_slip"
							type="checkbox"
							data-device-show-queue
						/>
						<span>{{ t("settings.showQueueOnSlipLabel") }}</span>
					</label>
				</div>

				<div class="form-actions">
					<button
						type="submit"
						class="btn btn-primary action-btn"
						data-save-device
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ t("common.save") }}</span>
					</button>
				</div>
			</form>
		</div>

		<div
			v-if="isGlobalAdmin"
			id="panel-settings-branding"
			v-show="activeTab === 'branding'"
			role="tabpanel"
			aria-labelledby="tab-settings-branding"
			class="panel-card"
		>
			<div class="section-header">
				<h2 class="section-heading">{{ t("settings.brandingTitle") }}</h2>
				<p class="section-subtitle">{{ t("settings.brandingHint") }}</p>
			</div>

			<div v-if="siteLoading" class="loading-box">{{ t("common.loading") }}</div>
			<form
				v-else
				data-branding-form
				class="settings-form"
				@submit.prevent="saveSiteSettings"
			>
				<NoticeBanner
					v-if="siteError"
					type="error"
					:inline="true"
					:message="siteError"
					@close="siteError = ''"
				/>
				<div v-if="!siteLoaded && !siteLoading" class="retry-row">
					<button
						type="button"
						class="btn btn-secondary action-btn"
						data-retry-branding
						@click="loadSiteSettings"
					>
						<span class="ms" aria-hidden="true">refresh</span>
						<span>{{ t("context.retry") }}</span>
					</button>
				</div>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="branding-app-name" class="form-label">
							{{ t("settings.appNameLabel") }} <span class="required">*</span>
						</label>
						<input
							id="branding-app-name"
							v-model="siteForm.app_name"
							type="text"
							class="form-input field-control"
							data-branding-app-name
							:placeholder="t('settings.appNamePlaceholder')"
						/>
					</div>
					<div class="form-field">
						<label for="branding-min-apk" class="form-label">
							{{ t("settings.minApkVersionLabel") }}
						</label>
						<input
							id="branding-min-apk"
							v-model="siteForm.min_supported_apk_version_code"
							type="number"
							min="1"
							step="1"
							class="form-input field-control tabular-nums"
							data-branding-min-apk
						/>
					</div>
				</div>

				<ImageUploadField
					:model-value="siteForm.app_logo"
					method="ropi_pos_2.api.admin.upload_site_logo"
					outlet=""
					purpose=""
					:label="t('settings.appLogoLabel')"
					@update:model-value="handleLogoUpdated"
					@uploading="siteLogoUploading = $event"
				/>

				<div class="form-field">
					<label for="branding-receipt-footer" class="form-label">
						{{ t("settings.defaultReceiptFooterLabel") }}
					</label>
					<textarea
						id="branding-receipt-footer"
						v-model="siteForm.default_receipt_footer"
						rows="3"
						class="form-input form-textarea"
						data-branding-footer
						:placeholder="t('settings.defaultReceiptFooterPlaceholder')"
					/>
				</div>

				<div class="form-actions">
					<button
						type="submit"
						class="btn btn-primary action-btn"
						data-save-branding
						:disabled="siteSaving || siteLogoUploading || siteLoading || !siteLoaded"
					>
						<span class="ms" aria-hidden="true">save</span>
						<span>{{ siteSaving ? t("common.saving") : t("common.save") }}</span>
					</button>
				</div>
			</form>
		</div>

		<div
			v-if="isGlobalAdmin"
			id="panel-settings-apk"
			v-show="activeTab === 'apk'"
			role="tabpanel"
			aria-labelledby="tab-settings-apk"
			class="panel-card apk-placeholder"
		>
			<NoticeBanner
				type="info"
				:inline="true"
				:dismissible="false"
				:message="t('settings.apkPhase6Banner')"
			/>
			<div class="apk-empty">
				<EmptyState
					icon="install_mobile"
					:title="t('settings.apkPhase6Title')"
					:message="t('settings.apkPhase6Body')"
				/>
			</div>
		</div>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import EmptyState from "@/components/ui/EmptyState.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { parseCleanInteger } from "@/utils/masterHelpers"
import { DEVICE_SETTINGS_KEY } from "@/utils/print/printService"

const VALID_ADAPTERS = new Set([
	"browser",
	"web-bluetooth",
	"rawbt",
	"imin",
	"android-bt",
	"android-usb",
])
const VALID_PAPERS = new Set(["58mm", "80mm"])

const auth = useAuthStore()
const isGlobalAdmin = computed(() => Boolean(auth.isGlobalAdmin))

const activeTab = ref("device")
const notice = reactive({ type: "info", message: "" })
const deviceForm = reactive(loadDeviceSettings())

const siteLoading = ref(false)
const siteLoaded = ref(false)
const siteSaving = ref(false)
const siteLogoUploading = ref(false)
const siteError = ref("")
const siteForm = reactive({
	app_name: auth.settings?.app_name || "ROPI POS 2",
	app_logo: auth.settings?.app_logo || "",
	default_receipt_footer: "",
	min_supported_apk_version_code: 1,
})

let isMounted = true
let siteSeq = 0

function defaultDeviceSettings() {
	return {
		adapter: "browser",
		paper_width: "58mm",
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		show_queue_on_slip: true,
	}
}

function loadDeviceSettings() {
	const defaults = defaultDeviceSettings()
	try {
		const raw = window.localStorage?.getItem(DEVICE_SETTINGS_KEY)
		if (!raw) {
			return defaults
		}
		const parsed = JSON.parse(raw)
		if (!parsed || typeof parsed !== "object") {
			return defaults
		}
		return {
			adapter: VALID_ADAPTERS.has(parsed.adapter) ? parsed.adapter : defaults.adapter,
			paper_width: VALID_PAPERS.has(parsed.paper_width) ? parsed.paper_width : defaults.paper_width,
			auto_print_receipt: Boolean(parsed.auto_print_receipt),
			auto_print_kitchen_slip: Boolean(parsed.auto_print_kitchen_slip),
			show_queue_on_slip:
				parsed.show_queue_on_slip === undefined
					? defaults.show_queue_on_slip
					: Boolean(parsed.show_queue_on_slip),
		}
	} catch {
		return defaults
	}
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function saveDeviceSettings() {
	const payload = {
		adapter: VALID_ADAPTERS.has(deviceForm.adapter) ? deviceForm.adapter : "browser",
		paper_width: VALID_PAPERS.has(deviceForm.paper_width) ? deviceForm.paper_width : "58mm",
		auto_print_receipt: Boolean(deviceForm.auto_print_receipt),
		auto_print_kitchen_slip: Boolean(deviceForm.auto_print_kitchen_slip),
		show_queue_on_slip: Boolean(deviceForm.show_queue_on_slip),
	}
	try {
		window.localStorage.setItem(DEVICE_SETTINGS_KEY, JSON.stringify(payload))
		setNotice("success", t("settings.deviceSaved"))
	} catch {
		setNotice("error", t("settings.deviceSaveFailed"))
	}
}

async function loadSiteSettings() {
	if (!isGlobalAdmin.value) {
		return
	}
	const seq = ++siteSeq
	siteLoading.value = true
	siteError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.admin.get_site_settings")
		if (!isMounted || seq !== siteSeq) {
			return
		}
		siteForm.app_name = res?.app_name || "ROPI POS 2"
		siteForm.app_logo = res?.app_logo || ""
		siteForm.default_receipt_footer = res?.default_receipt_footer || ""
		siteForm.min_supported_apk_version_code = Number(
			res?.min_supported_apk_version_code ?? 1,
		)
		siteLoaded.value = true
	} catch (error) {
		if (!isMounted || seq !== siteSeq) {
			return
		}
		siteLoaded.value = false
		siteError.value = error?.message || t("settings.brandingLoadFailed")
	} finally {
		if (isMounted && seq === siteSeq) {
			siteLoading.value = false
		}
	}
}

async function handleLogoUpdated(nextUrl) {
	siteForm.app_logo = nextUrl || ""
	if (!nextUrl) {
		return
	}
	try {
		await auth.loadBranding()
	} catch {
		// Upload already persisted server-side; keep the new URL if branding refresh fails.
	}
}

async function saveSiteSettings() {
	if (!isGlobalAdmin.value || !siteLoaded.value || siteSaving.value || siteLogoUploading.value) {
		return
	}
	siteError.value = ""
	const appName = String(siteForm.app_name || "").trim()
	if (!appName) {
		siteError.value = t("settings.appNameRequired")
		return
	}
	const minApkVersion = parseCleanInteger(siteForm.min_supported_apk_version_code, {
		defaultValue: 1,
		min: 1,
	})
	if (minApkVersion === null) {
		siteError.value = t("settings.minApkVersionInvalid")
		return
	}

	const seq = ++siteSeq
	const isCurrent = () => isMounted && seq === siteSeq

	siteSaving.value = true
	try {
		await callMethod("ropi_pos_2.api.admin.update_site_settings", {
			data: {
				app_name: appName,
				app_logo: siteForm.app_logo || "",
				default_receipt_footer: String(siteForm.default_receipt_footer || "").trim(),
				min_supported_apk_version_code: minApkVersion,
			},
		})
		if (!isCurrent()) {
			return
		}
		await auth.loadBranding()
		if (!isCurrent()) {
			return
		}
		setNotice("success", t("settings.brandingSaved"))
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		siteError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrent()) {
			siteSaving.value = false
		}
	}
}

watch(
	isGlobalAdmin,
	(allowed) => {
		if (allowed) {
			loadSiteSettings()
		} else {
			siteSeq += 1
			siteLoaded.value = false
			activeTab.value = "device"
		}
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	isMounted = false
	siteSeq += 1
})
</script>

<style scoped>
.master-page {
	width: 100%;
	max-width: 960px;
	margin: 0 auto;
}
.page-notice {
	margin-bottom: 14px;
}
.page-toolbar {
	display: flex;
	align-items: center;
	margin-bottom: 14px;
}
.page-tabs {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 4px;
	border-radius: 12px;
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	flex-wrap: wrap;
}
.tab-btn {
	min-height: 40px;
	padding: 0 14px;
	border: 0;
	border-radius: 9px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	font: inherit;
	font-size: 13.5px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
}
.tab-btn.active {
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 1px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.section-header {
	margin-bottom: 18px;
}
.section-heading {
	margin: 0 0 4px;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-subtitle {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
.settings-form {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.checkbox-stack {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	min-height: 40px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.field-control,
.action-btn {
	min-height: 40px;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.retry-row {
	display: flex;
	justify-content: flex-start;
}
.form-actions {
	display: flex;
	justify-content: flex-end;
	padding-top: 8px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.apk-placeholder {
	display: flex;
	flex-direction: column;
	gap: 20px;
}
.apk-empty {
	padding: 20px 0;
}
@media (max-width: 767px) {
	.tab-btn,
	.field-control,
	.action-btn,
	.checkbox-control {
		min-height: 44px;
	}
	.form-grid-2 {
		grid-template-columns: minmax(0, 1fr);
	}
	.form-actions .action-btn {
		width: 100%;
		justify-content: center;
	}
}
</style>
