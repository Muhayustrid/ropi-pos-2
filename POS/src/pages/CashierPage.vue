<template>
	<div class="cashier-page">
		<div v-if="!activeOutlet" class="cashier-empty-outlet" data-cashier-empty-outlet>
			<EmptyState
				icon="storefront"
				:title="t('cashier.noOutletTitle')"
				:message="t('cashier.noOutletBody')"
			/>
		</div>

		<div v-else class="cashier-layout" :inert="shiftGateLocked || undefined">
			<NoticeBanner
				v-if="notice.message"
				:type="notice.type"
				:message="notice.message"
				@close="clearNotice"
			/>

			<NoticeBanner
				v-if="stockNotice"
				type="warning"
				data-cashier-stock-notice
				:message="stockNotice"
				@close="stockNotice = ''"
			/>

			<section class="cashier-catalog-col">

				<div class="catalog-toolbar">
					<div class="catalog-search-wrap">
						<span class="ms catalog-search-icon" aria-hidden="true">search</span>
						<input
							v-model="searchQuery"
							type="search"
							enterkeyhint="search"
							class="form-input catalog-search-input"
							data-cashier-search
							:aria-label="t('cashier.searchLabel')"
							:placeholder="t('cashier.searchPlaceholder')"
							@keydown.enter.prevent="handleSearchEnter"
						/>
						<button
							v-if="searchQuery"
							type="button"
							class="catalog-search-clear"
							:aria-label="t('cashier.clearSearch')"
							@click="searchQuery = ''"
						>
							<span class="ms" aria-hidden="true">close</span>
						</button>
					</div>

					<div
						ref="viewToggleRef"
						class="catalog-view-toggle"
						:class="{ 'has-indicator': viewIndicator.visible.value }"
						role="group"
						:aria-label="t('cashier.viewModeLabel')"
					>
						<span
							v-show="viewIndicator.visible.value"
							class="catalog-view-indicator"
							:class="{ 'is-ready': viewIndicator.ready.value }"
							:style="viewIndicator.style.value"
							aria-hidden="true"
						/>
						<button
							type="button"
							class="catalog-view-btn"
							:class="{ active: viewMode === 'grid' }"
							data-view-grid
							:aria-label="t('cashier.viewGrid')"
							:aria-pressed="String(viewMode === 'grid')"
							@click="viewMode = 'grid'"
						>
							<span class="ms" aria-hidden="true">grid_view</span>
						</button>
						<button
							type="button"
							class="catalog-view-btn"
							:class="{ active: viewMode === 'list' }"
							data-view-list
							:aria-label="t('cashier.viewList')"
							:aria-pressed="String(viewMode === 'list')"
							@click="viewMode = 'list'"
						>
							<span class="ms" aria-hidden="true">view_list</span>
						</button>
					</div>
				</div>

				<div
					ref="categoryStripRef"
					class="catalog-categories"
					:class="{ 'has-indicator': categoryIndicator.visible.value }"
					role="group"
					:aria-label="t('cashier.categoryFilterLabel')"
				>
					<span
						v-show="categoryIndicator.visible.value"
						class="catalog-category-indicator"
						:class="{ 'is-ready': categoryIndicator.ready.value }"
						:style="categoryIndicator.style.value"
						aria-hidden="true"
					/>
					<button
						type="button"
						class="catalog-sort-btn"
						data-sort-toggle
						:aria-label="t('cashier.sortToggleAria', { order: sortLabel })"
						@click="toggleSort"
					>
						<span class="ms" aria-hidden="true">
							{{ sortDir === "asc" ? "arrow_upward" : "arrow_downward" }}
						</span>
						<span>{{ sortLabel }}</span>
					</button>
					<button
						type="button"
						class="catalog-cat-pill"
						:class="{ active: selectedCategory === 'ALL' }"
						data-category-pill="ALL"
						:aria-pressed="String(selectedCategory === 'ALL')"
						@click="selectedCategory = 'ALL'"
					>
						{{ t("cashier.categoryAll") }}
					</button>
					<button
						v-for="cat in displayCategories"
						:key="cat.name"
						type="button"
						class="catalog-cat-pill"
						:class="{ active: selectedCategory === cat.name }"
						:data-category-pill="cat.name"
						:aria-pressed="String(selectedCategory === cat.name)"
						@click="selectedCategory = cat.name"
					>
						{{ cat.category_name }}
					</button>
					<button
						v-if="packages.length"
						type="button"
						class="catalog-cat-pill"
						:class="{ active: selectedCategory === 'PACKAGE' }"
						data-category-pill="PACKAGE"
						:aria-pressed="String(selectedCategory === 'PACKAGE')"
						@click="selectedCategory = 'PACKAGE'"
					>
						{{ t("cashier.categoryPackage") }}
					</button>
				</div>

				<div class="catalog-scroll">
					<NoticeBanner
						v-if="catalogError"
						type="error"
						:inline="true"
						:dismissible="false"
						:message="catalogError"
						class="catalog-error-banner"
					/>
					<div v-if="catalogError" class="catalog-retry-wrap">
						<button
							type="button"
							class="btn btn-secondary catalog-retry-btn"
							@click="loadCatalog(activeOutlet)"
						>
							<span class="ms" aria-hidden="true">refresh</span>
							<span>{{ t("context.retry") }}</span>
						</button>
					</div>

					<div v-else-if="catalogLoading" class="catalog-state">
						{{ t("common.loading") }}
					</div>

					<EmptyState
						v-else-if="!products.length && !packages.length"
						icon="sell"
						:title="
							activePriceList
								? t('cashier.noPricedItemsTitle')
								: t('cashier.catalogNoItemsTitle')
						"
						:message="
							activePriceList
								? t('cashier.noPricedItemsBody')
								: t('cashier.catalogNoItemsBody')
						"
					>
						<template v-if="canManageCatalog" #action>
							<button
								v-if="activePriceList"
								type="button"
								class="btn btn-primary"
								data-open-price-lists-shortcut
								@click="navigateShortcut('/catalog/price-lists')"
							>
								{{ t("cashier.openPriceListsShortcut") }}
							</button>
							<button
								v-else
								type="button"
								class="btn btn-primary"
								data-open-products-shortcut
								@click="navigateShortcut('/catalog/products')"
							>
								{{ t("cashier.openProductsShortcut") }}
							</button>
						</template>
					</EmptyState>

					<EmptyState
						v-else-if="!filteredProducts.length && !filteredPackages.length"
						icon="search"
						:title="t('cashier.catalogEmptyTitle')"
						:message="t('cashier.catalogEmptyBody')"
					/>

					<div
						v-else
						class="catalog-items"
						:class="viewMode === 'list' ? 'is-list' : 'is-grid'"
						data-catalog-items
					>
						<button
							v-for="product in filteredProducts"
							:key="`prod-${product.name}`"
							type="button"
							class="catalog-card"
							:class="{ disabled: isProductDisabled(product) }"
							:data-product-card="product.name"
							:disabled="isProductDisabled(product)"
							@click="handleAddProduct(product, $event)"
						>
							<div class="catalog-card-media">
								<img
									v-if="product.image && !brokenImages[product.name]"
									:src="product.image"
									:alt="product.product_name"
									class="catalog-card-img"
									@error="markImageBroken(product.name)"
								/>
								<span v-else class="ms catalog-card-placeholder" aria-hidden="true">
									bakery_dining
								</span>
							</div>
							<div class="catalog-card-body">
								<strong class="catalog-card-name" data-product-name>
									{{ product.product_name }}
								</strong>
								<div class="catalog-card-price-row">
									<span class="catalog-card-price tabular-nums">
										{{ formatRupiah(product.price) }}
									</span>
								</div>
							</div>
							<span
								v-if="Number(product.track_stock) === 1"
								class="catalog-stock-badge tabular-nums"
								:class="stockBadgeClass(product)"
								data-stock-badge
							>
								{{ stockBadgeText(product) }}
							</span>
						</button>

						<button
							v-for="pkg in filteredPackages"
							:key="`pkg-${pkg.name}`"
							type="button"
							class="catalog-card is-package"
							:data-package-card="pkg.name"
							@click="openPackageBuilder(pkg)"
						>
							<div class="catalog-card-media">
								<img
									v-if="pkg.image && !brokenImages[`pkg:${pkg.name}`]"
									:src="pkg.image"
									:alt="pkg.package_name"
									class="catalog-card-img"
									@error="markImageBroken(`pkg:${pkg.name}`)"
								/>
								<span v-else class="ms catalog-card-placeholder" aria-hidden="true">
									shopping_bag
								</span>
							</div>
							<div class="catalog-card-body">
								<strong class="catalog-card-name">{{ pkg.package_name }}</strong>
								<div class="catalog-card-price-row">
									<span class="catalog-card-price tabular-nums">
										{{ formatRupiah(pkg.base_price) }}
									</span>
								</div>
							</div>
							<span class="catalog-pkg-badge">
								{{ t("cashier.packageBadge") }}
							</span>
						</button>
					</div>
				</div>
			</section>

			<Transition name="pn-fade">
				<div
					v-if="mobileCartOpen"
					ref="mobileBackdropRef"
					class="mobile-cart-backdrop"
					data-mobile-cart-backdrop
					aria-hidden="true"
					@click="mobileCartOpen = false"
				/>
			</Transition>

			<CashierCartPanel
				:outlet="activeOutlet"
				:outlet-info="outletInfo"
				:products="products"
				:packages="packages"
				:active-promos="activePromos"
				:manual-promos="manualPromos"
				:shift-disabled="shiftRequiredAndClosed"
				:can-manual-discount="canManualDiscount"
				:draft-count="draftCount"
				:saving-draft="savingDraft"
				:mobile-open="mobileCartOpen"
				:backdrop-el="mobileBackdropRef"
				@close-mobile="mobileCartOpen = false"
				@open-checkout="openCheckout"
				@open-drafts="draftsOpen = true"
				@save-draft="handleSaveDraft"
				@open-recovery="openRecoveryFromBar"
				@apply-promo="handleApplyPromo"
				@clear-promo="handleClearDiscount"
				@apply-coupon="handleApplyCoupon"
				@clear-coupon="handleClearDiscount"
				@apply-manual="handleApplyManual"
				@clear-manual="handleClearDiscount"
				@clear-cart="handleClearCart"
				@stock-blocked="handleStockBlocked"
			/>

			<button
				v-if="showMobileCartBar"
				type="button"
				class="mobile-cart-bar"
				data-mobile-cart-bar
				:aria-expanded="String(mobileCartOpen)"
				aria-controls="cashier-cart-panel"
				@click="mobileCartOpen = true"
			>
				<span class="mobile-bar-left">
					<span class="ms mobile-bar-icon" aria-hidden="true">shopping_cart</span>
					<span class="mobile-bar-summary">
						<span class="mobile-bar-count tabular-nums">
							{{ t("cashier.mobileBarItems", { count: formatQty(cart.itemCount) }) }}
						</span>
						<b class="mobile-bar-total tabular-nums">{{ formatRupiah(cartGrandTotal) }}</b>
					</span>
				</span>
				<span class="mobile-bar-action">{{ t("cashier.mobileBarAction") }}</span>
			</button>
		</div>

		<PackageBuilderDialog
			v-model:open="packageDialogOpen"
			:pkg="activePackage"
			@confirm="handlePackageConfirm"
		/>

		<CheckoutDialog
			:open="checkoutOpen"
			:outlet="activeOutlet"
			:outlet-info="outletInfo"
			:payment-methods="paymentMethods"
			:shift-disabled="shiftRequiredAndClosed"
			:initial-order="recoveredOrder"
			@update:open="handleCheckoutOpenChange"
			@completed="handleCheckoutCompleted"
			@needs-recovery="handleNeedsRecovery"
		/>

		<PendingRecoveryDialog
			:open="recoveryOpen"
			:outlet="activeOutlet"
			:attempt="recoveryAttempt"
			@update:open="handleRecoveryOpenChange"
			@recovered="handleRecovered"
			@cancelled="handleRecoveryCancelled"
		/>

		<DraftOrdersDialog
			v-model:open="draftsOpen"
			:outlet="activeOutlet"
			@load-draft="handleLoadDraft"
			@pay-draft="handlePayDraft"
			@changed="handleDraftCountChanged"
		/>

		<div v-if="shiftGateLocked" class="shift-inline-gate" data-shift-gate>
			<div class="shift-inline-card">
				<div class="shift-inline-icon" aria-hidden="true">
					<span class="ms">{{ occupiedDrawerShift ? "lock_clock" : "schedule" }}</span>
				</div>
				<h2 class="shift-inline-title">
					{{
						occupiedDrawerShift
							? t("cashier.shiftGateOccupiedTitle", {
									cashier: occupiedDrawerShift.cashier_name || occupiedDrawerShift.cashier,
								})
							: t("cashier.shiftGateTitle")
					}}
				</h2>
				<p v-if="occupiedDrawerShift" class="shift-inline-body">
					{{
						canJoinOccupiedShift
							? t("cashier.shiftGateOccupiedBody")
							: t("cashier.shiftGateOccupiedWaitBody")
					}}
				</p>
				<div class="shift-inline-actions">
					<button
						v-if="occupiedDrawerShift && canJoinOccupiedShift"
						type="button"
						class="btn btn-primary shift-inline-cta"
						data-join-shift-gate-btn
						:disabled="joiningShift"
						@click="handleJoinShiftFromGate"
					>
						<span class="ms" aria-hidden="true">lock_open</span>
						<span>{{ joiningShift ? t("shifts.joining") : t("shifts.joinShiftAction") }}</span>
					</button>
					<button
						v-else-if="!occupiedDrawerShift"
						type="button"
						class="btn btn-primary shift-inline-cta"
						data-open-shift-gate-btn
						@click="openShiftActionDialog"
					>
						<span class="ms" aria-hidden="true">play_arrow</span>
						<span>{{ t("cashier.shiftGateOpen") }}</span>
					</button>
					<button
						v-if="occupiedDrawerShift && canManageShift"
						type="button"
						class="btn btn-secondary shift-inline-cta"
						data-force-close-gate-btn
						@click="openForceCloseOccupiedShift"
					>
						<span>{{ t("shifts.forceCloseAction") }}</span>
					</button>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { routerKey } from "vue-router"
