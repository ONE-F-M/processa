<template>
	<div class="flex flex-col gap-3.5 p-4">
		<div
			v-if="detail.error"
			role="alert"
			class="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 text-[13px] text-red-800"
		>
			<Icon icon="lucide:circle-x" class="mt-0.5 h-4 w-4 shrink-0 text-red-700" />
			<span class="min-w-0">
				<span class="block font-mono text-xs font-semibold">{{ detail.error.code }}</span>
				<span class="mt-0.5 block break-words leading-[19px]">{{
					detail.error.message
				}}</span>
			</span>
		</div>
		<div v-if="detail.thinking">
			<div class="mb-1.5 text-xs text-gray-500">Thinking, the model's own summary</div>
			<p
				class="whitespace-pre-wrap break-words rounded-lg bg-violet-50 px-3 py-2 text-[13px] leading-5 text-gray-700"
			>
				{{ detail.thinking }}
			</p>
		</div>
		<div>
			<div class="flex items-center justify-between gap-2">
				<span class="text-xs text-gray-500">Message</span>
				<TabButtons v-model="format" :buttons="FORMATS" />
			</div>
			<p
				v-if="format === 'Preview'"
				class="mt-2 whitespace-pre-wrap break-words text-[13px] leading-5 text-gray-700"
			>
				{{ detail.text || "(no text)" }}
			</p>
			<pre
				v-else
				class="mt-2 whitespace-pre-wrap break-words rounded-lg bg-gray-50 px-3 py-2.5 font-mono text-xs"
				>{{ source }}</pre>
		</div>
		<div v-if="detail.toolCards.length">
			<div class="mb-1.5 text-xs text-gray-500">Tool calls</div>
			<div
				v-for="card in detail.toolCards"
				:key="card.id"
				class="mb-2 rounded-xl border border-gray-200 p-3"
			>
				<div class="flex flex-wrap items-center gap-2">
					<span class="font-mono text-[13px] font-medium">{{ card.name }}</span>
					<Badge :theme="card.bad ? 'red' : card.denied ? 'orange' : 'green'">{{
						card.bad ? "Failed" : card.status
					}}</Badge>
					<span class="grow"></span>
					<Button class="rounded-full" @click="emit('select', card.id)"
						>Open tool call</Button
					>
				</div>
				<div v-if="card.callId" class="mt-1 font-mono text-[11px] text-gray-500">
					{{ card.callId }}
				</div>
				<div class="mb-1 mt-2.5 text-xs text-gray-500">Arguments</div>
				<pre
					class="whitespace-pre-wrap break-words rounded-md bg-gray-50 px-2.5 py-2 font-mono text-xs"
					>{{ card.args }}</pre>
				<div class="mt-2.5 flex justify-between text-xs">
					<span class="text-gray-500">Output</span>
					<span>{{ card.out }}</span>
				</div>
			</div>
		</div>
		<div>
			<div class="mb-0.5 text-xs text-gray-500">Model call</div>
			<RunFactList :facts="detail.responseFacts" />
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Badge, Button, TabButtons } from "frappe-ui";
import { computed, ref } from "vue";
import RunFactList from "@/components/Run/RunFactList/RunFactList.vue";

const FORMATS = [{ label: "Preview" }, { label: "Source" }];

const props = defineProps({
	detail: { type: Object, required: true },
});
const emit = defineEmits(["select"]);
const format = ref("Preview");
const source = computed(() =>
	JSON.stringify([{ type: "text", text: props.detail.text }], null, 2),
);
</script>
