<template>
	<div class="flex flex-col gap-3 p-4">
		<RunErrorAlert v-if="detail.error" :error="detail.error" />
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
import { Button } from "frappe-ui";
import RunErrorAlert from "@/components/Run/RunErrorAlert/RunErrorAlert.vue";
import RunFactList from "@/components/Run/RunFactList/RunFactList.vue";

defineProps({
	detail: { type: Object, required: true },
});
const emit = defineEmits(["select"]);
</script>
