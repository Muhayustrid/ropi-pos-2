<template>
	<section class="master-page">
		<PageHeader title="outlets.title">
			<template #actions>
				<button
					v-if="canDuplicate"
					type="button"
					class="btn btn-secondary action-btn"
					data-open-duplicate
					@click="openDuplicateDialog"
				>
					<span class="ms" aria-hidden="true">content_copy</span>
					<span>{{ t("outlets.duplicateAction") }}</span>
				</button>
				<button
					v-if="isGlobalAdmin"
					type="button"
					class="btn btn-primary action-btn"
					data-create-outlet
					@click="openCreateDialog"
				>
					<span class="ms" aria-hidden="true">add</span>
					<span>{{ t("outlets.add") }}</span>
				</button>
			</template>
		</PageHeader>

		<NoticeBanner
			v-if="notice.message"
			:type="notice.type"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

		<div v-if="isGlobalAdmin" class="outlet-tabs" role="tablist">
			<button
				type="button"
				role="tab"
				class="outlet-tab-btn"
				:class="{ active: activeTab === 'registered' }"
				:aria-selected="activeTab === 'registered'"
				data-tab-outlets
				@click="selectTab('registered')"
			>
				<span>{{ t("outlets.tabRegistered") }}</span>
				<span class="tab-count tabular-nums">{{ outlets.length }}</span>
			</button>
			<button
				type="button"
				role="tab"
				class="outlet-tab-btn"
				:class="{ active: activeTab === 'frc' }"
				:aria-selected="activeTab === 'frc'"
				data-tab-frc
				@click="selectTab('frc')"
			>
				<span>{{ t("outlets.tabFrc") }}</span>
				<span v-if="frcLoaded && frcAvailable" class="tab-count tabular-nums">
					{{ t("outlets.frcCountBadge", { active: frcSummary.active, total: frcSummary.total }) }}
				</span>
			</button>
		</div>

		<template v-if="activeTab === 'registered' || !isGlobalAdmin">
			<FilterBar
				v-model:search="searchQuery"
				v-model:open="filterOpen"
				:placeholder="t('outlets.searchPlaceholder')"
				:filter-count="activeFilterCount"
				@apply="applyFilters"
				@reset="resetFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<label for="outlets-filter-inactive" class="checkbox-control">
							<input
								id="outlets-filter-inactive"
								v-model="includeInactive"
								type="checkbox"
								data-filter-inactive
							/>
							<span>{{ t("common.showInactive") }}</span>
						</label>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="loading"
						@click="loadOutlets"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div v-if="loading" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="!filteredOutlets.length" class="panel-card">
				<EmptyState
					icon="storefront"
					:title="t('outlets.emptyTitle')"
					:message="t('outlets.emptyBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in filteredOutlets"
					:key="row.name"
					class="panel-card outlet-card"
					:class="{ 'is-inactive': !Number(row.is_active) }"
					:data-outlet-row="row.outlet_code || row.name"
					tabindex="0"
					role="button"
					@click="openEditDialog(row)"
					@keydown.enter.prevent="openEditDialog(row)"
					@keydown.space.prevent="openEditDialog(row)"
				>
					<div class="outlet-main">
						<div class="outlet-title-row">
							<strong class="cell-primary">{{ row.outlet_name }}</strong>
							<StatusBadge
								v-if="Number(row.is_training)"
								:label="t('outlets.trainingBadge')"
								tone="warning"
							/>
							<StatusBadge
								:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
								:tone="Number(row.is_active) ? 'success' : 'gray'"
							/>
						</div>
						<div class="outlet-sub">
							<span class="tabular-nums">{{ row.outlet_code || row.name }}</span>
							<span v-if="row.phone" class="tabular-nums">{{ row.phone }}</span>
							<span v-if="row.address" class="outlet-address">{{ row.address }}</span>
						</div>
						<div class="outlet-chips">
							<span class="meta-pill tabular-nums">
								{{ row.receipt_paper_width || "58mm" }}
							</span>
							<StatusBadge
								:label="hqModeLabel(row.hq_bridge_mode)"
								:tone="row.hq_bridge_mode && row.hq_bridge_mode !== 'Off' ? 'primary' : 'gray'"
							/>
						</div>
					</div>
					<span class="row-chevron" aria-hidden="true">
						<span class="ms">chevron_right</span>
					</span>
				</article>
			</div>
		</template>

		<template v-else>
			<FilterBar
				v-model:search="frcSearch"
				v-model:open="frcFilterOpen"
				:placeholder="t('outlets.frcSearchPlaceholder')"
				:filter-count="frcActiveFilterCount"
				@apply="applyFrcFilters"
				@reset="resetFrcFilters"
			>
				<template #filters>
					<div class="filter-fields">
						<div class="form-field">
							<label for="frc-status-filter" class="form-label">
								{{ t("outlets.frcStatusLabel") }}
							</label>
							<select
								id="frc-status-filter"
								v-model="frcStatusFilter"
								class="form-input form-select field-control"
								data-frc-status-filter
							>
								<option value="all">{{ t("outlets.frcStatusAll") }}</option>
								<option value="active">{{ t("outlets.frcStatusActive") }}</option>
								<option value="inactive">{{ t("outlets.frcStatusInactive") }}</option>
								<option value="unregistered">{{ t("outlets.frcStatusUnregistered") }}</option>
							</select>
						</div>
					</div>
				</template>
				<template #actions>
					<button
						type="button"
						class="btn btn-secondary btn-icon control-btn"
						:aria-label="t('common.refresh')"
						:disabled="frcLoading"
						@click="loadFrcCustomers"
					>
						<span class="ms" aria-hidden="true">refresh</span>
					</button>
				</template>
			</FilterBar>

			<div v-if="frcLoading && !frcLoaded" class="panel-card loading-box">{{ t("common.loading") }}</div>
			<div v-else-if="frcLoaded && !frcAvailable" class="panel-card">
				<EmptyState
					icon="storefront"
					:title="t('outlets.frcUnavailableTitle')"
					:message="t('outlets.frcUnavailableBody')"
				/>
			</div>
			<div v-else-if="!filteredFrcItems.length" class="panel-card">
				<EmptyState
					icon="storefront"
					:title="t('outlets.frcEmptyTitle')"
					:message="t('outlets.frcEmptyBody')"
				/>
			</div>
			<div v-else class="card-list">
				<article
					v-for="row in filteredFrcItems"
					:key="row.customer_id"
					class="panel-card outlet-card"
					:data-frc-row="row.customer_id"
					tabindex="0"
					role="button"
					@click="openFrcDetail(row)"
					@keydown.enter.prevent="openFrcDetail(row)"
					@keydown.space.prevent="openFrcDetail(row)"
				>
					<div class="outlet-main">
						<div class="outlet-title-row">
							<strong class="cell-primary">{{ row.customer_name }}</strong>
							<StatusBadge
								v-if="Number(row.erpnext_disabled)"
								:label="t('outlets.frcDisabledErpnext')"
								tone="warning"
							/>
							<StatusBadge
								:label="frcStatusLabel(row.pos_status)"
								:tone="frcStatusTone(row.pos_status)"
							/>
						</div>
						<div class="outlet-sub">
							<span class="tabular-nums">
								{{ row.customer_id }}{{ row.territory ? ` · ${row.territory}` : "" }}
							</span>
							<span v-if="row.outlet" class="tabular-nums">
								{{ row.outlet.outlet_code }} ({{ hqModeLabel(row.outlet.hq_bridge_mode) }})
							</span>
						</div>
					</div>
					<span class="row-chevron" aria-hidden="true">
						<span class="ms">chevron_right</span>
					</span>
				</article>
			</div>
		</template>

		<FormPageSheet
			v-if="dialogOpen"
			max-width="960px"
			:title="isEditing ? t('outlets.edit') : t('outlets.add')"
			:busy="saving || logoUploading"
			@close="closeDialog"
		>
			<template #actions>
				<ActionMenu
					v-if="isEditing && editingOutlet && isGlobalAdmin"
					:items="[
						{
							key: 'training',
							show: Boolean(Number(editingOutlet.is_training)),
							label: t('outlets.trainingAction'),
							icon: 'sync',
							attrs: { 'data-training-outlet': editingOutlet.outlet_code || editingOutlet.name },
							onClick: openTrainingFromEdit,
						},
						{
							key: 'archive',
							label: Number(editingOutlet.is_active) ? t('outlets.archiveAction') : t('outlets.activateAction'),
							icon: Number(editingOutlet.is_active) ? 'inventory_2' : 'restore',
							tone: Number(editingOutlet.is_active) ? 'danger' : 'default',
							disabled: archiving,
							attrs: { 'data-archive-outlet': editingOutlet.outlet_code || editingOutlet.name },
							onClick: () => requestArchiveToggle(editingOutlet),
						},
					]"
					:disabled="saving || logoUploading"
				/>
				<button
					type="submit"
					form="outlet-form"
					class="btn btn-primary action-btn"
					data-save-outlet
					:disabled="saving || logoUploading"
				>
					<span class="ms" aria-hidden="true">save</span>
					<span>{{ saving ? t("common.saving") : t("common.save") }}</span>
				</button>
			</template>

			<form
				id="outlet-form"
				data-outlet-form
				class="dialog-form"
				@submit.prevent="submitOutletForm"
			>
				<NoticeBanner
					v-if="formError"
					type="error"
					:inline="true"
					:message="formError"
					@close="formError = ''"
				/>

				<div class="form-section">
					<h3 class="section-title">{{ t("outlets.sectionBasic") }}</h3>
					<div class="form-grid-2">
						<div class="form-field">
							<label for="outlet-code" class="form-label">
								{{ t("outlets.codeLabel") }} <span class="required">*</span>
							</label>
							<input
								id="outlet-code"
								v-model="form.outlet_code"
								type="text"
								class="form-input field-control uppercase-input"
								data-outlet-code
								:disabled="isEditing"
								:placeholder="t('outlets.codePlaceholder')"
								@input="normalizeCodeInput"
							/>
							<span v-if="!isEditing" class="field-hint">{{ t("outlets.codeHint") }}</span>
						</div>
						<div class="form-field">
							<label for="outlet-name" class="form-label">
								{{ t("outlets.nameLabel") }} <span class="required">*</span>
							</label>
							<input
								id="outlet-name"
								v-model="form.outlet_name"
								type="text"
								class="form-input field-control"
								data-outlet-name
								:placeholder="t('outlets.namePlaceholder')"
							/>
						</div>
					</div>
					<div class="form-grid-2">
						<div class="form-field">
							<label for="outlet-phone" class="form-label">{{ t("outlets.phoneLabel") }}</label>
							<input
								id="outlet-phone"
								v-model="form.phone"
								type="tel"
								class="form-input field-control tabular-nums"
								:placeholder="t('outlets.phonePlaceholder')"
							/>
						</div>
						<div class="form-field">
							<label for="outlet-address" class="form-label">{{ t("outlets.addressLabel") }}</label>
							<textarea
								id="outlet-address"
								v-model="form.address"
								rows="2"
								class="form-input form-textarea"
								:placeholder="t('outlets.addressPlaceholder')"
							/>
						</div>
					</div>

					<ImageUploadField
						v-if="isEditing"
						v-model="form.logo"
						:outlet="form.editingName"
						:label="t('outlets.logoLabel')"
						attached-to-doctype="POS 2 Outlet"
						:attached-to-name="form.editingName"
						@uploading="logoUploading = $event"
					/>
					<p v-else class="field-hint">{{ t("outlets.logoCreateHint") }}</p>
				</div>

				<div class="form-section">
					<h3 class="section-title">{{ t("outlets.sectionPolicy") }}</h3>
					<div class="checkbox-grid">
						<label for="outlet-require-shift" class="checkbox-control">
							<input id="outlet-require-shift" v-model="form.require_shift" type="checkbox" />
							<span>{{ t("outlets.requireShiftLabel") }}</span>
						</label>
						<label for="outlet-shift-slots" class="checkbox-control">
							<input
								id="outlet-shift-slots"
								v-model="form.enable_shift_slots"
								type="checkbox"
								data-outlet-shift-slots
							/>
							<span>{{ t("outlets.enableShiftSlotsLabel") }}</span>
						</label>
						<label for="outlet-blind-closing" class="checkbox-control">
							<input
								id="outlet-blind-closing"
								v-model="form.enable_blind_closing"
								type="checkbox"
								data-outlet-blind-closing
							/>
							<span>{{ t("outlets.enableBlindClosingLabel") }}</span>
						</label>
						<label for="outlet-cashier-void" class="checkbox-control">
							<input id="outlet-cashier-void" v-model="form.allow_cashier_void" type="checkbox" />
							<span>{{ t("outlets.allowCashierVoidLabel") }}</span>
						</label>
						<label for="outlet-negative-stock" class="checkbox-control">
							<input id="outlet-negative-stock" v-model="form.allow_negative_stock" type="checkbox" />
							<span>{{ t("outlets.allowNegativeStockLabel") }}</span>
						</label>
						<label for="outlet-allow-discount" class="checkbox-control">
							<input
								id="outlet-allow-discount"
								v-model="form.allow_cashier_manual_discount"
								type="checkbox"
								data-outlet-allow-discount
							/>
							<span>{{ t("outlets.allowCashierDiscountLabel") }}</span>
						</label>
					</div>

					<div v-if="form.allow_cashier_manual_discount" class="conditional-subbox">
						<div class="form-grid-2">
							<div class="form-field">
								<label for="outlet-max-discount" class="form-label">
									{{ t("outlets.maxDiscountPctLabel") }}
								</label>
								<input
									id="outlet-max-discount"
									v-model="form.max_cashier_discount_pct"
									type="number"
									min="0"
									max="100"
									step="0.01"
									class="form-input field-control tabular-nums"
									data-outlet-max-discount
								/>
							</div>
						</div>
						<NoticeBanner
							v-if="showDiscountFailClosedWarning"
							type="warning"
							:inline="true"
							:dismissible="false"
							data-discount-fail-closed
							:message="t('outlets.discountFailClosedWarning')"
						/>
					</div>

					<div class="outlet-shift-slots-box" data-outlet-shift-slots-box>
						<ShiftSlotsEditor
							v-if="form.enable_shift_slots"
							v-model="form.shift_slots"
							:title="t('outlets.shiftSlotsTitle')"
							:hint="t('outlets.shiftSlotsHint')"
							:empty-message="t('outlets.shiftSlotsEmpty')"
							:copy-source="globalShiftSlots"
							:disabled="saving"
						/>
						<p v-else class="field-hint shift-inherit-hint" data-outlet-shift-inherit-hint>
							{{ outletShiftInheritText }}
						</p>
					</div>
				</div>

				<details class="form-details" data-outlet-receipt-tax-details>
					<summary class="form-details-summary">
						<span class="details-summary-main">
							<span class="ms details-chevron" aria-hidden="true">expand_more</span>
							<span class="details-summary-title">{{ t("outlets.sectionReceiptAndTax") }}</span>
						</span>
						<span class="details-summary-pill tabular-nums">{{ receiptTaxSummary }}</span>
					</summary>
					<div class="form-details-body">
						<div class="details-subblock">
							<div class="checkbox-row-stack">
								<label for="outlet-enable-tax" class="checkbox-control">
									<input id="outlet-enable-tax" v-model="form.enable_tax" type="checkbox" />
									<span>{{ t("outlets.enableTaxLabel") }}</span>
								</label>
								<div v-if="form.enable_tax" class="form-grid-2 conditional-subbox">
									<div class="form-field">
										<label for="outlet-tax-label" class="form-label">{{ t("outlets.taxLabelField") }}</label>
										<input
											id="outlet-tax-label"
											v-model="form.tax_label"
											type="text"
											class="form-input field-control"
										/>
									</div>
									<div class="form-field">
										<label for="outlet-tax-pct" class="form-label">{{ t("outlets.taxPctField") }}</label>
										<input
											id="outlet-tax-pct"
											v-model="form.tax_pct"
											type="number"
											min="0"
											max="100"
											step="0.01"
											class="form-input field-control tabular-nums"
										/>
									</div>
								</div>
							</div>

							<div class="checkbox-row-stack">
								<label for="outlet-enable-service" class="checkbox-control">
									<input
										id="outlet-enable-service"
										v-model="form.enable_service_charge"
										type="checkbox"
									/>
									<span>{{ t("outlets.enableServiceChargeLabel") }}</span>
								</label>
								<div v-if="form.enable_service_charge" class="form-grid-2 conditional-subbox">
									<div class="form-field">
										<label for="outlet-service-label" class="form-label">
											{{ t("outlets.serviceChargeLabelField") }}
										</label>
										<input
											id="outlet-service-label"
											v-model="form.service_charge_label"
											type="text"
											class="form-input field-control"
										/>
									</div>
									<div class="form-field">
										<label for="outlet-service-pct" class="form-label">
											{{ t("outlets.serviceChargePctField") }}
										</label>
										<input
											id="outlet-service-pct"
											v-model="form.service_charge_pct"
											type="number"
											min="0"
											max="100"
											step="0.01"
											class="form-input field-control tabular-nums"
										/>
									</div>
								</div>
							</div>

							<div class="form-grid-2">
								<div class="form-field">
									<label for="outlet-rounding-step" class="form-label">
										{{ t("outlets.roundingStepLabel") }}
									</label>
									<select
										id="outlet-rounding-step"
										v-model="form.rounding_step"
										class="form-input form-select field-control tabular-nums"
									>
										<option value="0">{{ t("outlets.roundingNone") }}</option>
										<option value="100">{{ t("outlets.roundingStepOption", { step: "100" }) }}</option>
										<option value="500">{{ t("outlets.roundingStepOption", { step: "500" }) }}</option>
										<option value="1000">{{ t("outlets.roundingStepOption", { step: "1.000" }) }}</option>
									</select>
								</div>
								<div class="form-field">
									<label for="outlet-paper-width" class="form-label">
										{{ t("outlets.paperWidthLabel") }}
									</label>
									<select
										id="outlet-paper-width"
										v-model="form.receipt_paper_width"
										class="form-input form-select field-control"
									>
										<option value="58mm">58mm</option>
										<option value="80mm">80mm</option>
									</select>
								</div>
							</div>
						</div>

						<div class="details-subblock">
							<div class="checkbox-grid">
								<label for="outlet-queue-number" class="checkbox-control">
									<input id="outlet-queue-number" v-model="form.enable_queue_number" type="checkbox" />
									<span>{{ t("outlets.enableQueueLabel") }}</span>
								</label>
								<label for="outlet-kitchen-slip" class="checkbox-control">
									<input id="outlet-kitchen-slip" v-model="form.enable_kitchen_slip" type="checkbox" />
									<span>{{ t("outlets.enableKitchenSlipLabel") }}</span>
								</label>
							</div>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="outlet-receipt-header" class="form-label">
										{{ t("outlets.receiptHeaderLabel") }}
									</label>
									<textarea
										id="outlet-receipt-header"
										v-model="form.receipt_header"
										rows="2"
										class="form-input form-textarea"
										:placeholder="t('outlets.receiptHeaderPlaceholder')"
									/>
								</div>
								<div class="form-field">
									<label for="outlet-receipt-footer" class="form-label">
										{{ t("outlets.receiptFooterLabel") }}
									</label>
									<textarea
										id="outlet-receipt-footer"
										v-model="form.receipt_footer"
										rows="2"
										class="form-input form-textarea"
										:placeholder="t('outlets.receiptFooterPlaceholder')"
									/>
								</div>
							</div>
						</div>
					</div>
				</details>

				<details class="form-details" data-outlet-advanced-details>
					<summary class="form-details-summary">
						<span class="details-summary-main">
							<span class="ms details-chevron" aria-hidden="true">expand_more</span>
							<span class="details-summary-title">
								{{ isGlobalAdmin ? t("outlets.sectionAdvancedGlobal") : t("outlets.sectionAdvancedOutlet") }}
							</span>
						</span>
						<span class="details-summary-pill">{{ advancedSummary }}</span>
					</summary>
					<div class="form-details-body">
						<div class="details-subblock">
							<span class="subblock-label">{{ t("outlets.sectionOptionalFeatures") }}</span>
							<div class="checkbox-grid">
								<label for="outlet-production-bom" class="checkbox-control">
									<input
										id="outlet-production-bom"
										v-model="form.enable_production_bom"
										type="checkbox"
										data-outlet-production-bom
									/>
									<span>{{ t("outlets.enableProductionBomLabel") }}</span>
								</label>
								<label for="outlet-supplier-payables" class="checkbox-control">
									<input
										id="outlet-supplier-payables"
										v-model="form.enable_supplier_payables"
										type="checkbox"
										data-outlet-supplier-payables
									/>
									<span>{{ t("outlets.enableSupplierPayablesLabel") }}</span>
								</label>
								<label
									v-if="isGlobalAdmin"
									for="outlet-enable-inventory"
									class="checkbox-control"
								>
									<input
										id="outlet-enable-inventory"
										v-model="form.enable_inventory"
										type="checkbox"
										data-outlet-enable-inventory
									/>
									<span>{{ t("outlets.enableInventoryLabel") }}</span>
								</label>
							</div>
							<p v-if="isGlobalAdmin" class="field-hint">
								{{
									form.enable_inventory
										? t("outlets.enableInventoryOnHint")
										: t("outlets.enableInventoryOffHint")
								}}
							</p>
						</div>

						<div v-if="isGlobalAdmin" class="details-subblock" data-global-section>
							<span class="subblock-label">{{ t("outlets.sectionGlobal") }}</span>
							<div class="checkbox-grid">
								<label for="outlet-is-active" class="checkbox-control">
									<input
										id="outlet-is-active"
										v-model="form.is_active"
										type="checkbox"
										data-outlet-is-active
									/>
									<span>{{ t("outlets.isActiveLabel") }}</span>
								</label>
								<label for="outlet-is-training" class="checkbox-control">
									<input
										id="outlet-is-training"
										v-model="form.is_training"
										type="checkbox"
										data-outlet-is-training
									/>
									<span>{{ t("outlets.isTrainingLabel") }}</span>
								</label>
							</div>
						</div>

						<div v-if="isGlobalAdmin" class="details-subblock" data-hq-section>
							<span class="subblock-label">{{ t("outlets.sectionHq") }}</span>
							<div class="form-grid-2">
								<div class="form-field">
									<label for="outlet-hq-mode" class="form-label">{{ t("outlets.hqModeLabel") }}</label>
									<select
										id="outlet-hq-mode"
										v-model="form.hq_bridge_mode"
										class="form-input form-select field-control"
										data-hq-mode
									>
										<option value="Off">{{ t("outlets.hqOff") }}</option>
										<option value="Same-Site">{{ t("outlets.hqSameSite") }}</option>
										<option value="Remote REST API">{{ t("outlets.hqRemote") }}</option>
									</select>
									<span class="field-hint">{{ hqModeHint(form.hq_bridge_mode) }}</span>
								</div>
								<div v-if="form.hq_bridge_mode === 'Remote REST API'" class="form-field">
									<label for="outlet-hq-base-url" class="form-label">
										{{ t("outlets.hqBaseUrlLabel") }}
									</label>
									<input
										id="outlet-hq-base-url"
										v-model="form.hq_base_url"
										type="url"
										class="form-input field-control"
										data-hq-base-url
										:placeholder="t('outlets.hqBaseUrlPlaceholder')"
									/>
								</div>
							</div>
							<template v-if="form.hq_bridge_mode !== 'Off'">
								<div class="form-grid-2">
									<div class="form-field">
										<label for="outlet-hq-customer" class="form-label">
											{{ t("outlets.hqCustomerNameLabel") }}
										</label>
										<input
											id="outlet-hq-customer"
											v-model="form.hq_customer_name"
											type="text"
											class="form-input field-control"
											:placeholder="t('outlets.hqCustomerNamePlaceholder')"
										/>
									</div>
									<div class="form-field checkbox-field">
										<label for="outlet-hq-auto-submit" class="checkbox-control">
											<input
												id="outlet-hq-auto-submit"
												v-model="form.hq_auto_submit_so"
												type="checkbox"
											/>
											<span>{{ t("outlets.hqAutoSubmitSoLabel") }}</span>
										</label>
									</div>
								</div>
								<div class="form-grid-2">
									<div class="form-field">
										<label for="outlet-hq-item-groups" class="form-label">
											{{ t("outlets.hqItemGroupsLabel") }}
										</label>
										<input
											id="outlet-hq-item-groups"
											v-model="form.hq_item_groups"
											type="text"
											class="form-input field-control"
											data-hq-item-groups
											:placeholder="t('outlets.hqItemGroupsPlaceholder')"
										/>
									</div>
									<div class="form-field">
										<label for="outlet-hq-price-list" class="form-label">
											{{ t("outlets.hqPriceListLabel") }}
										</label>
										<div v-if="useHqPriceListSelect" class="hq-price-link-row">
											<SearchableSelect
												id="outlet-hq-price-list"
												v-model="form.hq_price_list"
												:options="hqPriceListOptions"
												:placeholder="t('outlets.hqPriceListPlaceholder')"
												input-class="field-control"
												data-hq-price-list
											/>
											<a
												v-if="form.hq_price_list"
												:href="`/desk/price-list/${encodeURIComponent(form.hq_price_list)}`"
												target="_blank"
												rel="noopener noreferrer"
												class="btn btn-secondary btn-icon hq-price-desk-link"
												data-hq-price-list-link
												:aria-label="t('outlets.openPriceListDesk', { name: form.hq_price_list })"
												:title="t('outlets.openPriceListDesk', { name: form.hq_price_list })"
											>
												<span class="ms" aria-hidden="true">open_in_new</span>
											</a>
										</div>
										<input
											v-else
											id="outlet-hq-price-list"
											v-model="form.hq_price_list"
											type="text"
											list="outlet-hq-price-lists"
											class="form-input field-control"
											data-hq-price-list
											:placeholder="t('outlets.hqPriceListPlaceholder')"
										/>
										<datalist v-if="!useHqPriceListSelect && hqPriceLists.length" id="outlet-hq-price-lists">
											<option v-for="pl in hqPriceLists" :key="pl" :value="pl" />
										</datalist>
									</div>
								</div>
							</template>
							<template v-if="form.hq_bridge_mode === 'Remote REST API'">
								<div class="form-grid-2">
									<div class="form-field">
										<div class="label-with-badge">
											<label for="outlet-hq-api-key" class="form-label">
												{{ t("outlets.hqApiKeyLabel") }}
											</label>
											<StatusBadge
												v-if="isEditing"
												:label="form.has_hq_api_key ? t('outlets.hqCredentialSaved') : t('outlets.hqCredentialNotSet')"
												:tone="form.has_hq_api_key ? 'success' : 'gray'"
											/>
										</div>
										<input
											id="outlet-hq-api-key"
											v-model="form.hq_api_key"
											type="text"
											autocomplete="new-password"
											class="form-input field-control"
											data-hq-api-key
											:placeholder="form.has_hq_api_key ? t('outlets.hqRotatePlaceholder') : ''"
										/>
									</div>
									<div class="form-field">
										<div class="label-with-badge">
											<label for="outlet-hq-api-secret" class="form-label">
												{{ t("outlets.hqApiSecretLabel") }}
											</label>
											<StatusBadge
												v-if="isEditing"
												:label="form.has_hq_api_secret ? t('outlets.hqCredentialSaved') : t('outlets.hqCredentialNotSet')"
												:tone="form.has_hq_api_secret ? 'success' : 'gray'"
											/>
										</div>
										<input
											id="outlet-hq-api-secret"
											v-model="form.hq_api_secret"
											type="password"
											autocomplete="new-password"
											class="form-input field-control"
											data-hq-api-secret
											:placeholder="form.has_hq_api_secret ? t('outlets.hqRotatePlaceholder') : ''"
										/>
									</div>
								</div>
								<div class="form-field">
									<div class="label-with-badge">
										<label for="outlet-hq-webhook-secret" class="form-label">
											{{ t("outlets.hqWebhookSecretLabel") }}
										</label>
										<StatusBadge
											v-if="isEditing"
											:label="form.has_hq_webhook_secret ? t('outlets.hqCredentialSaved') : t('outlets.hqCredentialNotSet')"
											:tone="form.has_hq_webhook_secret ? 'success' : 'gray'"
										/>
									</div>
									<input
										id="outlet-hq-webhook-secret"
										v-model="form.hq_webhook_secret"
										type="password"
										autocomplete="new-password"
										class="form-input field-control"
										data-hq-webhook-secret
										:placeholder="form.has_hq_webhook_secret ? t('outlets.hqRotatePlaceholder') : ''"
									/>
									<span class="field-hint">{{ t("outlets.hqWebhookUrlHint") }}</span>
								</div>
								<div v-if="isEditing" class="form-field">
									<label for="outlet-clear-hq" class="checkbox-control">
										<input
											id="outlet-clear-hq"
											v-model="form.clear_hq_credentials"
											type="checkbox"
											data-hq-clear-creds
										/>
										<span>{{ t("outlets.clearHqCredentialsLabel") }}</span>
									</label>
									<span class="field-hint">{{ t("outlets.clearHqCredentialsHint") }}</span>
									<label for="outlet-clear-hq-webhook" class="checkbox-control">
										<input
											id="outlet-clear-hq-webhook"
											v-model="form.clear_hq_webhook_secret"
											type="checkbox"
											data-hq-clear-webhook
										/>
										<span>{{ t("outlets.clearHqWebhookSecretLabel") }}</span>
									</label>
								</div>
							</template>
							<div v-if="isEditing && isGlobalAdmin && form.hq_bridge_mode !== 'Off'" class="form-field">
								<div class="hq-test-row">
									<button
										type="button"
										class="btn btn-secondary action-btn"
										data-test-hq-connection
										:disabled="testingHq || saving"
										@click="runTestHqConnection"
									>
										<span class="ms" aria-hidden="true">wifi</span>
										<span>{{ testingHq ? t("outlets.testingHqConnection") : t("outlets.testHqConnectionAction") }}</span>
									</button>
								</div>
								<NoticeBanner
									v-if="hqTestResult.message"
									:type="hqTestResult.type"
									:inline="true"
									:dismissible="false"
									data-hq-test-result
									:message="hqTestResult.message"
								/>
							</div>
						</div>
					</div>
				</details>
			</form>
		</FormPageSheet>

		<FormPageSheet
			v-if="selectedFrcCustomer && isGlobalAdmin"
			data-frc-detail-sheet
			max-width="760px"
			:title="selectedFrcCustomer.customer_name"
			:subtitle="t('outlets.frcDetailSubtitle')"
			:busy="togglingCustomerId === selectedFrcCustomer.customer_id"
			@close="closeFrcDetail"
		>
			<template #actions>
				<ActionMenu
					v-if="selectedFrcCustomer.outlet"
					:items="[{
						key: 'configure',
						label: t('outlets.frcConfigureAction'),
						icon: 'edit',
						attrs: { 'data-frc-configure': selectedFrcCustomer.customer_id },
						onClick: () => openFrcOutletConfig(selectedFrcCustomer),
					}]"
					:disabled="togglingCustomerId === selectedFrcCustomer.customer_id"
				/>
				<button
					type="button"
					class="btn action-btn"
					:class="selectedFrcCustomer.pos_status === 'active' ? 'btn-outline danger-outline' : 'btn-primary'"
					:data-frc-toggle="selectedFrcCustomer.customer_id"
					:disabled="
						togglingCustomerId === selectedFrcCustomer.customer_id ||
						(selectedFrcCustomer.pos_status !== 'active' &&
							Boolean(Number(selectedFrcCustomer.erpnext_disabled)))
					"
					@click="toggleFrcAccess(selectedFrcCustomer)"
				>
					<span>
						{{
							selectedFrcCustomer.pos_status === "active"
								? t("outlets.frcDisableAction")
								: t("outlets.frcEnableAction")
						}}
					</span>
				</button>
			</template>

			<div class="dialog-form">
				<NoticeBanner
					v-if="Number(selectedFrcCustomer.erpnext_disabled)"
					type="warning"
					:inline="true"
					:dismissible="false"
					:message="t('outlets.frcDisabledErpnext')"
				/>
				<div class="form-section">
					<div class="detail-grid">
						<div class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailCustomerId") }}</span>
							<strong class="detail-value tabular-nums">{{ selectedFrcCustomer.customer_id }}</strong>
						</div>
						<div class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailCustomerGroup") }}</span>
							<strong class="detail-value">{{ selectedFrcCustomer.customer_group || "-" }}</strong>
						</div>
						<div class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailTerritory") }}</span>
							<strong class="detail-value">{{ selectedFrcCustomer.territory || "-" }}</strong>
						</div>
						<div class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailPhone") }}</span>
							<strong class="detail-value tabular-nums">{{ selectedFrcCustomer.mobile_no || "-" }}</strong>
						</div>
						<div class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailErpStatus") }}</span>
							<div>
								<StatusBadge
									:label="
										Number(selectedFrcCustomer.erpnext_disabled)
											? t('outlets.frcDisabledErpnext')
											: t('outlets.frcDetailErpActive')
									"
									:tone="Number(selectedFrcCustomer.erpnext_disabled) ? 'warning' : 'success'"
								/>
							</div>
						</div>
						<div class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailPosStatus") }}</span>
							<div>
								<StatusBadge
									:label="frcStatusLabel(selectedFrcCustomer.pos_status)"
									:tone="frcStatusTone(selectedFrcCustomer.pos_status)"
								/>
							</div>
						</div>
						<div v-if="selectedFrcCustomer.outlet" class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailOutletCode") }}</span>
							<strong class="detail-value tabular-nums">{{ selectedFrcCustomer.outlet.outlet_code }}</strong>
						</div>
						<div v-if="selectedFrcCustomer.outlet" class="detail-item">
							<span class="detail-label">{{ t("outlets.frcDetailHqMode") }}</span>
							<strong class="detail-value">
								{{ hqModeLabel(selectedFrcCustomer.outlet.hq_bridge_mode) }}
							</strong>
						</div>
					</div>
					<p v-if="!selectedFrcCustomer.outlet" class="field-hint">
						{{ t("outlets.frcDetailUnregisteredHint") }}
					</p>
				</div>
			</div>
		</FormPageSheet>

		<FormPageSheet
			v-if="duplicateOpen && isAdmin"
			max-width="760px"
			:title="t('outlets.duplicateTitle')"
			:busy="duplicating"
			@close="closeDuplicateDialog"
		>
			<template #actions>
				<button
					type="submit"
					form="duplicate-catalog-form"
					class="btn btn-primary action-btn"
					data-submit-duplicate
					:disabled="duplicating"
				>
					{{ duplicating ? t("outlets.duplicateRunning") : t("outlets.duplicateSubmit") }}
				</button>
			</template>

			<form
				id="duplicate-catalog-form"
				data-duplicate-form
				class="dialog-form"
				@submit.prevent="submitDuplicate"
			>
				<NoticeBanner
					type="info"
					:inline="true"
					:dismissible="false"
					:message="t('outlets.duplicateHint')"
				/>
				<NoticeBanner
					v-if="duplicateError"
					type="error"
					:inline="true"
					:message="duplicateError"
					@close="duplicateError = ''"
				/>

				<div class="form-grid-2">
					<div class="form-field">
						<label for="dup-source" class="form-label">{{ t("outlets.duplicateSourceLabel") }}</label>
						<select
							id="dup-source"
							v-model="duplicateForm.source_outlet"
							class="form-input form-select field-control"
							data-duplicate-source
						>
							<option v-for="opt in outlets" :key="opt.name" :value="opt.name">
								{{ opt.outlet_name }} ({{ opt.outlet_code || opt.name }})
							</option>
						</select>
					</div>
					<div class="form-field">
						<label for="dup-target" class="form-label">{{ t("outlets.duplicateTargetLabel") }}</label>
						<select
							id="dup-target"
							v-model="duplicateForm.target_outlet"
							class="form-input form-select field-control"
							data-duplicate-target
						>
							<option v-for="opt in outlets" :key="opt.name" :value="opt.name">
								{{ opt.outlet_name }} ({{ opt.outlet_code || opt.name }})
							</option>
						</select>
					</div>
				</div>

				<div class="checkbox-grid">
					<label for="dup-suppliers" class="checkbox-control">
						<input
							id="dup-suppliers"
							v-model="duplicateForm.include_suppliers"
							type="checkbox"
							data-duplicate-suppliers
						/>
						<span>{{ t("outlets.duplicateIncludeSuppliers") }}</span>
					</label>
					<label for="dup-promos" class="checkbox-control">
						<input
							id="dup-promos"
							v-model="duplicateForm.include_promos"
							type="checkbox"
							data-duplicate-promos
						/>
						<span>{{ t("outlets.duplicateIncludePromos") }}</span>
					</label>
				</div>

				<div v-if="duplicateResult" class="summary-card" data-duplicate-summary>
					<h4 class="summary-title">{{ t("outlets.duplicateSummaryTitle") }}</h4>
					<div class="summary-columns">
						<div class="summary-group">
							<strong>{{ t("outlets.summaryCopied") }}</strong>
							<ul>
								<li v-for="item in formatStatEntries(duplicateResult.copied)" :key="`c-${item.key}`">
									<span>{{ item.label }}</span>
									<strong class="tabular-nums">{{ item.value }}</strong>
								</li>
							</ul>
						</div>
						<div class="summary-group">
							<strong>{{ t("outlets.summarySkipped") }}</strong>
							<ul>
								<li v-for="item in formatStatEntries(duplicateResult.skipped)" :key="`s-${item.key}`">
									<span>{{ item.label }}</span>
									<strong class="tabular-nums">{{ item.value }}</strong>
								</li>
							</ul>
						</div>
					</div>
					<p class="summary-meta tabular-nums">
						{{ t("outlets.summaryFilesCloned", { count: duplicateResult.files_cloned ?? 0 }) }}
					</p>
				</div>
			</form>
		</FormPageSheet>

		<FormPageSheet
			v-if="trainingOutlet && isGlobalAdmin"
			max-width="760px"
			:title="t('outlets.trainingTitle', { name: trainingOutlet.outlet_name })"
			:busy="trainingBusy"
			@close="closeTrainingDialog"
		>

			<div class="dialog-form">
				<NoticeBanner
					type="info"
					:inline="true"
					:dismissible="false"
					:message="t('outlets.trainingBanner')"
				/>
				<NoticeBanner
					v-if="trainingNotice.message"
					:type="trainingNotice.type"
					:inline="true"
					:message="trainingNotice.message"
					@close="trainingNotice.message = ''"
				/>

				<div class="training-card">
					<div class="training-card-body">
						<h4 class="training-card-title">{{ t("outlets.seedAction") }}</h4>
						<p class="training-card-text">{{ t("outlets.seedDescription") }}</p>
					</div>
					<button
						type="button"
						class="btn btn-primary action-btn"
						data-seed-training
						:disabled="trainingBusy"
						@click="runSeedTraining"
					>
						<span class="ms" aria-hidden="true">play_arrow</span>
						<span>{{ seeding ? t("outlets.seedRunning") : t("outlets.seedAction") }}</span>
					</button>
				</div>

				<div v-if="seedResult" class="summary-card" data-seed-summary>
					<div class="summary-columns">
						<div class="summary-group">
							<strong>{{ t("outlets.summaryCreated") }}</strong>
							<ul>
								<li v-for="item in formatStatEntries(seedResult.created)" :key="`sc-${item.key}`">
									<span>{{ item.label }}</span>
									<strong class="tabular-nums">{{ item.value }}</strong>
								</li>
							</ul>
						</div>
						<div class="summary-group">
							<strong>{{ t("outlets.summarySkipped") }}</strong>
							<ul>
								<li v-for="item in formatStatEntries(seedResult.skipped)" :key="`ss-${item.key}`">
									<span>{{ item.label }}</span>
									<strong class="tabular-nums">{{ item.value }}</strong>
								</li>
							</ul>
						</div>
					</div>
				</div>

				<div class="training-card training-card-danger">
					<div class="training-card-body">
						<h4 class="training-card-title">{{ t("outlets.resetOpenAction") }}</h4>
						<p class="training-card-text">{{ t("outlets.resetDescription") }}</p>
					</div>
					<button
						type="button"
						class="btn btn-danger action-btn"
						data-open-reset-training
						:disabled="trainingBusy"
						@click="openResetTrainingDialog"
					>
						<span class="ms" aria-hidden="true">delete</span>
						<span>{{ t("outlets.resetOpenAction") }}</span>
					</button>
				</div>

				<div v-if="resetResult" class="summary-card" data-reset-summary>
					<strong class="summary-title">{{ t("outlets.summaryDeleted") }}</strong>
					<ul class="summary-list-single">
						<li v-for="item in formatStatEntries(resetResult.deleted)" :key="`rd-${item.key}`">
							<span>{{ item.label }}</span>
							<strong class="tabular-nums">{{ item.value }}</strong>
						</li>
					</ul>
					<p class="summary-meta tabular-nums">
						{{ t("outlets.summaryFilesDeleted", { count: resetResult.files_deleted ?? 0 }) }}
					</p>
				</div>
			</div>
		</FormPageSheet>

		<CashierDialog
			v-if="resetDialogOpen && trainingOutlet && isGlobalAdmin"
			size="compact"
			role="alertdialog"
			:title="t('outlets.resetTitle')"
			:busy="resetting"
			@close="closeResetTrainingDialog"
		>
			<div class="dialog-form">
				<NoticeBanner
					type="warning"
					:inline="true"
					:dismissible="false"
					:message="t('outlets.resetWarning', { code: trainingOutletCode })"
				/>
				<NoticeBanner
					v-if="resetError"
					type="error"
					:inline="true"
					:message="resetError"
					@close="resetError = ''"
				/>
				<div class="form-field">
					<label for="reset-confirm-code" class="form-label">
						{{ t("outlets.resetConfirmLabel", { code: trainingOutletCode }) }}
					</label>
					<input
						id="reset-confirm-code"
						v-model="resetConfirmCode"
						type="text"
						autocomplete="off"
						class="form-input field-control uppercase-input"
						data-reset-confirm-code
						:placeholder="trainingOutletCode"
					/>
				</div>
				<label for="reset-catalog-toggle" class="checkbox-control">
					<input
						id="reset-catalog-toggle"
						v-model="resetCatalog"
						type="checkbox"
						data-reset-catalog
					/>
					<span>{{ t("outlets.resetCatalogLabel") }}</span>
				</label>
			</div>

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="resetting"
					@click="closeResetTrainingDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="button"
					class="btn btn-danger action-btn"
					data-confirm-reset-training
					:disabled="!isResetConfirmMatched || trainingBusy"
					@click="confirmResetTraining"
				>
					{{ resetting ? t("outlets.resetRunning") : t("outlets.resetSubmit") }}
				</button>
			</template>
		</CashierDialog>

		<ConfirmDialog
			v-if="pendingArchive && isGlobalAdmin"
			:tone="Number(pendingArchive.is_active) ? 'danger' : 'primary'"
			:title="Number(pendingArchive.is_active) ? t('outlets.archiveTitle') : t('outlets.activateTitle')"
			:message="
				Number(pendingArchive.is_active)
					? t('outlets.archiveMessage', { name: pendingArchive.outlet_name })
					: t('outlets.activateMessage', { name: pendingArchive.outlet_name })
			"
			:confirm-label="Number(pendingArchive.is_active) ? t('outlets.archiveAction') : t('outlets.activateAction')"
			:loading="archiving"
			@confirm="confirmArchiveToggle"
			@close="cancelArchiveToggle"
		/>
	</section>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref } from "vue"
