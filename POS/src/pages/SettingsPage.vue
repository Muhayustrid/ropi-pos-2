<template>
	<section class="master-page">
		<PageHeader :title="pageTitle" />

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="props.mode !== 'device'" class="page-toolbar">
			<div
				class="page-tabs"
				role="tablist"
				:aria-label="t('settings.tabsLabel')"
			>
				<button
					v-if="showDeviceTab"
					id="tab-settings-device"
					ref="tabDeviceRef"
					type="button"
					role="tab"
					data-tab="device"
					class="tab-btn"
					:class="{ active: activeTab === 'device' }"
					:aria-selected="String(activeTab === 'device')"
					:tabindex="activeTab === 'device' ? 0 : -1"
					aria-controls="panel-settings-device"
					@click="activeTab = 'device'"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">print</span>
					<span>{{ t("settings.tabDevice") }}</span>
				</button>
				<button
					v-if="showAdminTabs"
					id="tab-settings-branding"
					ref="tabBrandingRef"
					type="button"
					role="tab"
					data-tab="branding"
					class="tab-btn"
					:class="{ active: activeTab === 'branding' }"
					:aria-selected="String(activeTab === 'branding')"
					:tabindex="activeTab === 'branding' ? 0 : -1"
					aria-controls="panel-settings-branding"
					@click="activeTab = 'branding'"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">settings</span>
					<span>{{ t("settings.tabBranding") }}</span>
				</button>
				<button
					v-if="showAdminTabs"
					id="tab-settings-apk"
					ref="tabApkRef"
					type="button"
					role="tab"
					data-tab="apk"
					class="tab-btn"
					:class="{ active: activeTab === 'apk' }"
					:aria-selected="String(activeTab === 'apk')"
					:tabindex="activeTab === 'apk' ? 0 : -1"
					aria-controls="panel-settings-apk"
					@click="activeTab = 'apk'"
					@keydown="onTabKeydown"
				>
					<span class="ms" aria-hidden="true">install_mobile</span>
					<span>{{ t("settings.tabApk") }}</span>
				</button>
			</div>
		</div>

		<div
			v-if="showDeviceTab"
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

				<div v-if="deviceForm.adapter === 'android-bt'" class="adapter-extra" data-device-bt-section>
					<div class="form-grid-2">
						<div class="form-field">
							<label for="device-bt-address" class="form-label">
								{{ t("settings.deviceBtAddressLabel") }}
							</label>
							<input
								id="device-bt-address"
								v-model="deviceForm.bt_address"
								type="text"
								class="form-input field-control"
								data-device-bt-address
								:placeholder="t('settings.deviceBtAddressPlaceholder')"
							/>
						</div>
						<div class="form-field">
							<label for="device-bt-name" class="form-label">
								{{ t("settings.deviceBtNameLabel") }}
							</label>
							<input
								id="device-bt-name"
								v-model="deviceForm.bt_name"
								type="text"
								class="form-input field-control"
								data-device-bt-name
								:placeholder="t('settings.deviceBtNamePlaceholder')"
							/>
						</div>
					</div>
					<div v-if="canScanBt" class="scan-row">
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-scan-bt-printers
							:disabled="btScanning"
							@click="scanBluetoothPrinters"
						>
							<span class="ms" aria-hidden="true">search</span>
							<span>
								{{
									btScanning
										? t("settings.deviceBtScanning")
										: t("settings.deviceBtScan")
								}}
							</span>
						</button>
					</div>
					<div v-if="btDevices.length" class="device-picker" data-bt-device-list>
						<span class="form-label">
							{{ t("settings.deviceBtSelectLabel") }}
						</span>
						<div class="device-chip-list">
							<button
								v-for="device in btDevices"
								:key="device.address"
								type="button"
								class="btn btn-secondary device-chip"
								:data-select-bt="device.address"
								@click="selectBluetoothDevice(device)"
							>
								<span>{{ device.name || device.address }}</span>
								<code class="chip-meta">{{ device.address }}</code>
							</button>
						</div>
					</div>
				</div>

				<div v-if="deviceForm.adapter === 'android-usb'" class="adapter-extra" data-device-usb-section>
					<div v-if="canScanUsb || canRequestUsbPermission" class="scan-row">
						<button
							v-if="canScanUsb"
							type="button"
							class="btn btn-secondary action-btn"
							data-scan-usb-printers
							:disabled="usbScanning"
							@click="scanUsbPrinters"
						>
							<span class="ms" aria-hidden="true">search</span>
							<span>
								{{
									usbScanning
										? t("settings.deviceUsbScanning")
										: t("settings.deviceUsbScan")
								}}
							</span>
						</button>
						<button
							v-if="canRequestUsbPermission"
							type="button"
							class="btn btn-secondary action-btn"
							data-request-usb-permission
							:disabled="usbPermissionBusy"
							@click="requestUsbAccess"
						>
							<span class="ms" aria-hidden="true">key</span>
							<span>{{ t("settings.deviceUsbRequestPermission") }}</span>
						</button>
					</div>
					<div v-if="usbDevices.length" class="device-picker" data-usb-device-list>
						<span class="form-label">
							{{ t("settings.deviceUsbSelectLabel") }}
						</span>
						<div class="device-chip-list">
							<button
								v-for="device in usbDevices"
								:key="`${device.deviceId}-${device.vendorId}-${device.productId}`"
								type="button"
								class="btn btn-secondary device-chip"
								:data-select-usb="device.deviceId"
								@click="selectUsbDevice(device)"
							>
								<span>{{ device.name || device.manufacturer || `USB ${device.deviceId}` }}</span>
								<code class="chip-meta">{{ device.vendorId }}:{{ device.productId }}</code>
							</button>
						</div>
					</div>
					<details class="form-details" data-device-usb-manual>
						<summary class="form-details-summary">
							<span class="details-summary-main">
								<span class="ms details-chevron" aria-hidden="true">expand_more</span>
								<span class="details-summary-title">{{ t("settings.deviceUsbManualTitle") }}</span>
							</span>
							<span v-if="deviceForm.usb_name" class="details-summary-pill">{{ deviceForm.usb_name }}</span>
						</summary>
						<div class="form-details-body">
							<div class="form-field">
								<label for="device-usb-name" class="form-label">
									{{ t("settings.deviceUsbNameLabel") }}
								</label>
								<input
									id="device-usb-name"
									v-model="deviceForm.usb_name"
									type="text"
									class="form-input field-control"
									data-device-usb-name
									:placeholder="t('settings.deviceUsbNamePlaceholder')"
								/>
							</div>
							<div class="form-grid-3">
								<div class="form-field">
									<label for="device-usb-vendor" class="form-label">
										{{ t("settings.deviceUsbVendorLabel") }}
									</label>
									<input
										id="device-usb-vendor"
										v-model="deviceForm.usb_vendor_id"
										type="number"
										min="0"
										step="1"
										class="form-input field-control tabular-nums"
										data-device-usb-vendor-id
									/>
								</div>
								<div class="form-field">
									<label for="device-usb-product" class="form-label">
										{{ t("settings.deviceUsbProductLabel") }}
									</label>
									<input
										id="device-usb-product"
										v-model="deviceForm.usb_product_id"
										type="number"
										min="0"
										step="1"
										class="form-input field-control tabular-nums"
										data-device-usb-product-id
									/>
								</div>
								<div class="form-field">
									<label for="device-usb-device" class="form-label">
										{{ t("settings.deviceUsbDeviceLabel") }}
									</label>
									<input
										id="device-usb-device"
										v-model="deviceForm.usb_device_id"
										type="number"
										min="0"
										step="1"
										class="form-input field-control tabular-nums"
										data-device-usb-device-id
									/>
								</div>
							</div>
						</div>
					</details>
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

			<NativeUpdateCard
				v-if="isNative"
				@notice="({ type, message }) => setNotice(type, message)"
			/>
		</div>

		<div
			v-if="showAdminTabs"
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

				<div class="sku-prefix-section" data-sku-prefix-section>
					<div class="sku-prefix-head">
						<div class="sku-prefix-copy">
							<h3 class="sku-prefix-title">{{ t("settings.skuPrefixTitle") }}</h3>
							<p class="sku-prefix-hint">{{ t("settings.skuPrefixHint") }}</p>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-add-sku-prefix
							@click="addSkuPrefixRow"
						>
							<span class="ms" aria-hidden="true">add</span>
							<span>{{ t("settings.skuPrefixAdd") }}</span>
						</button>
					</div>

					<p v-if="!siteForm.sku_prefixes.length" class="sku-prefix-empty">
						{{ t("settings.skuPrefixEmpty") }}
					</p>

					<div v-else class="sku-prefix-list">
						<div
							v-for="(row, idx) in siteForm.sku_prefixes"
							:key="row._key"
							class="sku-prefix-card"
							:data-sku-prefix-row="idx"
						>
							<div class="sku-prefix-grid">
								<div class="form-field">
									<label :for="`sku-code-${row._key}`" class="form-label">
										{{ t("settings.skuPrefixCode") }} <span class="required">*</span>
									</label>
									<input
										:id="`sku-code-${row._key}`"
										v-model="row.prefix"
										type="text"
										maxlength="16"
										autocapitalize="characters"
										autocorrect="off"
										class="form-input field-control sku-code-input"
										:data-sku-prefix-code="idx"
										placeholder="ROT"
										@input="row.prefix = String(row.prefix || '').toUpperCase().replace(/[^A-Z0-9]/g, '')"
									/>
								</div>
								<div class="form-field">
									<label :for="`sku-label-${row._key}`" class="form-label">
										{{ t("settings.skuPrefixLabel") }}
									</label>
									<input
										:id="`sku-label-${row._key}`"
										v-model="row.label"
										type="text"
										maxlength="80"
										class="form-input field-control"
										:data-sku-prefix-label="idx"
										placeholder="Roti"
									/>
								</div>
							</div>

							<div class="sku-prefix-foot">
								<span class="sku-preview-pill tabular-nums">
									{{ t("settings.skuPrefixPreview", { sample: formatSkuPreview(row) }) }}
								</span>
								<div class="sku-prefix-foot-actions">
									<label class="checkbox-control sku-default-check">
										<input
											type="checkbox"
											:checked="Boolean(row.is_default)"
											:data-sku-prefix-default="idx"
											@change="toggleSkuDefault(idx, $event.target.checked)"
										/>
										<span>{{ t("settings.skuPrefixDefault") }}</span>
									</label>
									<button
										type="button"
										class="btn btn-outline sku-remove-btn"
										:data-remove-sku-prefix="idx"
										:aria-label="t('settings.skuPrefixDelete', { prefix: row.prefix || idx + 1 })"
										@click="removeSkuPrefixRow(idx)"
									>
										<span class="ms" aria-hidden="true">delete</span>
									</button>
								</div>
							</div>
						</div>
					</div>
				</div>

				<div class="sku-config-section" data-shift-slots-section>
					<ShiftSlotsEditor
						v-model="siteForm.shift_slots"
						:title="t('settings.shiftSlotsTitle')"
						:hint="t('settings.shiftSlotsHint')"
						:empty-message="t('settings.shiftSlotsEmpty')"
						:disabled="siteSaving || siteLoading || !siteLoaded"
					/>
				</div>

				<details class="form-details" data-settings-tech-details>
					<summary class="form-details-summary">
						<span class="details-summary-main">
							<span class="ms details-chevron" aria-hidden="true">expand_more</span>
							<span class="details-summary-title">{{ t("settings.androidTechTitle") }}</span>
						</span>
						<span class="details-summary-pill tabular-nums">
							{{ t("settings.androidTechSummary", { code: siteForm.min_supported_apk_version_code || 1 }) }}
						</span>
					</summary>
					<div class="form-details-body">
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
							<span class="field-hint">{{ t("settings.minApkVersionHint") }}</span>
						</div>
					</div>
				</details>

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
			v-if="showAdminTabs"
			id="panel-settings-apk"
			v-show="activeTab === 'apk'"
			role="tabpanel"
			aria-labelledby="tab-settings-apk"
			class="panel-card"
		>
			<ApkReleasesTab
				:active="activeTab === 'apk'"
				@notice="({ type, message }) => setNotice(type, message)"
			/>
		</div>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { callMethod } from "@/api/client"
