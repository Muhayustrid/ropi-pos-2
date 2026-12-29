const ESC = 0x1b
const GS = 0x1d
const LF = 0x0a
const BASE64_CHUNK_SIZE = 0x2000
const RASTER_BAND_ROWS = 128
const DOTS_PER_MM = 8
const RECEIPT_LOGO_MM = 14
const LOGO_DECODE_TIMEOUT_MS = 600
const LOGO_THRESHOLD = 128

const ALIGN_CODES = {
	left: 0x00,
	center: 0x01,
	right: 0x02,
}

const ASCII_REPLACEMENTS = [
	[/[\u2014\u2013\u2212]/g, "-"],
	[/[\u00b7\u2022]/g, "."],
	[/[\u201c\u201d\u201e\u201f]/g, '"'],
	[/[\u2018\u2019\u201a\u201b]/g, "'"],
	[/[\u00a0\u202f\u2007]/g, " "],
	[/\u2026/g, "..."],
	[/\u00d7/g, "x"],
	[/\u00f7/g, "/"],
	[/\u00b1/g, "+/-"],
]

const logoRasterCache = new Map()

export function columnsForPaper(paperWidth) {
	return paperWidth === "80mm" ? 48 : 32
}

export function dotsForPaper(paperWidth) {
	return paperWidth === "80mm" ? 576 : 384
}

export function sanitizeAscii(text) {
	if (text === null || text === undefined) {
		return ""
	}
	let out = String(text)
	for (const [pattern, replacement] of ASCII_REPLACEMENTS) {
		out = out.replace(pattern, replacement)
	}
	out = out
		.normalize("NFD")
		.replace(/[\u0300-\u036f]/g, "")
		.replace(/\r\n?/g, "\n")
		.replace(/\t/g, " ")
		// Strip non-printable control characters while preserving newline boundaries.
		.replace(/[\x00-\x09\x0b\x0c\x0e-\x1f\x7f]/g, "")
		.replace(/[^\x20-\x7e\n]/g, "")
	return out
}

export function wrapText(text, cols = 32) {
	const width = normalizeCols(cols)
	const clean = sanitizeAscii(text)
	if (!clean) {
		return [""]
	}

	const lines = []
	for (const paragraph of clean.split("\n")) {
		const trimmed = paragraph.trim()
		if (!trimmed) {
			lines.push("")
			continue
		}
		let current = ""
		for (const word of trimmed.split(/\s+/)) {
			if (!current) {
				pushWord(word, width, lines, (next) => {
					current = next
				})
			} else if (current.length + 1 + word.length <= width) {
				current += ` ${word}`
			} else {
				lines.push(current)
				current = ""
				pushWord(word, width, lines, (next) => {
					current = next
				})
			}
		}
		if (current) {
			lines.push(current)
		}
	}
	return lines
}

export function formatTwoColumn(left, right, cols = 32) {
	const width = normalizeCols(cols)
	const cleanLeft = sanitizeAscii(left).replace(/\n+/g, " ").trim()
	const cleanRight = sanitizeAscii(right).replace(/\n+/g, " ").trim()

	if (cleanRight.length >= width) {
		return [...wrapText(cleanLeft, width), ...wrapText(cleanRight, width)]
	}
	if (cleanLeft.length + 1 + cleanRight.length <= width) {
		const gap = width - cleanLeft.length - cleanRight.length
		return [`${cleanLeft}${" ".repeat(gap)}${cleanRight}`]
	}

	const wrappedLeft = wrapText(cleanLeft, width)
	const lastLine = wrappedLeft[wrappedLeft.length - 1] || ""
	if (lastLine.length + 1 + cleanRight.length <= width) {
		const gap = width - lastLine.length - cleanRight.length
		wrappedLeft[wrappedLeft.length - 1] = `${lastLine}${" ".repeat(gap)}${cleanRight}`
		return wrappedLeft
	}
	wrappedLeft.push(cleanRight.padStart(width, " "))
	return wrappedLeft
}

/**
 * Mirrors pos_next leftRight(): keeps `right` flush right on the FIRST line
 * and wraps long `left` text indented by `indent` so wrapped item names stay
 * aligned under the name and never run underneath the price column.
 */