import { callMethod } from "@/api/client"
import CashierDialog from "@/components/ui/CashierDialog.vue"
import ConfirmDialog from "@/components/ui/ConfirmDialog.vue"
import ShiftSlotsEditor from "@/components/shifts/ShiftSlotsEditor.vue"
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import ActionMenu from "@/components/ui/ActionMenu.vue"
import FormPageSheet from "@/components/ui/FormPageSheet.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import SearchableSelect from "@/components/ui/SearchableSelect.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { parseStrictNonNegative } from "@/utils/masterHelpers"
import { makeShiftSlotRow, validateAndNormalizeShiftSlots } from "@/utils/shiftSlots"

const STAT_LABEL_KEYS = Object.freeze({
	units: "outlets.statUnits",
	categories: "outlets.statCategories",
	products: "outlets.statProducts",
	packages: "outlets.statPackages",
	payment_methods: "outlets.statPayments",
	suppliers: "outlets.statSuppliers",
	expense_categories: "outlets.statExpenses",
	promos: "outlets.statPromos",
	coupons: "outlets.statCoupons",
	"POS 2 Order": "outlets.statOrders",
	"POS 2 Order (returns)": "outlets.statReturns",
	"POS 2 Shift": "outlets.statShifts",
	"POS 2 Queue Counter": "outlets.statQueues",
	"POS 2 Unit": "outlets.statUnits",
	"POS 2 Category": "outlets.statCategories",
	"POS 2 Product": "outlets.statProducts",
	"POS 2 Package": "outlets.statPackages",
	"POS 2 Payment Method": "outlets.statPayments",
	"POS 2 Supplier": "outlets.statSuppliers",
	"POS 2 Expense Category": "outlets.statExpenses",
	"POS 2 Promo": "outlets.statPromos",
	"POS 2 Coupon": "outlets.statCoupons",
	"POS 2 Customer": "outlets.statCustomers",
	"POS 2 Purchase Order": "outlets.statPurchaseOrders",
	"POS 2 Purchase Receipt": "outlets.statPurchaseReceipts",
	"POS 2 Purchase Payment": "outlets.statPurchasePayments",
	"POS 2 Stock Entry": "outlets.statStockEntries",
	"POS 2 Stock Ledger": "outlets.statStockLedgers",
	"POS 2 HPP History": "outlets.statHppHistories",
	"POS 2 Expense": "outlets.statExpenseEntries",
	"POS 2 Refund Code": "outlets.statRefundCodes",
	"POS 2 Price List": "outlets.statPriceLists",
})