import ApkReleasesTab from "@/components/settings/ApkReleasesTab.vue"
import NativeUpdateCard from "@/components/settings/NativeUpdateCard.vue"
import ShiftSlotsEditor from "@/components/shifts/ShiftSlotsEditor.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { parseCleanInteger } from "@/utils/masterHelpers"
import { getCapacitorPlugin, isNativeAndroid } from "@/utils/native/nativeApp"
import { DEVICE_SETTINGS_KEY } from "@/utils/print/printService"
import { makeShiftSlotRow, validateAndNormalizeShiftSlots } from "@/utils/shiftSlots"

const VALID_ADAPTERS = new Set([
	"browser",
	"web-bluetooth",
	"rawbt",
	"imin",
	"android-bt",
	"android-usb",
])
const VALID_PAPERS = new Set(["58mm", "80mm"])
const MAC_ADDRESS_RE = /^([0-9a-f]{2}:){5}[0-9a-f]{2}$/i

const props = defineProps({
	mode: { type: String, default: "all" },
})

const auth = useAuthStore()
const isGlobalAdmin = computed(() => Boolean(auth.isGlobalAdmin))
const showDeviceTab = computed(() => props.mode !== "admin")
const showAdminTabs = computed(() => props.mode !== "device" && isGlobalAdmin.value)
const pageTitle = computed(() =>
	props.mode === "device" ? "settings.printerTitle" : "settings.title",
)
const visibleTabs = computed(() => {
	const tabs = []
	if (showDeviceTab.value) tabs.push("device")
	if (showAdminTabs.value) tabs.push("branding", "apk")
	return tabs
})
const isNative = ref(isNativeAndroid())
const printerPlugin = computed(() => getCapacitorPlugin("Printer"))
const canScanBt = computed(() => typeof printerPlugin.value?.listDevices === "function")
const canScanUsb = computed(() => typeof printerPlugin.value?.listUsbDevices === "function")
const canRequestUsbPermission = computed(
	() => typeof printerPlugin.value?.requestUsbPermission === "function",
)

