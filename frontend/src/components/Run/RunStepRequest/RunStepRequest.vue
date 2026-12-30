<template>
	<div class="flex flex-col gap-1.5 p-4">
		<template v-if="request.segments.length">
			<div class="flex h-2.5 overflow-hidden rounded-full bg-gray-100">
				<span
					v-for="segment in request.segments"
					:key="segment.label"
					:class="SEGMENT_TONES[segment.tone]"
					:style="{ width: segment.width }"
				></span>
			</div>
			<div class="flex flex-wrap gap-x-3 gap-y-1 text-xs text-gray-700">
				<span
					v-for="segment in request.segments"
					:key="segment.label"
					class="inline-flex items-center gap-1.5"
				>
					<span class="h-2 w-2 rounded-full" :class="SEGMENT_TONES[segment.tone]"></span
					>{{ segment.short }} {{ segment.share }}
				</span>
				<span class="text-gray-500">{{ request.inputTotal }}</span>
			</div>
			<div class="text-xs text-gray-500">Shares estimated from text length</div>
		</template>
		<div class="mt-2">
			<div v-for="section in sections" :key="section.key" class="border-t border-gray-100">
				<button
					type="button"
					class="flex min-h-11 w-full items-center gap-2 text-left text-[13px]"
					:aria-expanded="open[section.key]"
					@click="open[section.key] = !open[section.key]"
				>
					<Icon
						:icon="open[section.key] ? 'lucide:chevron-down' : 'lucide:chevron-right'"
						class="h-4 w-4 shrink-0"
					/>
					<span class="grow">{{ section.title }}</span>
					<span class="text-xs text-gray-500">{{ section.size }}</span>
				</button>
				<div v-if="open[section.key]" class="pb-3 pl-6">
					<p
						v-if="section.text"
						class="max-h-80 overflow-auto whitespace-pre-wrap break-words text-[13px] leading-5 text-gray-700"
					>
						{{ section.text }}
					</p>
					<div v-if="section.key === 'tools'" class="flex flex-wrap gap-1.5">
						<span
							v-for="tool in request.toolsSeen"
							:key="tool.name"
							class="inline-flex h-7 items-center rounded-lg border px-2.5 font-mono text-xs"
							:class="
								tool.called
									? 'border-blue-400 bg-blue-50'
									: 'border-gray-300 bg-white'
							"
						>
							{{ tool.name }}
						</span>
					</div>
					<div v-if="section.key === 'history'">
						<div
							v-for="(message, index) in request.history"
							:key="index"
							class="flex gap-2 border-b border-gray-50 py-1.5 text-[13px]"
						>
							<span class="min-w-14 text-gray-500">{{ message.who }}</span>
							<span class="min-w-0 truncate">{{ message.text }}</span>
						</div>
					</div>
					<p v-if="section.note" class="mt-2 text-xs leading-[18px] text-gray-500">
						{{ section.note }}
					</p>
				</div>
			</div>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { computed, reactive } from "vue";
import { plural } from "@/utils/runDetail";

const SEGMENT_TONES = { system: "bg-blue-300", rest: "bg-violet-300", output: "bg-amber-400" };

const props = defineProps({
	request: { type: Object, required: true },
});
const open = reactive({
	system: false,
	user: true,
	history: false,
	tools: true,
	memory: false,
	settings: false,
});

const sections = computed(() => {
	const { request } = props;
	return [
		{
			key: "system",
			title: `System prompt, version ${request.system.version}`,
			size: request.system.size,
			text: request.system.text,
		},
		{
			key: "user",
			title: "User prompt as sent",
			size: request.user ? request.user.size : "",
			text: request.user ? request.user.text : "No user message before this call.",
		},
		{
			key: "history",
			title: "History",
			size: plural(request.history.length, "message"),
			note: "Rebuilt from the earlier steps of this run. The exact messages sent are not recorded.",
		},
		{
			key: "tools",
			title: "Tools offered",
			size: `${request.toolsSeen.length} seen in this run`,
			note: "Not recorded. Only the tools this run called are known; the ones called in this step are marked.",
		},
		{
			key: "memory",
			title: "Memory search",
			size: request.memory ? request.memory.tokens : "Nothing searched",
			text: request.memory ? request.memory.query : "",
			note: request.memory ? "" : "Memory was not searched for this run.",
		},
		{
			key: "settings",
			title: "Request settings",
			size: "Not recorded",
			note: "The request settings and the number of images sent are not recorded.",
		},
	];
});
</script>