const auth = useAuthStore()
const isAdmin = computed(() => auth.hasCapability("can_manage_outlet_settings"))
const isGlobalAdmin = computed(() => Boolean(auth.isGlobalAdmin))
const canDuplicate = computed(() => isAdmin.value && outlets.value.length >= 2)

const outlets = ref([])
const activeTab = ref("registered")
const frcLoaded = ref(false)
const hqPriceLists = ref([])
let hqPriceListsLoaded = false

const hqPriceListOptions = computed(() => {
	const seen = new Set()
	const opts = []
	for (const raw of hqPriceLists.value) {
		const name = String(raw || "").trim()
		if (!name || seen.has(name)) continue
		seen.add(name)
		opts.push({ value: name, label: name })
	}
	const current = String(form.hq_price_list || "").trim()
	if (current && !seen.has(current)) {
		opts.unshift({ value: current, label: current })
	}
	return opts
})
const useHqPriceListSelect = computed(
	() => form.hq_bridge_mode === "Same-Site" && hqPriceListOptions.value.length > 0,
)

async function ensureHqPriceListsLoaded() {
	if (!isGlobalAdmin.value || hqPriceListsLoaded) return
	hqPriceListsLoaded = true
	try {
		const res = await callMethod("ropi_pos_2.api.admin.list_hq_price_lists")
		if (isMounted && Array.isArray(res?.items)) {
			hqPriceLists.value = res.items
		}
	} catch {
		// Non-blocking suggestion list; manual text input still works.
	}
}
const frcAvailable = ref(true)
const frcLoading = ref(false)
const frcItems = ref([])
const frcSummary = reactive({ total: 0, active: 0, inactive: 0, unregistered: 0 })
const frcSearch = ref("")
const frcStatusFilter = ref("all")
const frcFilterOpen = ref(false)
const togglingCustomerId = ref("")
const selectedFrcCustomerId = ref("")
const editingOutlet = ref(null)
const searchQuery = ref("")
const includeInactive = ref(false)
const filterOpen = ref(false)
const loading = ref(false)
const saving = ref(false)
const logoUploading = ref(false)
const archiving = ref(false)
const duplicating = ref(false)
const seeding = ref(false)
const resetting = ref(false)
const dialogOpen = ref(false)
const duplicateOpen = ref(false)
const resetDialogOpen = ref(false)
const formError = ref("")
const testingHq = ref(false)
const hqTestResult = reactive({ type: "info", message: "" })
const duplicateError = ref("")
const resetError = ref("")
const pendingArchive = ref(null)
const trainingOutlet = ref(null)
const resetConfirmCode = ref("")
const resetCatalog = ref(false)
const duplicateResult = ref(null)
const seedResult = ref(null)
const resetResult = ref(null)
const notice = reactive({ type: "info", message: "" })
const trainingNotice = reactive({ type: "info", message: "" })
const form = reactive(emptyForm())
const duplicateForm = reactive({
	source_outlet: "",
	target_outlet: "",
	include_suppliers: false,
	include_promos: false,
})