const activeTab = ref(props.mode === "admin" ? "branding" : "device")
const tabDeviceRef = ref(null)
const tabBrandingRef = ref(null)
const tabApkRef = ref(null)
const notice = reactive({ type: "info", message: "" })
const deviceForm = reactive(loadDeviceSettings())

const btScanning = ref(false)
const btDevices = ref([])
const usbScanning = ref(false)
const usbPermissionBusy = ref(false)
const usbDevices = ref([])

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
	sku_prefixes: [],
	shift_slots: [],
})

const SKU_PREFIX_RE = /^[A-Z0-9]{1,16}$/
let skuRowKey = 1
let isMounted = true
let siteSeq = 0

function makeSkuRow(item = {}) {
	return {
		_key: skuRowKey++,
		prefix: String(item.prefix || "").trim().toUpperCase(),
		label: String(item.label || "").trim(),
		separator: item.separator === undefined || item.separator === null ? "-" : String(item.separator),
		digits: Number(item.digits || 4),
		is_default: Boolean(Number(item.is_default || 0)),
	}
}

function formatSkuPreview(row) {
	const code = String(row.prefix || "SKU").trim().toUpperCase() || "SKU"
	const sep = row.separator === undefined || row.separator === null ? "-" : String(row.separator)
	const digits = Math.min(8, Math.max(2, Number(row.digits) || 4))
	return `${code}${sep}${"1".padStart(digits, "0")}`
}

