<template>
	<div
		class="pn-data-table overflow-x-auto"
		:class="[wrapperClass, { 'pn-table-cards': mobileCards }]"
	>
		<div
			v-if="sort !== undefined && sortableColumns.length"
			class="pn-mobile-sort"
		>
			<label :for="sortId">{{ t("common.sort") }}</label>
			<select
				:id="sortId"
				class="form-input form-select"
				:value="sort?.key || ''"
				@change="onSortColumn"
			>
				<option value="">{{ t("common.sortDefault") }}</option>
				<option
					v-for="column in sortableColumns"
					:key="column.key"
					:value="column.key"
				>
					{{ column.label }}
				</option>
			</select>
			<button
				type="button"
				class="btn btn-secondary pn-mobile-sort-dir"
				:disabled="!sort"
				:aria-label="directionLabel"
				@click="toggleDirection"
			>
				<span class="ms" aria-hidden="true">{{
					sort?.direction === "desc" ? "arrow_downward" : "arrow_upward"
				}}</span>
			</button>
		</div>

		<table class="data-table" :class="tableClass">
			<colgroup v-if="hasColumnWidths">
				<col v-if="showIndex" style="width: 2.5rem" />
				<col
					v-for="column in columns"
					:key="column.key"
					:style="column.width ? { width: column.width } : undefined"
				/>
			</colgroup>
			<thead>
				<tr>
					<th v-if="showIndex" class="col-index">{{ t("common.indexColumn") }}</th>
					<th
						v-for="column in columns"
						:key="column.key"
						:class="[column.class, { 'sort-active': isSorted(column) }]"
						:data-sort="isSortable(column) ? column.key : undefined"
						:aria-sort="getAriaSort(column)"
					>
						<button
							v-if="isSortable(column)"
							type="button"
							class="th-sort"
							@click="$emit('update:sort', getNextSort(sort, column.key))"
						>
							{{ column.label }}
							<span
								class="sort-icon"
								:class="{
									active: isSorted(column),
									desc: isSorted(column) && sort.direction === 'desc',
								}"
								aria-hidden="true"
							>
								<svg
									width="12"
									height="12"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="1.75"
									stroke-linecap="round"
									stroke-linejoin="round"
								>
									<path v-if="isSorted(column)" d="m6 15 6-6 6 6" />
									<path v-else d="m8 9 4-4 4 4M8 15l4 4 4-4" />
								</svg>
							</span>
						</button>
						<template v-else>{{ column.label }}</template>
					</th>
				</tr>
			</thead>
			<tbody>
				<template v-for="(row, index) in rows" :key="row[rowKey] ?? index">
					<slot v-if="$slots.row" name="row" :row="row" :index="index" />
					<tr
						v-else
						v-bind="rowAttributes ? rowAttributes(row) : {}"
						:data-open-row="clickable ? true : undefined"
						:tabindex="clickable ? 0 : undefined"
						:role="clickable ? 'button' : undefined"
						@click="clickable && $emit('row-click', row, $event)"
						@keydown.enter="onRowKeydown(row, $event)"
						@keydown.space="onRowKeydown(row, $event)"
					>
						<td v-if="showIndex" class="col-index">{{ index + 1 }}</td>
						<td
							v-for="column in columns"
							:key="column.key"
							:class="column.class"
							:data-label="column.label"
						>
							<slot :name="`cell-${column.key}`" :row="row" :index="index">
								{{ row[column.key] }}
							</slot>
						</td>
					</tr>
				</template>
			</tbody>
		</table>

		<slot v-if="!rows.length" name="empty">
			<p v-if="emptyText" class="table-empty-text">
				{{ emptyText }}
			</p>
		</slot>
	</div>
</template>

<script setup>
import { computed, useId } from "vue"
import { t } from "@/utils/i18n"

const props = defineProps({
	rows: { type: Array, required: true },
	columns: { type: Array, required: true },
	rowKey: { type: String, default: "id" },
	wrapperClass: { type: String, default: "" },
	tableClass: { type: String, default: "" },
	emptyText: { type: String, default: "" },
	clickable: Boolean,
	showIndex: Boolean,
	mobileCards: { type: Boolean, default: true },
	rowAttributes: { type: Function, default: null },
	// Header sorting is active only when caller binds v-model:sort (null = original order).
	sort: { type: Object, default: undefined },
})

const emit = defineEmits(["row-click", "update:sort"])

const sortId = useId()
const hasColumnWidths = computed(() =>
	props.columns.some((column) => column.width),
)
const sortableColumns = computed(() =>
	props.columns.filter((column) => column.sortable),
)
const directionLabel = computed(() =>
	props.sort?.direction === "desc" ? t("common.sortAsc") : t("common.sortDesc"),
)

