<template>
	<div class="printer-section">
		<div class="printer-head">
			<h2 class="section-heading">{{ t("settings.deviceTitle") }}</h2>
			<p class="section-subtitle">{{ t("settings.deviceHint") }}</p>
		</div>

		<form
			data-device-form
			class="printer-form"
			@submit.prevent
		>
			<!-- Role 1: Receipt Printer -->
			<section class="settings-group" data-printer-role="receipt">
				<div class="group-head">
					<div class="group-copy">
						<h3 class="group-title">{{ t("settings.printerReceiptTitle") }}</h3>
						<p class="group-hint">{{ t("settings.printerReceiptHint") }}</p>
					</div>
					<span
						class="status-text"
						:class="receiptReady ? 'is-ready' : 'is-unset'"
						data-printer-status="receipt"
					>
						<span v-if="receiptReady" class="ms status-check" aria-hidden="true">check</span>
						<span>{{ receiptReady ? t("settings.printerStatusReady") : t("settings.printerStatusUnset") }}</span>
					</span>
				</div>

				<div
					class="transport-group"
					role="group"
					:aria-label="t('settings.transportLabel')"
				>
					<button
						v-for="opt in transportOptions"
						:key="opt.value"
						type="button"
						class="transport-btn"
						:class="{ active: deviceForm.adapter === opt.value }"
						:aria-pressed="deviceForm.adapter === opt.value"
						:data-printer-transport="`receipt-${opt.value}`"
						@click="setRoleAdapter('receipt', opt.value)"
					>
						<span class="ms" aria-hidden="true">{{ opt.icon }}</span>
						<span>{{ t(opt.labelKey) }}</span>
					</button>
				</div>

				<!-- Receipt Bluetooth Picker -->
				<div v-if="deviceForm.adapter === 'android-bt'" class="device-block" data-device-bt-section>
					<div
						v-if="hasSelectedPrinter('receipt')"
						class="selected-printer"
						data-selected-printer="receipt"
					>
						<span class="ms selected-icon" aria-hidden="true">bluetooth</span>
						<span class="selected-name">{{ selectedPrinterName("receipt") }}</span>
						<button
							type="button"
							class="clear-btn"
							data-clear-printer="receipt"
							:aria-label="t('settings.printerSelectedClear')"
							@click="clearSelectedPrinter('receipt')"
						>
							<span class="ms" aria-hidden="true">close</span>
						</button>
					</div>
					<p v-else class="quiet-note">
						{{ btSearched.receipt ? t("settings.deviceBtPairedHint") : t("settings.printerEmptyNote") }}
					</p>

					<div v-if="canScanBt" class="inline-actions">
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-scan-bt-printers
							:disabled="btScanning.receipt"
							@click="scanBluetoothPrinters('receipt')"
						>
							<span class="ms" aria-hidden="true">refresh</span>
							<span>{{ btScanning.receipt ? t("settings.deviceBtScanning") : t("settings.deviceBtScan") }}</span>
						</button>
					</div>

					<div v-if="btDevices.receipt.length" class="device-list" data-bt-device-list>
						<span class="field-caption">{{ t("settings.deviceBtSelectLabel") }}</span>
						<div class="device-options">
							<button
								v-for="device in btDevices.receipt"
								:key="device.address"
								type="button"
								class="device-option-btn"
								:data-select-bt="device.address"
								@click="selectBluetoothDevice('receipt', device)"
							>
								<span class="ms" aria-hidden="true">bluetooth</span>
								<span class="device-option-name">{{ device.name || device.address }}</span>
							</button>
						</div>
					</div>
				</div>

				<!-- Receipt USB OTG Picker -->
				<div v-if="deviceForm.adapter === 'android-usb'" class="device-block" data-device-usb-section>
					<div
						v-if="hasSelectedPrinter('receipt')"
						class="selected-printer"
						data-selected-printer="receipt"
					>
						<span class="ms selected-icon" aria-hidden="true">usb</span>
						<span class="selected-name">{{ selectedPrinterName("receipt") }}</span>
						<button
							type="button"
							class="clear-btn"
							data-clear-printer="receipt"
							:aria-label="t('settings.printerSelectedClear')"
							@click="clearSelectedPrinter('receipt')"
						>
							<span class="ms" aria-hidden="true">close</span>
						</button>
					</div>
					<p v-else class="quiet-note">
						{{ usbSearched.receipt ? t("settings.deviceUsbConnectedHint") : t("settings.printerEmptyNote") }}
					</p>

					<div v-if="canScanUsb" class="inline-actions">
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-scan-usb-printers
							:disabled="usbScanning.receipt || usbSelecting.receipt"
							@click="scanUsbPrinters('receipt')"
						>
							<span class="ms" aria-hidden="true">refresh</span>
							<span>{{ usbScanning.receipt ? t("settings.deviceUsbScanning") : t("settings.deviceUsbScan") }}</span>
						</button>
					</div>

					<div v-if="usbDevices.receipt.length" class="device-list" data-usb-device-list>
						<span class="field-caption">{{ t("settings.deviceUsbSelectLabel") }}</span>
						<div class="device-options">
							<button
								v-for="device in usbDevices.receipt"
								:key="usbDeviceKey(device)"
								type="button"
								class="device-option-btn"
								:data-select-usb="device.deviceId"
								:disabled="usbSelecting.receipt"
								@click="selectUsbDevice('receipt', device)"
							>
								<span class="ms" aria-hidden="true">usb</span>
								<span class="device-option-name">{{ formatUsbDeviceName(device) }}</span>
							</button>
						</div>
					</div>
				</div>

				<!-- Receipt iMin Status Row -->
				<div v-if="deviceForm.adapter === 'imin'" class="imin-row" data-device-imin-section>
					<span class="imin-status" data-imin-probe-status>
						{{ iminProbeText.receipt || t("settings.iminReadyLabel") }}
					</span>
					<button
						type="button"
						class="btn btn-secondary action-btn"
						data-imin-probe="receipt"
						:disabled="iminProbing.receipt"
						@click="detectImin('receipt')"
					>
						<span class="ms" aria-hidden="true">print</span>
						<span>{{ iminProbing.receipt ? t("settings.iminDetecting") : t("settings.iminDetectBtn") }}</span>
					</button>
				</div>

				<div class="paper-and-test">
					<div class="form-field paper-field">
						<label for="device-paper-width" class="form-label">
							{{ t("settings.paperWidthLabel") }}
						</label>
						<select
							id="device-paper-width"
							v-model="deviceForm.paper_width"
							class="form-input form-select field-control"
							data-device-paper
						>
							<option value="58mm">58 mm</option>
							<option value="80mm">80 mm</option>
						</select>
					</div>
					<button
						type="button"
						class="btn btn-secondary action-btn test-btn"
						data-test-print="receipt"
						data-test-print-btn="receipt"
						:disabled="testingRole !== '' || !receiptReady"
						@click="runTestPrint('receipt')"
					>
						<span class="ms" aria-hidden="true">print</span>
						<span>{{ testingRole === "receipt" ? t("settings.testPrinting") : t("settings.testPrintBtn") }}</span>
					</button>
				</div>
			</section>

			<!-- Role 2: Kitchen Printer -->
			<section class="settings-group" data-printer-role="kitchen">
				<div class="group-head">
					<div class="group-copy">
						<h3 class="group-title">{{ t("settings.printerKitchenTitle") }}</h3>
						<p class="group-hint">{{ t("settings.printerKitchenHint") }}</p>
					</div>
					<span
						class="status-text"
						:class="kitchenReady ? 'is-ready' : 'is-unset'"
						data-printer-status="kitchen"
					>
						<span v-if="kitchenReady" class="ms status-check" aria-hidden="true">check</span>
						<span>{{ kitchenReady ? t("settings.printerStatusReady") : t("settings.printerStatusUnset") }}</span>
					</span>
				</div>

				<label for="kitchen-same-as-receipt" class="checkbox-control">
					<input
						id="kitchen-same-as-receipt"
						v-model="deviceForm.kitchen_same_as_receipt"
						type="checkbox"
						data-kitchen-same-toggle
					/>
					<span>{{ t("settings.kitchenToggleSame") }}</span>
				</label>

				<div v-if="deviceForm.kitchen_same_as_receipt" class="inline-actions">
					<button
						type="button"
						class="btn btn-secondary action-btn"
						data-test-print="kitchen"
						data-test-print-btn="kitchen"
						:disabled="testingRole !== '' || !kitchenReady"
						@click="runTestPrint('kitchen')"
					>
						<span class="ms" aria-hidden="true">print</span>
						<span>{{ testingRole === "kitchen" ? t("settings.testPrinting") : t("settings.testPrintBtn") }}</span>
					</button>
				</div>

				<template v-else>
					<div
						class="transport-group"
						role="group"
						:aria-label="t('settings.transportLabel')"
					>
						<button
							v-for="opt in transportOptions"
							:key="`kitchen-${opt.value}`"
							type="button"
							class="transport-btn"
							:class="{ active: kitchenForm.adapter === opt.value }"
							:aria-pressed="kitchenForm.adapter === opt.value"
							:data-printer-transport="`kitchen-${opt.value}`"
							@click="setRoleAdapter('kitchen', opt.value)"
						>
							<span class="ms" aria-hidden="true">{{ opt.icon }}</span>
							<span>{{ t(opt.labelKey) }}</span>
						</button>
					</div>

					<!-- Kitchen Bluetooth Picker -->
					<div v-if="kitchenForm.adapter === 'android-bt'" class="device-block" data-kitchen-bt-section>
						<div
							v-if="hasSelectedPrinter('kitchen')"
							class="selected-printer"
							data-selected-printer="kitchen"
						>
							<span class="ms selected-icon" aria-hidden="true">bluetooth</span>
							<span class="selected-name">{{ selectedPrinterName("kitchen") }}</span>
							<button
								type="button"
								class="clear-btn"
								data-clear-printer="kitchen"
								:aria-label="t('settings.printerSelectedClear')"
								@click="clearSelectedPrinter('kitchen')"
							>
								<span class="ms" aria-hidden="true">close</span>
							</button>
						</div>
						<p v-else class="quiet-note">
							{{ btSearched.kitchen ? t("settings.deviceBtPairedHint") : t("settings.printerEmptyNote") }}
						</p>

						<div v-if="canScanBt" class="inline-actions">
							<button
								type="button"
								class="btn btn-secondary action-btn"
								data-scan-kitchen-bt
								:disabled="btScanning.kitchen"
								@click="scanBluetoothPrinters('kitchen')"
							>
								<span class="ms" aria-hidden="true">refresh</span>
								<span>{{ btScanning.kitchen ? t("settings.deviceBtScanning") : t("settings.deviceBtScan") }}</span>
							</button>
						</div>

						<div v-if="btDevices.kitchen.length" class="device-list" data-kitchen-bt-device-list>
							<span class="field-caption">{{ t("settings.deviceBtSelectLabel") }}</span>
							<div class="device-options">
								<button
									v-for="device in btDevices.kitchen"
									:key="`kitchen-${device.address}`"
									type="button"
									class="device-option-btn"
									:data-select-kitchen-bt="device.address"
									@click="selectBluetoothDevice('kitchen', device)"
								>
									<span class="ms" aria-hidden="true">bluetooth</span>
									<span class="device-option-name">{{ device.name || device.address }}</span>
								</button>
							</div>
						</div>
					</div>

					<!-- Kitchen USB OTG Picker -->
					<div v-if="kitchenForm.adapter === 'android-usb'" class="device-block" data-kitchen-usb-section>
						<div
							v-if="hasSelectedPrinter('kitchen')"
							class="selected-printer"
							data-selected-printer="kitchen"
						>
							<span class="ms selected-icon" aria-hidden="true">usb</span>
							<span class="selected-name">{{ selectedPrinterName("kitchen") }}</span>
							<button
								type="button"
								class="clear-btn"
								data-clear-printer="kitchen"
								:aria-label="t('settings.printerSelectedClear')"
								@click="clearSelectedPrinter('kitchen')"
							>
								<span class="ms" aria-hidden="true">close</span>
							</button>
						</div>
						<p v-else class="quiet-note">
							{{ usbSearched.kitchen ? t("settings.deviceUsbConnectedHint") : t("settings.printerEmptyNote") }}
						</p>

						<div v-if="canScanUsb" class="inline-actions">
							<button
								type="button"
								class="btn btn-secondary action-btn"
								data-scan-kitchen-usb
								:disabled="usbScanning.kitchen || usbSelecting.kitchen"
								@click="scanUsbPrinters('kitchen')"
							>
								<span class="ms" aria-hidden="true">refresh</span>
								<span>{{ usbScanning.kitchen ? t("settings.deviceUsbScanning") : t("settings.deviceUsbScan") }}</span>
							</button>
						</div>

						<div v-if="usbDevices.kitchen.length" class="device-list" data-kitchen-usb-device-list>
							<span class="field-caption">{{ t("settings.deviceUsbSelectLabel") }}</span>
							<div class="device-options">
								<button
									v-for="device in usbDevices.kitchen"
									:key="`kitchen-${usbDeviceKey(device)}`"
									type="button"
									class="device-option-btn"
									:data-select-kitchen-usb="device.deviceId"
									:disabled="usbSelecting.kitchen"
									@click="selectUsbDevice('kitchen', device)"
								>
									<span class="ms" aria-hidden="true">usb</span>
									<span class="device-option-name">{{ formatUsbDeviceName(device) }}</span>
								</button>
							</div>
						</div>
					</div>

					<!-- Kitchen iMin Status Row -->
					<div v-if="kitchenForm.adapter === 'imin'" class="imin-row" data-kitchen-imin-section>
						<span class="imin-status" data-kitchen-imin-probe-status>
							{{ iminProbeText.kitchen || t("settings.iminReadyLabel") }}
						</span>
						<button
							type="button"
							class="btn btn-secondary action-btn"
							data-imin-probe="kitchen"
							:disabled="iminProbing.kitchen"
							@click="detectImin('kitchen')"
						>
							<span class="ms" aria-hidden="true">print</span>
							<span>{{ iminProbing.kitchen ? t("settings.iminDetecting") : t("settings.iminDetectBtn") }}</span>
						</button>
					</div>

					<div class="paper-and-test">
						<div class="form-field paper-field">
							<label for="kitchen-paper-width" class="form-label">
								{{ t("settings.kitchenPaperWidthLabel") }}
							</label>
							<select
								id="kitchen-paper-width"
								v-model="kitchenForm.paper_width"
								class="form-input form-select field-control"
								data-kitchen-paper
							>
								<option value="58mm">58 mm</option>
								<option value="80mm">80 mm</option>
							</select>
						</div>
						<button
							type="button"
							class="btn btn-secondary action-btn test-btn"
							data-test-print="kitchen"
							data-test-print-btn="kitchen"
							:disabled="testingRole !== '' || !kitchenReady"
							@click="runTestPrint('kitchen')"
						>
							<span class="ms" aria-hidden="true">print</span>
							<span>{{ testingRole === "kitchen" ? t("settings.testPrinting") : t("settings.testPrintBtn") }}</span>
						</button>
					</div>
				</template>
			</section>

			<!-- Section 3: Auto-Print -->
			<section class="settings-group" data-printer-auto-section>
				<h3 class="group-title">{{ t("settings.autoPrintTitle") }}</h3>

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
					<label for="device-auto-return" class="checkbox-control">
						<input
							id="device-auto-return"
							v-model="deviceForm.auto_print_return"
							type="checkbox"
							data-device-auto-return
						/>
						<span>{{ t("settings.autoPrintReturnLabel") }}</span>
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

				<div
					v-if="deviceForm.auto_print_kitchen_slip"
					class="form-field delay-field"
				>
					<label for="device-print-delay" class="form-label">
						{{ t("settings.printDelayLabel") }}
					</label>
					<input
						id="device-print-delay"
						v-model.number="deviceForm.print_delay_seconds"
						type="number"
						inputmode="numeric"
						min="0"
						max="30"
						step="1"
						class="form-input field-control tabular-nums"
						data-device-print-delay
						@input="delayEdited = true"
					/>
					<span class="quiet-note">{{ t("settings.printDelayHint") }}</span>
				</div>
			</section>

			<p class="auto-saved-note" data-auto-saved-note>
				{{ t("settings.autoSavedNote") }}
			</p>
		</form>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, reactive, ref, watch } from "vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { getCapacitorPlugin, isNativeAndroid } from "@/utils/native/nativeApp"