import { callMethod } from "@/api/client"
import CashierCartPanel from "@/components/cashier/CashierCartPanel.vue"
import CheckoutDialog from "@/components/cashier/CheckoutDialog.vue"
import DraftOrdersDialog from "@/components/cashier/DraftOrdersDialog.vue"
import PackageBuilderDialog from "@/components/cashier/PackageBuilderDialog.vue"
import PendingRecoveryDialog from "@/components/cashier/PendingRecoveryDialog.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import { useFlyToCart } from "@/composables/useFlyToCart"
import { useSlidingIndicator } from "@/composables/useSlidingIndicator"
import { useAuthStore } from "@/stores/auth"
import { useCartStore } from "@/stores/cart"
import { formatRupiah, t } from "@/utils/i18n"

const PREVIEW_DEBOUNCE_MS = 180

const router = inject(routerKey, null)
const auth = useAuthStore()
const cart = useCartStore()

const outletInfo = ref(null)
const categories = ref([])
const products = ref([])
const packages = ref([])
const paymentMethods = ref([])
const activePromos = ref([])
const manualPromos = ref([])
const activePriceList = ref(null)
const catalogLoading = ref(false)
const catalogError = ref("")

const searchQuery = ref("")
const selectedCategory = ref("ALL")
const viewMode = ref("grid")
const sortDir = ref("asc")
const viewToggleRef = ref(null)
const categoryStripRef = ref(null)
const brokenImages = ref({})
const flyToCart = useFlyToCart()

