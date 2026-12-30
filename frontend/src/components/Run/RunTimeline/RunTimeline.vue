<template>
	<section
		aria-label="Run timeline"
		class="rounded-2xl border border-gray-200 bg-white py-2 pl-2 pr-3"
	>
		<div class="flex min-h-11 items-center gap-1">
			<Button
				variant="ghost"
				class="rounded-full"
				:aria-expanded="open"
				@click="open = !open"
			>
				<template #prefix>
					<Icon
						:icon="open ? 'lucide:chevron-down' : 'lucide:chevron-right'"
						class="h-4 w-4"
					/>
				</template>
				Run timeline
			</Button>
			<div class="grow"></div>
			<Button
				v-if="open"
				variant="ghost"
				class="rounded-full"
				label="Previous step"
				@click="emit('step', -1)"
			>
				<template #icon>
					<Icon icon="lucide:chevron-left" class="h-4 w-4" />
				</template>
			</Button>
			<span class="text-[13px] tabular-nums text-gray-600">{{ view.countLabel }}</span>
			<Button
				v-if="open"
				variant="ghost"
				class="rounded-full"
				label="Next step"
				@click="emit('step', 1)"
			>
				<template #icon>
					<Icon icon="lucide:chevron-right" class="h-4 w-4" />
				</template>
			</Button>
			<Dropdown v-if="open" :options="chooser" placement="right">
				<Button variant="ghost" class="rounded-full" label="Choose chart and steps shown">
					<template #icon>
						<Icon icon="lucide:sliders-horizontal" class="h-4 w-4" />
					</template>
				</Button>
			</Dropdown>
		</div>
		<template v-if="open">
			<div class="grid grid-cols-[2.75rem_minmax(0,1fr)] pl-2 pr-1 pt-1">
				<div class="relative h-[130px] text-[11px] tabular-nums text-gray-500">
					<span
						class="absolute right-2 -translate-y-1/2"
						:style="{ top: view.peakTop }"
						>{{ view.yTop }}</span
					>
					<span class="absolute bottom-0 right-2 translate-y-1/2">0</span>
				</div>
				<div
					role="img"
					:aria-label="chartLabel"
					class="relative h-[130px] border-b border-gray-400"
				>
					<div
						class="absolute inset-x-0 border-t border-dashed border-gray-300"
						:style="{ top: view.peakTop }"
					></div>
					<svg
						v-if="view.isContext && view.line"
						viewBox="0 0 1000 120"
						preserveAspectRatio="none"
						aria-hidden="true"
						class="absolute inset-0 h-full w-full overflow-visible"
					>
						<path :d="view.area" class="fill-blue-50" />
						<path
							:d="view.line"
							fill="none"
							class="stroke-blue-600"
							stroke-width="2"
							vector-effect="non-scaling-stroke"
						/>
						<path
							v-if="view.cumulative"
							:d="view.cumulative"
							fill="none"
							class="stroke-violet-600"
							stroke-width="1.5"
							stroke-dasharray="5 4"
							vector-effect="non-scaling-stroke"
						/>
					</svg>
					<button
						v-for="bar in view.bars"
						:key="bar.id"
						type="button"
						class="absolute bottom-0 min-w-2 -translate-x-1/2 rounded-t"
						:class="[
							BAR_TONES[bar.tone],
							bar.tone === 'on' ? 'ring-2 ring-gray-900' : '',
						]"
						:style="{ left: bar.left, width: bar.width, height: bar.height }"
						:aria-label="bar.label"
						@click="emit('select', bar.id)"
					></button>
					<div
						v-for="turn in view.turnMarks"
						:key="turn.id"
						class="absolute inset-y-0 border-l border-dotted border-gray-500"
						:style="{ left: turn.left }"
					>
						<span class="absolute left-1 top-0.5 text-[11px] text-gray-600">{{
							turn.label
						}}</span>
					</div>
					<div
						v-if="view.selectedLeft"
						class="absolute inset-y-0 border-l-2 border-blue-600"
						:style="{ left: view.selectedLeft }"
					></div>
					<button
						v-for="point in view.points"
						:key="point.id"
						type="button"
						class="group absolute -ml-3.5 -mt-3.5 flex h-7 w-7 items-center justify-center"
						:style="{ left: point.left, top: point.top }"
						:aria-label="point.label"
						@click="emit('select', point.id)"
					>
						<span
							class="rounded-full border-2 border-white ring-1 transition-transform group-hover:scale-125"
							:class="[
								point.on ? 'h-3 w-3 bg-blue-600' : 'h-2.5 w-2.5 bg-white',
								point.failed ? 'ring-red-600' : 'ring-blue-600',
							]"
						></span>
					</button>
					<span
						class="absolute -translate-y-[130%] whitespace-nowrap bg-white px-1 text-[11px] text-gray-700"
						:class="view.peakOnRight ? 'right-0' : 'left-[60%] -translate-x-full'"
						:style="{ top: view.peakTop }"
					>
						{{ view.peakLabel }}
					</span>
					<span
						v-if="view.cumulative"
						class="absolute right-0 top-0.5 text-[11px] text-violet-700"
					>
						{{ view.cumulativeLabel }}
					</span>
					<button
						v-for="fail in view.fails"
						:key="fail.id"
						type="button"
						class="absolute -bottom-1.5 -ml-3 flex h-6 w-6 items-end justify-center"
						:style="{ left: fail.left }"
						:aria-label="fail.label"
						@click="emit('select', fail.id)"
					>
						<span class="h-2.5 w-2.5 rounded-sm border border-white bg-red-600"></span>
					</button>
					<Tooltip v-for="mark in view.marks" :key="mark.target" :text="mark.label">
						<button
							type="button"
							class="absolute top-3.5 z-[2] -ml-3.5 flex h-7 w-7 items-center justify-center rounded-full border"
							:class="
								mark.kind === 'approval'
									? 'border-amber-400 bg-amber-50 text-amber-800'
									: 'border-gray-400 bg-gray-100 text-gray-700'
							"
							:style="{ left: mark.left }"
							:aria-label="mark.label"
							@click="emit('select', mark.target)"
						>
							<Icon
								:icon="
									mark.kind === 'approval' ? 'lucide:user' : 'lucide:minimize-2'
								"
								class="h-3.5 w-3.5"
							/>
						</button>
					</Tooltip>
				</div>
				<div></div>
				<div class="relative h-[30px]">
					<button
						v-for="tick in view.ticks"
						:key="tick.id"
						type="button"
						class="absolute top-0 flex h-7 w-7 -translate-x-1/2 flex-col items-center gap-0.5 text-xs"
						:class="
							tick.on
								? 'font-semibold text-blue-600'
								: tick.failed
									? 'font-semibold text-red-700'
									: 'text-gray-600'
						"
						:style="{ left: tick.left }"
						:aria-label="`Open step ${tick.n}`"
						@click="emit('select', tick.id)"
					>
						<span
							class="h-1.5 w-px"
							:class="tick.on ? 'bg-blue-600' : 'bg-gray-500'"
						></span>
						{{ tick.n }}
					</button>
				</div>
			</div>
			<div
				class="flex flex-wrap gap-x-4 gap-y-1.5 pb-1.5 pl-[3.25rem] pr-2 pt-1 text-xs text-gray-600"
			>
				<span
					v-for="item in view.legend"
					:key="item.label"
					class="inline-flex items-center gap-1.5"
				>
					<span :class="SWATCHES[item.swatch]"></span>{{ item.label }}
				</span>
			</div>
		</template>
	</section>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button, Dropdown, Tooltip } from "frappe-ui";