import {
	DEFAULT_PRINT_DELAY_SECONDS,
	DEFAULT_RAWBT_WS_URL,
	DEVICE_SETTINGS_KEY,
	VALID_ADAPTERS,
	VALID_PAPERS,
	VALID_RAWBT_MODES,
	clampDelaySeconds,
	defaultAdapterForRuntime,
	isRolePrinterReady,
	normalizeOptionalString,
	normalizeWsUrl,
	parseOptionalNonNegativeInt,
} from "@/utils/print/printerConfig"
import {
	printTestSlip,
	probeIminPrinter,
} from "@/utils/print/printService"

const NATIVE_TRANSPORT_OPTIONS = [
	{ value: "android-bt", icon: "bluetooth", labelKey: "settings.transportBluetooth" },
	{ value: "android-usb", icon: "usb", labelKey: "settings.transportUsb" },
	{ value: "imin", icon: "print", labelKey: "settings.transportImin" },
]

const WEB_TRANSPORT_OPTIONS = [
	{ value: "browser", icon: "print", labelKey: "settings.transportBrowser" },
	{ value: "web-bluetooth", icon: "bluetooth", labelKey: "settings.transportWebBluetooth" },
	{ value: "rawbt", icon: "tune", labelKey: "settings.transportRawbt" },
]

