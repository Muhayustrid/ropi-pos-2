const MESSAGES = {
	"app.defaultName": "ROPI POS 2",
	"app.tagline": "Sistem kasir & operasional outlet mandiri",
	"login.title": "Masuk ke {app}",
	"login.subtitle": "Akses sistem kasir dan operasional outlet Anda",
	"login.usernameLabel": "Username atau Email",
	"login.usernamePlaceholder": "Masukkan username atau email",
	"login.usernameRequired": "Username atau email wajib diisi.",
	"login.passwordLabel": "Kata Sandi",
	"login.passwordPlaceholder": "Masukkan kata sandi",
	"login.passwordRequired": "Kata sandi wajib diisi.",
	"login.showPassword": "Tampilkan kata sandi",
	"login.hidePassword": "Sembunyikan kata sandi",
	"login.rememberMe": "Ingat username di perangkat ini",
	"login.submit": "Masuk",
	"login.submitting": "Sedang masuk…",
	"login.failed": "Gagal masuk. Periksa kembali akun Anda dan coba lagi.",
	"placeholder.body": "Halaman ini sedang disiapkan dan akan tersedia pada fase berikutnya.",
	"placeholder.backToCashier": "Kembali ke Kasir",
}

const DATE_TIME_FORMATTER = new Intl.DateTimeFormat("id-ID", {
	day: "2-digit",
	month: "short",
	year: "numeric",
	hour: "2-digit",
	minute: "2-digit",
})

export function t(key, params = {}) {
	const template = MESSAGES[key]
	if (!template) {
		return key
	}
	return template.replace(/\{(\w+)\}/g, (_match, name) =>
		params[name] === undefined || params[name] === null ? "" : String(params[name]),
	)
}

export function formatRupiah(value) {
	const numeric = Number(value)
	if (!Number.isFinite(numeric)) {
		return "Rp 0"
	}
	const rounded = Math.round(numeric)
	if (rounded === 0) {
		return "Rp 0"
	}
	const sign = rounded < 0 ? "-" : ""
	const digits = Math.abs(rounded)
		.toString()
		.replace(/\B(?=(\d{3})+(?!\d))/g, ".")
	return `${sign}Rp ${digits}`
}

export function formatDateTime(value) {
	if (!value) {
		return ""
	}
	const date = value instanceof Date ? value : new Date(value)
	if (Number.isNaN(date.getTime())) {
		return ""
	}
	return DATE_TIME_FORMATTER.format(date).replace(/\u00a0/g, " ")
}
