<template>
	<p v-if="!view" class="px-4 py-5 text-sm text-gray-500">
		No model call in this run recorded its input tokens.
	</p>
	<div v-else class="flex flex-col">
		<div class="border-b border-gray-100 px-4 py-3.5 text-[15px]">
			<span class="font-semibold">{{ view.heading }}</span>
			<span class="text-gray-500"> {{ view.note }}</span>
		</div>
		<div class="flex flex-col gap-3 p-4">
			<div class="flex flex-wrap items-center gap-2">
				<span class="font-semibold">Context in this call</span>
				<span class="font-mono text-xs text-gray-600">{{ view.title }}</span>
				<div class="grow"></div>
				<Button
					variant="ghost"
					class="rounded-full"
					label="Previous model call"
					@click="emit('focus', view.previous)"
				>
					<template #icon>
						<Icon icon="lucide:chevron-left" class="h-4 w-4" />
					</template>
				</Button>
				<Button
					variant="ghost"
					class="rounded-full"
					label="Next model call"
					@click="emit('focus', view.next)"
				>
					<template #icon>
						<Icon icon="lucide:chevron-right" class="h-4 w-4" />
					</template>
				</Button>
				<Button class="rounded-full" @click="emit('select', `s${view.n}`)"
					>Open step {{ view.n }}</Button
				>
			</div>
			<div class="flex h-3 overflow-hidden rounded-full bg-gray-100">
				<span
					v-for="segment in view.segments"
					:key="segment.label"
					:class="SEGMENT_TONES[segment.tone]"
					:style="{ width: segment.width }"
				></span>
			</div>
			<div class="text-xs text-gray-500">
				Split estimated from text length (about 4 characters a token).
			</div>
			<div>
				<div
					v-for="segment in view.segments"
					:key="segment.label"
					class="flex items-start gap-2.5 border-b border-gray-100 py-2.5"
				>
					<span
						class="mt-1.5 h-2.5 w-2.5 shrink-0 rounded-full"
						:class="SEGMENT_TONES[segment.tone]"
					></span>
					<div class="min-w-0 grow">
						<span class="font-medium">{{ segment.label }}</span>
						<span class="text-gray-500"> {{ segment.desc }}</span>
						<div v-if="segment.tone === 'rest'" class="mt-1 text-xs text-gray-500">
							Tool schemas and history are not recorded apart yet.
						</div>
					</div>
					<span class="min-w-12 text-right tabular-nums">{{ segment.tokens }}</span>
					<span class="min-w-10 text-right tabular-nums text-gray-500">{{
						segment.share
					}}</span>
				</div>
			</div>
			<div
				class="flex flex-wrap justify-between gap-3 rounded-lg bg-gray-50 px-3.5 py-3 text-[13px]"
			>
				<span class="font-medium">Cached share</span>
				<span class="text-gray-600">{{ view.cached }}</span>
			</div>
		</div>
		<div class="px-4 pb-4 pt-1">
			<h3 class="mb-2 mt-1 text-[15px] font-semibold">Model calls in this run</h3>
			<div
				class="grid items-center gap-x-3 border-b border-gray-200 py-2 text-xs text-gray-500"
				:class="GRID"
			>
				<span>Call</span>
				<span class="hidden md:block">Window fill</span>
				<span class="text-right">In context</span>
				<span class="text-right">Cached</span>
			</div>
			<button
				v-for="call in view.calls"
				:key="call.n"
				type="button"
				class="grid min-h-11 w-full items-center gap-x-3 border-b border-gray-100 py-1.5 text-left text-[13px] hover:bg-gray-50"
				:class="[GRID, call.active ? '!bg-blue-50' : '']"
				:aria-pressed="call.active"
				@click="emit('focus', call.n)"
			>
				<span class="flex min-w-0 items-center gap-1.5 overflow-hidden">
					<span class="text-gray-500">#{{ call.n }}</span>
					<span class="truncate">
						<span v-if="call.toTool" class="text-gray-500">to </span>
						<span class="font-mono text-xs">{{ call.tools }}</span>
					</span>
					<Badge v-if="call.peak" theme="blue">Peak</Badge>
				</span>
				<span class="hidden h-2 overflow-hidden rounded-full bg-gray-100 md:block">
					<span
						class="block h-full rounded-full bg-blue-600"
						:style="{ width: call.fill }"
					></span>
				</span>
				<span class="text-right tabular-nums">{{ call.inContext }}</span>
				<span class="text-right tabular-nums text-gray-600">{{ call.cached }}</span>
			</button>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Badge, Button } from "frappe-ui";

const GRID =
	"grid-cols-[minmax(0,1fr)_4rem_3.5rem] md:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)_4.5rem_4rem]";
const SEGMENT_TONES = { system: "bg-blue-300", rest: "bg-violet-300", output: "bg-amber-400" };

defineProps({
	view: { type: Object, default: null },
});
const emit = defineEmits(["focus", "select"]);
</script>
