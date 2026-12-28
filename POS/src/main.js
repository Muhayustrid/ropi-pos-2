import { createApp } from "vue"
import { createPinia } from "pinia"
import "@fontsource-variable/plus-jakarta-sans"
import "./styles/tailwind.css"
import "./styles/app.css"
import "./styles/posnext.css"
import "./styles/cashier.css"
import "./styles/salesPages.css"
import "./styles/native-mobile.css"
import "./styles/cashier-v2.css"
import "./styles/pos2-motion.css"
import App from "./App.vue"
import { createAppRouter } from "./router"
import { isNativeAndroid } from "./utils/native/nativeApp"

const app = createApp(App)
const pinia = createPinia()
const router = createAppRouter()

app.use(pinia)
app.use(router)
app.mount("#app")

if (
	import.meta.env.PROD &&
	!isNativeAndroid() &&
	typeof navigator !== "undefined" &&
	"serviceWorker" in navigator
) {
	const SW_RELOAD_KEY = "ropi-pos-2-sw-reloaded-script"
	let hadController = Boolean(navigator.serviceWorker.controller)
	let reloadScheduled = false

	navigator.serviceWorker.addEventListener("controllerchange", () => {
		if (!hadController) {
			hadController = true
			return
		}
		if (reloadScheduled) {
			return
		}
		// Never interrupt an active modal or form sheet while a user is editing.
		if (
			document.querySelector(
				".form-page-sheet, .cashier-modal-backdrop, .slide-drawer-backdrop",
			)
		) {
			return
		}
		const activeUrl = navigator.serviceWorker.controller?.scriptURL || "updated"
		try {
			if (sessionStorage.getItem(SW_RELOAD_KEY) === activeUrl) {
				return
			}
			sessionStorage.setItem(SW_RELOAD_KEY, activeUrl)
		} catch {
			// Ignore private browsing storage restrictions.
		}
		reloadScheduled = true
		window.location.reload()
	})

	window.addEventListener("load", () => {
		navigator.serviceWorker
			.register("/ropi-pos-2-sw.js", { scope: "/ropi-pos-2" })
			.then((reg) => {
				reg.update().catch(() => {})
				document.addEventListener("visibilitychange", () => {
					if (document.visibilityState === "visible") {
						reg.update().catch(() => {})
					}
				})
			})
			.catch(() => {
				// Offline SW registration failure must not break online POS usage.
			})
	})
}