const emit = defineEmits(["notice"])
const auth = useAuthStore()

const isNative = computed(() => isNativeAndroid())
const transportOptions = computed(() =>
	isNative.value ? NATIVE_TRANSPORT_OPTIONS : WEB_TRANSPORT_OPTIONS,
)
const printerPlugin = computed(() => getCapacitorPlugin("Printer"))
const canScanBt = computed(() => typeof printerPlugin.value?.listDevices === "function")
const canScanUsb = computed(() => typeof printerPlugin.value?.listUsbDevices === "function")
const canRequestUsbPermission = computed(
	() => typeof printerPlugin.value?.requestUsbPermission === "function",
)

let isHydrating = true
const initialState = loadInitialForms()
const deviceForm = reactive(initialState.receipt)
const kitchenForm = reactive(initialState.kitchen)
const delayEdited = ref(initialState.hadSavedDelay)

const btScanning = reactive({ receipt: false, kitchen: false })
const btSearched = reactive({ receipt: false, kitchen: false })
const btDevices = reactive({ receipt: [], kitchen: [] })
const usbScanning = reactive({ receipt: false, kitchen: false })
const usbSearched = reactive({ receipt: false, kitchen: false })
const usbSelecting = reactive({ receipt: false, kitchen: false })
const usbDevices = reactive({ receipt: [], kitchen: [] })
const iminProbing = reactive({ receipt: false, kitchen: false })
const iminProbeText = reactive({ receipt: "", kitchen: "" })
const testingRole = ref("")

