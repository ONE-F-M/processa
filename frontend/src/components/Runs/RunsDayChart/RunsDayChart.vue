<template>
	<section
		aria-label="Runs per day"
		class="rounded-2xl border border-gray-200 bg-white px-4 pb-3 pt-4"
	>
		<div class="flex flex-wrap items-baseline gap-x-5 gap-y-1.5">
			<div>
				<span class="text-2xl tabular-nums text-gray-900">{{ totalLabel }}</span>
				<span class="text-gray-500"> runs</span>
			</div>
			<div>
				<span class="text-2xl tabular-nums text-red-700">{{ errorsLabel }}</span>
				<span class="text-gray-500"> ended in error</span>
			</div>
			<div class="min-h-5 grow text-sm text-gray-600 md:text-right">{{ hoverLabel }}</div>
		</div>
		<div class="mt-3 grid grid-cols-[2rem_minmax(0,1fr)]">
			<div class="relative h-[120px] text-[11px] text-gray-500">
				<span class="absolute right-2 top-0 -translate-y-1/2">{{ chart.max }}</span>
				<span class="absolute right-2 top-1/2 -translate-y-1/2">{{ chart.max / 2 }}</span>
				<span class="absolute bottom-0 right-2 translate-y-1/2">0</span>
			</div>
			<div class="relative h-[120px] border-b border-gray-400">
				<div class="absolute inset-x-0 top-0 border-t border-gray-100"></div>
				<div class="absolute inset-x-0 top-1/2 border-t border-gray-100"></div>
				<div class="relative flex h-full items-end gap-px">
					<button
						v-for="(bar, index) in chart.bars"
						:key="bar.key"
						type="button"
						class="group flex h-full min-w-0 flex-1 flex-col justify-end"
						:class="hovered === index ? 'bg-gray-100' : 'bg-transparent'"
						:aria-label="bar.text"
						@mouseenter="hovered = index"
						@focus="hovered = index"
						@click="hovered = index"
					>
						<span
							class="block bg-red-600 group-hover:opacity-75"
							:style="{ height: share(bar.error) }"
						></span>
						<span
							class="block bg-amber-400 group-hover:opacity-75"
							:style="{ height: share(bar.other) }"
						></span>
						<span
							class="block bg-blue-600 group-hover:opacity-75"
							:style="{ height: share(bar.success) }"
						></span>
					</button>
				</div>
			</div>
			<div></div>
			<div class="relative h-5 text-[11px] text-gray-500">
				<span
					v-for="tick in chart.ticks"
					:key="tick.key"
					class="absolute top-1 -translate-x-1/2 whitespace-nowrap"
					:style="{ left: tick.left }"
					>{{ tick.label }}</span
				>
			</div>
		</div>
		<div class="mt-1.5 flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-gray-600">
			<span
				v-for="item in LEGEND"
				:key="item.label"
				class="inline-flex items-center gap-1.5"
			>
				<span class="h-2.5 w-2.5 rounded-sm" :class="item.tone"></span>{{ item.label }}
			</span>
		</div>
	</section>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { fmtInt } from "@/utils/formatters";
import { buildDayBars } from "@/utils/runsList";

const LEGEND = [
	{ label: "Success", tone: "bg-blue-600" },
	{ label: "Error", tone: "bg-red-600" },
	{ label: "Running or suspended", tone: "bg-amber-400" },
];

const props = defineProps({
	days: { type: Array, required: true },
	fromDate: { type: String, default: "" },
	toDate: { type: String, required: true },
	total: { type: Number, required: true },
	errors: { type: Number, required: true },
	windowLabel: { type: String, default: "" },
});

const hovered = ref(null);
const chart = computed(() => buildDayBars(props.days, props.fromDate, props.toDate));
const totalLabel = computed(() => fmtInt(props.total));
const errorsLabel = computed(() => fmtInt(props.errors));
const hoverLabel = computed(() => {
	const bar = hovered.value === null ? null : chart.value.bars[hovered.value];
	if (bar) return bar.text;
	return props.windowLabel ? `${chart.value.range}, ${props.windowLabel}` : chart.value.range;
});

function share(count) {
	return `${(count / chart.value.max) * 100}%`;
}

watch(chart, () => {
	hovered.value = null;
});
</script>