let isMounted = true
let loadSeq = 0
let frcLoadSeq = 0
let dialogSeq = 0
let actionSeq = 0

const isEditing = computed(() => Boolean(form.editingName))
const trainingBusy = computed(() => seeding.value || resetting.value)
const trainingOutletCode = computed(() =>
	String(trainingOutlet.value?.outlet_code || trainingOutlet.value?.name || "")
		.trim()
		.toUpperCase(),
)
const isResetConfirmMatched = computed(
	() =>
		Boolean(trainingOutletCode.value) &&
		resetConfirmCode.value.trim().toUpperCase() === trainingOutletCode.value,
)
const showDiscountFailClosedWarning = computed(
	() =>
		Boolean(form.allow_cashier_manual_discount) &&
		Number(form.max_cashier_discount_pct || 0) === 0,
)
const globalShiftSlots = computed(() => {
	const fromEditing = editingOutlet.value?.global_shift_slots
	if (Array.isArray(fromEditing)) {
		return fromEditing
	}
	const fromList = outlets.value.find((row) => Array.isArray(row?.global_shift_slots))
		?.global_shift_slots
	return Array.isArray(fromList) ? fromList : []
})
const outletShiftInheritText = computed(() => {
	if (!globalShiftSlots.value.length) {
		return t("outlets.shiftSlotsNoGlobal")
	}
	const names = globalShiftSlots.value
		.map((slot) =>
			slot.start_time && slot.end_time
				? `${slot.slot_name} (${slot.start_time} - ${slot.end_time})`
				: slot.slot_name,
		)
		.join(", ")
	return t("outlets.shiftSlotsInheritGlobal", {
		count: globalShiftSlots.value.length,
		names,
	})
})
const receiptTaxSummary = computed(() => {
	const parts = [form.receipt_paper_width || "58mm"]
	if (form.enable_tax) {
		parts.push(`${form.tax_label || "Pajak"} ${Number(form.tax_pct || 0)}%`)
	} else {
		parts.push(t("outlets.taxSummaryOff"))
	}
	if (form.enable_service_charge) {
		parts.push(`${form.service_charge_label || "Layanan"} ${Number(form.service_charge_pct || 0)}%`)
	}
	return parts.join(" · ")
})
const advancedSummary = computed(() => {
	if (isGlobalAdmin.value) {
		return hqModeLabel(form.hq_bridge_mode)
	}
	const enabled = [form.enable_production_bom, form.enable_supplier_payables].filter(Boolean).length
	return enabled > 0
		? t("outlets.advancedActiveCount", { count: enabled })
		: t("outlets.advancedOptional")
})
const activeFilterCount = computed(() => (includeInactive.value ? 1 : 0))
const frcActiveFilterCount = computed(() => (frcStatusFilter.value !== "all" ? 1 : 0))