let isMounted = true

const draftSnapshot = computed(() => buildSettingsPayload())
const receiptReady = computed(() => isRolePrinterReady(draftSnapshot.value, "receipt"))
const kitchenReady = computed(() => isRolePrinterReady(draftSnapshot.value, "kitchen"))

watch(
	[deviceForm, kitchenForm, delayEdited],
	() => {
		if (isHydrating) {
			return
		}
		saveDeviceSettings(buildSettingsPayload())
	},
	{ deep: true },
)

isHydrating = false

function makeEmptyRole(adapter, paper = "58mm") {
	return {
		adapter,
		paper_width: paper,
		bt_address: "",
		bt_name: "",
		usb_vendor_id: "",
		usb_product_id: "",
		usb_device_id: "",
		usb_name: "",
		rawbt_mode: "intent",
		rawbt_ws_url: DEFAULT_RAWBT_WS_URL,
	}
}

function loadInitialForms() {
	const defaultAdapter = defaultAdapterForRuntime()
	const receipt = {
		...makeEmptyRole(defaultAdapter, "58mm"),
		auto_print_receipt: false,
		auto_print_kitchen_slip: false,
		auto_print_return: false,
		show_queue_on_slip: true,
		kitchen_same_as_receipt: true,
		print_delay_seconds: DEFAULT_PRINT_DELAY_SECONDS,
	}
	const kitchen = makeEmptyRole(defaultAdapter, "80mm")
	let hadSavedDelay = false

	try {
		const raw = window.localStorage?.getItem(DEVICE_SETTINGS_KEY)
		if (!raw) {
			return { receipt, kitchen, hadSavedDelay }
		}
		const parsed = JSON.parse(raw)
		if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
			return { receipt, kitchen, hadSavedDelay }
		}
		receipt.adapter = VALID_ADAPTERS.has(parsed.adapter) ? parsed.adapter : defaultAdapter
		receipt.paper_width = VALID_PAPERS.has(parsed.paper_width) ? parsed.paper_width : "58mm"
		receipt.auto_print_receipt = Boolean(parsed.auto_print_receipt)
		receipt.auto_print_kitchen_slip = Boolean(parsed.auto_print_kitchen_slip)
		receipt.auto_print_return = Boolean(parsed.auto_print_return)
		receipt.show_queue_on_slip =
			parsed.show_queue_on_slip === undefined ? true : Boolean(parsed.show_queue_on_slip)
		receipt.bt_address = normalizeOptionalString(parsed.bt_address)
		receipt.bt_name = normalizeOptionalString(parsed.bt_name)
		receipt.usb_vendor_id = parsed.usb_vendor_id ?? ""
		receipt.usb_product_id = parsed.usb_product_id ?? ""
		receipt.usb_device_id = parsed.usb_device_id ?? ""
		receipt.usb_name = normalizeOptionalString(parsed.usb_name)
		receipt.rawbt_mode = VALID_RAWBT_MODES.has(parsed.rawbt_mode) ? parsed.rawbt_mode : "intent"
		receipt.rawbt_ws_url = normalizeWsUrl(parsed.rawbt_ws_url) || DEFAULT_RAWBT_WS_URL
		receipt.kitchen_same_as_receipt = parsed.kitchen_same_as_receipt !== false
		if (parsed.print_delay_seconds !== undefined && parsed.print_delay_seconds !== null && parsed.print_delay_seconds !== "") {
			receipt.print_delay_seconds = clampDelaySeconds(parsed.print_delay_seconds)
			hadSavedDelay = true
		}

		const kp = parsed.kitchen_printer
		if (kp && typeof kp === "object" && !Array.isArray(kp)) {
			kitchen.adapter = VALID_ADAPTERS.has(kp.adapter) ? kp.adapter : receipt.adapter
			kitchen.paper_width = VALID_PAPERS.has(kp.paper_width) ? kp.paper_width : "80mm"
			kitchen.bt_address = normalizeOptionalString(kp.bt_address)
			kitchen.bt_name = normalizeOptionalString(kp.bt_name)
			kitchen.usb_vendor_id = kp.usb_vendor_id ?? ""
			kitchen.usb_product_id = kp.usb_product_id ?? ""
			kitchen.usb_device_id = kp.usb_device_id ?? ""
			kitchen.usb_name = normalizeOptionalString(kp.usb_name)
			kitchen.rawbt_mode = VALID_RAWBT_MODES.has(kp.rawbt_mode) ? kp.rawbt_mode : "intent"
			kitchen.rawbt_ws_url = normalizeWsUrl(kp.rawbt_ws_url) || DEFAULT_RAWBT_WS_URL
		}
	} catch {
		return { receipt, kitchen, hadSavedDelay }
	}
	return { receipt, kitchen, hadSavedDelay }
}