export function formatLeftRightIndented(left, right, cols = 32, indent = 0) {
	const width = normalizeCols(cols)
	const cleanLeft = sanitizeAscii(left).replace(/\n+/g, " ").trimEnd()
	const cleanRight = sanitizeAscii(right).replace(/\n+/g, " ").trim()
	const safeIndent = Math.max(0, Math.min(Math.floor(Number(indent) || 0), width - 4))
	const firstColWidth = Math.max(1, cleanRight ? width - cleanRight.length - 1 : width)

	if (!cleanRight && cleanLeft.length <= width) {
		return [cleanLeft]
	}

	const firstLines = wrapPreservingLeadingIndent(cleanLeft, firstColWidth)
	const head = cleanRight
		? `${firstLines[0].padEnd(width - cleanRight.length, " ")}${cleanRight}`
		: firstLines[0]
	const out = [head]
	const remainder = firstLines.slice(1).join(" ").trim()
	if (remainder) {
		const contWidth = Math.max(1, firstColWidth - safeIndent)
		for (const line of wrapText(remainder, contWidth)) {
			out.push(`${" ".repeat(safeIndent)}${line}`)
		}
	}
	return out
}

/**
 * Encodes a binarized RGBA ImageData buffer as ESC/POS GS v 0 raster bytes
 * in 128-row bands (compatible with iMin, Epson, RPP, and RawBT printers).
 */
export function escRaster(image) {
	const { width, height, data } = image || {}
	if (!(width > 0) || !(height > 0) || !data) {
		return []
	}
	const bytesPerRow = Math.ceil(width / 8)
	const out = []
	for (let top = 0; top < height; top += RASTER_BAND_ROWS) {
		const rows = Math.min(RASTER_BAND_ROWS, height - top)
		out.push(
			GS,
			0x76,
			0x30,
			0x00,
			bytesPerRow & 0xff,
			(bytesPerRow >> 8) & 0xff,
			rows & 0xff,
			(rows >> 8) & 0xff,
		)
		for (let y = top; y < top + rows; y += 1) {
			const rowStart = y * width * 4
			for (let bx = 0; bx < bytesPerRow; bx += 1) {
				let byte = 0
				for (let bit = 0; bit < 8; bit += 1) {
					const x = bx * 8 + bit
					if (x >= width) continue
					const idx = rowStart + x * 4
					if (data[idx + 3] !== 0 && data[idx] < LOGO_THRESHOLD) {
						byte |= 0x80 >> bit
					}
				}
				out.push(byte)
			}
		}
	}
	return out
}

/**
 * Loads and binarizes the receipt logo centered on a full-width paper canvas.
 * Returns null gracefully when canvas/Image decoding is unavailable (e.g. jsdom).
 */
export function loadLogoRaster(src, paperWidth = "58mm") {
	if (!src || !canRenderCanvas2d()) {
		return Promise.resolve(null)
	}
	const paperDots = dotsForPaper(paperWidth)
	const widthDots = Math.min(paperDots, RECEIPT_LOGO_MM * DOTS_PER_MM)
	const cacheKey = `${src}::${widthDots}::${paperDots}`
	if (logoRasterCache.has(cacheKey)) {
		return logoRasterCache.get(cacheKey)
	}

	const task = new Promise((resolve) => {
		let settled = false
		const finish = (value) => {
			if (settled) return
			settled = true
			clearTimeout(timer)
			if (!value) {
				logoRasterCache.delete(cacheKey)
			}
			resolve(value)
		}
		const timer = setTimeout(() => finish(null), LOGO_DECODE_TIMEOUT_MS)
		try {
			const img = new Image()
			img.crossOrigin = "anonymous"
			const renderToCanvas = () => {
				try {
					if (!img.naturalWidth || !img.naturalHeight) {
						finish(null)
						return
					}
					const height = Math.max(
						1,
						Math.round((img.naturalHeight / img.naturalWidth) * widthDots),
					)
					const canvas = document.createElement("canvas")
					canvas.width = paperDots
					canvas.height = height
					const ctx = canvas.getContext("2d")
					if (!ctx) {
						finish(null)
						return
					}
					ctx.fillStyle = "#ffffff"
					ctx.fillRect(0, 0, canvas.width, height)
					ctx.drawImage(
						img,
						Math.floor((canvas.width - widthDots) / 2),
						0,
						widthDots,
						height,
					)
					const imageData = ctx.getImageData(0, 0, canvas.width, height)
					binarizeImageData(imageData)
					finish(imageData)
				} catch {
					finish(null)
				}
			}
			img.onload = renderToCanvas
			img.onerror = () => finish(null)
			img.src = src
			if (img.complete && img.naturalWidth > 0) {
				renderToCanvas()
			}
		} catch {
			finish(null)
		}
	})
	logoRasterCache.set(cacheKey, task)
	return task
}

export class EscPosBuilder {
	constructor() {
		this.bytes = []
	}

	init() {
		this.bytes.push(ESC, 0x40)
		return this
	}

	align(mode = "left") {
		const code = ALIGN_CODES[mode] ?? ALIGN_CODES.left
		this.bytes.push(ESC, 0x61, code)
		return this
	}