const filteredFrcItems = computed(() => {
	const keyword = frcSearch.value.trim().toLowerCase()
	if (!keyword) {
		return frcItems.value
	}
	return frcItems.value.filter((row) =>
		[
			row.customer_name,
			row.customer_id,
			row.territory,
			row.outlet?.outlet_code,
			row.outlet?.outlet_name,
		]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword)),
	)
})

const selectedFrcCustomer = computed(() =>
	selectedFrcCustomerId.value
		? frcItems.value.find((row) => row.customer_id === selectedFrcCustomerId.value) || null
		: null,
)

const frcColumns = computed(() => [
	{ key: "customer", label: t("outlets.frcColCustomer") },
	{ key: "pos_outlet", label: t("outlets.frcColOutlet"), width: "170px" },
	{ key: "pos_status", label: t("outlets.frcColStatus"), width: "140px" },
])

const filteredOutlets = computed(() => {
	const keyword = searchQuery.value.trim().toLowerCase()
	if (!keyword) {
		return outlets.value
	}
	return outlets.value.filter((row) =>
		[row.outlet_code, row.name, row.outlet_name, row.address, row.phone]
			.filter(Boolean)
			.some((val) => String(val).toLowerCase().includes(keyword)),
	)
})

const columns = computed(() => {
	const base = [
		{ key: "outlet", label: t("outlets.colOutlet") },
		{ key: "phone", label: t("outlets.colContact"), width: "150px" },
		{ key: "receipt_paper_width", label: t("outlets.colPaper"), width: "110px" },
	]
	if (isAdmin.value) {
		base.push({ key: "hq_bridge_mode", label: t("outlets.colHq"), width: "150px" })
	}
	base.push({ key: "status", label: t("common.status"), width: "110px" })
	return base
})

function emptyForm() {
	return {
		editingName: "",
		outlet_code: "",
		outlet_name: "",
		address: "",
		phone: "",
		logo: "",
		receipt_header: "",
		receipt_footer: "",
		receipt_paper_width: "58mm",
		require_shift: true,
		enable_shift_slots: false,
		shift_slots: [],
		enable_blind_closing: false,
		enable_inventory: false,
		enable_production_bom: false,
		enable_supplier_payables: false,
		allow_negative_stock: false,
		enable_queue_number: false,
		enable_kitchen_slip: false,
		allow_cashier_void: false,
		allow_cashier_manual_discount: false,
		max_cashier_discount_pct: 0,
		enable_tax: false,
		tax_label: "PB1",
		tax_pct: 0,
		enable_service_charge: false,
		service_charge_label: "Service",
		service_charge_pct: 0,
		rounding_step: "0",
		is_active: true,
		is_training: false,
		hq_bridge_mode: "Off",
		hq_base_url: "",
		hq_customer_name: "",
		hq_auto_submit_so: false,
		hq_item_groups: "",
		hq_price_list: "",
		hq_api_key: "",
		hq_api_secret: "",
		hq_webhook_secret: "",
		has_hq_api_key: false,
		has_hq_api_secret: false,
		has_hq_webhook_secret: false,
		clear_hq_credentials: false,
		clear_hq_webhook_secret: false,
	}
}

function hqModeLabel(mode) {
	if (mode === "Remote REST API") {
		return t("outlets.hqRemote")
	}
	if (mode === "Same-Site") {
		return t("outlets.hqSameSite")
	}
	return t("outlets.hqOff")
}

function hqModeHint(mode) {
	if (mode === "Remote REST API") {
		return t("outlets.hqHintRemote")
	}
	if (mode === "Same-Site") {
		return t("outlets.hqHintSameSite")
	}
	return t("outlets.hqHintOff")
}

function formatStatEntries(stats) {
	if (!stats || typeof stats !== "object") {
		return []
	}
	return Object.entries(stats).map(([key, value]) => ({
		key,
		label: STAT_LABEL_KEYS[key] ? t(STAT_LABEL_KEYS[key]) : key,
		value: Number(value ?? 0),
	}))
}

function setNotice(type, message) {
	notice.type = type
	notice.message = message
}

function clearNotice() {
	notice.message = ""
}

function normalizeCodeInput() {
	form.outlet_code = String(form.outlet_code || "").toUpperCase()
}

function applyFilters() {
	filterOpen.value = false
	loadOutlets()
}

function resetFilters() {
	searchQuery.value = ""
	includeInactive.value = false
	filterOpen.value = false
	loadOutlets()
}

function selectTab(tab) {
	activeTab.value = tab
	if (tab === "frc" && isGlobalAdmin.value) {
		loadFrcCustomers()
	}
}

function frcStatusLabel(status) {
	if (status === "active") return t("outlets.frcStatusBadgeActive")
	if (status === "inactive") return t("outlets.frcStatusBadgeInactive")
	return t("outlets.frcStatusBadgeUnregistered")
}

function frcStatusTone(status) {
	if (status === "active") return "success"
	if (status === "inactive") return "gray"
	return "warning"
}

function applyFrcFilters() {
	frcFilterOpen.value = false
	loadFrcCustomers()
}

function resetFrcFilters() {
	frcSearch.value = ""
	frcStatusFilter.value = "all"
	frcFilterOpen.value = false
	loadFrcCustomers()
}

async function loadFrcCustomers({ suppressError = false } = {}) {
	if (!isGlobalAdmin.value) {
		return true
	}
	const seq = ++frcLoadSeq
	frcLoading.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.admin.list_frc_customers", {
			status: frcStatusFilter.value,
		})
		if (!isMounted || seq !== frcLoadSeq) {
			return true
		}
		frcAvailable.value = Boolean(res?.available)
		frcItems.value = Array.isArray(res?.items) ? res.items : []
		Object.assign(frcSummary, {
			total: Number(res?.summary?.total ?? 0),
			active: Number(res?.summary?.active ?? 0),
			inactive: Number(res?.summary?.inactive ?? 0),
			unregistered: Number(res?.summary?.unregistered ?? 0),
		})
		frcLoaded.value = true
		return true
	} catch (error) {
		if (!isMounted || seq !== frcLoadSeq) {
			return true
		}
		if (!suppressError) {
			setNotice("error", error?.message || t("common.loadFailed"))
		}
		return false
	} finally {
		if (isMounted && seq === frcLoadSeq) {
			frcLoading.value = false
		}
	}
}

