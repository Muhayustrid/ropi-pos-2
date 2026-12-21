const CSRF_COOKIE = "csrf_token"
const INVALID_CSRF_VALUES = new Set(["", "None", "{{ csrf_token }}"])
const DOWNLOAD_REVOKE_DELAY_MS = 60000

/**
 * Calls a Frappe whitelisted method using POST JSON, session cookies, and CSRF header.
 */
export async function callMethod(method, args = {}) {
	return requestMethod(method, {
		headers: buildHeaders({ "Content-Type": "application/json" }),
		body: JSON.stringify(args ?? {}),
	})
}

/**
 * Uploads a multipart file to a Frappe whitelisted method without setting Content-Type
 * manually so the browser generates the multipart boundary.
 */
export async function uploadFile(method, file, fields = {}) {
	const formData = new FormData()
	formData.append("file", file)
	for (const [key, value] of Object.entries(fields ?? {})) {
		if (value !== undefined && value !== null) {
			formData.append(key, value)
		}
	}
	return requestMethod(method, {
		headers: buildHeaders(),
		body: formData,
	})
}

/**
 * Downloads a file from a Frappe whitelisted GET endpoint using session cookies.
 * Throws a parsed Frappe Error on non-2xx responses instead of navigating away.
 */
export async function downloadMethodFile(
	method,
	params = {},
	fallbackFilename = "download",
) {
	const query = buildQueryString(params)
	const url = query ? `/api/method/${method}?${query}` : `/api/method/${method}`
	const response = await fetch(url, {
		method: "GET",
		credentials: "same-origin",
	})
	if (!response.ok) {
		const payload = await parseJsonSafely(response)
		throw buildApiError(response.status, response.statusText, payload)
	}

	const filename = extractDownloadFilename(
		response.headers?.get?.("Content-Disposition") ||
			response.headers?.get?.("content-disposition") ||
			"",
		fallbackFilename,
	)
	const blob = await response.blob()
	if (typeof document !== "undefined" && document.body && typeof URL?.createObjectURL === "function") {
		const objectUrl = URL.createObjectURL(blob)
		const anchor = document.createElement("a")
		anchor.href = objectUrl
		anchor.download = filename
		anchor.style.display = "none"
		document.body.appendChild(anchor)
		try {
			anchor.click()
		} finally {
			anchor.remove()
			setTimeout(() => {
				URL.revokeObjectURL?.(objectUrl)
			}, DOWNLOAD_REVOKE_DELAY_MS)
		}
	}
	return { filename, size: blob.size }
}

function buildQueryString(params) {
	const search = new URLSearchParams()
	for (const [key, value] of Object.entries(params ?? {})) {
		if (value === null || value === undefined || value === "") {
			continue
		}
		search.append(key, String(value))
	}
	return search.toString()
}

function extractDownloadFilename(headerValue, fallbackFilename) {
	const safeFallback = sanitizeFilename(fallbackFilename) || "download"
	if (!headerValue) {
		return safeFallback
	}
	const extendedMatch = headerValue.match(/(?:^|;)\s*filename\*\s*=\s*utf-8'[^']*'([^;]+)/i)
	if (extendedMatch?.[1]) {
		const rawExtended = extendedMatch[1].trim().replace(/^"(.*)"$/, "$1")
		try {
			const decoded = decodeURIComponent(rawExtended)
			const clean = sanitizeFilename(decoded)
			if (clean) {
				return clean
			}
		} catch {
			// Fall back to plain filename parameter if percent-encoding is malformed.
		}
	}
	const quotedMatch = headerValue.match(/(?:^|;)\s*filename\s*=\s*"((?:\\.|[^"\\])*)"/i)
	if (quotedMatch?.[1]) {
		const unescaped = quotedMatch[1].replace(/\\(.)/g, "$1")
		const clean = sanitizeFilename(unescaped)
		if (clean) {
			return clean
		}
	}
	const plainMatch = headerValue.match(/(?:^|;)\s*filename\s*=\s*([^;\s]+)/i)
	if (plainMatch?.[1]) {
		const clean = sanitizeFilename(plainMatch[1])
		if (clean) {
			return clean
		}
	}
	return safeFallback
}

function sanitizeFilename(rawName) {
	const cleaned = String(rawName || "")
		.replace(/[\x00-\x1f\x7f]/g, "")
		.replace(/["<>:|?*]/g, "")
		.replace(/\\/g, "/")
		.split("/")
		.pop()
		?.trim()
		.replace(/^\.+/, "")
		.replace(/\.+$/, "")
		.trim()
	if (!cleaned || cleaned === "." || cleaned === "..") {
		return ""
	}
	return cleaned
}

function buildHeaders(extra = {}) {
	const headers = {
		Accept: "application/json",
		...extra,
	}
	const csrfToken = getCsrfToken()
	if (csrfToken) {
		headers["X-Frappe-CSRF-Token"] = csrfToken
	}
	return headers
}

async function requestMethod(method, init) {
	const response = await fetch(`/api/method/${method}`, {
		method: "POST",
		credentials: "same-origin",
		...init,
	})

	const payload = await parseJsonSafely(response)
	if (!response.ok || (payload?.exc_type && payload.message === undefined)) {
		throw buildApiError(response.status, response.statusText, payload)
	}
	return payload && Object.hasOwn(payload, "message") ? payload.message : payload
}

function getCsrfToken() {
	const bootToken =
		typeof window !== "undefined" ? window.boot?.csrf_token : undefined
	if (isValidToken(bootToken)) {
		return bootToken
	}
	return readCookie(CSRF_COOKIE)
}

function readCookie(name) {
	if (typeof document === "undefined" || !document.cookie) {
		return null
	}
	const parts = `; ${document.cookie}`.split(`; ${name}=`)
	if (parts.length < 2) {
		return null
	}
	const raw = parts.pop().split(";").shift() || ""
	const decoded = decodeURIComponent(raw.trim())
	return isValidToken(decoded) ? decoded : null
}

function isValidToken(token) {
	return typeof token === "string" && !INVALID_CSRF_VALUES.has(token.trim())
}

async function parseJsonSafely(response) {
	try {
		return await response.json()
	} catch {
		return null
	}
}

function buildApiError(status, statusText, payload) {
	const message = extractErrorMessage(payload, status, statusText)
	const error = new Error(message)
	error.status = status
	error.exc_type = payload?.exc_type || null
	return error
}

function extractErrorMessage(payload, status, statusText) {
	const serverMessage = extractServerMessage(payload?._server_messages)
	if (serverMessage) {
		return serverMessage
	}
	if (typeof payload?.message === "string" && payload.message.trim()) {
		return stripTags(payload.message)
	}
	if (typeof payload?.exception === "string" && payload.exception.trim()) {
		const cleaned = payload.exception.replace(/^[\w.]+:\s*/, "")
		if (cleaned.trim()) {
			return stripTags(cleaned)
		}
	}
	if (statusText) {
		return `Permintaan gagal (${status} ${statusText}).`
	}
	return `Permintaan gagal (${status}).`
}

function extractServerMessage(raw) {
	if (typeof raw !== "string" || !raw.trim()) {
		return null
	}
	try {
		const entries = JSON.parse(raw)
		if (!Array.isArray(entries) || entries.length === 0) {
			return null
		}
		const first = typeof entries[0] === "string" ? JSON.parse(entries[0]) : entries[0]
		if (typeof first?.message === "string" && first.message.trim()) {
			return stripTags(first.message)
		}
		return null
	} catch {
		return null
	}
}

function stripTags(value) {
	return String(value).replace(/<[^>]+>/g, "").trim()
}