function getRoleForm(role) {
	return role === "kitchen" ? kitchenForm : deviceForm
}

function setRoleAdapter(role, adapter) {
	const target = getRoleForm(role)
	target.adapter = adapter
	btDevices[role] = []
	btSearched[role] = false
	usbDevices[role] = []
	usbSearched[role] = false
	iminProbeText[role] = ""
}

function hasSelectedPrinter(role) {
	const target = getRoleForm(role)
	if (target.adapter === "android-bt") {
		return Boolean(normalizeOptionalString(target.bt_address))
	}
	if (target.adapter === "android-usb") {
		const deviceId = parseOptionalNonNegativeInt(target.usb_device_id)
		const vendorId = parseOptionalNonNegativeInt(target.usb_vendor_id)
		const productId = parseOptionalNonNegativeInt(target.usb_product_id)
		return deviceId !== null || (vendorId !== null && productId !== null)
	}
	return false
}

function selectedPrinterName(role) {
	const target = getRoleForm(role)
	if (target.adapter === "android-bt") {
		return normalizeOptionalString(target.bt_name) || normalizeOptionalString(target.bt_address)
	}
	if (target.adapter === "android-usb") {
		return normalizeOptionalString(target.usb_name) || "Printer USB"
	}
	return ""
}

function clearSelectedPrinter(role) {
	const target = getRoleForm(role)
	if (target.adapter === "android-bt") {
		target.bt_address = ""
		target.bt_name = ""
	} else if (target.adapter === "android-usb") {
		target.usb_device_id = ""
		target.usb_vendor_id = ""
		target.usb_product_id = ""
		target.usb_name = ""
	}
}