async function toggleFrcAccess(row) {
	if (!isGlobalAdmin.value || !row?.customer_id || togglingCustomerId.value) {
		return
	}
	const nextEnabled = row.pos_status === "active" ? 0 : 1
	const reqActionSeq = ++actionSeq
	const isCurrent = () => isMounted && actionSeq === reqActionSeq

	togglingCustomerId.value = row.customer_id
	try {
		const res = await callMethod("ropi_pos_2.api.admin.set_frc_outlet_access", {
			customer: row.customer_id,
			enabled: nextEnabled,
		})
		if (!isCurrent()) {
			return
		}
		const action = res?.action || ""
		const statusMessage =
			action === "created"
				? t("outlets.frcCreatedNotice", { name: row.customer_name })
				: action === "activated"
					? t("outlets.frcActivatedNotice", { name: row.customer_name })
					: t("outlets.frcDeactivatedNotice", { name: row.customer_name })
		setNotice(nextEnabled ? "success" : "warning", statusMessage)
		await refreshAfterMutation({
			includeOutlets: true,
			noticeTarget: "page",
			baseMessage: statusMessage,
		})
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		setNotice("error", error?.message || t("common.saveFailed"))
	} finally {
		if (isCurrent()) {
			togglingCustomerId.value = ""
		}
	}
}

function openFrcDetail(row) {
	if (!row?.customer_id) {
		return
	}
	selectedFrcCustomerId.value = row.customer_id
}

function closeFrcDetail() {
	if (!togglingCustomerId.value) {
		selectedFrcCustomerId.value = ""
	}
}

async function openFrcOutletConfig(row) {
	if (!row?.outlet?.name) {
		return
	}
	try {
		const fullOutlet = await callMethod("ropi_pos_2.api.admin.get_outlet", {
			outlet: row.outlet.name,
		})
		if (isMounted && fullOutlet) {
			selectedFrcCustomerId.value = ""
			openEditDialog(fullOutlet)
		}
	} catch (error) {
		if (isMounted) {
			setNotice("error", error?.message || t("common.loadFailed"))
		}
	}
}

function handleVisibilityRefresh() {
	if (
		isMounted &&
		isGlobalAdmin.value &&
		activeTab.value === "frc" &&
		typeof document !== "undefined" &&
		document.visibilityState === "visible"
	) {
		loadFrcCustomers({ suppressError: true })
	}
}

async function loadOutlets({ suppressError = false } = {}) {
	const seq = ++loadSeq
	loading.value = true
	try {
		const rows = await callMethod("ropi_pos_2.api.admin.list_outlets", {
			include_inactive: includeInactive.value ? 1 : 0,
		})
		if (!isMounted || seq !== loadSeq) {
			return true
		}
		outlets.value = Array.isArray(rows) ? rows : []
		return true
	} catch (error) {
		if (!isMounted || seq !== loadSeq) {
			return true
		}
		if (!suppressError) {
			setNotice("error", error?.message || t("common.loadFailed"))
		}
		return false
	} finally {
		if (isMounted && seq === loadSeq) {
			loading.value = false
		}
	}
}

async function refreshAfterMutation({
	includeOutlets = false,
	noticeTarget = "page",
	baseMessage = "",
	isDialogCurrent = null,
} = {}) {
	let refreshFailed = false
	if (includeOutlets) {
		const ok = await loadOutlets({ suppressError: true })
		if (!ok) {
			refreshFailed = true
		}
		if (isGlobalAdmin.value && activeTab.value === "frc") {
			const frcOk = await loadFrcCustomers({ suppressError: true })
			if (!frcOk) {
				refreshFailed = true
			}
		}
	}
	try {
		await auth.loadContext()
	} catch {
		refreshFailed = true
	}
	if (!refreshFailed || !isMounted) {
		return
	}
	const warningMessage = t("outlets.refreshPartialWarning", {
		message: baseMessage,
	})
	if (noticeTarget === "training" && trainingOutlet.value && (!isDialogCurrent || isDialogCurrent())) {
		trainingNotice.type = "warning"
		trainingNotice.message = warningMessage
		return
	}
	setNotice("warning", warningMessage)
}

function openCreateDialog() {
	if (!isGlobalAdmin.value) {
		return
	}
	dialogSeq += 1
	formError.value = ""
	logoUploading.value = false
	editingOutlet.value = null
	Object.assign(form, emptyForm())
	dialogOpen.value = true
	void ensureHqPriceListsLoaded()
}

function openEditDialog(row) {
	dialogSeq += 1
	formError.value = ""
	hqTestResult.message = ""
	testingHq.value = false
	logoUploading.value = false
	editingOutlet.value = row
	Object.assign(form, {
		...emptyForm(),
		editingName: row.name,
		outlet_code: String(row.outlet_code || row.name || "").toUpperCase(),
		outlet_name: row.outlet_name || "",
		address: row.address || "",
		phone: row.phone || "",
		logo: row.logo || "",
		receipt_header: row.receipt_header || "",
		receipt_footer: row.receipt_footer || "",
		receipt_paper_width: row.receipt_paper_width || "58mm",
		require_shift: Boolean(Number(row.require_shift ?? 1)),
		enable_shift_slots: Boolean(Number(row.enable_shift_slots ?? 0)),
		shift_slots: Array.isArray(row.shift_slots)
			? row.shift_slots.map((slot, idx) => makeShiftSlotRow(slot, idx))
			: [],
		enable_blind_closing: Boolean(Number(row.enable_blind_closing ?? 0)),
		enable_inventory: Boolean(Number(row.enable_inventory ?? 0)),
		enable_production_bom: Boolean(Number(row.enable_production_bom ?? 0)),
		enable_supplier_payables: Boolean(Number(row.enable_supplier_payables ?? 0)),
		allow_negative_stock: Boolean(Number(row.allow_negative_stock ?? 0)),
		enable_queue_number: Boolean(Number(row.enable_queue_number ?? 0)),
		enable_kitchen_slip: Boolean(Number(row.enable_kitchen_slip ?? 0)),
		allow_cashier_void: Boolean(Number(row.allow_cashier_void ?? 0)),
		allow_cashier_manual_discount: Boolean(Number(row.allow_cashier_manual_discount ?? 0)),
		max_cashier_discount_pct: Number(row.max_cashier_discount_pct ?? 0),
		enable_tax: Boolean(Number(row.enable_tax ?? 0)),
		tax_label: row.tax_label ?? "PB1",
		tax_pct: Number(row.tax_pct ?? 0),
		enable_service_charge: Boolean(Number(row.enable_service_charge ?? 0)),
		service_charge_label: row.service_charge_label ?? "Service",
		service_charge_pct: Number(row.service_charge_pct ?? 0),
		rounding_step: String(row.rounding_step ?? "0"),
		is_active: Boolean(Number(row.is_active ?? 1)),
		is_training: Boolean(Number(row.is_training ?? 0)),
		hq_bridge_mode: row.hq_bridge_mode || "Off",
		hq_base_url: row.hq_base_url || "",
		hq_customer_name: row.hq_customer_name || "",
		hq_auto_submit_so: Boolean(Number(row.hq_auto_submit_so ?? 0)),
		hq_item_groups: row.hq_item_groups || "",
		hq_price_list: row.hq_price_list || "",
		hq_api_key: "",
		hq_api_secret: "",
		hq_webhook_secret: "",
		has_hq_api_key: Boolean(row.has_hq_api_key),
		has_hq_api_secret: Boolean(row.has_hq_api_secret),
		has_hq_webhook_secret: Boolean(row.has_hq_webhook_secret),
		clear_hq_credentials: false,
		clear_hq_webhook_secret: false,
	})
	dialogOpen.value = true
	void ensureHqPriceListsLoaded()
}

async function runTestHqConnection() {
	if (!isGlobalAdmin.value || !form.editingName || testingHq.value) {
		return
	}
	const reqSeq = dialogSeq
	testingHq.value = true
	hqTestResult.message = ""
	try {
		const res = await callMethod("ropi_pos_2.api.admin.test_hq_connection", {
			outlet: form.editingName,
		})
		if (!isMounted || dialogSeq !== reqSeq) return
		if (res?.ok) {
			hqTestResult.type = "success"
			hqTestResult.message = t("outlets.testHqConnectionSuccess", {
				mode: res.mode || form.hq_bridge_mode,
				warehouses: Number(res.warehouse_count ?? 0),
				items: Number(res.sample_item_count ?? 0),
				priceList: res.price_list || "-",
			})
		} else {
			hqTestResult.type = "error"
			hqTestResult.message = t("outlets.testHqConnectionFailed", {
				error: res?.error || t("common.loadFailed"),
			})
		}
	} catch (error) {
		if (!isMounted || dialogSeq !== reqSeq) return
		hqTestResult.type = "error"
		hqTestResult.message = t("outlets.testHqConnectionFailed", {
			error: error?.message || t("common.loadFailed"),
		})
	} finally {
		if (isMounted && dialogSeq === reqSeq) {
			testingHq.value = false
		}
	}
}

function closeDialog() {
	if (!saving.value && !logoUploading.value) {
		dialogSeq += 1
		dialogOpen.value = false
		editingOutlet.value = null
		formError.value = ""
		form.hq_api_key = ""
		form.hq_api_secret = ""
		form.hq_webhook_secret = ""
		hqTestResult.message = ""
		testingHq.value = false
	}
}

function openTrainingFromEdit() {
	const target = editingOutlet.value
	if (!target || saving.value || logoUploading.value) {
		return
	}
	closeDialog()
	openTrainingDialog(target)
}

function parsePercentField(raw, label) {
	const value = parseStrictNonNegative(raw, { allowEmpty: true, defaultValue: 0 })
	if (value === null || value > 100) {
		formError.value = t("outlets.invalidPercent", { field: label })
		return null
	}
	return value
}