function addSkuPrefixRow() {
	const isFirst = siteForm.sku_prefixes.length === 0
	siteForm.sku_prefixes.push(makeSkuRow({ prefix: "", label: "", separator: "-", digits: 4, is_default: isFirst }))
}

function removeSkuPrefixRow(idx) {
	siteForm.sku_prefixes.splice(idx, 1)
}

function toggleSkuDefault(targetIdx, checked) {
	siteForm.sku_prefixes.forEach((row, idx) => {
		row.is_default = checked && idx === targetIdx
	})
}

function defaultDeviceSettings() {
	return {
		adapter: "browser",
		paper_width: "58mm",
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		show_queue_on_slip: true,
		bt_address: "",
		bt_name: "",
		usb_vendor_id: "",
		usb_product_id: "",
		usb_device_id: "",
		usb_name: "",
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
			bt_address: typeof parsed.bt_address === "string" ? parsed.bt_address.trim() : "",
			bt_name: typeof parsed.bt_name === "string" ? parsed.bt_name.trim() : "",
			usb_vendor_id: parsed.usb_vendor_id ?? "",
			usb_product_id: parsed.usb_product_id ?? "",
			usb_device_id: parsed.usb_device_id ?? "",
			usb_name: typeof parsed.usb_name === "string" ? parsed.usb_name.trim() : "",
		}
	} catch {
		return defaults
	}
}