const viewIndicator = useSlidingIndicator(
	viewToggleRef,
	".catalog-view-btn.active",
	[viewMode],
)
const categoryIndicator = useSlidingIndicator(
	categoryStripRef,
	".catalog-cat-pill.active",
	[selectedCategory, () => categories.value.length, () => packages.value.length],
	{ trackHeight: true },
)
const mobileCartOpen = ref(false)
const mobileBackdropRef = ref(null)
const stockNotice = ref("")
const notice = ref({ type: "info", message: "" })

const packageDialogOpen = ref(false)
const activePackage = ref(null)
const checkoutOpen = ref(false)
const draftsOpen = ref(false)
const draftCount = ref(0)
const savingDraft = ref(false)
const joiningShift = ref(false)
const recoveredOrder = ref(null)
const recoveryOpen = ref(false)
const recoveryAttempt = ref(null)

let catalogSeq = 0
let previewTimer = null
let lastImmediatePreviewSig = ""
let shiftChangeCount = 0
let syncingShiftFromCatalog = false

const activeOutlet = computed(() => auth.activeOutlet?.name || "")
const canManageShift = computed(() => auth.hasCapability("can_join_shift"))
const canManageCatalog = computed(() => auth.hasCapability("can_manage_catalog"))
const hasPendingAttempt = computed(() =>
	Boolean(
		activeOutlet.value &&
			cart.pendingAttempt &&
			cart.pendingAttempt.outlet === activeOutlet.value,
	),
)
const occupiedDrawerShift = computed(() => {
	const openShift = auth.outletOpenShift
	if (!openShift || auth.activeShift) {
		return null
	}
	return openShift.outlet === activeOutlet.value ? openShift : null
})
const canJoinOccupiedShift = computed(() => canManageShift.value)
const canManualDiscount = computed(() => {
	if (canManageShift.value) {
		return true
	}
	return (
		Number(outletInfo.value?.allow_cashier_manual_discount) === 1 &&
		Number(outletInfo.value?.max_cashier_discount_pct) > 0
	)
})
const shiftRequiredAndClosed = computed(
	() => Number(outletInfo.value?.require_shift) === 1 && !auth.activeShift,
)
const shiftGateLocked = computed(
	() =>
		Boolean(activeOutlet.value) &&
		!catalogLoading.value &&
		!catalogError.value &&
		shiftRequiredAndClosed.value &&
		!recoveryOpen.value &&
		!auth.shiftDialog.open,
)
const showMobileCartBar = computed(
	() =>
		!shiftGateLocked.value &&
		(cart.itemCount > 0 || draftCount.value > 0 || hasPendingAttempt.value),
)
const allowNegativeStock = computed(
	() => Number(outletInfo.value?.allow_negative_stock) === 1,
)
const sortLabel = computed(() =>
	sortDir.value === "asc" ? t("cashier.sortAsc") : t("cashier.sortDesc"),
)
const cartGrandTotal = computed(() => Math.max(0, Math.round(Number(cart.displayTotal) || 0)))

const packageById = computed(() => {
	const map = new Map()
	for (const pkg of packages.value) {
		if (pkg?.name) {
			map.set(pkg.name, pkg)
		}
	}
	return map
})

const cartQtyByProduct = computed(() => {
	const totals = {}
	for (const line of cart.items) {
		const lineQty = Number(line.qty) || 0
		if (!lineQty) {
			continue
		}
		if (!line.is_package && line.product) {
			totals[line.product] = (totals[line.product] || 0) + lineQty
			continue
		}
		if (line.is_package && line.package) {
			const pkg = packageById.value.get(line.package)
			for (const item of pkg?.items || []) {
				if (item?.product) {
					const itemQty = (Number(item.qty) || 1) * lineQty
					totals[item.product] = (totals[item.product] || 0) + itemQty
				}
			}
			for (const opt of line.selected_options || []) {
				if (opt?.product) {
					totals[opt.product] = (totals[opt.product] || 0) + lineQty
				}
			}
		}
	}
	return totals
})

const displayCategories = computed(() => {
	if (!packages.value.length) {
		return categories.value
	}
	const categoriesWithProducts = new Set(
		products.value
			.filter((prod) => prod.is_active === undefined || Number(prod.is_active) !== 0)
			.map((prod) => prod.category),
	)
	return categories.value.filter(
		(cat) =>
			String(cat.category_name || "").trim().toLowerCase() !== "paket" ||
			categoriesWithProducts.has(cat.name),
	)
})

