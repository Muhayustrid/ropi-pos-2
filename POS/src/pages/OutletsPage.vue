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
			:inline="true"
			:message="notice.message"
			class="page-notice"
			@close="clearNotice"
		/>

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

		<div class="panel-card table-card">
			<div v-if="loading" class="loading-box">{{ t("common.loading") }}</div>
			<DataTable v-else :rows="filteredOutlets" :columns="columns" row-key="name">
				<template #cell-outlet="{ row }">
					<div class="outlet-cell">
						<div class="outlet-title-row">
							<strong class="cell-primary">{{ row.outlet_name }}</strong>
							<StatusBadge
								v-if="Number(row.is_training)"
								:label="t('outlets.trainingBadge')"
								tone="warning"
							/>
						</div>
						<span class="cell-meta">{{ row.outlet_code || row.name }}</span>
						<span v-if="row.address" class="cell-meta cell-address">{{ row.address }}</span>
					</div>
				</template>
				<template #cell-phone="{ row }">
					<span class="tabular-nums">{{ row.phone || "-" }}</span>
				</template>
				<template #cell-receipt_paper_width="{ row }">
					<span class="tabular-nums">{{ row.receipt_paper_width || "58mm" }}</span>
				</template>
				<template #cell-hq_bridge_mode="{ row }">
					<StatusBadge
						:label="hqModeLabel(row.hq_bridge_mode)"
						:tone="row.hq_bridge_mode && row.hq_bridge_mode !== 'Off' ? 'primary' : 'gray'"
					/>
				</template>
				<template #cell-status="{ row }">
					<StatusBadge
						:label="Number(row.is_active) ? t('common.active') : t('common.inactive')"
						:tone="Number(row.is_active) ? 'success' : 'gray'"
					/>
				</template>
				<template #cell-actions="{ row }">
					<div class="row-actions">
						<button
							v-if="isGlobalAdmin && Number(row.is_training)"
							type="button"
							class="btn btn-secondary action-btn row-text-btn"
							:data-training-outlet="row.outlet_code || row.name"
							:aria-label="`${t('outlets.trainingAction')} ${row.outlet_name}`"
							@click="openTrainingDialog(row)"
						>
							<span class="ms" aria-hidden="true">sync</span>
							<span class="btn-text-desktop">{{ t("outlets.trainingAction") }}</span>
						</button>
						<button
							type="button"
							class="btn btn-secondary btn-icon row-action-btn"
							:data-edit-outlet="row.outlet_code || row.name"
							:aria-label="`${t('common.edit')} ${row.outlet_name}`"
							@click="openEditDialog(row)"
						>
							<span class="ms" aria-hidden="true">edit</span>
						</button>
						<button
							v-if="isGlobalAdmin"
							type="button"
							class="btn btn-outline btn-icon row-action-btn"
							:class="{ 'danger-outline': Boolean(Number(row.is_active)) }"
							:data-archive-outlet="row.outlet_code || row.name"
							:aria-label="`${Number(row.is_active) ? t('outlets.archiveAction') : t('outlets.activateAction')} ${row.outlet_name}`"
							@click="requestArchiveToggle(row)"
						>
							<span class="ms" aria-hidden="true">
								{{ Number(row.is_active) ? "inventory_2" : "restore" }}
							</span>
						</button>
					</div>
				</template>
				<template #empty>
					<EmptyState
						icon="storefront"
						:title="t('outlets.emptyTitle')"
						:message="t('outlets.emptyBody')"
					/>
				</template>
			</DataTable>
		</div>

		<CashierDialog
			v-if="dialogOpen"
			form-sheet
			size="large"
			:title="isEditing ? t('outlets.edit') : t('outlets.add')"
			:busy="saving || logoUploading"
			@close="closeDialog"
		>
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
					<h3 class="section-title">{{ t("outlets.sectionReceipt") }}</h3>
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
					<div class="form-grid-3">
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
						<div class="form-field checkbox-field">
							<label for="outlet-queue-number" class="checkbox-control">
								<input id="outlet-queue-number" v-model="form.enable_queue_number" type="checkbox" />
								<span>{{ t("outlets.enableQueueLabel") }}</span>
							</label>
						</div>
						<div class="form-field checkbox-field">
							<label for="outlet-kitchen-slip" class="checkbox-control">
								<input id="outlet-kitchen-slip" v-model="form.enable_kitchen_slip" type="checkbox" />
								<span>{{ t("outlets.enableKitchenSlipLabel") }}</span>
							</label>
						</div>
					</div>
				</div>

				<div class="form-section">
					<h3 class="section-title">{{ t("outlets.sectionPolicy") }}</h3>
					<div class="checkbox-grid">
						<label for="outlet-require-shift" class="checkbox-control">
							<input id="outlet-require-shift" v-model="form.require_shift" type="checkbox" />
							<span>{{ t("outlets.requireShiftLabel") }}</span>
						</label>
						<label for="outlet-negative-stock" class="checkbox-control">
							<input id="outlet-negative-stock" v-model="form.allow_negative_stock" type="checkbox" />
							<span>{{ t("outlets.allowNegativeStockLabel") }}</span>
						</label>
						<label for="outlet-cashier-void" class="checkbox-control">
							<input id="outlet-cashier-void" v-model="form.allow_cashier_void" type="checkbox" />
							<span>{{ t("outlets.allowCashierVoidLabel") }}</span>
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

				<div class="form-section">
					<h3 class="section-title">{{ t("outlets.sectionTax") }}</h3>
					<div class="form-grid-3">
						<div class="form-field checkbox-field">
							<label for="outlet-enable-tax" class="checkbox-control">
								<input id="outlet-enable-tax" v-model="form.enable_tax" type="checkbox" />
								<span>{{ t("outlets.enableTaxLabel") }}</span>
							</label>
						</div>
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
					<div class="form-grid-3">
						<div class="form-field checkbox-field">
							<label for="outlet-enable-service" class="checkbox-control">
								<input
									id="outlet-enable-service"
									v-model="form.enable_service_charge"
									type="checkbox"
								/>
								<span>{{ t("outlets.enableServiceChargeLabel") }}</span>
							</label>
						</div>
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
					</div>
				</div>

				<div v-if="isGlobalAdmin" class="form-section" data-global-section>
					<h3 class="section-title">{{ t("outlets.sectionGlobal") }}</h3>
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

				<div v-if="isAdmin" class="form-section" data-hq-section>
					<h3 class="section-title">{{ t("outlets.sectionHq") }}</h3>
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
								<option value="Remote REST API">{{ t("outlets.hqRemote") }}</option>
								<option value="Same-Site">{{ t("outlets.hqSameSite") }}</option>
							</select>
						</div>
						<div class="form-field">
							<label for="outlet-hq-base-url" class="form-label">
								{{ t("outlets.hqBaseUrlLabel") }}
							</label>
							<input
								id="outlet-hq-base-url"
								v-model="form.hq_base_url"
								type="url"
								class="form-input field-control"
								:placeholder="t('outlets.hqBaseUrlPlaceholder')"
							/>
						</div>
					</div>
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
					</div>
				</div>
			</form>

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="saving || logoUploading"
					@click="closeDialog"
				>
					{{ t("common.cancel") }}
				</button>
				<button
					type="submit"
					form="outlet-form"
					class="btn btn-primary action-btn"
					data-save-outlet
					:disabled="saving || logoUploading"
				>
					{{ saving ? t("common.saving") : t("common.save") }}
				</button>
			</template>
		</CashierDialog>

		<CashierDialog
			v-if="duplicateOpen && isAdmin"
			form-sheet
			size="medium"
			:title="t('outlets.duplicateTitle')"
			:busy="duplicating"
			@close="closeDuplicateDialog"
		>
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

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					data-close-duplicate
					:disabled="duplicating"
					@click="closeDuplicateDialog"
				>
					{{ t("common.close") }}
				</button>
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
		</CashierDialog>

		<CashierDialog
			v-if="trainingOutlet && isGlobalAdmin"
			form-sheet
			size="medium"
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

			<template #footer>
				<button
					type="button"
					class="btn btn-secondary action-btn"
					:disabled="trainingBusy"
					@click="closeTrainingDialog"
				>
					{{ t("common.close") }}
				</button>
			</template>
		</CashierDialog>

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
import DataTable from "@/components/ui/DataTable.vue"
import EmptyState from "@/components/ui/EmptyState.vue"
import FilterBar from "@/components/ui/FilterBar.vue"
import ImageUploadField from "@/components/ui/ImageUploadField.vue"
import NoticeBanner from "@/components/ui/NoticeBanner.vue"
import PageHeader from "@/components/ui/PageHeader.vue"
import StatusBadge from "@/components/ui/StatusBadge.vue"
import { ROLE_ADMIN } from "@/router"
import { useAuthStore } from "@/stores/auth"
import { t } from "@/utils/i18n"
import { parseStrictNonNegative } from "@/utils/masterHelpers"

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
})

