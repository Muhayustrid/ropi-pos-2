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
	window.addEventListener("load", () => {
		navigator.serviceWorker
			.register("/ropi-pos-2-sw.js", { scope: "/ropi-pos-2" })
			.catch(() => {
				// Offline SW registration failure must not break online POS usage.
			})
	})
}