function usbDeviceKey(device) {
	return `${device?.deviceId ?? ""}-${device?.vendorId ?? ""}-${device?.productId ?? ""}`
}

function formatUsbDeviceName(device) {
	return normalizeOptionalString(device?.name) || normalizeOptionalString(device?.manufacturer) || "Printer USB"
}

function serializeRoleFields(form) {
	const adapter = VALID_ADAPTERS.has(form.adapter) ? form.adapter : defaultAdapterForRuntime()
	const out = {
		adapter,
		paper_width: VALID_PAPERS.has(form.paper_width) ? form.paper_width : "58mm",
	}
	if (adapter === "android-bt") {
		const btAddress = normalizeOptionalString(form.bt_address)
		const btName = normalizeOptionalString(form.bt_name)
		if (btAddress) out.bt_address = btAddress
		if (btName) out.bt_name = btName
	}
	if (adapter === "android-usb") {
		const vendorId = parseOptionalNonNegativeInt(form.usb_vendor_id)
		const productId = parseOptionalNonNegativeInt(form.usb_product_id)
		const deviceId = parseOptionalNonNegativeInt(form.usb_device_id)
		const usbName = normalizeOptionalString(form.usb_name)
		if (vendorId !== null) out.usb_vendor_id = vendorId
		if (productId !== null) out.usb_product_id = productId
		if (deviceId !== null) out.usb_device_id = deviceId
		if (usbName) out.usb_name = usbName
	}
	if (adapter === "rawbt" && form.rawbt_mode === "websocket") {
		const wsUrl = normalizeWsUrl(form.rawbt_ws_url)
		if (wsUrl) {
			out.rawbt_mode = "websocket"
			out.rawbt_ws_url = wsUrl
		}
	}
	return out
}

function buildSettingsPayload() {
	const payload = {
		...serializeRoleFields(deviceForm),
		auto_print_receipt: Boolean(deviceForm.auto_print_receipt),
		auto_print_kitchen_slip: Boolean(deviceForm.auto_print_kitchen_slip),
		show_queue_on_slip: Boolean(deviceForm.show_queue_on_slip),
	}
	if (deviceForm.auto_print_return) {
		payload.auto_print_return = true
	}
	if (!deviceForm.kitchen_same_as_receipt) {
		payload.kitchen_same_as_receipt = false
		payload.kitchen_printer = serializeRoleFields(kitchenForm)
	}
	if (delayEdited.value) {
		payload.print_delay_seconds = clampDelaySeconds(deviceForm.print_delay_seconds)
	}
	return payload
}

function saveDeviceSettings(payload) {
	try {
		window.localStorage.setItem(DEVICE_SETTINGS_KEY, JSON.stringify(payload))
	} catch {
		emit("notice", { type: "error", message: t("settings.deviceSaveFailed") })
	}
}

async function detectImin(role) {
	if (iminProbing[role]) {
		return
	}
	iminProbing[role] = true
	iminProbeText[role] = ""
	try {
		const res = await probeIminPrinter()
		if (!isMounted) {
			return
		}
		if (res?.ok) {
			const model = normalizeOptionalString(res.model)
			const msg = model ? `Printer iMin ${model} siap digunakan.` : t("settings.iminReadyLabel")
			iminProbeText[role] = msg
			emit("notice", { type: "success", message: msg })
		} else {
			const errMsg = res?.error?.message || t("settings.iminDetectFailed")
			iminProbeText[role] = errMsg
			emit("notice", { type: "error", message: errMsg })
		}
	} finally {
		if (isMounted) {
			iminProbing[role] = false
		}
	}
}