const auth = useAuthStore()
const isAdmin = computed(() => auth.roleLevel === ROLE_ADMIN)
const isGlobalAdmin = computed(() => Boolean(auth.isGlobalAdmin))
const canDuplicate = computed(() => isAdmin.value && outlets.value.length >= 2)

const outlets = ref([])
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
const activeFilterCount = computed(() => (includeInactive.value ? 1 : 0))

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
	base.push(
		{ key: "status", label: t("common.status"), width: "110px" },
		{
			key: "actions",
			label: t("common.actions"),
			class: "text-right",
			width: isGlobalAdmin.value ? "220px" : "90px",
		},
	)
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
		hq_api_key: "",
		hq_api_secret: "",
		has_hq_api_key: false,
		has_hq_api_secret: false,
		clear_hq_credentials: false,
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
	Object.assign(form, emptyForm())
	dialogOpen.value = true
}

function openEditDialog(row) {
	dialogSeq += 1
	formError.value = ""
	logoUploading.value = false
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
		hq_api_key: "",
		hq_api_secret: "",
		has_hq_api_key: Boolean(row.has_hq_api_key),
		has_hq_api_secret: Boolean(row.has_hq_api_secret),
		clear_hq_credentials: false,
	})
	dialogOpen.value = true
}

function closeDialog() {
	if (!saving.value && !logoUploading.value) {
		dialogSeq += 1
		dialogOpen.value = false
		formError.value = ""
		form.hq_api_key = ""
		form.hq_api_secret = ""
	}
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

	const data = {
		outlet_name: outletName,
		address: String(form.address || "").trim(),
		phone: String(form.phone || "").trim(),
		receipt_header: String(form.receipt_header || "").trim(),
		receipt_footer: String(form.receipt_footer || "").trim(),
		receipt_paper_width: form.receipt_paper_width || "58mm",
		require_shift: form.require_shift ? 1 : 0,
		allow_negative_stock: form.allow_negative_stock ? 1 : 0,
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
	}

	if (isAdmin.value) {
		data.hq_bridge_mode = form.hq_bridge_mode || "Off"
		data.hq_base_url = String(form.hq_base_url || "").trim()
		data.hq_customer_name = String(form.hq_customer_name || "").trim()
		data.hq_auto_submit_so = form.hq_auto_submit_so ? 1 : 0
		if (!creating && form.clear_hq_credentials) {
			data.clear_hq_credentials = 1
		}
		const newKey = String(form.hq_api_key || "").trim()
		if (newKey) {
			data.hq_api_key = newKey
		}
		const newSecret = String(form.hq_api_secret || "").trim()
		if (newSecret) {
			data.hq_api_secret = newSecret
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
})

onBeforeUnmount(() => {
	isMounted = false
	loadSeq += 1
	dialogSeq += 1
	actionSeq += 1
	form.hq_api_key = ""
	form.hq_api_secret = ""
})
</script>

<style scoped>
.master-page {
	width: 100%;
	max-width: 1120px;
	margin: 0 auto;
}
.page-notice {
	margin-bottom: 14px;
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
@media (max-width: 767px) {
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
	.summary-columns {
		grid-template-columns: minmax(0, 1fr);
	}
	.btn-text-desktop {
		display: none;
	}
}
</style>