	bold(on = true) {
		this.bytes.push(ESC, 0x45, on ? 0x01 : 0x00)
		return this
	}

	doubleSize(on = true) {
		this.bytes.push(GS, 0x21, on ? 0x11 : 0x00)
		return this
	}

	doubleHeight(on = true) {
		this.bytes.push(GS, 0x21, on ? 0x01 : 0x00)
		return this
	}

	raster(imageData) {
		const encoded = escRaster(imageData)
		for (let i = 0; i < encoded.length; i += 1) {
			this.bytes.push(encoded[i])
		}
		return this
	}

	textLine(text = "") {
		const clean = sanitizeAscii(text)
		for (let i = 0; i < clean.length; i += 1) {
			this.bytes.push(clean.charCodeAt(i))
		}
		this.bytes.push(LF)
		return this
	}

	wrappedLines(text, cols = 32) {
		for (const line of wrapText(text, cols)) {
			this.textLine(line)
		}
		return this
	}

	twoColumn(left, right, cols = 32) {
		for (const line of formatTwoColumn(left, right, cols)) {
			this.textLine(line)
		}
		return this
	}

	leftRight(left, right, cols = 32, indent = 0) {
		for (const line of formatLeftRightIndented(left, right, cols, indent)) {
			this.textLine(line)
		}
		return this
	}

	divider(char = "-", cols = 32) {
		const width = normalizeCols(cols)
		const sanitized = sanitizeAscii(char).replace(/\n/g, "")
		const glyph = sanitized ? sanitized[0] : "-"
		return this.textLine(glyph.repeat(width))
	}

	feedDots(dots = 24) {
		let left = Math.max(0, Math.round(Number(dots) || 0))
		while (left > 0) {
			const n = Math.min(255, left)
			this.bytes.push(ESC, 0x4a, n)
			left -= n
		}
		return this
	}

	feed(lines = 3) {
		const count = Math.max(0, Math.floor(Number(lines) || 0))
		for (let i = 0; i < count; i += 1) {
			this.bytes.push(LF)
		}
		return this
	}

	cut() {
		this.bytes.push(GS, 0x56, 0x42, 0x00)
		return this
	}

	build() {
		return new Uint8Array(this.bytes)
	}
}

export function toBase64(bytes) {
	const data = bytes instanceof Uint8Array ? bytes : new Uint8Array(bytes || 0)
	if (typeof globalThis.btoa === "function") {
		let binary = ""
		for (let offset = 0; offset < data.length; offset += BASE64_CHUNK_SIZE) {
			const chunk = data.subarray(offset, offset + BASE64_CHUNK_SIZE)
			binary += String.fromCharCode.apply(null, chunk)
		}
		return globalThis.btoa(binary)
	}
	return Buffer.from(data).toString("base64")
}

function normalizeCols(cols) {
	const parsed = Math.floor(Number(cols) || 32)
	return parsed > 0 ? parsed : 32
}

function pushWord(word, width, lines, setCurrent) {
	if (word.length <= width) {
		setCurrent(word)
		return
	}
	let remaining = word
	while (remaining.length > width) {
		lines.push(remaining.slice(0, width))
		remaining = remaining.slice(width)
	}
	setCurrent(remaining)
}

function wrapPreservingLeadingIndent(text, width) {
	const leadingMatch = String(text || "").match(/^ +/)
	const leading = leadingMatch ? leadingMatch[0] : ""
	const trimmed = String(text || "").trim()
	if (!trimmed) {
		return [""]
	}
	if (leading.length + trimmed.length <= width) {
		return [`${leading}${trimmed}`]
	}
	const innerWidth = Math.max(1, width - leading.length)
	const wrapped = wrapText(trimmed, innerWidth)
	return wrapped.map((line, idx) => (idx === 0 ? `${leading}${line}` : line))
}

function binarizeImageData(imageData) {
	const { data } = imageData
	for (let i = 0; i < data.length; i += 4) {
		const lum = Math.round(0.299 * data[i] + 0.587 * data[i + 1] + 0.114 * data[i + 2])
		const v = lum < LOGO_THRESHOLD ? 0 : 255
		data[i] = v
		data[i + 1] = v
		data[i + 2] = v
	}
}

function canRenderCanvas2d() {
	if (
		typeof Image === "undefined" ||
		typeof document === "undefined" ||
		typeof document.createElement !== "function"
	) {
		return false
	}
	if (typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent || "")) {
		return false
	}
	try {
		const probe = document.createElement("canvas")
		return Boolean(probe && typeof probe.getContext === "function" && probe.getContext("2d"))
	} catch {
		return false
	}
}
