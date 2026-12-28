<template>
	<div class="img-upload-field">
		<label v-if="resolvedLabel" :for="inputId" class="form-label">
			{{ resolvedLabel }}
		</label>

		<div class="img-upload-row">
			<div class="img-upload-preview" :class="{ 'has-image': Boolean(modelValue && !imageFailed) }">
				<img
					v-if="modelValue && !imageFailed"
					:src="modelValue"
					:alt="resolvedLabel"
					width="80"
					height="80"
					class="img-upload-thumb"
					@error="imageFailed = true"
				/>
				<span v-else class="ms img-upload-placeholder-icon" aria-hidden="true">
					image
				</span>
			</div>

			<div class="img-upload-controls">
				<input
					:id="inputId"
					ref="fileInput"
					type="file"
					accept="image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp"
					class="img-upload-native-input"
					:disabled="isDisabled"
					@change="handleFileChange"
				/>
				<div class="img-upload-actions">
					<button
						type="button"
						class="btn btn-secondary img-upload-btn"
						:disabled="isDisabled"
						@click="openPicker"
					>
						<span class="ms" aria-hidden="true">upload</span>
						<span>
							{{
								uploading
									? t("upload.uploading")
									: modelValue
										? t("upload.change")
										: t("upload.choose")
							}}
						</span>
					</button>
					<button
						v-if="modelValue"
						type="button"
						class="btn btn-outline img-upload-btn"
						data-remove-image
						:disabled="isDisabled"
						@click="clearImage"
					>
						<span class="ms" aria-hidden="true">delete</span>
						<span>{{ t("upload.remove") }}</span>
					</button>
				</div>
				<p class="img-upload-hint">{{ t("upload.hint") }}</p>
			</div>
		</div>

		<NoticeBanner
			v-if="errorMessage"
			type="error"
			:inline="true"
			:message="errorMessage"
			class="img-upload-error"
			@close="errorMessage = ''"
		/>
	</div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, useId, watch } from "vue"
import { uploadFile } from "@/api/client"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { t } from "@/utils/i18n"

const MAX_UPLOAD_BYTES = 5 * 1024 * 1024
const ALLOWED_MIME_TYPES = new Set(["image/jpeg", "image/png", "image/webp"])
const ALLOWED_EXTENSIONS = new Set(["jpg", "jpeg", "png", "webp"])

const props = defineProps({
	modelValue: { type: String, default: "" },
	outlet: { type: String, default: "" },
	label: { type: String, default: "" },
	method: { type: String, default: "ropi_pos_2.api.catalog.upload_media" },
	purpose: { type: String, default: "image" },
	disabled: { type: Boolean, default: false },
	attachedToDoctype: { type: String, default: "" },
	attachedToName: { type: String, default: "" },
})

const emit = defineEmits(["update:modelValue", "uploading"])

const inputId = useId()
const fileInput = ref(null)
const uploading = ref(false)
const imageFailed = ref(false)
const errorMessage = ref("")

let uploadSeq = 0
let isMounted = true

const resolvedLabel = computed(() => props.label || t("upload.defaultLabel"))
const isDisabled = computed(() => props.disabled || uploading.value)

function invalidatePendingUpload() {
	uploadSeq += 1
	if (uploading.value) {
		uploading.value = false
		emit("uploading", false)
	}
}

watch(
	() => props.modelValue,
	() => {
		imageFailed.value = false
	},
)

watch(
	[() => props.outlet, () => props.attachedToDoctype, () => props.attachedToName],
	() => {
		invalidatePendingUpload()
		errorMessage.value = ""
	},
)

onBeforeUnmount(() => {
	isMounted = false
	invalidatePendingUpload()
})

function openPicker() {
	if (!isDisabled.value) {
		fileInput.value?.click()
	}
}

function clearImage() {
	errorMessage.value = ""
	emit("update:modelValue", "")
}

function isAllowedImage(file) {
	const mime = String(file?.type || "").toLowerCase()
	if (mime) {
		return ALLOWED_MIME_TYPES.has(mime)
	}
	const filename = String(file?.name || "").toLowerCase()
	const ext = filename.includes(".") ? filename.split(".").pop() : ""
	return ALLOWED_EXTENSIONS.has(ext)
}

function buildUploadFields() {
	const fields = {}
	if (props.outlet) {
		fields.outlet = props.outlet
	}
	if (props.purpose) {
		fields.purpose = props.purpose
	}
	if (props.attachedToDoctype) {
		fields.attached_to_doctype = props.attachedToDoctype
	}
	if (props.attachedToName) {
		fields.attached_to_name = props.attachedToName
	}
	return fields
}

async function handleFileChange(event) {
	const input = event.target
	const file = input?.files?.[0]
	errorMessage.value = ""
	if (!file) {
		return
	}

	if (!isAllowedImage(file)) {
		errorMessage.value = t("upload.invalidType")
		input.value = ""
		return
	}
	if (file.size <= 0) {
		errorMessage.value = t("upload.emptyFile")
		input.value = ""
		return
	}
	if (file.size > MAX_UPLOAD_BYTES) {
		errorMessage.value = t("upload.maxSize")
		input.value = ""
		return
	}

	const seq = ++uploadSeq
	const snapshotOutlet = props.outlet
	const snapshotDoctype = props.attachedToDoctype
	const snapshotName = props.attachedToName
	const isCurrent = () =>
		isMounted &&
		seq === uploadSeq &&
		props.outlet === snapshotOutlet &&
		props.attachedToDoctype === snapshotDoctype &&
		props.attachedToName === snapshotName

	uploading.value = true
	emit("uploading", true)
	try {
		const result = await uploadFile(props.method, file, buildUploadFields())
		if (!isCurrent()) {
			return
		}
		const fileUrl = result?.file_url
		if (!fileUrl) {
			errorMessage.value = t("upload.noUrl")
			return
		}
		emit("update:modelValue", fileUrl)
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		errorMessage.value = error?.message || t("upload.failed")
	} finally {
		if (seq === uploadSeq && uploading.value) {
			uploading.value = false
			emit("uploading", false)
		}
		if (input) {
			input.value = ""
		}
	}
}
</script>

<style scoped>
.img-upload-field {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.img-upload-row {
	display: flex;
	align-items: center;
	gap: 14px;
	flex-wrap: wrap;
}
.img-upload-preview {
	width: 80px;
	height: 80px;
	flex: 0 0 80px;
	border-radius: 12px;
	border: 1px dashed var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	overflow: hidden;
}
.img-upload-preview.has-image {
	border-style: solid;
	background: var(--v2-surface, #ffffff);
}
.img-upload-thumb {
	width: 100%;
	height: 100%;
	object-fit: cover;
}
.img-upload-placeholder-icon {
	font-size: 28px;
	color: var(--v2-muted, #64748b);
}
.img-upload-controls {
	display: flex;
	flex-direction: column;
	gap: 6px;
	min-width: 0;
	flex: 1 1 200px;
}
.img-upload-native-input {
	position: absolute;
	width: 1px;
	height: 1px;
	padding: 0;
	margin: -1px;
	overflow: hidden;
	clip: rect(0, 0, 0, 0);
	white-space: nowrap;
	border: 0;
}
.img-upload-actions {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.img-upload-btn {
	min-height: 40px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.img-upload-hint {
	margin: 0;
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.img-upload-error {
	margin-top: 2px;
}
@media (max-width: 767px) {
	.img-upload-btn {
		min-height: 44px;
	}
}
</style>
