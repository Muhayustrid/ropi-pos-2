const CSRF_COOKIE = "csrf_token"
const INVALID_CSRF_VALUES = new Set(["", "None", "{{ csrf_token }}"])

/**
 * Calls a Frappe whitelisted method using POST JSON, session cookies, and CSRF header.
 */
export async function callMethod(method, args = {}) {
	const headers = {
		Accept: "application/json",
		"Content-Type": "application/json",
	}
	const csrfToken = getCsrfToken()
	if (csrfToken) {
		headers["X-Frappe-CSRF-Token"] = csrfToken
	}

	const response = await fetch(`/api/method/${method}`, {
		method: "POST",
		credentials: "same-origin",
		headers,
		body: JSON.stringify(args ?? {}),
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
