<template>
	<div>
		<div v-if="searching" class="border-b border-gray-100 px-3 py-2.5">
			<TextInput
				v-model="query"
				type="search"
				size="md"
				placeholder="Filter by tool, model or text"
				aria-label="Filter steps"
				:debounce="200"
			>
				<template #prefix>
					<Icon icon="lucide:search" class="h-4 w-4 text-gray-500" />
				</template>
				<template #suffix>
					<span v-if="query" class="whitespace-nowrap text-xs text-gray-500"
						>{{ found }} found</span
					>
				</template>
			</TextInput>
		</div>
		<div
			class="grid items-center gap-x-3 border-b border-gray-200 px-4 py-2 text-xs text-gray-500"
			:class="GRID"
		>
			<span>Name</span>
			<span class="text-right">Time</span>
			<span class="hidden text-right md:block">Tokens</span>
			<div class="relative hidden h-4 md:block">
				<span
					v-for="(tick, index) in axis"
					:key="tick.left"
					class="absolute top-0 whitespace-nowrap tabular-nums"
					:class="
						index === 0
							? ''
							: index === axis.length - 1
								? '-translate-x-full'
								: '-translate-x-1/2'
					"
					:style="{ left: tick.left }"
				>
					{{ tick.label }}
				</span>
			</div>
		</div>
		<button
			v-for="row in rows"
			:key="row.id"
			type="button"
			class="grid min-h-11 w-full items-center gap-x-3 border-b border-gray-100 px-4 py-1.5 text-left hover:bg-gray-50"
			:class="[
				GRID,
				row.kind === 'group' ? 'bg-gray-50' : '',
				row.id === selection
					? '!bg-blue-50 shadow-[inset_3px_0_0_theme(colors.blue.600)]'
					: '',
			]"
			:aria-pressed="row.kind === 'group' ? undefined : row.id === selection"
			:aria-expanded="row.kind === 'group' ? !row.closed : undefined"
			@click="row.kind === 'group' ? toggle(row.id) : emit('select', row.id)"
		>
			<span class="flex min-w-0 items-center gap-2" :class="INDENTS[row.indent]">
				<Icon
					:icon="iconOf(row)"
					class="h-4 w-4 shrink-0"
					:class="ICON_TONES[row.kind] || 'text-gray-600'"
				/>
				<span
					v-if="row.num"
					class="min-w-3.5 text-right text-xs tabular-nums text-gray-500"
					>{{ row.num }}</span
				>
				<span class="flex min-w-0 flex-col">
					<span class="flex min-w-0 items-center gap-1.5">
						<span v-if="row.source" class="shrink-0 text-gray-500">{{
							row.source
						}}</span>
						<span
							class="truncate"
							:class="[
								row.mono ? 'font-mono text-[13px]' : 'text-sm',
								row.strong ? 'font-medium' : '',
							]"
						>
							{{ row.label }}
						</span>
					</span>
					<span
						v-if="row.sub"
						class="truncate text-xs"
						:class="row.bad ? 'text-red-700' : 'text-gray-500'"
					>
						{{ row.sub }}
					</span>
				</span>
			</span>
			<span class="text-right text-xs tabular-nums text-gray-700">{{ row.time }}</span>
			<span class="hidden text-right text-xs tabular-nums text-gray-500 md:block">{{
				row.tokens
			}}</span>
			<span class="relative col-span-full block h-2 md:col-span-1 md:h-5">
				<span
					class="absolute inset-y-[22%] min-w-[3px] rounded"
					:class="BAR_TONES[row.tone]"
					:style="{ left: `${row.left}%`, width: `${Math.max(row.width, 0.4)}%` }"
				></span>
			</span>
		</button>
		<p v-if="!rows.length" class="px-4 py-5 text-sm text-gray-500">
			No steps match this filter.
		</p>
		<p v-if="model.timesMissing" class="px-4 pt-2.5 text-xs leading-[18px] text-gray-500">
			Model call times were not saved for some steps, so those steps have no bars.
		</p>
		<div class="flex flex-wrap gap-x-4 gap-y-1.5 px-4 py-2.5 text-xs text-gray-600">
			<span
				v-for="item in legend"
				:key="item.label"
				class="inline-flex items-center gap-1.5"
			>
				<span
					class="h-2 rounded-sm"
					:class="[BAR_TONES[item.tone], item.tone === 'tool' ? 'w-1' : 'w-3.5']"
				></span>
				{{ item.label }}
			</span>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { TextInput } from "frappe-ui";
import { computed, ref, watch } from "vue";
import { waterfallAxis, waterfallLegend, waterfallRows } from "@/utils/runDetailViews";

const GRID =
	"grid-cols-[minmax(0,1fr)_3.25rem] md:grid-cols-[minmax(0,1fr)_3.5rem_4.5rem_minmax(0,1.1fr)]";
const INDENTS = ["", "pl-5", "pl-10", "pl-[3.75rem]"];
const BAR_TONES = {
	model: "bg-blue-600",
	tool: "bg-violet-600",
	failed: "bg-red-600",
	sub: "bg-gray-400",
	wait: "bg-amber-400",
	child: "bg-cyan-600",
	turn: "bg-gray-200 ring-1 ring-inset ring-gray-400",
	message: "bg-gray-500",
};
const ICONS = {
	message: "lucide:message-square",
	model: "lucide:sparkles",
	sub: "lucide:minimize-2",
	wait: "lucide:user",
	child: "lucide:git-branch",
	tool: "lucide:wrench",
};
const ICON_TONES = { wait: "text-amber-700", child: "text-cyan-700", sub: "text-gray-500" };

const props = defineProps({
	model: { type: Object, required: true },
	show: { type: Object, required: true },
	selection: { type: String, default: "" },
	searching: { type: Boolean, default: false },
});
const emit = defineEmits(["select"]);
const collapsed = ref({});
const query = ref("");

const rows = computed(() =>
	waterfallRows(props.model, {
		collapsed: collapsed.value,
		query: query.value,
		show: props.show,
	}),
);
const axis = computed(() => waterfallAxis(props.model));
const legend = computed(() => waterfallLegend(props.model));
const found = computed(() => rows.value.filter((row) => row.kind !== "group").length);

watch(
	() => props.searching,
	() => {
		query.value = "";
	},
);

function toggle(id) {
	collapsed.value[id] = !collapsed.value[id];
}

function iconOf(row) {
	if (row.kind === "group") return row.closed ? "lucide:chevron-right" : "lucide:chevron-down";
	return ICONS[row.kind];
}
</script>