async function scanBluetoothPrinters(role) {
	const plugin = printerPlugin.value
	if (!plugin || typeof plugin.listDevices !== "function" || btScanning[role]) {
		return
	}
	btScanning[role] = true
	try {
		if (typeof plugin.hasPermission === "function") {
			let perm = await plugin.hasPermission()
			if (!isMounted) return
			if (!perm?.granted && typeof plugin.requestPermission === "function") {
				perm = await plugin.requestPermission()
				if (!isMounted) return
			}
			if (perm?.ok === false || perm?.granted === false) {
				emit("notice", {
					type: "error",
					message: perm?.error?.message || t("settings.deviceBtScanFailed"),
				})
				return
			}
		}
		const res = await plugin.listDevices()
		if (!isMounted) return
		if (res?.ok === false) {
			emit("notice", {
				type: "error",
				message: res?.error?.message || t("settings.deviceBtScanFailed"),
			})
			return
		}
		btDevices[role] = Array.isArray(res?.devices) ? res.devices : []
		btSearched[role] = true
		if (!btDevices[role].length) {
			emit("notice", { type: "info", message: t("settings.deviceBtEmpty") })
		}
	} catch (error) {
		if (isMounted) {
			emit("notice", {
				type: "error",
				message: error?.message || t("settings.deviceBtScanFailed"),
			})
		}
	} finally {
		if (isMounted) {
			btScanning[role] = false
		}
	}
}

function selectBluetoothDevice(role, device) {
	const target = getRoleForm(role)
	target.bt_address = normalizeOptionalString(device?.address)
	target.bt_name = normalizeOptionalString(device?.name)
	btDevices[role] = []
	btSearched[role] = false
}

async function scanUsbPrinters(role) {
	const plugin = printerPlugin.value
	if (!plugin || typeof plugin.listUsbDevices !== "function" || usbScanning[role]) {
		return
	}
	usbScanning[role] = true
	try {
		const res = await plugin.listUsbDevices()
		if (!isMounted) return
		if (res?.ok === false) {
			emit("notice", {
				type: "error",
				message: res?.error?.message || t("settings.deviceUsbScanFailed"),
			})
			return
		}
		usbDevices[role] = Array.isArray(res?.devices) ? res.devices : []
		usbSearched[role] = true
		if (!usbDevices[role].length) {
			emit("notice", { type: "info", message: t("settings.deviceUsbEmpty") })
		}
	} catch (error) {
		if (isMounted) {
			emit("notice", {
				type: "error",
				message: error?.message || t("settings.deviceUsbScanFailed"),
			})
		}
	} finally {
		if (isMounted) {
			usbScanning[role] = false
		}
	}
}

async function selectUsbDevice(role, device) {
	if (usbSelecting[role]) {
		return
	}
	const deviceId = parseOptionalNonNegativeInt(device?.deviceId)
	const vendorId = parseOptionalNonNegativeInt(device?.vendorId)
	const productId = parseOptionalNonNegativeInt(device?.productId)
	const plugin = printerPlugin.value

	if (canRequestUsbPermission.value && device?.hasPermission !== true) {
		const args = {}
		if (deviceId !== null) args.deviceId = deviceId
		if (vendorId !== null) args.vendorId = vendorId
		if (productId !== null) args.productId = productId

		usbSelecting[role] = true
		try {
			const perm = await plugin.requestUsbPermission(args)
			if (!isMounted) return
			if (perm?.ok === false || perm?.granted === false) {
				emit("notice", {
					type: "error",
					message: perm?.error?.message || t("settings.deviceUsbPermissionFailed"),
				})
				return
			}
		} catch (error) {
			if (isMounted) {
				emit("notice", {
					type: "error",
					message: error?.message || t("settings.deviceUsbPermissionFailed"),
				})
			}
			return
		} finally {
			if (isMounted) {
				usbSelecting[role] = false
			}
		}
	}

	const target = getRoleForm(role)
	target.usb_device_id = deviceId !== null ? deviceId : ""
	target.usb_vendor_id = vendorId !== null ? vendorId : ""
	target.usb_product_id = productId !== null ? productId : ""
	target.usb_name = formatUsbDeviceName(device)
	usbDevices[role] = []
	usbSearched[role] = false
}

async function runTestPrint(role) {
	if (testingRole.value) {
		return
	}
	testingRole.value = role
	try {
		await printTestSlip(role, auth.activeOutlet || {}, {
			settings: draftSnapshot.value,
		})
		if (isMounted) {
			emit("notice", { type: "success", message: t("settings.testPrintSuccess") })
		}
	} catch (error) {
		if (isMounted) {
			emit("notice", {
				type: "error",
				message: t("settings.testPrintFailed", {
					reason: error?.message || t("common.loadFailed"),
				}),
			})
		}
	} finally {
		if (isMounted) {
			testingRole.value = ""
		}
	}
}

onBeforeUnmount(() => {
	isMounted = false
})
</script>