function buildOutletPayload(creating) {
	const outletName = String(form.outlet_name || "").trim()
	if (!outletName) {
		formError.value = t("outlets.nameRequired")
		return null
	}

	const maxDiscountPct = parsePercentField(
		form.max_cashier_discount_pct,
		t("outlets.maxDiscountPctLabel"),
	)
	if (maxDiscountPct === null) {
		return null
	}
	const taxPct = parsePercentField(form.tax_pct, t("outlets.taxPctField"))
	if (taxPct === null) {
		return null
	}
	const serviceChargePct = parsePercentField(
		form.service_charge_pct,
		t("outlets.serviceChargePctField"),
	)
	if (serviceChargePct === null) {
		return null
	}

	let normalizedShiftSlots = null
	if (form.enable_shift_slots) {
		const slotsValidation = validateAndNormalizeShiftSlots(form.shift_slots, {
			nameRequired: t("shifts.slotNameRequired"),
			duplicate: t("shifts.slotDuplicate"),
			timePair: t("shifts.slotTimePair"),
			timeInvalid: t("shifts.slotTimeInvalid"),
		})
		if (!slotsValidation.ok) {
			formError.value = slotsValidation.error
			return null
		}
		normalizedShiftSlots = slotsValidation.rows
	}

	const data = {
		outlet_name: outletName,
		address: String(form.address || "").trim(),
		phone: String(form.phone || "").trim(),
		receipt_header: String(form.receipt_header || "").trim(),
		receipt_footer: String(form.receipt_footer || "").trim(),
		receipt_paper_width: form.receipt_paper_width || "58mm",
		require_shift: form.require_shift ? 1 : 0,
		enable_shift_slots: form.enable_shift_slots ? 1 : 0,
		enable_blind_closing: form.enable_blind_closing ? 1 : 0,
		enable_production_bom: form.enable_production_bom ? 1 : 0,
		enable_supplier_payables: form.enable_supplier_payables ? 1 : 0,
		allow_negative_stock: form.allow_negative_stock ? 1 : 0,
		...(normalizedShiftSlots !== null ? { shift_slots: normalizedShiftSlots } : {}),
		enable_queue_number: form.enable_queue_number ? 1 : 0,
		enable_kitchen_slip: form.enable_kitchen_slip ? 1 : 0,
		allow_cashier_void: form.allow_cashier_void ? 1 : 0,
		allow_cashier_manual_discount: form.allow_cashier_manual_discount ? 1 : 0,
		max_cashier_discount_pct: maxDiscountPct,
		enable_tax: form.enable_tax ? 1 : 0,
		tax_label: String(form.tax_label || "").trim(),
		tax_pct: taxPct,
		enable_service_charge: form.enable_service_charge ? 1 : 0,
		service_charge_label: String(form.service_charge_label || "").trim(),
		service_charge_pct: serviceChargePct,
		rounding_step: String(form.rounding_step ?? "0"),
	}

	if (creating) {
		const code = String(form.outlet_code || "").trim().toUpperCase()
		if (!code) {
			formError.value = t("outlets.codeRequired")
			return null
		}
		data.outlet_code = code
	} else {
		data.logo = form.logo || ""
	}

	// Strict role-scoped payloads: never send forbidden keys to update_outlet.
	if (isGlobalAdmin.value) {
		data.is_active = form.is_active ? 1 : 0
		data.is_training = form.is_training ? 1 : 0
		data.enable_inventory = form.enable_inventory ? 1 : 0
		data.hq_bridge_mode = form.hq_bridge_mode || "Off"
		data.hq_base_url = String(form.hq_base_url || "").trim()
		data.hq_customer_name = String(form.hq_customer_name || "").trim()
		data.hq_auto_submit_so = form.hq_auto_submit_so ? 1 : 0
		data.hq_item_groups = String(form.hq_item_groups || "").trim()
		data.hq_price_list = String(form.hq_price_list || "").trim()
		if (!creating && form.clear_hq_credentials) {
			data.clear_hq_credentials = 1
		}
		if (!creating && form.clear_hq_webhook_secret) {
			data.clear_hq_webhook_secret = 1
		}
		const newKey = String(form.hq_api_key || "").trim()
		if (newKey) {
			data.hq_api_key = newKey
		}
		const newSecret = String(form.hq_api_secret || "").trim()
		if (newSecret) {
			data.hq_api_secret = newSecret
		}
		const newWebhookSecret = String(form.hq_webhook_secret || "").trim()
		if (newWebhookSecret) {
			data.hq_webhook_secret = newWebhookSecret
		}
	}

	return data
}

async function submitOutletForm() {
	if (saving.value || logoUploading.value) {
		return
	}
	formError.value = ""
	const creating = !isEditing.value
	if (creating && !isGlobalAdmin.value) {
		return
	}
	const data = buildOutletPayload(creating)
	if (!data) {
		return
	}

	const reqDialogSeq = dialogSeq
	const targetOutlet = form.editingName
	const outletLabel = data.outlet_name
	const isCurrent = () => isMounted && dialogSeq === reqDialogSeq

	saving.value = true
	try {
		if (creating) {
			await callMethod("ropi_pos_2.api.admin.create_outlet", { data })
		} else {
			await callMethod("ropi_pos_2.api.admin.update_outlet", {
				outlet: targetOutlet,
				data,
			})
		}
		if (!isCurrent()) {
			return
		}
		form.hq_api_key = ""
		form.hq_api_secret = ""
		saving.value = false
		dialogSeq += 1
		dialogOpen.value = false
		const successMessage = creating
			? t("outlets.created", { name: outletLabel })
			: t("outlets.updated", { name: outletLabel })
		setNotice("success", successMessage)
		await refreshAfterMutation({
			includeOutlets: true,
			noticeTarget: "page",
			baseMessage: successMessage,
		})
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		formError.value = error?.message || t("common.saveFailed")
	} finally {
		form.hq_api_key = ""
		form.hq_api_secret = ""
		form.hq_webhook_secret = ""
		if (isCurrent()) {
			saving.value = false
		}
	}
}

function requestArchiveToggle(row) {
	if (!isGlobalAdmin.value) {
		return
	}
	actionSeq += 1
	pendingArchive.value = row
}

function cancelArchiveToggle() {
	if (!archiving.value) {
		actionSeq += 1
		pendingArchive.value = null
	}
}

async function confirmArchiveToggle() {
	if (!isGlobalAdmin.value || !pendingArchive.value || archiving.value) {
		return
	}
	const target = pendingArchive.value
	const nextActive = Number(target.is_active) ? 0 : 1
	const reqSeq = actionSeq
	const isCurrent = () => isMounted && actionSeq === reqSeq

	archiving.value = true
	try {
		await callMethod("ropi_pos_2.api.admin.archive_outlet", {
			outlet: target.name,
			is_active: nextActive,
		})
		if (!isCurrent()) {
			return
		}
		archiving.value = false
		actionSeq += 1
		pendingArchive.value = null
		if (editingOutlet.value?.name === target.name) {
			dialogOpen.value = false
			editingOutlet.value = null
		}
		const statusMessage = nextActive
			? t("outlets.activatedSuccess", { name: target.outlet_name })
			: t("outlets.archivedSuccess", { name: target.outlet_name })
		setNotice(nextActive ? "success" : "warning", statusMessage)
		await refreshAfterMutation({
			includeOutlets: true,
			noticeTarget: "page",
			baseMessage: statusMessage,
		})
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		archiving.value = false
		actionSeq += 1
		pendingArchive.value = null
		setNotice("error", error?.message || t("common.saveFailed"))
	} finally {
		if (isCurrent()) {
			archiving.value = false
		}
	}
}

function openDuplicateDialog() {
	if (!canDuplicate.value) {
		return
	}
	dialogSeq += 1
	duplicateError.value = ""
	duplicateResult.value = null
	duplicateForm.source_outlet = outlets.value[0]?.name || ""
	duplicateForm.target_outlet = outlets.value[1]?.name || ""
	duplicateForm.include_suppliers = false
	duplicateForm.include_promos = false
	duplicateOpen.value = true
}

function closeDuplicateDialog() {
	if (!duplicating.value) {
		dialogSeq += 1
		duplicateOpen.value = false
		duplicateError.value = ""
		duplicateResult.value = null
	}
}

async function submitDuplicate() {
	if (!isAdmin.value || duplicating.value) {
		return
	}
	duplicateError.value = ""
	duplicateResult.value = null
	const sourceCode = String(duplicateForm.source_outlet || "").trim().toUpperCase()
	const targetCode = String(duplicateForm.target_outlet || "").trim().toUpperCase()
	if (!sourceCode || !targetCode || sourceCode === targetCode) {
		duplicateError.value = t("outlets.duplicateSameOutletError")
		return
	}

	const reqDialogSeq = dialogSeq
	const isCurrent = () => isMounted && dialogSeq === reqDialogSeq

	duplicating.value = true
	try {
		const res = await callMethod("ropi_pos_2.api.admin.duplicate_outlet_catalog", {
			source_outlet: String(duplicateForm.source_outlet || "").trim(),
			target_outlet: String(duplicateForm.target_outlet || "").trim(),
			include_suppliers: duplicateForm.include_suppliers ? 1 : 0,
			include_promos: duplicateForm.include_promos ? 1 : 0,
		})
		if (!isCurrent()) {
			return
		}
		duplicateResult.value = res || { copied: {}, skipped: {}, files_cloned: 0 }
		setNotice("success", t("outlets.duplicateSuccess"))
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		duplicateError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrent()) {
			duplicating.value = false
		}
	}
}

function openTrainingDialog(row) {
	if (!isGlobalAdmin.value || !Number(row.is_training)) {
		return
	}
	dialogSeq += 1
	trainingOutlet.value = row
	trainingNotice.message = ""
	seedResult.value = null
	resetResult.value = null
	resetDialogOpen.value = false
	resetConfirmCode.value = ""
	resetCatalog.value = false
	resetError.value = ""
}

function closeTrainingDialog() {
	if (!trainingBusy.value) {
		dialogSeq += 1
		trainingOutlet.value = null
		trainingNotice.message = ""
		seedResult.value = null
		resetResult.value = null
		resetDialogOpen.value = false
		resetConfirmCode.value = ""
		resetCatalog.value = false
		resetError.value = ""
	}
}

async function runSeedTraining() {
	if (!isGlobalAdmin.value || !trainingOutlet.value || trainingBusy.value) {
		return
	}
	const reqDialogSeq = dialogSeq
	const targetName = trainingOutlet.value.name
	const isCurrent = () => isMounted && dialogSeq === reqDialogSeq

	seeding.value = true
	trainingNotice.message = ""
	try {
		const res = await callMethod("ropi_pos_2.api.admin.seed_training_data", {
			outlet: targetName,
		})
		if (!isCurrent()) {
			return
		}
		seedResult.value = res || { created: {}, skipped: {} }
		seeding.value = false
		const seedMessage = t("outlets.seedSuccess")
		trainingNotice.type = "success"
		trainingNotice.message = seedMessage
		await refreshAfterMutation({
			includeOutlets: false,
			noticeTarget: "training",
			baseMessage: seedMessage,
			isDialogCurrent: isCurrent,
		})
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		trainingNotice.type = "error"
		trainingNotice.message = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrent()) {
			seeding.value = false
		}
	}
}

function openResetTrainingDialog() {
	if (!isGlobalAdmin.value || !trainingOutlet.value || trainingBusy.value) {
		return
	}
	resetConfirmCode.value = ""
	resetCatalog.value = false
	resetError.value = ""
	resetDialogOpen.value = true
}

function closeResetTrainingDialog() {
	if (!resetting.value) {
		resetDialogOpen.value = false
		resetConfirmCode.value = ""
		resetCatalog.value = false
		resetError.value = ""
	}
}

async function confirmResetTraining() {
	if (
		!isGlobalAdmin.value ||
		!trainingOutlet.value ||
		!isResetConfirmMatched.value ||
		trainingBusy.value
	) {
		return
	}
	const reqDialogSeq = dialogSeq
	const targetName = trainingOutlet.value.name
	const confirmCode = trainingOutletCode.value
	const shouldResetCatalog = resetCatalog.value ? 1 : 0
	const isCurrent = () => isMounted && dialogSeq === reqDialogSeq

	resetting.value = true
	resetError.value = ""
	try {
		const res = await callMethod("ropi_pos_2.api.admin.reset_training_data", {
			outlet: targetName,
			confirm_outlet_code: confirmCode,
			reset_catalog: shouldResetCatalog,
		})
		if (!isCurrent()) {
			return
		}
		resetResult.value = res || { deleted: {}, files_deleted: 0 }
		resetDialogOpen.value = false
		resetConfirmCode.value = ""
		resetCatalog.value = false
		resetting.value = false
		const resetMessage = t("outlets.resetSuccess", { code: confirmCode })
		trainingNotice.type = "success"
		trainingNotice.message = resetMessage
		await refreshAfterMutation({
			includeOutlets: false,
			noticeTarget: "training",
			baseMessage: resetMessage,
			isDialogCurrent: isCurrent,
		})
	} catch (error) {
		if (!isCurrent()) {
			return
		}
		resetError.value = error?.message || t("common.saveFailed")
	} finally {
		if (isCurrent()) {
			resetting.value = false
		}
	}
}

