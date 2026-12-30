<template>
	<div class="flex flex-col gap-2.5">
		<router-link
			v-for="row in rows"
			:key="row.name"
			:to="`/processa/runs/${row.name}`"
			class="block rounded-2xl border border-gray-200 bg-white p-3.5 text-gray-900"
		>
			<div class="flex items-center gap-2">
				<span class="min-w-0 grow font-semibold">{{ row.agent }}</span>
				<Badge :theme="row.statusTheme">
					<template #prefix>
						<span class="block h-1.5 w-1.5 rounded-full bg-current"></span>
					</template>
					{{ row.status }}
				</Badge>
			</div>
			<div class="mt-1 flex flex-wrap gap-x-2 text-xs text-gray-500">
				<span class="font-mono text-blue-600">{{ row.name }}</span>
				<span>{{ row.started }}</span>
				<span>{{ row.childRuns }}</span>
			</div>
			<div class="mt-0.5 truncate text-xs text-gray-500">{{ row.model }}</div>
			<div class="truncate text-xs text-gray-500">{{ row.user }}</div>
			<div v-if="row.trouble" class="mt-2">
				<RunsTrouble :trouble="row.trouble" :show-none="false" />
			</div>
			<dl class="mt-2.5 grid grid-cols-4 gap-2 text-xs text-gray-500">
				<div v-for="figure in figures(row)" :key="figure.label">
					<dt>{{ figure.label }}</dt>
					<dd
						class="text-sm tabular-nums"
						:class="figure.muted ? 'text-gray-500' : 'text-gray-900'"
					>
						{{ figure.value }}
					</dd>
				</div>
			</dl>
		</router-link>
	</div>
</template>

<script setup>
import { Badge } from "frappe-ui";
import RunsTrouble from "@/components/Runs/RunsTrouble/RunsTrouble.vue";

defineProps({
	rows: { type: Array, required: true },
});

function figures(row) {
	return [
		{ label: "Steps", value: row.steps },
		{ label: "Tokens", value: row.tokens },
		{ label: "Cost", value: row.cost || "n/a", muted: !row.cost },
		{ label: "Time", value: row.duration },
	];
}
</script>