<style scoped>
.printer-section {
	display: flex;
	flex-direction: column;
	gap: 16px;
}
.printer-head {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.section-heading {
	margin: 0;
	font-size: 16px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.section-subtitle {
	margin: 0;
	font-size: 13px;
	color: #475569;
	line-height: 1.45;
}
.printer-form {
	display: flex;
	flex-direction: column;
	gap: 20px;
}
.settings-group {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding-top: 18px;
	border-top: 1px solid var(--v2-border, #e2e8f0);
}
.settings-group:first-child {
	padding-top: 0;
	border-top: none;
}
.group-head {
	display: flex;
	align-items: baseline;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.group-copy {
	flex: 1 1 200px;
	min-width: 0;
}
.group-title {
	margin: 0;
	font-size: 14.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.group-hint {
	margin: 2px 0 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.4;
}
.status-text {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	font-size: 12.5px;
	font-weight: 600;
	white-space: nowrap;
	flex-shrink: 0;
}
.status-text.is-ready {
	color: #166534;
}
.status-text.is-unset {
	color: #475569;
}
.status-check {
	font-size: 16px;
}
.transport-group {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 4px;
	padding: 4px;
	border-radius: 10px;
	background: #eef2f6;
}
.transport-btn {
	min-height: 44px;
	padding: 6px 10px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #334155;
	font: inherit;
	font-size: 13px;
	font-weight: 500;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.transport-btn .ms {
	font-size: 18px;
}
.transport-btn.active {
	background: #ffffff;
	color: var(--v2-ink, #0f172a);
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.transport-btn:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: -2px;
}
.device-block {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.selected-printer {
	display: flex;
	align-items: center;
	gap: 10px;
	min-height: 44px;
	padding: 4px 4px 4px 12px;
	border-radius: 10px;
	background: #f8fafc;
	border: 1px solid var(--v2-border, #e2e8f0);
	min-width: 0;
}
.selected-icon {
	font-size: 19px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
}
.selected-name {
	flex: 1;
	min-width: 0;
	font-size: 13.5px;
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
	overflow-wrap: anywhere;
}
.clear-btn {
	width: 44px;
	height: 44px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: #475569;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	flex-shrink: 0;
	touch-action: manipulation;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out;
}
.clear-btn .ms {
	font-size: 19px;
}
.clear-btn:hover {
	background: #fee2e2;
	color: #b91c1c;
}
.device-list {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.field-caption {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
}
.device-options {
	display: flex;
	flex-wrap: wrap;
	gap: 8px;
}
.device-option-btn {
	min-height: 44px;
	padding: 8px 12px;
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 10px;
	background: #ffffff;
	color: var(--v2-ink, #0f172a);
	font: inherit;
	font-size: 13.5px;
	font-weight: 500;
	display: inline-flex;
	align-items: center;
	gap: 8px;
	cursor: pointer;
	touch-action: manipulation;
	min-width: 0;
	max-width: 100%;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.device-option-btn:hover:not(:disabled) {
	border-color: var(--primary, #0070cc);
	background: #f8fbff;
}
.device-option-btn:disabled {
	cursor: not-allowed;
	opacity: 0.6;
}
.device-option-btn .ms {
	font-size: 18px;
	color: var(--primary, #0070cc);
	flex-shrink: 0;
}
.device-option-name {
	min-width: 0;
	overflow-wrap: anywhere;
}
.imin-row {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	flex-wrap: wrap;
}
.imin-status {
	font-size: 13.5px;
	color: #334155;
	min-width: 0;
	overflow-wrap: anywhere;
}
.paper-and-test {
	display: flex;
	align-items: flex-end;
	gap: 12px;
	flex-wrap: wrap;
}
.paper-field {
	flex: 1 1 180px;
	max-width: 240px;
}
.test-btn {
	flex-shrink: 0;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
}
.delay-field {
	max-width: 260px;
}
.inline-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.checkbox-stack {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 10px;
	min-height: 44px;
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
	cursor: pointer;
	flex-shrink: 0;
}
.field-control,
.action-btn {
	min-height: 44px;
}
.action-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	cursor: pointer;
}
.action-btn:disabled {
	cursor: not-allowed;
}
.quiet-note {
	margin: 0;
	font-size: 12.5px;
	color: #475569;
	line-height: 1.45;
}
.auto-saved-note {
	margin: 0;
	padding-top: 12px;
	border-top: 1px solid var(--v2-border, #e2e8f0);
	font-size: 12.5px;
	color: #475569;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
@media (max-width: 767px) {
	.paper-and-test {
		flex-direction: column;
		align-items: stretch;
	}
	.paper-field {
		flex: 0 0 auto;
		max-width: none;
	}
	.delay-field {
		max-width: none;
	}
	.test-btn {
		width: 100%;
	}
}
@media (max-width: 480px) {
	.transport-group {
		grid-template-columns: repeat(3, minmax(0, 1fr));
	}
	.transport-btn {
		padding: 0 6px;
		font-size: 12.5px;
		gap: 4px;
	}
	.transport-btn .ms {
		font-size: 16px;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