function hasValidPrice(value) {
	return value !== null && value !== undefined && value !== "" && Number.isFinite(Number(value))
}

const filteredProducts = computed(() => {
	if (selectedCategory.value === "PACKAGE") {
		return []
	}
	const q = searchQuery.value.trim().toLowerCase()
	const list = products.value.filter((product) => {
		if (product.is_active !== undefined && Number(product.is_active) === 0) {
			return false
		}
		if (!hasValidPrice(product.price)) {
			return false
		}
		if (selectedCategory.value !== "ALL" && product.category !== selectedCategory.value) {
			return false
		}
		if (!q) {
			return true
		}
		return (
			String(product.product_name || "").toLowerCase().includes(q) ||
			String(product.sku || "").toLowerCase().includes(q) ||
			String(product.barcode || "").toLowerCase().includes(q)
		)
	})
	return sortByName(list, "product_name")
})

const filteredPackages = computed(() => {
	if (selectedCategory.value !== "ALL" && selectedCategory.value !== "PACKAGE") {
		const inCategory = packages.value.filter(
			(pkg) => pkg.category === selectedCategory.value,
		)
		return filterAndSortPackages(inCategory)
	}
	return filterAndSortPackages(packages.value)
})

const previewSignature = computed(() =>
	JSON.stringify({
		outlet: activeOutlet.value,
		items: cart.items.map((line) => [
			line.is_package ? `pkg:${line.package}` : `prod:${line.product}`,
			line.qty,
			(line.selected_options || []).map((opt) => opt.name || `${opt.group_title}:${opt.product}`),
		]),
		customer: cart.customer || "",
		discountMode: cart.discountMode,
		selectedPromo: cart.selectedPromo,
		couponCode: cart.couponCode,
		manualDiscountType: cart.manualDiscountType,
		manualDiscountValue: cart.manualDiscountValue,
	}),
)

async function loadCatalog(outlet, { silent = false, syncShift = true } = {}) {
	if (!outlet) {
		catalogSeq += 1
		clearPreviewTimer()
		resetCatalogState()
		catalogLoading.value = false
		cart.setOutlet("")
		return
	}
	const seq = ++catalogSeq
	const shiftSnapshot = auth.activeShift
	const shiftRev = shiftChangeCount
	if (!silent) {
		clearPreviewTimer()
		lastImmediatePreviewSig = ""
		resetCatalogState()
		// Switch and clear cart synchronously before awaiting so OUT-1 items never preview under OUT-2.
		cart.setOutlet(outlet)
		catalogLoading.value = true
	}
	try {
		const res = await callMethod("ropi_pos_2.api.cashier.get_catalog", { outlet })
		if (seq !== catalogSeq) {
			return
		}
		outletInfo.value = res?.outlet ?? null
		activePriceList.value = res?.active_price_list ?? null
		categories.value = Array.isArray(res?.categories) ? res.categories : []
		products.value = Array.isArray(res?.products) ? res.products : []
		packages.value = Array.isArray(res?.packages) ? res.packages : []
		paymentMethods.value = Array.isArray(res?.payment_methods)
			? res.payment_methods
			: []
		activePromos.value = Array.isArray(res?.active_promos) ? res.active_promos : []
		manualPromos.value = Array.isArray(res?.manual_promos) ? res.manual_promos : []
		draftCount.value = Number(res?.draft_count || 0)
		if (res?.server_now) {
			auth.syncServerTime(res.server_now)
		}
		// Skip activeShift sync if AppShell opened/closed a shift while this fetch was in flight.
		if (
			syncShift &&
			auth.activeOutlet?.name === outlet &&
			auth.activeShift === shiftSnapshot &&
			shiftChangeCount === shiftRev
		) {
			syncingShiftFromCatalog = true
			try {
				auth.activeShift = res?.active_shift ?? null
			} finally {
				syncingShiftFromCatalog = false
			}
		}

		if (!silent && cart.pendingAttempt && cart.pendingAttempt.outlet === outlet) {
			recoveryAttempt.value = cart.pendingAttempt
			recoveryOpen.value = true
		}
		if (!silent) {
			await resumeQueryDraftIfRequested(outlet, seq)
		}
	} catch (error) {
		if (seq !== catalogSeq) {
			return
		}
		if (!silent) {
			catalogError.value = error?.message || t("cashier.catalogLoadFailed")
		}
	} finally {
		if (seq === catalogSeq && !silent) {
			catalogLoading.value = false
		}
	}
}

function resetCatalogState() {
	outletInfo.value = null
	activePriceList.value = null
	categories.value = []
	products.value = []
	packages.value = []
	paymentMethods.value = []
	activePromos.value = []
	manualPromos.value = []
	catalogError.value = ""
	searchQuery.value = ""
	selectedCategory.value = "ALL"
	brokenImages.value = {}
	stockNotice.value = ""
	clearNotice()
	mobileCartOpen.value = false
	packageDialogOpen.value = false
	activePackage.value = null
	checkoutOpen.value = false
	draftsOpen.value = false
	draftCount.value = 0
	savingDraft.value = false
	joiningShift.value = false
	recoveredOrder.value = null
	recoveryOpen.value = false
	recoveryAttempt.value = null
}

function resolveCartLandingTarget() {
	if (typeof document === "undefined") {
		return null
	}
	const mobileBar = document.querySelector("[data-mobile-cart-bar]")
	if (mobileBar && mobileBar.getBoundingClientRect().width > 0) {
		return mobileBar
	}
	const cartPane = document.querySelector("[data-cashier-cart-pane]")
	if (cartPane && cartPane.getBoundingClientRect().width > 0) {
		return cartPane
	}
	return null
}

function handleAddProduct(product, event) {
	if (shiftRequiredAndClosed.value) {
		return
	}
	if (isProductDisabled(product)) {
		handleStockBlocked({
			name: product.product_name,
			available: Number(product.current_stock) || 0,
		})
		return
	}
	stockNotice.value = ""
	const sourceEl = event?.currentTarget || null
	const lineKey = `prod:${product.name}`
	cart.addProduct(product, 1)
	if (sourceEl) {
		flyToCart.launch({
			sourceEl,
			getTargetEl: () =>
				document.querySelector(`[data-cart-line="${CSS?.escape ? CSS.escape(lineKey) : lineKey}"]`) ||
				resolveCartLandingTarget(),
			imageSrc:
				product.image && !brokenImages.value[product.name] ? product.image : "",
			onLand: () => {
				const target =
					document.querySelector(
						`[data-cart-line="${CSS?.escape ? CSS.escape(lineKey) : lineKey}"]`,
					) || resolveCartLandingTarget()
				flyToCart.pulseTarget(target)
			},
		})
	}
}

