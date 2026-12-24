import { t } from "@/utils/i18n"
import { toFiniteNumber } from "@/utils/inventoryHelpers"
import { formatShortDate } from "@/utils/masterHelpers"

export const PROOF_MAX_BYTES = 5 * 1024 * 1024
export const PROOF_ACCEPT = ".jpg,.jpeg,.png,.webp,.pdf"
const PROOF_EXTENSIONS = new Set(["jpg", "jpeg", "png", "webp", "pdf"])
const ISO_DATE_RE = /^\d{4}-\d{2}-\d{2}$/

export const FALLBACK_PAYMENT_METHODS = Object.freeze(["Tunai", "Transfer"])

export function todayIsoDate() {
	const now = new Date()
	const year = now.getFullYear()
	const month = String(now.getMonth() + 1).padStart(2, "0")
	const day = String(now.getDate()).padStart(2, "0")
	return `${year}-${month}-${day}`
}

export function isIsoDate(value) {
	return ISO_DATE_RE.test(String(value || "").trim())
}

export function formatPurchasingDate(value) {
	return formatShortDate(value) || "-"
}

export function poStatusMeta(status) {
	if (status === "Ordered") {
		return { label: t("purchasing.statusOrdered"), tone: "info" }
	}
	if (status === "Completed") {
		return { label: t("purchasing.statusCompleted"), tone: "success" }
	}
	if (status === "Cancelled") {
		return { label: t("purchasing.statusCancelled"), tone: "danger" }
	}
	return { label: t("purchasing.statusDraft"), tone: "gray" }
}

export function receiptStatusMeta(status) {
	if (status === "Penuh") {
		return { label: t("purchasing.receiptPenuh"), tone: "success" }
	}
	if (status === "Sebagian") {
		return { label: t("purchasing.receiptSebagian"), tone: "warning" }
	}
	return { label: t("purchasing.receiptBelum"), tone: "gray" }
}

export function receiptDocStatusMeta(status) {
	if (status === "Cancelled") {
		return { label: t("purchasing.statusCancelled"), tone: "danger" }
	}
	return { label: t("purchasing.statusPosted"), tone: "success" }
}

export function paymentStatusMeta(status) {
	if (status === "Lunas") {
		return { label: t("purchasing.payPaid"), tone: "success" }
	}
	if (status === "Sebagian") {
		return { label: t("purchasing.payPartial"), tone: "warning" }
	}
	return { label: t("purchasing.payUnpaid"), tone: "danger" }
}

export function hqSyncStatusMeta(status) {
	if (status === "Synced") {
		return { label: t("purchasing.hqSynced"), tone: "success" }
	}
	if (status === "Failed") {
		return { label: t("purchasing.hqFailed"), tone: "danger" }
	}
	if (status === "Pending") {
		return { label: t("purchasing.hqPending"), tone: "warning" }
	}
	return { label: t("purchasing.hqNone"), tone: "gray" }
}

export function payableDoctypeLabel(doctype) {
	return doctype === "POS 2 Purchase Receipt"
		? t("purchasing.typeStandaloneReceipt")
		: t("purchasing.typePo")
}

export function isOutletHqBridgeActive(outlet) {
	const mode = String(outlet?.hq_bridge_mode || "Off").trim()
	return mode === "Remote REST API" || mode === "Same-Site"
}

export function canSyncPoToHq(po, hqBridgeActive = true) {
	if (!hqBridgeActive || !po || Number(po.is_hq_order) !== 1) return false
	if (po.status !== "Ordered" && po.status !== "Completed") return false
	return po.hq_sync_status === "Failed"
}

export function isHqPoLocked(po) {
	if (!po || Number(po.is_hq_order) !== 1 || !po.hq_sales_order) return false
	const delivery = String(po.hq_delivery_status || "").trim()
	const invoice = String(po.hq_invoice_status || "").trim()
	const soStatus = String(po.hq_so_status || "").trim()
	if (delivery && delivery !== "Belum Dikirim") return true
	if (invoice && invoice !== "Belum Ditagih") return true
	return soStatus === "Closed" || soStatus === "Completed"
}

export function canRevisePo(po) {
	if (!po || po.status !== "Ordered") return false
	if (po.receipt_status !== "Belum") return false
	if (toFiniteNumber(po.paid_amount, 0) > 0) return false
	return !isHqPoLocked(po)
}

export function canDeletePo(po) {
	return Boolean(po && po.status === "Draft")
}

export function canCancelPo(po) {
	if (!po || po.status !== "Ordered") return false
	if (po.receipt_status !== "Belum") return false
	if (toFiniteNumber(po.paid_amount, 0) > 0) return false
	return !isHqPoLocked(po)
}

export function safeProofUrl(url) {
	if (typeof url !== "string") {
		return ""
	}
	const trimmed = url.trim()
	const prefix = "/private/files/"
	if (!trimmed.startsWith(prefix)) {
		return ""
	}
	if (/[\s\x00-\x1f\x7f\\?#]/.test(trimmed) || /%2e|%2f|%5c/i.test(trimmed)) {
		return ""
	}
	const filename = trimmed.slice(prefix.length)
	if (!filename || filename === "." || filename === ".." || filename.includes("/")) {
		return ""
	}
	return trimmed
}

export function validateProofFile(file) {
	if (!file) {
		return t("purchasing.proofEmptyFile")
	}
	const filename = String(file.name || "")
	const ext = filename.includes(".") ? filename.split(".").pop().trim().toLowerCase() : ""
	if (!PROOF_EXTENSIONS.has(ext)) {
		return t("purchasing.proofInvalidType")
	}
	if (toFiniteNumber(file.size, 0) <= 0) {
		return t("purchasing.proofEmptyFile")
	}
	if (file.size > PROOF_MAX_BYTES) {
		return t("purchasing.proofMaxSize")
	}
	return ""
}

export function computeLineTotal(qty, unitCost) {
	const safeQty = toFiniteNumber(qty, 0)
	const safeCost = toFiniteNumber(unitCost, 0)
	return Math.round(safeQty * safeCost)
}