onMounted(() => {
	loadOutlets()
	if (typeof document !== "undefined") {
		document.addEventListener("visibilitychange", handleVisibilityRefresh)
	}
})

onBeforeUnmount(() => {
	isMounted = false
	loadSeq += 1
	frcLoadSeq += 1
	dialogSeq += 1
	actionSeq += 1
	if (typeof document !== "undefined") {
		document.removeEventListener("visibilitychange", handleVisibilityRefresh)
	}
	form.hq_api_key = ""
	form.hq_api_secret = ""
})
</script>

<style scoped>
.master-page {
	width: 100%;
	max-width: 1040px;
	margin: 0 auto;
	display: flex;
	flex-direction: column;
	gap: 12px;
}
.page-notice {
	margin: 0;
}
.outlet-tabs {
	display: inline-flex;
	align-items: center;
	gap: 3px;
	padding: 3px;
	background: #eef2f6;
	border: 1px solid #e2e8f0;
	border-radius: 10px;
	align-self: flex-start;
	max-width: 100%;
}
.outlet-tab-btn {
	display: inline-flex;
	align-items: center;
	justify-content: center;
	gap: 6px;
	min-height: 36px;
	padding: 0 12px;
	border: 0;
	border-radius: 7px;
	background: transparent;
	color: #475569;
	font-size: 13px;
	font-weight: 500;
	cursor: pointer;
	touch-action: manipulation;
	user-select: none;
	-webkit-user-select: none;
	transition:
		background-color 120ms ease-out,
		color 120ms ease-out,
		box-shadow 120ms ease-out;
}
.outlet-tab-btn.active {
	background: #ffffff;
	color: #0f172a;
	font-weight: 600;
	box-shadow: 0 1px 2px rgba(15, 23, 42, 0.08);
}
.tab-count {
	font-size: 11.5px;
	font-weight: 700;
	padding: 1px 6px;
	border-radius: 999px;
	background: rgba(255, 255, 255, 0.72);
	color: #475569;
}
.outlet-tab-btn.active .tab-count {
	background: #eef2f6;
	color: #0f172a;
}
.card-list {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.outlet-card {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 12px;
	padding: 13px 14px;
	cursor: pointer;
	touch-action: manipulation;
	transition:
		border-color 120ms ease-out,
		background-color 120ms ease-out;
}
.outlet-card:active {
	background: #f8fafc;
}
.outlet-card:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
}
.outlet-card.is-inactive {
	opacity: 0.72;
}
.outlet-main {
	display: flex;
	flex-direction: column;
	gap: 5px;
	min-width: 0;
	flex: 1;
}
.outlet-sub {
	display: flex;
	align-items: center;
	gap: 4px 10px;
	flex-wrap: wrap;
	font-size: 12.5px;
	color: #475569;
}
.outlet-address {
	overflow-wrap: anywhere;
}
.outlet-chips {
	display: flex;
	align-items: center;
	gap: 6px;
	flex-wrap: wrap;
}
.meta-pill {
	display: inline-flex;
	align-items: center;
	padding: 2px 8px;
	border-radius: 999px;
	background: #f1f5f9;
	color: #334155;
	font-size: 11.5px;
	font-weight: 600;
}
.row-chevron {
	width: 22px;
	flex-shrink: 0;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	color: #64748b;
}
.row-chevron .ms {
	font-size: 20px;
}
.detail-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px 20px;
}
.detail-item {
	display: flex;
	flex-direction: column;
	gap: 4px;
}
.detail-label {
	font-size: 12px;
	color: var(--v2-text-muted, #64748b);
}
.detail-value {
	font-size: 14px;
	color: var(--v2-text, #0f172a);
}
.panel-card {
	background: var(--v2-surface, #ffffff);
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 16px;
	padding: 20px;
}
.table-card {
	padding: 0;
	overflow: hidden;
}
.loading-box {
	padding: 32px;
	text-align: center;
	color: var(--v2-muted, #64748b);
	font-size: 14px;
}
.filter-fields {
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.outlet-cell {
	display: flex;
	flex-direction: column;
	gap: 2px;
	min-width: 0;
}
.outlet-title-row {
	display: flex;
	align-items: center;
	gap: 8px;
	flex-wrap: wrap;
}
.cell-primary {
	font-weight: 600;
	color: var(--v2-ink, #0f172a);
}
.cell-meta {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
}
.cell-address {
	max-width: 300px;
	overflow: hidden;
	text-overflow: ellipsis;
	white-space: nowrap;
}
.tabular-nums {
	font-variant-numeric: tabular-nums;
}
.uppercase-input {
	text-transform: uppercase;
}
.row-actions {
	display: inline-flex;
	align-items: center;
	justify-content: flex-end;
	gap: 6px;
}
.row-text-btn {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	padding: 0 10px;
}
.action-btn,
.control-btn,
.row-action-btn,
.checkbox-control,
.field-control {
	min-height: 40px;
}
.control-btn,
.row-action-btn {
	min-width: 40px;
	justify-content: center;
}
.danger-outline {
	color: #b91c1c;
	border-color: #fecaca;
}
.danger-outline:hover:not(:disabled) {
	background: #fef2f2;
}
.dialog-form {
	display: flex;
	flex-direction: column;
	gap: 18px;
}
.form-section {
	display: flex;
	flex-direction: column;
	gap: 12px;
	padding-top: 14px;
	border-top: 1px solid var(--v2-border, #e8eef6);
}
.form-section:first-child {
	padding-top: 0;
	border-top: 0;
}
.section-title {
	margin: 0;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.conditional-subbox {
	padding: 12px 14px;
	border-radius: 10px;
	background: #f8fafc;
	border: 1px solid #e2e8f0;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.checkbox-row-stack {
	display: flex;
	flex-direction: column;
	gap: 8px;
}
.form-details {
	border: 1px solid var(--v2-border, #e2e8f0);
	border-radius: 12px;
	background: #ffffff;
	overflow: hidden;
}
.form-details-summary {
	list-style: none;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 10px;
	padding: 12px 14px;
	min-height: 46px;
	cursor: pointer;
	user-select: none;
	-webkit-user-select: none;
	background: #f8fafc;
}
.form-details-summary::-webkit-details-marker {
	display: none;
}
.details-summary-main {
	display: inline-flex;
	align-items: center;
	gap: 6px;
	min-width: 0;
}
.details-chevron {
	font-size: 20px;
	color: #475569;
	flex-shrink: 0;
	transform: rotate(-90deg);
}
.form-details[open] > .form-details-summary .details-chevron {
	transform: rotate(0deg);
}
@media (prefers-reduced-motion: no-preference) {
	.details-chevron {
		transition: transform 160ms ease;
	}
}
.details-summary-title {
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.details-summary-pill {
	font-size: 12px;
	font-weight: 600;
	color: #475569;
	background: #ffffff;
	border: 1px solid #e2e8f0;
	padding: 2px 9px;
	border-radius: 999px;
	white-space: nowrap;
	flex-shrink: 0;
}
.form-details-body {
	padding: 14px;
	border-top: 1px solid #e2e8f0;
	display: flex;
	flex-direction: column;
	gap: 14px;
}
.details-subblock {
	display: flex;
	flex-direction: column;
	gap: 10px;
	padding-top: 12px;
	border-top: 1px solid #eef2f6;
}
.details-subblock:first-child {
	padding-top: 0;
	border-top: 0;
}
.subblock-label {
	font-size: 13px;
	font-weight: 700;
	color: #334155;
}
.form-grid-2 {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.form-grid-3 {
	display: grid;
	grid-template-columns: repeat(3, minmax(0, 1fr));
	gap: 14px;
}
.checkbox-grid {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 8px 16px;
}
.form-field {
	display: flex;
	flex-direction: column;
	gap: 6px;
}
.label-with-badge {
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 8px;
	flex-wrap: wrap;
}
.checkbox-field {
	justify-content: flex-end;
}
.checkbox-control {
	display: inline-flex;
	align-items: center;
	gap: 8px;
	font-size: 13.5px;
	font-weight: 500;
	color: var(--v2-ink, #0f172a);
	cursor: pointer;
}
.checkbox-control input[type="checkbox"] {
	width: 18px;
	height: 18px;
	accent-color: var(--primary, #0070cc);
}
.field-hint {
	font-size: 12px;
	color: var(--v2-muted, #64748b);
	line-height: 1.4;
}
.summary-card {
	border: 1px solid var(--v2-border, #e8eef6);
	background: var(--v2-bg, #f7f9fc);
	border-radius: 12px;
	padding: 14px 16px;
	display: flex;
	flex-direction: column;
	gap: 10px;
}
.summary-title {
	margin: 0;
	font-size: 13.5px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.summary-columns {
	display: grid;
	grid-template-columns: repeat(2, minmax(0, 1fr));
	gap: 14px;
}
.summary-group ul,
.summary-list-single {
	list-style: none;
	margin: 6px 0 0;
	padding: 0;
	display: flex;
	flex-direction: column;
	gap: 4px;
	font-size: 13px;
}
.summary-group li,
.summary-list-single li {
	display: flex;
	justify-content: space-between;
	gap: 12px;
}
.summary-meta {
	margin: 0;
	font-size: 12.5px;
	color: var(--v2-muted, #64748b);
}
.training-card {
	border: 1px solid var(--v2-border, #e8eef6);
	border-radius: 14px;
	padding: 16px;
	display: flex;
	align-items: center;
	justify-content: space-between;
	gap: 16px;
	flex-wrap: wrap;
}
.training-card-danger {
	border-color: #fecaca;
	background: #fef2f2;
}
.training-card-body {
	flex: 1 1 240px;
	min-width: 0;
}
.training-card-title {
	margin: 0 0 4px;
	font-size: 14px;
	font-weight: 700;
	color: var(--v2-ink, #0f172a);
}
.training-card-text {
	margin: 0;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
	line-height: 1.45;
}
.outlet-shift-slots-box {
	padding: 12px 14px;
	border-radius: 12px;
	border: 1px solid #e2e8f0;
	background: #ffffff;
}
.shift-inherit-hint {
	margin: 0;
	font-size: 13px;
	color: #475569;
	line-height: 1.45;
}
.hq-price-link-row {
	display: flex;
	align-items: stretch;
	gap: 8px;
}
.hq-price-link-row > :first-child {
	flex: 1 1 auto;
	min-width: 0;
}
.hq-price-desk-link {
	flex: 0 0 auto;
	min-width: 40px;
	display: inline-flex;
	align-items: center;
	justify-content: center;
	text-decoration: none;
}
@media (hover: hover) and (pointer: fine) {
	.outlet-card:hover {
		border-color: #cbd5e1;
		background: #fafcff;
	}
	.outlet-tab-btn:hover:not(.active) {
		color: #0f172a;
		background: rgba(255, 255, 255, 0.55);
	}
}
@media (max-width: 767px) {
	.outlet-tabs {
		width: 100%;
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
	}
	.outlet-tab-btn {
		min-height: 40px;
		padding: 0 8px;
		font-size: 12.5px;
	}
	.action-btn,
	.control-btn,
	.row-action-btn,
	.checkbox-control,
	.field-control {
		min-height: 44px;
	}
	.control-btn,
	.row-action-btn {
		min-width: 44px;
	}
	.form-grid-2,
	.form-grid-3,
	.checkbox-grid,
	.summary-columns,
	.detail-grid {
		grid-template-columns: minmax(0, 1fr);
	}
	.btn-text-desktop {
		display: none;
	}
}
@media (pointer: coarse) {
	.field-control {
		font-size: 16px;
	}
}
</style>
