<template>
	<div class="flex flex-col gap-3 p-4">
		<div
			v-for="message in messages"
			:key="message.id"
			class="rounded-xl px-3.5 py-3"
			:class="TONES[message.tone]"
		>
			<div class="flex justify-between text-xs text-gray-500">
				<span>{{ message.who }}</span>
				<span>{{ message.meta }}</span>
			</div>
			<p class="mt-1.5 whitespace-pre-wrap break-words text-[13px] leading-5">
				{{ message.text }}
			</p>
			<button
				v-for="tool in message.tools"
				:key="tool.id"
				type="button"
				class="mt-2 flex w-full flex-wrap items-center gap-2 rounded-lg border border-gray-300 bg-white px-2.5 py-2 text-left text-xs hover:bg-gray-50"
				@click="emit('select', tool.id)"
			>
				<Icon icon="lucide:wrench" class="h-3.5 w-3.5 text-gray-600" />
				<span class="font-mono">{{ tool.name }}</span>
				<span class="text-gray-500">{{ tool.out }}</span>
				<span class="grow"></span>
				<span :class="tool.bad ? 'text-red-700' : 'text-green-700'">{{
					tool.status
				}}</span>
			</button>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";

const TONES = { prompt: "bg-gray-100", sub: "ml-8 bg-gray-50", agent: "ml-4 bg-blue-50" };

defineProps({
	messages: { type: Array, required: true },
});
const emit = defineEmits(["select"]);
</script>
