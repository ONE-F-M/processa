<template>
	<div class="flex flex-col gap-3 p-4">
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
		<div class="text-xs text-gray-500">Arguments</div>
		<pre
			class="whitespace-pre-wrap break-words rounded-md bg-gray-50 px-2.5 py-2 font-mono text-xs"
			>{{ detail.args }}</pre>
		<RunFactList :facts="detail.facts" />
		<div class="text-xs text-gray-500">Result</div>
		<pre
			class="max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-md bg-gray-50 px-2.5 py-2 font-mono text-xs"
			>{{ detail.result }}</pre>
		<template v-if="detail.artifact">
			<div class="text-xs text-gray-500">Artifact</div>
			<pre
				class="max-h-60 overflow-auto whitespace-pre-wrap break-words rounded-md bg-gray-50 px-2.5 py-2 font-mono text-xs"
				>{{ detail.artifact }}</pre>
		</template>
		<a
			v-if="detail.artifactFile"
			:href="`/app/file/${encodeURIComponent(detail.artifactFile)}`"
			target="_blank"
			class="text-[13px] text-blue-600 hover:underline"
		>
			Open the artifact file
		</a>
		<template v-if="detail.outcome">
			<div class="text-xs text-gray-500">Outcome of the diagram task it started</div>
			<pre
				class="max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-md bg-gray-50 px-2.5 py-2 font-mono text-xs"
				>{{ detail.outcome }}</pre>
		</template>
		<div class="flex flex-wrap gap-2">
			<Button class="rounded-full" @click="emit('select', `s${detail.n}`)"
				>Open model call, step {{ detail.n }}</Button
			>
			<Button
				v-if="detail.child"
				variant="solid"
				class="rounded-full"
				@click="$router.push(`/processa/runs/${detail.child.id}`)"
			>
				Open {{ detail.child.agent }}'s run
			</Button>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button } from "frappe-ui";
import RunFactList from "@/components/Run/RunFactList/RunFactList.vue";

defineProps({
	detail: { type: Object, required: true },
});
const emit = defineEmits(["select"]);
</script>