import { computed, ref } from "vue";

const BAR_TONES = {
	failed: "bg-red-600",
	sub: "bg-gray-400",
	on: "bg-blue-600",
	plain: "bg-blue-300",
};
const SWATCHES = {
	line: "h-0.5 w-3.5 bg-blue-600",
	bar: "h-3 w-2 rounded-t-sm bg-blue-300",
	sub: "h-3 w-2 rounded-t-sm bg-gray-400",
	fail: "h-2.5 w-2.5 rounded-sm bg-red-600",
	approval: "h-3 w-3 rounded-full border border-amber-400 bg-amber-50",
	compaction: "h-3 w-3 rounded-full border border-gray-400 bg-gray-100",
	turn: "w-2.5 border-t border-dotted border-gray-600",
};
const SHOWN = [
	{ key: "user", label: "User and system" },
	{ key: "agent", label: "Agent" },
	{ key: "tools", label: "Reasoning and tools" },
];

const props = defineProps({
	view: { type: Object, required: true },
	chart: { type: String, required: true },
	show: { type: Object, required: true },
	cumulative: { type: Boolean, default: false },
});
const emit = defineEmits(["select", "step", "chart", "toggle-show", "toggle-cumulative"]);
const open = ref(true);

const chartLabel = computed(() =>
	props.view.isContext
		? "Run timeline: context size by step"
		: "Run timeline: tokens per call by step",
);
const checked = (on) => (on ? "lucide:check" : null);
const chooser = computed(() => [
	{
		group: "Chart",
		items: [
			{
				label: "Context size",
				icon: checked(props.chart === "context"),
				onClick: () => emit("chart", "context"),
			},
			{
				label: "Tokens per call",
				icon: checked(props.chart === "calls"),
				onClick: () => emit("chart", "calls"),
			},
		],
	},
	{
		group: "Steps shown",
		items: SHOWN.map(({ key, label }) => ({
			label,
			icon: checked(props.show[key]),
			onClick: () => emit("toggle-show", key),
		})),
	},
	{
		group: "Line",
		items: [
			{
				label: "Cumulative tokens line",
				icon: checked(props.cumulative),
				onClick: () => emit("toggle-cumulative"),
				condition: () => props.chart === "context",
			},
		],
	},
]);
</script>