function onTabKeydown(event) {
	const tabs = visibleTabs.value
	const idx = tabs.indexOf(activeTab.value)
	if (idx === -1 || tabs.length <= 1) {
		return
	}
	let nextIdx = -1
	if (event.key === "ArrowRight") {
		nextIdx = (idx + 1) % tabs.length
	} else if (event.key === "ArrowLeft") {
		nextIdx = (idx - 1 + tabs.length) % tabs.length
	} else if (event.key === "Home") {
		nextIdx = 0
	} else if (event.key === "End") {
		nextIdx = tabs.length - 1
	} else {
		return
	}
	event.preventDefault()
	const nextTab = tabs[nextIdx]
	activeTab.value = nextTab
	const refMap = {
		device: tabDeviceRef,
		branding: tabBrandingRef,
		apk: tabApkRef,
	}
	refMap[nextTab]?.value?.focus?.()
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function parseOptionalUsbField(raw) {
	const normalized = typeof raw === "string" ? raw.trim() : raw
	if (normalized === "" || normalized === null || normalized === undefined) {
		return { ok: true, value: null }
	}
	const parsed = parseCleanInteger(normalized, { defaultValue: null, min: 0 })
	return parsed === null ? { ok: false, value: null } : { ok: true, value: parsed }
}

function saveDeviceSettings() {
	const adapter = VALID_ADAPTERS.has(deviceForm.adapter) ? deviceForm.adapter : "browser"
	const payload = {
		adapter,
		paper_width: VALID_PAPERS.has(deviceForm.paper_width) ? deviceForm.paper_width : "58mm",
		auto_print_receipt: Boolean(deviceForm.auto_print_receipt),
		auto_print_kitchen_slip: Boolean(deviceForm.auto_print_kitchen_slip),
		show_queue_on_slip: Boolean(deviceForm.show_queue_on_slip),
	}
	if (adapter === "android-bt") {
		const btAddress = String(deviceForm.bt_address || "").trim()
		if (btAddress && !MAC_ADDRESS_RE.test(btAddress)) {
			setNotice("error", t("settings.deviceBtAddressInvalid"))
			return
		}
		if (btAddress) payload.bt_address = btAddress
		const btName = String(deviceForm.bt_name || "").trim()
		if (btName) payload.bt_name = btName
	}
	if (adapter === "android-usb") {
		const vendor = parseOptionalUsbField(deviceForm.usb_vendor_id)
		const product = parseOptionalUsbField(deviceForm.usb_product_id)
		const deviceId = parseOptionalUsbField(deviceForm.usb_device_id)
		if (!vendor.ok || !product.ok || !deviceId.ok) {
			setNotice("error", t("settings.deviceUsbIdInvalid"))
			return
		}
		if (vendor.value !== null) payload.usb_vendor_id = vendor.value
		if (product.value !== null) payload.usb_product_id = product.value
		if (deviceId.value !== null) payload.usb_device_id = deviceId.value
		const usbName = String(deviceForm.usb_name || "").trim()
		if (usbName) payload.usb_name = usbName
	}
	try {
		window.localStorage.setItem(DEVICE_SETTINGS_KEY, JSON.stringify(payload))
		setNotice("success", t("settings.deviceSaved"))
	} catch {
		setNotice("error", t("settings.deviceSaveFailed"))
	}
}

async function scanBluetoothPrinters() {
	const plugin = printerPlugin.value
	if (!plugin || typeof plugin.listDevices !== "function" || btScanning.value) {
		return
	}
	btScanning.value = true
	try {
		if (typeof plugin.hasPermission === "function") {
			let perm = await plugin.hasPermission()
			if (!isMounted) {
				return
			}
			if (!perm?.granted && typeof plugin.requestPermission === "function") {
				perm = await plugin.requestPermission()
				if (!isMounted) {
					return
				}
			}
			if (perm?.ok === false || perm?.granted === false) {
				setNotice("error", perm?.error?.message || t("settings.deviceBtScanFailed"))
				return
			}
		}
		const res = await plugin.listDevices()
		if (!isMounted) {
			return
		}
		if (res?.ok === false) {
			setNotice("error", res?.error?.message || t("settings.deviceBtScanFailed"))
			return
		}
		btDevices.value = Array.isArray(res?.devices) ? res.devices : []
		if (!btDevices.value.length) {
			setNotice("info", t("settings.deviceBtEmpty"))
		}
	} catch (error) {
		if (isMounted) {
			setNotice("error", error?.message || t("settings.deviceBtScanFailed"))
		}
	} finally {
		if (isMounted) {
			btScanning.value = false
		}
	}
}

function selectBluetoothDevice(device) {
	deviceForm.bt_address = String(device?.address || "").trim()
	deviceForm.bt_name = String(device?.name || "").trim()
}

async function scanUsbPrinters() {
	const plugin = printerPlugin.value
	if (!plugin || typeof plugin.listUsbDevices !== "function" || usbScanning.value) {
		return
	}
	usbScanning.value = true
	try {
		const res = await plugin.listUsbDevices()
		if (!isMounted) {
			return
		}
		if (res?.ok === false) {
			setNotice("error", res?.error?.message || t("settings.deviceUsbScanFailed"))
			return
		}
		usbDevices.value = Array.isArray(res?.devices) ? res.devices : []
		if (!usbDevices.value.length) {
			setNotice("info", t("settings.deviceUsbEmpty"))
		}
	} catch (error) {
		if (isMounted) {
			setNotice("error", error?.message || t("settings.deviceUsbScanFailed"))
		}
	} finally {
		if (isMounted) {
			usbScanning.value = false
		}
	}
}

function selectUsbDevice(device) {
	deviceForm.usb_device_id = device?.deviceId ?? ""
	deviceForm.usb_vendor_id = device?.vendorId ?? ""
	deviceForm.usb_product_id = device?.productId ?? ""
	deviceForm.usb_name = String(device?.name || device?.manufacturer || "").trim()
}

async function requestUsbAccess() {
	const plugin = printerPlugin.value
	if (!plugin || typeof plugin.requestUsbPermission !== "function" || usbPermissionBusy.value) {
		return
	}
	const deviceId = parseOptionalUsbField(deviceForm.usb_device_id)
	const vendorId = parseOptionalUsbField(deviceForm.usb_vendor_id)
	const productId = parseOptionalUsbField(deviceForm.usb_product_id)
	if (
		!deviceId.ok ||
		!vendorId.ok ||
		!productId.ok ||
		(deviceId.value === null && (vendorId.value === null || productId.value === null))
	) {
		setNotice("error", t("settings.deviceUsbPermissionRequired"))
		return
	}
	const args = {}
	if (deviceId.value !== null) args.deviceId = deviceId.value
	if (vendorId.value !== null) args.vendorId = vendorId.value
	if (productId.value !== null) args.productId = productId.value

	usbPermissionBusy.value = true
	try {
		const res = await plugin.requestUsbPermission(args)
		if (!isMounted) {
			return
		}
		if (res?.ok === false) {
			setNotice("error", res?.error?.message || t("settings.deviceUsbPermissionFailed"))
			return
		}
		setNotice("success", t("settings.deviceUsbPermissionGranted"))
	} catch (error) {
		if (isMounted) {
			setNotice("error", error?.message || t("settings.deviceUsbPermissionFailed"))
		}
	} finally {
		if (isMounted) {
			usbPermissionBusy.value = false
		}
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
		siteForm.sku_prefixes = Array.isArray(res?.sku_prefixes)
			? res.sku_prefixes.map((row) => makeSkuRow(row))
			: []
		siteForm.shift_slots = Array.isArray(res?.shift_slots)
			? res.shift_slots.map((row, idx) => makeShiftSlotRow(row, idx))
			: []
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

	const seenPrefixes = new Set()
	const normalizedPrefixes = []
	for (const row of siteForm.sku_prefixes) {
		const code = String(row.prefix || "").trim().toUpperCase()
		if (!SKU_PREFIX_RE.test(code) || seenPrefixes.has(code)) {
			siteError.value = t("settings.skuPrefixInvalid")
			return
		}
		seenPrefixes.add(code)
		const digits = parseCleanInteger(row.digits, { defaultValue: 4, min: 2, max: 8 })
		if (digits === null) {
			siteError.value = t("settings.skuPrefixInvalid")
			return
		}
		normalizedPrefixes.push({
			prefix: code,
			label: String(row.label || "").trim(),
			separator: row.separator === undefined || row.separator === null ? "-" : String(row.separator),
			digits,
			is_default: row.is_default ? 1 : 0,
		})
	}

	const slotsValidation = validateAndNormalizeShiftSlots(siteForm.shift_slots, {
		nameRequired: t("shifts.slotNameRequired"),
		duplicate: t("shifts.slotDuplicate"),
		timePair: t("shifts.slotTimePair"),
		timeInvalid: t("shifts.slotTimeInvalid"),
	})
	if (!slotsValidation.ok) {
		siteError.value = slotsValidation.error
		return
	}

	const seq = ++siteSeq
	const isCurrent = () => isMounted && seq === siteSeq

	siteSaving.value = true
	try {
		const saved = await callMethod("ropi_pos_2.api.admin.update_site_settings", {
			data: {
				app_name: appName,
				app_logo: siteForm.app_logo || "",
				default_receipt_footer: String(siteForm.default_receipt_footer || "").trim(),
				min_supported_apk_version_code: minApkVersion,
				sku_prefixes: normalizedPrefixes,
				shift_slots: slotsValidation.rows,
			},
		})
		if (!isCurrent()) {
			return
		}
		if (Array.isArray(saved?.sku_prefixes)) {
			siteForm.sku_prefixes = saved.sku_prefixes.map((row) => makeSkuRow(row))
		}
		if (Array.isArray(saved?.shift_slots)) {
			siteForm.shift_slots = saved.shift_slots.map((row, idx) => makeShiftSlotRow(row, idx))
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
	[() => props.mode, isGlobalAdmin],
	([mode, allowed]) => {
		if (!visibleTabs.value.includes(activeTab.value)) {
			activeTab.value = visibleTabs.value[0] || "device"
		}
		if (allowed && mode !== "device") {
			loadSiteSettings()
		} else {
			siteSeq += 1
			siteLoaded.value = false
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
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.page-notice {
	margin: 0;
}
.page-toolbar {
	display: flex;
	align-items: center;
}
.page-tabs {
	display: flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	border-radius: 10px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	overflow-x: auto;
	-webkit-overflow-scrolling: touch;
	scrollbar-width: none;
	max-width: 100%;
}
.page-tabs::-webkit-scrollbar {
	display: none;
}
.tab-btn {
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	cursor: pointer;
	white-space: nowrap;
	flex-shrink: 0;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.tab-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: #475569;
	font-size: 14px;
}
.section-header {
	margin-bottom: 16px;
}
.section-heading {
	margin: 0 0 4px;
	font-size: 15.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-subtitle {
	margin: 0;
	font-size: 13px;
	color: #475569;
}
.settings-form {
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 12px;
}
.form-grid-3 {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 12px;
}
.adapter-extra {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding: 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
}
.scan-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.device-picker {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.device-chip-list {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.device-chip {
	min-height: 40px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.chip-meta {
	font-size: 11.5px;
	color: #475569;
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
	user-select: none;
	-webkit-user-select: none;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.field-control,
.action-btn {
	min-height: 42px;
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
.sku-prefix-section {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding-top: 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.sku-prefix-head {
	display: flex;
	align-items: flex-start;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.sku-prefix-copy {
	flex: 1 1 220px;
	min-width: 0;
}
.sku-prefix-title {
	margin: 0 0 3px;
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.sku-prefix-hint {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.4;
}
.sku-prefix-empty {
	margin: 0;
	padding: 12px 14px;
	border-radius: 10px;
	background: #f8fafc;
	border: 1px dashed #cbd5e1;
	font-size: 13px;
	color: #475569;
}
.sku-prefix-list {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.sku-prefix-card {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
}
.sku-prefix-grid {
	display: grid;
	grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr);
	gap: 10px;
}
.form-details {
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	background: #ffffff;
	overflow: hidden;
}
.form-details-summary {
	list-style: none;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding: 12px 14px;
	min-height: 46px;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	background: #f8fafc;
}
.form-details-summary::-webkit-details-marker {
	display: none;
}
.details-summary-main {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-width: 0;
}
.details-chevron {
	font-size: 20px;
	color: #475569;
	flex-shrink: 0;
	transform: rotate(-90deg);
}
.form-details[open] > .form-details-summary .details-chevron {
	transform: rotate(0deg);
}
@media (prefers-reduced-motion: no-preference) {
	.details-chevron {
		transition: transform 160ms ease;
	}
}
.details-summary-title {
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.details-summary-pill {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	padding: 2px 9px;
	border-radius: 999px;
	white-space: nowrap;
	flex-shrink: 0;
}
.form-details-body {
	padding: 14px;
	border-top: 1px solid #e2e8f0;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.sku-code-input {
	font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
	font-weight: 600;
	text-transform: uppercase;
}
.sku-prefix-foot {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	flex-wrap: wrap;
}
.sku-preview-pill {
	display: inline-flex;
	align-items: center;
	padding: 3px 10px;
	border-radius: 999px;
	background: #eaf2fb;
	color: #0070cc;
	font-size: 12px;
	font-weight: 600;
}
.sku-prefix-foot-actions {
	display: inline-flex;
	align-items: center;
	gap: 8px;
}
.sku-default-check {
	min-height: 36px;
	font-size: 12.5px;
}
.sku-remove-btn {
	min-width: 38px;
	min-height: 38px;
	padding: 0 8px;
	color: #b91c1c;
	border-color: #fecaca;
	display: inline-flex;
	align-items: center;
	justify-content: center;
}
.form-actions {
	display: flex;
	justify-content: flex-end;
	padding-top: 8px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
@media (max-width: 767px) {
	.page-tabs {
		width: 100%;
	}
	.tab-btn {
		flex: 1 0 auto;
		min-height: 40px;
	}
	.field-control,
	.action-btn,
	.checkbox-control,
	.device-chip {
		min-height: 44px;
	}
	.form-grid-2,
	.form-grid-3,
	.sku-prefix-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.sku-remove-btn {
		min-width: 44px;
		min-height: 44px;
	}
	.form-actions .action-btn {
		width: 100%;
		justify-content: center;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