function isSortable(column) {
	return Boolean(column.sortable && props.sort !== undefined)
}

function isSorted(column) {
	return isSortable(column) && props.sort?.key === column.key
}

const INTERACTIVE_SELECTOR =
	"button, a, input, select, textarea, [contenteditable]"

function onRowKeydown(row, event) {
	if (!props.clickable) {
		return
	}
	const target = event?.target
	if (
		target &&
		target !== event.currentTarget &&
		target.closest?.(INTERACTIVE_SELECTOR)
	) {
		return
	}
	event.preventDefault()
	emit("row-click", row, event)
}

function getAriaSort(column) {
	if (!isSorted(column)) {
		return undefined
	}
	return props.sort.direction === "desc" ? "descending" : "ascending"
}

function getNextSort(current, key) {
	if (current?.key !== key) {
		return { key, direction: "asc" }
	}
	return current.direction === "asc" ? { key, direction: "desc" } : null
}

function onSortColumn(event) {
	const key = event.target.value
	if (!key) {
		emit("update:sort", null)
		return
	}
	emit("update:sort", { key, direction: props.sort?.direction || "asc" })
}

function toggleDirection() {
	if (!props.sort) {
		return
	}
	emit("update:sort", {
		...props.sort,
		direction: props.sort.direction === "desc" ? "asc" : "desc",
	})
}
</script>

<style scoped>
.pn-mobile-sort {
	display: none;
}
.th-sort {
	display: inline-flex;
	align-items: center;
	gap: 4px;
	min-height: 40px;
	margin: -10px 0;
	padding: 0;
	border: 0;
	background: none;
	color: inherit;
	font: inherit;
	letter-spacing: inherit;
	text-transform: inherit;
	cursor: pointer;
}
.th-sort:focus-visible {
	outline: 2px solid var(--primary, #0070cc);
	outline-offset: 2px;
	border-radius: 4px;
}
.sort-icon:not(.active) {
	opacity: 0.45;
}
.data-table tbody tr[data-open-row] {
	cursor: pointer;
}
.table-empty-text {
	padding: 24px;
	text-align: center;
	font-size: 13px;
	color: var(--v2-muted, #64748b);
}
@media (max-width: 1023px) {
	.pn-mobile-sort {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 0 0 10px;
	}
	.pn-mobile-sort label {
		flex: 0 0 auto;
		color: var(--v2-muted, #64748b);
		font-size: 12px;
		font-weight: 500;
	}
	.pn-mobile-sort select {
		flex: 1 1 auto;
		min-width: 0;
		min-height: 44px;
	}
	.pn-mobile-sort-dir {
		flex: 0 0 44px;
		width: 44px;
		height: 44px;
		padding: 0;
		justify-content: center;
	}
	.pn-table-cards {
		overflow: visible !important;
		padding: 12px;
		background: var(--v2-bg, #f7f9fc);
	}
	.pn-table-cards table,
	.pn-table-cards tbody {
		display: block;
		width: 100% !important;
		min-width: 0 !important;
	}
	.pn-table-cards thead {
		display: none;
	}
	.pn-table-cards tr {
		display: block;
		margin: 0 0 10px;
		padding: 12px 14px;
		border: 1px solid var(--v2-border, #e8eef6);
		border-radius: 14px;
		background: var(--v2-surface, #ffffff);
	}
	.pn-table-cards tr:last-child {
		margin-bottom: 0;
	}
	.pn-table-cards td {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		width: auto !important;
		padding: 4px 0 !important;
		border: 0 !important;
		text-align: right;
	}
	.pn-table-cards td::before {
		content: attr(data-label);
		flex: 0 0 auto;
		color: var(--v2-muted, #64748b);
		font-size: 12px;
		font-weight: 500;
		text-align: left;
	}
	.pn-table-cards td[data-label=""]::before,
	.pn-table-cards td.col-index {
		display: none;
	}
	.pn-table-cards td:first-child:not(.col-index),
	.pn-table-cards td.col-index + td {
		display: block;
		margin-bottom: 6px;
		padding: 0 0 8px !important;
		border-bottom: 1px solid var(--v2-border, #e8eef6) !important;
		font-size: 15px;
		font-weight: 600;
		text-align: left;
	}
	.pn-table-cards td:first-child:not(.col-index)::before,
	.pn-table-cards td.col-index + td::before {
		display: none;
	}
	.pn-table-cards td:empty {
		display: none;
	}
	.pn-table-cards [data-open-row] {
		cursor: pointer;
	}
	.pn-table-cards [data-open-row]:active {
		background: var(--primary-light, #eaf2fb);
	}
}
</style>
