<template>
	<div class="space-y-6">
		<div class="flex flex-wrap items-center gap-2 sm:gap-3">
			<div class="w-full sm:w-96">
				<Autocomplete
					v-model="selected"
					:options="options"
					:placeholder="__('Select a Work Item')"
					@update:query="onQuery"
				/>
			</div>
			<Button
				v-if="selected"
				variant="outline"
				:label="__('Refresh')"
				:loading="loading"
				@click="fetchReport"
			/>
		</div>

		<div
			v-if="error"
			class="flex flex-col items-center justify-center h-48 text-center gap-3"
		>
			<ErrorMessage :message="error" />
			<Button
				:label="__('Retry')"
				@click="fetchReport"
			/>
		</div>

		<div
			v-else-if="!selected"
			class="flex flex-col items-center justify-center h-48 text-center"
		>
			<Icon
				icon="lucide:package-search"
				class="w-12 h-12 text-gray-300 mb-3"
			/>
			<h3 class="text-base font-medium text-gray-900">{{ __("Select a Work Item") }}</h3>
			<p class="text-sm text-gray-500">{{ __("Pick an Orchestrator Work Item to see what its agent runs cost.") }}</p>
		</div>

		<div
			v-else-if="loading && !report"
			class="flex justify-center py-12"
		>
			<LoadingIndicator class="w-6 h-6 text-gray-400" />
		</div>

		<template v-else-if="report">
			<div class="grid grid-cols-1 sm:grid-cols-2 gap-4">
				<div class="rounded-lg border p-4">
					<div class="text-xs font-medium uppercase tracking-wide text-gray-500">{{ __("Total cost") }}</div>
					<div class="mt-1 text-2xl font-semibold text-gray-900">{{ formatCost(report.total_cost) }}</div>
				</div>
				<div class="rounded-lg border p-4">
					<div class="text-xs font-medium uppercase tracking-wide text-gray-500">{{ __("Total tokens") }}</div>
					<div class="mt-1 text-2xl font-semibold text-gray-900">{{ formatTokens(report.total_tokens) }}</div>
				</div>
			</div>

			<!-- The depth cap stopped the walk early, so these totals are a floor, not the whole figure. -->
			<div
				v-if="report.chain_truncated"
				class="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-700"
			>
				{{ __("The delegation chain is deeper than this report follows. These totals are a minimum.") }}
			</div>

			<div
				v-if="!breakdown.length"
				class="flex flex-col items-center justify-center h-48 text-center"
			>
				<Icon
					icon="lucide:receipt"
					class="w-12 h-12 text-gray-300 mb-3"
				/>
				<h3 class="text-base font-medium text-gray-900">{{ __("No runs for this Work Item") }}</h3>
				<p class="text-sm text-gray-500">{{ __("No agent has worked on it yet, so nothing has been spent.") }}</p>
			</div>

			<div
				v-else
				class="overflow-x-auto rounded-lg border"
			>
				<table class="w-full text-sm">
					<thead class="bg-gray-50 text-xs uppercase tracking-wide text-gray-500">
						<tr>
							<th class="px-4 py-2 text-left font-medium">{{ __("Agent") }}</th>
							<th class="px-4 py-2 text-left font-medium">{{ __("Model") }}</th>
							<th class="px-4 py-2 text-right font-medium">{{ __("Cost") }}</th>
							<th class="px-4 py-2 text-right font-medium">{{ __("Tokens") }}</th>
						</tr>
					</thead>
					<tbody class="divide-y">
						<tr
							v-for="run in breakdown"
							:key="run.run"
						>
							<td class="px-4 py-2 text-gray-900">{{ run.agent_configuration || "—" }}</td>
							<td class="px-4 py-2 text-gray-700">{{ run.model || "—" }}</td>
							<td class="px-4 py-2 text-right tabular-nums text-gray-900">{{ formatCost(run.cost) }}</td>
							<td class="px-4 py-2 text-right tabular-nums text-gray-700">{{ formatTokens(run.tokens) }}</td>
						</tr>
					</tbody>
				</table>
			</div>
		</template>
	</div>
</template>

<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from "vue"
import { Autocomplete, Button, ErrorMessage, LoadingIndicator, frappeRequest } from "frappe-ui"
import { Icon } from "@iconify/vue"

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s

const API = "/api/method/processa.api.insights"
const SEARCH_DELAY_MS = 250

const selected = ref(null)
const workItems = ref([])
const report = ref(null)
const loading = ref(false)
const error = ref(null)
let searchTimer = null
let requestId = 0

const breakdown = computed(() => report.value?.breakdown || [])
const options = computed(() =>
	workItems.value.map((item) => ({
		label: item.title ? `${item.name} — ${item.title}` : item.name,
		value: item.name,
	}))
)

const costFormat = new Intl.NumberFormat(undefined, { style: "currency", currency: "USD", minimumFractionDigits: 2, maximumFractionDigits: 4 })
const tokenFormat = new Intl.NumberFormat()
const formatCost = (value) => costFormat.format(value || 0)
const formatTokens = (value) => tokenFormat.format(value || 0)

async function searchWorkItems(query) {
	try {
		const response = await frappeRequest({
			url: `${API}.search_orchestrator_work_items`,
			method: "POST",
			params: query ? { query } : {},
		})
		workItems.value = Array.isArray(response) ? response : []
	} catch {
		workItems.value = []
	}
}

function onQuery(query) {
	clearTimeout(searchTimer)
	searchTimer = setTimeout(() => searchWorkItems(query), SEARCH_DELAY_MS)
}

async function fetchReport() {
	if (!selected.value) return
	const id = ++requestId
	loading.value = true
	error.value = null
	try {
		const response = await frappeRequest({
			url: `${API}.get_work_item_delegation_cost`,
			method: "POST",
			params: { work_item_name: selected.value.value },
		})
		if (id === requestId) report.value = response
	} catch (e) {
		if (id === requestId) error.value = e
	} finally {
		if (id === requestId) loading.value = false
	}
}

watch(selected, () => {
	// Drop the previous work item's figures so they never sit under the new name.
	report.value = null
	error.value = null
	if (selected.value) fetchReport()
	else requestId++
})

onMounted(() => searchWorkItems(""))
onBeforeUnmount(() => clearTimeout(searchTimer))
</script>
