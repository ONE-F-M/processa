<template>
	<table class="w-full min-w-[1100px] table-fixed text-[13px] tabular-nums">
		<thead>
			<tr class="border-b border-gray-100 text-left text-xs text-gray-500">
				<th scope="col" class="w-[3%] py-3 pl-4 pr-2">
					<Checkbox
						aria-label="Select all runs"
						:model-value="allSelected"
						@update:model-value="emit('toggle-all')"
					/>
				</th>
				<th
					v-for="column in COLUMNS"
					:key="column.label"
					scope="col"
					class="px-2 py-3 font-medium"
					:class="column.class"
				>
					{{ column.label }}
				</th>
			</tr>
		</thead>
		<tbody>
			<tr
				v-for="row in rows"
				:key="row.name"
				class="border-b border-gray-100 last:border-b-0 hover:bg-gray-50"
			>
				<td class="h-[60px] py-0 pl-4 pr-2">
					<Checkbox
						:aria-label="`Select run ${row.name}`"
						:model-value="selected.includes(row.name)"
						@update:model-value="emit('toggle', row.name)"
					/>
				</td>
				<td class="whitespace-nowrap p-2 text-gray-700">
					{{ row.started }}
					<div class="mt-0.5 truncate text-xs text-gray-500">
						{{ row.user }}
					</div>
				</td>
				<td class="p-2">
					<router-link
						:to="`/processa/runs/${row.name}`"
						class="font-mono text-xs text-blue-600 hover:underline"
						>{{ row.name }}</router-link
					>
					<div class="mt-0.5 truncate text-xs text-gray-500">
						{{ row.title }}
					</div>
					<router-link
						v-if="row.instance"
						:to="`/processa/instances/${row.instance}`"
						class="font-mono text-[11px] text-gray-500 hover:underline"
						>{{ row.instance }}</router-link
					>
				</td>
				<td class="p-2">
					<div class="truncate font-medium text-gray-900">{{ row.agent }}</div>
					<div class="mt-0.5 truncate text-xs text-gray-500">
						{{ row.model }}
					</div>
				</td>
				<td class="p-2">
					<div class="flex flex-wrap items-center gap-1.5">
						<Badge :theme="row.statusTheme">
							<template #prefix>
								<span class="block h-1.5 w-1.5 rounded-full bg-current"></span>
							</template>
							{{ row.status }}
						</Badge>
						<Tooltip v-if="row.childRuns" text="Runs started by this run's tools">
							<span class="whitespace-nowrap text-xs text-gray-600">{{
								row.childRuns
							}}</span>
						</Tooltip>
					</div>
				</td>
				<td class="p-2">
					<RunsTrouble :trouble="row.trouble" />
				</td>
				<td class="whitespace-nowrap p-2 text-gray-700">{{ row.goal }}</td>
				<td class="whitespace-nowrap p-2 text-right">{{ row.steps }}</td>
				<td class="whitespace-nowrap p-2 text-right">
					<Tooltip :text="row.ownTokens" :disabled="!row.ownTokens">
						<span>{{ row.tokens }}</span>
					</Tooltip>
				</td>
				<td class="whitespace-nowrap p-2 text-right">
					<Tooltip v-if="row.cost" :text="row.ownCost" :disabled="!row.ownCost">
						<span>{{ row.cost }}</span>
					</Tooltip>
					<span v-else class="text-gray-500">{{ NOT_RECORDED }}</span>
				</td>
				<td class="whitespace-nowrap py-2 pl-2 pr-4 text-right">
					<Tooltip :text="row.agentTime" :disabled="!row.agentTime">
						<span>{{ row.duration }}</span>
					</Tooltip>
				</td>
			</tr>
		</tbody>
	</table>
</template>

<script setup>
import { Badge, Checkbox, Tooltip } from "frappe-ui";
import RunsTrouble from "@/components/Runs/RunsTrouble/RunsTrouble.vue";
import { NOT_RECORDED } from "@/utils/runFormat";

const COLUMNS = [
	{ label: "Started", class: "w-[11%]" },
	{ label: "Run", class: "w-[15%]" },
	{ label: "Agent", class: "w-[15%]" },
	{ label: "Status", class: "w-[10%]" },
	{ label: "Trouble", class: "w-[14%]" },
	{ label: "Goal", class: "w-[9%]" },
	{ label: "Steps", class: "w-[5%] text-right" },
	{ label: "Tokens", class: "w-[6%] text-right" },
	{ label: "Cost", class: "w-[6%] text-right" },
	{ label: "Duration", class: "w-[6%] pr-4 text-right" },
];

defineProps({
	rows: { type: Array, required: true },
	selected: { type: Array, required: true },
	allSelected: { type: Boolean, required: true },
});
const emit = defineEmits(["toggle", "toggle-all"]);
</script>