function handleSearchEnter() {
	if (shiftRequiredAndClosed.value) {
		return
	}
	const query = searchQuery.value.trim().toLowerCase()
	if (!query) {
		return
	}
	const matches = products.value.filter((product) => {
		if (product.is_active !== undefined && Number(product.is_active) === 0) {
			return false
		}
		if (!hasValidPrice(product.price)) {
			return false
		}
		const barcode = String(product.barcode || "").trim().toLowerCase()
		const sku = String(product.sku || "").trim().toLowerCase()
		return (barcode && barcode === query) || (sku && sku === query)
	})
	if (matches.length !== 1) {
		return
	}
	handleAddProduct(matches[0])
	searchQuery.value = ""
}

function openPackageBuilder(pkg) {
	if (shiftRequiredAndClosed.value) {
		return
	}
	stockNotice.value = ""
	activePackage.value = pkg
	packageDialogOpen.value = true
}

function handlePackageConfirm({ pkg, selectedOptions, qty, itemNote }) {
	cart.addPackage(pkg, selectedOptions, qty, itemNote)
}

function handleApplyPromo(promoName) {
	cart.setManualPromo(promoName)
	runPreviewNow()
}

function handleApplyCoupon(code) {
	cart.setCoupon(code)
	runPreviewNow()
}

function handleApplyManual({ type, value }) {
	cart.setManualDiscount(type, value)
	runPreviewNow()
}

function handleClearDiscount() {
	cart.clearManualAndCoupon()
	runPreviewNow()
}

function handleClearCart() {
	clearPreviewTimer()
	lastImmediatePreviewSig = ""
	stockNotice.value = ""
	cart.clearCart()
}

function runPreviewNow() {
	clearPreviewTimer()
	lastImmediatePreviewSig = previewSignature.value
	if (cart.items.length && activeOutlet.value) {
		cart.refreshPreview(activeOutlet.value)
	}
}

function openCheckout() {
	if (!cart.items.length || shiftRequiredAndClosed.value) {
		return
	}
	if (cart.pendingAttempt && cart.pendingAttempt.outlet === activeOutlet.value) {
		openRecoveryFromBar()
		return
	}
	recoveredOrder.value = null
	mobileCartOpen.value = false
	checkoutOpen.value = true
}

function openRecoveryFromBar() {
	if (!cart.pendingAttempt || cart.pendingAttempt.outlet !== activeOutlet.value) {
		return
	}
	mobileCartOpen.value = false
	recoveryAttempt.value = cart.pendingAttempt
	recoveryOpen.value = true
}

function handleCheckoutOpenChange(isOpen) {
	checkoutOpen.value = isOpen
	if (!isOpen) {
		recoveredOrder.value = null
	}
}

function handleCheckoutCompleted() {
	loadCatalog(activeOutlet.value, { silent: true })
}

function handleNeedsRecovery(attempt) {
	checkoutOpen.value = false
	recoveredOrder.value = null
	recoveryAttempt.value = attempt
	recoveryOpen.value = true
}

function handleRecoveryOpenChange(isOpen) {
	recoveryOpen.value = isOpen
	if (!isOpen) {
		recoveryAttempt.value = null
	}
}

function handleRecovered(order) {
	recoveryOpen.value = false
	recoveryAttempt.value = null
	recoveredOrder.value = order
	checkoutOpen.value = true
	notice.value = { type: "success", message: t("cashier.recoverySuccessNotice") }
	loadCatalog(activeOutlet.value, { silent: true })
}

function handleRecoveryCancelled() {
	recoveryOpen.value = false
	recoveryAttempt.value = null
	notice.value = { type: "info", message: t("cashier.recoveryCancelledNotice") }
}

async function resumeQueryDraftIfRequested(outlet, seq) {
	const draftName = router?.currentRoute?.value?.query?.draft
	if (!draftName || typeof draftName !== "string") {
		return
	}
	try {
		const detail = await callMethod("ropi_pos_2.api.orders.get_order_detail", {
			outlet,
			order: draftName,
		})
		if (seq !== catalogSeq || !detail || detail.status !== "Draft") {
			return
		}
		cart.loadDraftOrder(detail, products.value, packages.value)
		runPreviewNow()
		router.replace({ path: router.currentRoute.value.path, query: {} })
	} catch {
		// Ignore stale/deleted draft query parameters gracefully.
	}
}

async function handleSaveDraft() {
	if (!cart.items.length || shiftRequiredAndClosed.value || savingDraft.value || !activeOutlet.value) {
		return
	}
	savingDraft.value = true
	clearNotice()
	try {
		const args = {
			outlet: activeOutlet.value,
			payload: cart.buildCheckoutPayload(),
		}
		if (cart.activeDraftName) {
			args.draft_order = cart.activeDraftName
		}
		const res = await callMethod("ropi_pos_2.api.cashier.save_draft_order", args)
		const saved = res?.order
		const label = saved?.table_label || saved?.buyer_name || saved?.order_no || saved?.name || ""
		if (!cart.activeDraftName) {
			draftCount.value += 1
		}
		cart.clearCart()
		mobileCartOpen.value = false
		notice.value = {
			type: "success",
			message: t("cashier.draftSavedNotice", { label }),
		}
	} catch (error) {
		notice.value = {
			type: "error",
			message: error?.message || t("cashier.draftSaveFailed"),
		}
	} finally {
		savingDraft.value = false
	}
}

function handleLoadDraft(draft) {
	if (!draft) {
		return
	}
	draftsOpen.value = false
	cart.loadDraftOrder(draft, products.value, packages.value)
	runPreviewNow()
}

function handlePayDraft(draft) {
	if (!draft) {
		return
	}
	draftsOpen.value = false
	cart.loadDraftOrder(draft, products.value, packages.value)
	runPreviewNow()
	openCheckout()
}

function handleDraftCountChanged(nextCount) {
	draftCount.value = Number(nextCount) || 0
}

async function handleJoinShiftFromGate() {
	if (!activeOutlet.value || joiningShift.value) {
		return
	}
	joiningShift.value = true
	clearNotice()
	try {
		const joined = await callMethod("ropi_pos_2.api.shifts.join_shift", {
			outlet: activeOutlet.value,
		})
		if (joined?.server_now) {
			auth.syncServerTime(joined.server_now)
		}
		auth.activeShift = joined
		auth.outletOpenShift = joined
	} catch (error) {
		notice.value = {
			type: "error",
			message: error?.message || t("shifts.joinFailed"),
		}
	} finally {
		joiningShift.value = false
	}
}

function openForceCloseOccupiedShift() {
	if (!occupiedDrawerShift.value) {
		return
	}
	auth.requestShiftDialog("force-close", { ...occupiedDrawerShift.value })
}

function openShiftActionDialog() {
	if (!activeOutlet.value) {
		return
	}
	mobileCartOpen.value = false
	auth.requestShiftDialog(auth.activeShift ? "close" : "open")
}

