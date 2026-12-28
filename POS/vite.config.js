import crypto from "node:crypto"
import path from "node:path"
import { promises as fs } from "node:fs"
import { fileURLToPath } from "node:url"
import vue from "@vitejs/plugin-vue"
import { defineConfig } from "vite"
import { VitePWA } from "vite-plugin-pwa"

const __dirname = path.dirname(fileURLToPath(import.meta.url))
const isApkBuild = process.env.ROPI_POS2_APK_BUILD === "1"
const ASSET_BASE = "/assets/ropi_pos_2/pos/"
const OUT_DIR = path.resolve(__dirname, "../ropi_pos_2/public/pos")
const APK_OUT_DIR = path.resolve(
	__dirname,
	process.env.ROPI_POS2_OTA_OUT_DIR ||
		"../android-capacitor/app/build/generated/vue/public",
)
const WWW_HTML_PATH = path.resolve(__dirname, "../ropi_pos_2/www/ropi-pos-2.html")
const APK_CSP =
	"default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; media-src 'self' blob:; font-src 'self' data:; connect-src 'self'; worker-src 'self' blob:; frame-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"

const BOOT_SCRIPT_BLOCK = `  <script>
    window.boot = {{ boot | tojson }};
  </script>`

/**
 * Injects a strict Content-Security-Policy meta tag into Capacitor APK/OTA HTML builds.
 */
function ropiPos2ApkCspPlugin() {
	return {
		name: "ropi-pos-2-apk-csp",
		apply: "build",
		transformIndexHtml: {
			order: "pre",
			handler(html) {
				if (!html.includes("<head>")) {
					throw new Error("ropi-pos-2-apk-csp: missing <head> in index.html")
				}
				return html.replace(
					"<head>",
					`<head>\n  <meta http-equiv="Content-Security-Policy" content="${APK_CSP}" />`,
				)
			},
		},
	}
}

/**
 * Writes deterministic ota-version.json containing a SHA-256 hash over sorted
 * emitted bundle files so native Android skips redundant OTA downloads.
 */
function ropiPos2OtaVersionPlugin(targetDir) {
	return {
		name: "ropi-pos-2-ota-version",
		apply: "build",
		closeBundle: {
			sequential: true,
			order: "post",
			async handler() {
				const entries = []
				async function walk(dir, prefix = "") {
					const items = await fs.readdir(dir, { withFileTypes: true })
					for (const item of items) {
						const rel = prefix ? `${prefix}/${item.name}` : item.name
						const full = path.join(dir, item.name)
						if (item.isDirectory()) {
							await walk(full, rel)
						} else if (item.isFile() && rel !== "ota-version.json") {
							entries.push({ rel, full })
						}
					}
				}
				await walk(targetDir)
				entries.sort((a, b) => (a.rel < b.rel ? -1 : a.rel > b.rel ? 1 : 0))
				const hasher = crypto.createHash("sha256")
				for (const entry of entries) {
					hasher.update(`${entry.rel}\n`)
					hasher.update(await fs.readFile(entry.full))
					hasher.update("\n")
				}
				const contentHash = hasher.digest("hex")
				await fs.writeFile(
					path.join(targetDir, "ota-version.json"),
					`${JSON.stringify({ content_hash: contentHash }, null, 2)}\n`,
					"utf8",
				)
			},
		},
	}
}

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
	// APK/OTA builds serve from https://ropi-pos-2.app/ with root asset paths;
	// MainActivity sets startPath "/ropi-pos-2/" to match Vue Router's history base.
	base: isApkBuild ? "/" : ASSET_BASE,
	plugins: isApkBuild
		? [vue(), ropiPos2ApkCspPlugin(), ropiPos2OtaVersionPlugin(APK_OUT_DIR)]
		: [
				vue(),
				VitePWA({
					registerType: "autoUpdate",
					injectRegister: false,
					manifest: {
						name: "ROPI POS 2",
						short_name: "ROPI POS 2",
						description: "Sistem kasir dan operasional outlet mandiri ROPI POS 2",
						lang: "id",
						theme_color: "#ffffff",
						background_color: "#f7f9fc",
						display: "standalone",
						scope: "/ropi-pos-2",
						start_url: "/ropi-pos-2",
						icons: [
							{
								src: `${ASSET_BASE}icons/icon-192.png`,
								sizes: "192x192",
								type: "image/png",
								purpose: "any",
							},
							{
								src: `${ASSET_BASE}icons/icon-512.png`,
								sizes: "512x512",
								type: "image/png",
								purpose: "any",
							},
							{
								src: `${ASSET_BASE}icons/icon-maskable-512.png`,
								sizes: "512x512",
								type: "image/png",
								purpose: "maskable",
							},
						],
					},
					workbox: {
						globPatterns: ["**/*.{js,css,html,ico,png,svg,woff,woff2,ttf}"],
						maximumFileSizeToCacheInBytes: 4 * 1024 * 1024,
						inlineWorkboxRuntime: true,
						cleanupOutdatedCaches: true,
						skipWaiting: true,
						clientsClaim: true,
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
		outDir: isApkBuild ? APK_OUT_DIR : OUT_DIR,
		emptyOutDir: true,
		...(isApkBuild ? { target: "es2020" } : {}),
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
