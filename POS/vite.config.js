import path from "node:path"
import { promises as fs } from "node:fs"
import { fileURLToPath } from "node:url"
import vue from "@vitejs/plugin-vue"
import { defineConfig } from "vite"
import { VitePWA } from "vite-plugin-pwa"

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const ASSET_BASE = "/assets/ropi_pos_2/pos/"
const OUT_DIR = path.resolve(__dirname, "../ropi_pos_2/public/pos")
const WWW_HTML_PATH = path.resolve(__dirname, "../ropi_pos_2/www/ropi-pos-2.html")

const BOOT_SCRIPT_BLOCK = `  <script>
    window.boot = {{ boot | tojson }};
  </script>`

/**
 * Rewrites relative precache URLs (and workbox runtime imports if not inlined)
 * in the built sw.js to absolute /assets/ropi_pos_2/pos/ paths because Frappe
 * serves the service worker from /ropi-pos-2-sw.js with scope "/ropi-pos-2".
 */
function ropiPos2SwPathFixPlugin() {
	const swFile = path.join(OUT_DIR, "sw.js")
	return {
		name: "ropi-pos-2-sw-path-fix",
		apply: "build",
		closeBundle: {
			sequential: true,
			order: "post",
			async handler() {
				let source = await fs.readFile(swFile, "utf8")
				source = source.replaceAll(
					'define(["./workbox-',
					`define(["${ASSET_BASE}workbox-`,
				)
				const listStart = source.indexOf('[{url:"')
				if (
					listStart === -1 ||
					!source.slice(listStart, listStart + 256).includes('revision:"')
				) {
					throw new Error(
						"ropi-pos-2-sw-path-fix: precache manifest not found in generated sw.js",
					)
				}
				const listEnd = source.indexOf("])", listStart)
				if (listEnd === -1) {
					throw new Error(
						"Unable to locate precache manifest array in sw.js",
					)
				}
				const manifest = source.slice(listStart, listEnd + 1)
				const fixedManifest = manifest.replace(
					/(url:")([^"/][^"]*)(")/g,
					(_match, prefix, url, suffix) => `${prefix}${ASSET_BASE}${url}${suffix}`,
				)
				source =
					source.slice(0, listStart) + fixedManifest + source.slice(listEnd + 1)
				await fs.writeFile(swFile, source, "utf8")
			},
		},
	}
}

/**
 * Copies the built index.html into Frappe's www/ropi-pos-2.html template and
 * injects the Jinja window.boot block expected by ropi_pos_2/www/ropi_pos_2.py.
 */
function ropiPos2WwwHtmlPlugin() {
	const builtIndex = path.join(OUT_DIR, "index.html")
	return {
		name: "ropi-pos-2-www-html",
		apply: "build",
		closeBundle: {
			sequential: true,
			order: "post",
			async handler() {
				const html = await fs.readFile(builtIndex, "utf8")
				if (!html.includes("</body>")) {
					throw new Error("ropi-pos-2-www-html: missing </body> in built index.html")
				}
				const templated = html.replace("</body>", `${BOOT_SCRIPT_BLOCK}\n</body>`)
				await fs.mkdir(path.dirname(WWW_HTML_PATH), { recursive: true })
				await fs.writeFile(WWW_HTML_PATH, templated, "utf8")
			},
		},
	}
}

export default defineConfig({
	base: ASSET_BASE,
	plugins: [
		vue(),
		VitePWA({
			registerType: "autoUpdate",
			injectRegister: false,
			manifest: {
				name: "ROPI POS 2",
				short_name: "ROPI POS 2",
				description: "Sistem kasir dan operasional outlet mandiri ROPI POS 2",
				theme_color: "#0070cc",
				background_color: "#f7f9fc",
				display: "standalone",
				scope: "/ropi-pos-2",
				start_url: "/ropi-pos-2",
			},
			workbox: {
				globPatterns: ["**/*.{js,css,html,ico,png,svg,woff,woff2,ttf}"],
				maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
				inlineWorkboxRuntime: true,
				navigateFallback: null,
				navigateFallbackDenylist: [/^\/api/, /^\/app/, /^\/desk/],
				runtimeCaching: [
					{
						urlPattern: /\/api\/.*/i,
						handler: "NetworkOnly",
					},
				],
			},
		}),
		ropiPos2SwPathFixPlugin(),
		ropiPos2WwwHtmlPlugin(),
	],
	build: {
		outDir: OUT_DIR,
		emptyOutDir: true,
	},
	resolve: {
		alias: {
			"@": path.resolve(__dirname, "src"),
		},
	},
	server: {
		allowedHosts: true,
		port: 5174,
		proxy: {
			"^/(api|assets|files)": {
				target: "http://127.0.0.1:8006",
				changeOrigin: true,
				secure: false,
			},
		},
	},
})