function navigateShortcut(path) {
	mobileCartOpen.value = false
	if (router && path) {
		router.push(path)
	}
}

function handleStockBlocked({ name, available }) {
	stockNotice.value = t("cashier.stockLimitWarning", {
		name,
		available: formatQty(available),
	})
}

function toggleSort() {
	sortDir.value = sortDir.value === "asc" ? "desc" : "asc"
}

function remainingStock(product) {
	const available = Number(product.current_stock) || 0
	const inCart = cartQtyByProduct.value[product.name] || 0
	return allowNegativeStock.value
		? available - inCart
		: Math.max(0, available - inCart)
}

function isProductDisabled(product) {
	if (Number(product.track_stock) !== 1 || allowNegativeStock.value) {
		return false
	}
	return remainingStock(product) < 1
}

function stockBadgeText(product) {
	const stock = remainingStock(product)
	return stock <= 0
		? t("cashier.stockOut")
		: t("cashier.stockCount", { qty: formatQty(stock) })
}

function stockBadgeClass(product) {
	const stock = remainingStock(product)
	if (stock <= 0) {
		return "is-out"
	}
	return stock <= 5 ? "is-low" : "is-ok"
}

function markImageBroken(key) {
	brokenImages.value = { ...brokenImages.value, [key]: true }
}

function filterAndSortPackages(list) {
	const q = searchQuery.value.trim().toLowerCase()
	const filtered = list.filter((pkg) => {
		if (pkg.is_active !== undefined && Number(pkg.is_active) === 0) {
			return false
		}
		if (!hasValidPrice(pkg.base_price)) {
			return false
		}
		if (!q) {
			return true
		}
		return (
			String(pkg.package_name || "").toLowerCase().includes(q) ||
			String(pkg.package_code || "").toLowerCase().includes(q) ||
			String(pkg.name || "").toLowerCase().includes(q)
		)
	})
	return sortByName(filtered, "package_name")
}

function sortByName(list, field) {
	const factor = sortDir.value === "asc" ? 1 : -1
	return [...list].sort(
		(a, b) =>
			String(a?.[field] || "").localeCompare(String(b?.[field] || ""), "id") * factor,
	)
}

function clearNotice() {
	notice.value = { type: "info", message: "" }
}

function clearPreviewTimer() {
	if (previewTimer !== null) {
		clearTimeout(previewTimer)
		previewTimer = null
	}
}

function formatQty(value) {
	const num = Number(value)
	return Number.isFinite(num) ? num.toLocaleString("id-ID") : "0"
}

function onDocumentKeydown(event) {
	if (event.key !== "Escape" || event.defaultPrevented || !mobileCartOpen.value) {
		return
	}
	// Do not dismiss the cart sheet behind CashierCustomerPicker, AppShell shift dialogs, or any modal.
	if (
		packageDialogOpen.value ||
		checkoutOpen.value ||
		recoveryOpen.value ||
		auth.shiftDialog.open ||
		globalThis.__ropiPos2DialogStack?.length > 0 ||
		document.querySelector('[aria-modal="true"]:not([data-cashier-cart-pane])')
	) {
		return
	}
	mobileCartOpen.value = false
}

watch(
	() => auth.activeShift,
	() => {
		if (!syncingShiftFromCatalog) {
			shiftChangeCount += 1
		}
	},
	{ flush: "sync" },
)

watch(
	() => auth.activeShift?.name || "",
	(nextId, prevId) => {
		if (syncingShiftFromCatalog || nextId === prevId || !activeOutlet.value || catalogLoading.value) {
			return
		}
		loadCatalog(activeOutlet.value, { silent: true, syncShift: false })
	},
)

watch(
	activeOutlet,
	(nextOutlet) => {
		loadCatalog(nextOutlet, { silent: false })
	},
	{ immediate: true },
)

watch(previewSignature, (sig) => {
	if (!cart.items.length || !activeOutlet.value) {
		clearPreviewTimer()
		lastImmediatePreviewSig = ""
		return
	}
	if (sig === lastImmediatePreviewSig) {
		return
	}
	lastImmediatePreviewSig = ""
	clearPreviewTimer()
	const targetOutlet = activeOutlet.value
	previewTimer = setTimeout(() => {
		previewTimer = null
		cart.refreshPreview(targetOutlet)
	}, PREVIEW_DEBOUNCE_MS)
})

onMounted(() => {
	document.addEventListener("keydown", onDocumentKeydown)
})

onBeforeUnmount(() => {
	catalogSeq += 1
	clearPreviewTimer()
	document.removeEventListener("keydown", onDocumentKeydown)
})
</script>

