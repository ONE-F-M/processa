<template>
	<section
		aria-label="Turns on this instance"
		class="rounded-2xl border border-gray-200 bg-white"
	>
		<Button
			variant="ghost"
			class="m-2 rounded-full"
			:aria-expanded="open"
			@click="open = !open"
		>
			<template #prefix>
				<Icon
					:icon="open ? 'lucide:chevron-down' : 'lucide:chevron-right'"
					class="h-4 w-4"
				/>
			</template>
			Turns on this instance ({{ rows.length }})
		</Button>
		<ul v-if="open" class="border-t border-gray-100">
			<li
				v-for="row in rows"
				:key="row.name"
				class="border-b border-gray-100 last:border-b-0"
			>
				<div v-if="row.idle" class="px-4 pt-1 text-[11px] text-gray-500">
					{{ row.idle }} idle
				</div>
				<button
					type="button"
					class="grid w-full grid-cols-[2rem_minmax(0,1fr)] items-center gap-x-3 px-4 py-2 text-left text-[13px] hover:bg-gray-50 md:grid-cols-[2rem_6rem_5.5rem_minmax(0,1fr)_4rem_4.5rem_4.5rem]"
					:class="row.current ? 'bg-blue-50' : ''"
					:aria-current="row.current ? 'true' : undefined"
					@click="emit('open', row.name)"
				>
					<span class="text-gray-500">{{ row.index }}</span>
					<span class="font-mono text-xs text-blue-600">{{ row.name }}</span>
					<Badge class="hidden w-fit md:inline-flex" :theme="row.theme">{{
						row.status
					}}</Badge>
					<span class="col-span-2 truncate text-gray-600 md:col-span-1">{{
						row.answer
					}}</span>
					<span class="hidden text-right tabular-nums md:block">{{ row.time }}</span>
					<span class="hidden text-right tabular-nums md:block">{{ row.tokens }}</span>
					<span class="hidden text-right tabular-nums md:block">{{ row.cost }}</span>
				</button>
				<ErrorMessage
					v-if="errors[row.name]"
					:message="errors[row.name]"
					class="px-4 pb-2"
				/>
			</li>
		</ul>
	</section>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Badge, Button, ErrorMessage } from "frappe-ui";
import { computed, ref } from "vue";
import { dayjs } from "@/dayjs";
import { fmtCurrency, fmtDuration } from "@/utils/formatters";
import { fmtK } from "@/utils/runDetail";

const STATUS_THEMES = { Success: "green", Error: "red", Running: "blue", Suspended: "orange" };

const props = defineProps({
	siblings: { type: Array, required: true },
	current: { type: String, required: true },
	errors: { type: Object, required: true },
});
const emit = defineEmits(["open"]);
const open = ref(true);

const rows = computed(() => {
	let previousEnd = null;
	return props.siblings.map((sibling, index) => {
		const start = sibling.started_at ? dayjs(sibling.started_at).valueOf() : null;
		const gap = start && previousEnd && start > previousEnd ? start - previousEnd : 0;
		previousEnd = sibling.ended_at ? dayjs(sibling.ended_at).valueOf() : start;
		return {
			name: sibling.name,
			index: index + 1,
			current: sibling.name === props.current,
			status: sibling.status,
			theme: STATUS_THEMES[sibling.status] || "gray",
			answer: sibling.final_output || sibling.error_code || "",
			time: fmtDuration(sibling.duration_ms || sibling.agent_latency_ms),
			tokens: fmtK(sibling.total_tokens),
			cost: fmtCurrency(sibling.estimated_cost),
			idle: gap ? fmtDuration(gap) : "",
		};
	});
});
</script>