<style scoped>
.cashier-page {
	position: relative;
	margin: 0;
	height: calc(
		100dvh - var(--header-height, 56px) - env(safe-area-inset-top, 0px) -
			var(--bottom-nav-space, 76px)
	);
	min-height: 0;
	display: flex;
	flex-direction: column;
	background: var(--v2-bg, #f7f9fc);
	color: var(--v2-ink, #0f172a);
}
.cashier-empty-outlet {
	flex: 1;
	min-height: 0;
	overflow-y: auto;
	-webkit-overflow-scrolling: touch;
	display: flex;
	align-items: center;
	justify-content: center;
	padding: 24px;
}
.cashier-layout {
	flex: 1;
	min-height: 0;
	display: flex;
	overflow: hidden;
}
.shift-inline-gate {
	position: absolute;
	inset: 0;
	z-index: 40;
	display: flex;
	align-items: flex-start;
	justify-content: center;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
	padding: 20px;
	background: rgba(248, 250, 252, 0.86);
	backdrop-filter: blur(3px);
}
.shift-inline-card {
	width: 100%;
	max-width: 420px;
	margin: auto;
	display: flex;
	flex-direction: column;
	align-items: center;
	text-align: center;
	gap: 10px;
	padding: 28px 24px;
	border-radius: 16px;
	background: #ffffff;
	border: 1px solid var(--v2-border, #e2e8f0);
	box-shadow: 0 10px 28px rgba(15, 23, 42, 0.08);
}
.shift-inline-icon {
	width: 52px;
	height: 52px;
	border-radius: 14px;
	background: var(--primary-light, #eaf2fb);
	color: var(--primary, #0070cc);
	display: flex;
	align-items: center;
	justify-content: center;
}
.shift-inline-icon .ms {
	font-size: 28px;
}
.shift-inline-title {
	margin: 0;
	font-size: 18px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.shift-inline-body {
	margin: 0;
	font-size: 13.5px;
	line-height: 1.5;
	color: var(--v2-muted, #64748b);
}
.shift-inline-actions {
	width: 100%;
	margin-top: 8px;
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.shift-inline-cta {
	width: 100%;
	min-height: 44px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
}
.cashier-catalog-col {
	flex: 1;
	min-width: 0;
	min-height: 0;
	display: flex;
	flex-direction: column;
	background: var(--v2-bg, #f7f9fc);
	container-type: inline-size;
}
.cashier-notice-pad {
	padding: 8px 14px 0;
	flex-shrink: 0;
}
.catalog-toolbar {
	display: flex;
	align-items: center;
	gap: 8px;
	padding: 10px 14px 6px;
	background: var(--v2-surface, #ffffff);
	flex-shrink: 0;
}
.catalog-search-wrap {
	position: relative;
	flex: 1;
	min-width: 0;
	display: flex;
	align-items: center;
}
.catalog-search-icon {
	position: absolute;
	left: 11px;
	font-size: 18px;
	color: #94a3b8;
	pointer-events: none;
}
.catalog-search-input {
	width: 100%;
	height: 38px;
	min-height: 38px;
	padding: 0 36px 0 36px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: #f4f7fb;
	font-size: 13px;
	color: var(--v2-ink, #0f172a);
}
.catalog-search-input::placeholder {
	color: #94a3b8;
}
.catalog-search-input:focus {
	background: #ffffff;
	border-color: var(--primary, #0070cc);
	box-shadow: 0 0 0 3px rgba(0, 112, 204, 0.12);
}
.catalog-search-clear {
	position: absolute;
	right: 3px;
	width: 32px;
	height: 32px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: var(--v2-muted, #64748b);
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
}
.catalog-search-clear .ms {
	font-size: 17px;
}
.catalog-view-toggle {
	display: inline-flex;
	padding: 2px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: #f4f7fb;
	gap: 2px;
	flex-shrink: 0;
}
.catalog-view-btn {
	width: 32px;
	height: 32px;
	border: 0;
	border-radius: 8px;
	background: transparent;
	color: #7c8ba1;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	cursor: pointer;
	transition: background 120ms ease, color 120ms ease, box-shadow 120ms ease;
}
.catalog-view-btn .ms {
	font-size: 18px;
}
.catalog-view-btn:active {
	transform: scale(0.95);
}
.catalog-view-btn.active {
	background: #ffffff;
	color: var(--primary, #0070cc);
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.catalog-categories {
	display: flex;
	align-items: center;
	gap: 6px;
	padding: 4px 14px 10px;
	background: var(--v2-surface, #ffffff);
	border-bottom: 1px solid var(--v2-border, #e8eef6);
	overflow-x: auto;
	scrollbar-width: none;
	flex-shrink: 0;
}
.catalog-categories::-webkit-scrollbar {
	display: none;
}
.catalog-sort-btn {
	flex-shrink: 0;
	height: 34px;
	padding: 0 10px;
	border-radius: 10px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: #ffffff;
	color: #334155;
	font: inherit;
	font-size: 12px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	gap: 4px;
	cursor: pointer;
	white-space: nowrap;
	transition: border-color 120ms ease-out, background-color 120ms ease-out, color 120ms ease-out, transform 100ms ease-out;
}
.catalog-sort-btn:active {
	transform: scale(0.96);
}
.catalog-sort-btn .ms {
	font-size: 15px;
	color: #64748b;
}
.catalog-cat-pill {
	flex-shrink: 0;
	height: 34px;
	padding: 0 13px;
	border-radius: 10px;
	border: 1px solid transparent;
	background: #f4f7fb;
	color: #51627a;
	font: inherit;
	font-size: 12.5px;
	font-weight: 600;
	display: inline-flex;
	align-items: center;
	cursor: pointer;
	white-space: nowrap;
	transition: background-color 120ms ease-out, color 120ms ease-out, border-color 120ms ease-out, transform 100ms ease-out;
}
.catalog-cat-pill:active {
	transform: scale(0.97);
}
.catalog-cat-pill.active {
	background: rgba(0, 112, 204, 0.12);
	border-color: rgba(0, 112, 204, 0.22);
	color: var(--primary, #0070cc);
}
.catalog-scroll {
	flex: 1 1 auto;
	min-height: 0;
	overflow-y: auto;
	overscroll-behavior: contain;
	-webkit-overflow-scrolling: touch;
	padding: 12px 14px 24px;
}
.catalog-error-banner {
	margin-bottom: 12px;
}
.catalog-retry-wrap {
	display: flex;
	justify-content: center;
}
.catalog-retry-btn {
	min-height: 38px;
	display: inline-flex;
	align-items: center;
	gap: 6px;
}
.catalog-state {
	padding: 36px 16px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 13.5px;
}
.catalog-items.is-grid {
	display: grid;
	grid-template-columns: repeat(auto-fill, minmax(152px, 1fr));
	gap: 10px;
}
@container (min-width: 600px) {
	.catalog-items.is-grid {
		grid-template-columns: repeat(4, minmax(0, 1fr));
	}
}
@container (min-width: 1080px) {
	.catalog-items.is-grid {
		grid-template-columns: repeat(5, minmax(0, 1fr));
	}
}
@container (max-width: 599px) {
	.catalog-items.is-grid {
		grid-template-columns: repeat(3, minmax(0, 1fr));
	}
}
@container (max-width: 420px) {
	.catalog-items.is-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
}
.catalog-items.is-list {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.catalog-card {
	position: relative;
	display: flex;
	flex-direction: column;
	text-align: left;
	padding: 8px;
	border-radius: 14px;
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-surface, #ffffff);
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.03);
	color: var(--v2-ink, #0f172a);
	font: inherit;
	cursor: pointer;
	transition: border-color 120ms ease-out, background-color 120ms ease-out, transform 100ms ease-out;
}
.catalog-card:active:not(:disabled) {
	transform: scale(0.98);
}
.catalog-card:disabled,
.catalog-card.disabled {
	opacity: 0.55;
	border-style: dashed;
	cursor: not-allowed;
}
.catalog-card.is-package {
	border-color: #c9def5;
	background: #fbfdff;
}
.catalog-card-media {
	position: relative;
	aspect-ratio: 1 / 1;
	border-radius: 10px;
	background: #f4f7fb;
	display: flex;
	align-items: center;
	justify-content: center;
	overflow: hidden;
	margin-bottom: 8px;
}
.catalog-card-img {
	width: 100%;
	height: 100%;
	object-fit: cover;
}
.catalog-card-placeholder {
	font-size: 28px;
	color: #b8c4d4;
}
.catalog-stock-badge,
.catalog-pkg-badge {
	position: absolute;
	top: 14px;
	right: 14px;
	z-index: 1;
	padding: 2px 8px;
	border-radius: 999px;
	font-size: 10.5px;
	font-weight: 700;
	border: 1px solid transparent;
	backdrop-filter: blur(6px);
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.catalog-stock-badge.is-ok {
	background: #ecfdf3;
	color: #15803d;
	border-color: #bbf7d0;
}
.catalog-stock-badge.is-low {
	background: #fffbeb;
	color: #b45309;
	border-color: #fde68a;
}
.catalog-stock-badge.is-out {
	background: #fef2f2;
	color: #b91c1c;
	border-color: #fecaca;
}
.catalog-pkg-badge {
	background: var(--v2-primary-tint, #eef6ff);
	color: var(--primary, #0070cc);
	border-color: #bfdaf5;
}
.catalog-card-body {
	display: flex;
	flex-direction: column;
	gap: 4px;
	padding: 0 2px 2px;
	min-width: 0;
}
.catalog-card-name {
	font-size: 12.5px;
	font-weight: 600;
	line-height: 1.3;
	letter-spacing: -0.01em;
	color: var(--v2-ink, #0f172a);
	display: -webkit-box;
	-webkit-line-clamp: 2;
	-webkit-box-orient: vertical;
	overflow: hidden;
	overflow-wrap: anywhere;
}
.catalog-card-price-row {
	display: flex;
	align-items: baseline;
}
.catalog-card-price {
	font-size: 14px;
	font-weight: 700;
	letter-spacing: -0.02em;
	color: var(--primary, #0070cc);
}
.catalog-items.is-list .catalog-card {
	flex-direction: row;
	align-items: center;
	gap: 10px;
	padding: 8px 12px;
	border-radius: 12px;
}
.catalog-items.is-list .catalog-card-media {
	width: 46px;
	height: 46px;
	aspect-ratio: 1 / 1;
	margin-bottom: 0;
	flex-shrink: 0;
}
.catalog-items.is-list .catalog-card-body {
	flex: 1;
	gap: 2px;
	padding: 0;
}
.catalog-items.is-list .catalog-stock-badge,
.catalog-items.is-list .catalog-pkg-badge {
	position: static;
	align-self: center;
	margin-left: auto;
	flex-shrink: 0;
	white-space: nowrap;
	backdrop-filter: none;
	box-shadow: none;
}
.mobile-cart-backdrop,
.mobile-cart-bar {
	display: none;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}

@media (hover: hover) and (pointer: fine) {
	.catalog-view-btn:hover {
		color: var(--v2-ink, #0f172a);
	}
	.catalog-sort-btn:hover {
		border-color: #bfdaf5;
		background: #f4f7fb;
		color: var(--primary, #0070cc);
	}
	.catalog-cat-pill:hover {
		background: #eaf1f9;
		color: var(--v2-ink, #0f172a);
	}
	.catalog-card:hover:not(:disabled) {
		border-color: #bfdaf5;
		background: #fcfdff;
	}
}

@media (pointer: coarse) {
	.catalog-search-input {
		font-size: 16px;
	}
}

@media (max-width: 1023px) {
	.cashier-page {
		margin: 0;
		height: calc(
			100dvh - var(--header-height, 56px) - env(safe-area-inset-top, 0px) -
				var(--bottom-nav-space, 76px)
		);
	}
	.cashier-layout {
		flex-direction: column;
	}
	.catalog-search-input,
	.catalog-sort-btn,
	.catalog-view-btn,
	.catalog-cat-pill,
	.catalog-search-clear,
	.catalog-retry-btn {
		height: 44px;
		min-height: 44px;
	}
	.catalog-view-btn,
	.catalog-search-clear {
		width: 44px;
		min-width: 44px;
	}
	.catalog-scroll {
		padding-bottom: calc(88px + env(safe-area-inset-bottom, 0px));
	}
	.mobile-cart-backdrop {
		display: block;
		position: fixed;
		inset: 0;
		z-index: 199;
		background: rgba(15, 23, 42, 0.45);
	}
	.mobile-cart-bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 10px;
		position: fixed;
		left: 12px;
		right: 12px;
		bottom: calc(10px + var(--bottom-nav-space, 76px));
		z-index: 80;
		min-height: 52px;
		padding: 8px 10px 8px 14px;
		border: 0;
		border-radius: 14px;
		background: var(--primary, #0070cc);
		color: #ffffff;
		font: inherit;
		box-shadow: 0 6px 20px rgba(15, 23, 42, 0.16);
		cursor: pointer;
		transition: transform 100ms ease-out;
	}
	.mobile-cart-bar:active {
		transform: scale(0.98);
	}
	.mobile-bar-left {
		display: inline-flex;
		align-items: center;
		gap: 10px;
		min-width: 0;
		overflow: hidden;
	}
	.mobile-bar-icon {
		font-size: 20px;
		flex-shrink: 0;
	}
	.mobile-bar-summary {
		display: flex;
		flex-direction: column;
		align-items: flex-start;
		min-width: 0;
		line-height: 1.2;
	}
	.mobile-bar-count {
		font-size: 11.5px;
		font-weight: 500;
		color: #ffffff;
		white-space: nowrap;
	}
	.mobile-bar-total {
		font-size: 14.5px;
		font-weight: 700;
		color: #ffffff;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		max-width: 100%;
	}
	.mobile-bar-action {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-height: 36px;
		padding: 6px 12px;
		border-radius: 10px;
		background: #ffffff;
		color: var(--primary-dark, #005ba6);
		font-size: 13px;
		font-weight: 700;
		flex-shrink: 0;
		white-space: nowrap;
	}
}

@media (min-width: 680px) and (max-width: 1023px) and (max-height: 500px) {
	.cashier-layout {
		flex-direction: row;
	}
	.catalog-toolbar {
		padding: 6px 10px 4px;
	}
	.catalog-categories {
		padding: 2px 10px 6px;
	}
	.catalog-search-input,
	.catalog-sort-btn,
	.catalog-view-btn,
	.catalog-cat-pill,
	.catalog-search-clear {
		height: 38px;
		min-height: 38px;
	}
	.catalog-view-btn,
	.catalog-search-clear {
		width: 38px;
		min-width: 38px;
	}
	.catalog-scroll {
		padding: 8px 10px 16px;
	}
	.catalog-items.is-grid {
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 8px;
	}
	.catalog-items.is-grid .catalog-card {
		flex-direction: row;
		align-items: center;
		gap: 8px;
		padding: 6px 8px;
		border-radius: 12px;
	}
	.catalog-items.is-grid .catalog-card-media {
		width: 48px;
		height: 48px;
		aspect-ratio: 1 / 1;
		margin-bottom: 0;
		flex-shrink: 0;
	}
	.catalog-items.is-grid .catalog-card-body {
		flex: 1;
		gap: 2px;
		padding: 0;
	}
	.catalog-items.is-grid .catalog-stock-badge,
	.catalog-items.is-grid .catalog-pkg-badge {
		position: static;
		align-self: center;
		margin-left: auto;
		flex-shrink: 0;
		white-space: nowrap;
		backdrop-filter: none;
		box-shadow: none;
	}
	.mobile-cart-bar,
	.mobile-cart-backdrop {
		display: none !important;
	}
}
</style>
