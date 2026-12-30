<template>
	<div>
		<div class="flex items-center gap-1 pl-3 pr-2 pt-2.5">
			<Button variant="ghost" class="rounded-full" label="Back" @click="emit('back')">
				<template #icon>
					<Icon icon="lucide:arrow-left" class="h-4 w-4" />
				</template>
			</Button>
			<h2 class="min-w-0 grow text-base font-semibold">{{ detail.heading }}</h2>
			<Button
				variant="ghost"
				class="rounded-full"
				label="Previous step"
				@click="emit('step', -1)"
			>
				<template #icon>
					<Icon icon="lucide:chevron-left" class="h-4 w-4" />
				</template>
			</Button>
			<Button
				variant="ghost"
				class="rounded-full"
				label="Next step"
				@click="emit('step', 1)"
			>
				<template #icon>
					<Icon icon="lucide:chevron-right" class="h-4 w-4" />
				</template>
			</Button>
			<Button
				v-if="detail.raw"
				variant="ghost"
				class="rounded-full"
				label="Copy step JSON"
				@click="copyRaw"
			>
				<template #icon>
					<Icon icon="lucide:copy" class="h-4 w-4" />
				</template>
			</Button>
		</div>
		<div
			class="flex flex-wrap justify-between gap-2 pl-[22px] pr-4 pt-0.5 text-xs text-gray-500"
		>
			<span class="break-all font-mono">{{ detail.who }}</span>
			<span>{{ detail.meta }}</span>
		</div>
		<div class="overflow-x-auto border-b border-gray-200 px-4 pb-2 pt-2">
			<TabButtons v-model="tab" :buttons="tabs" />
		</div>
		<RunStepRequest v-if="tab === 'Request'" :request="detail.request" />
		<RunStepResponse
			v-else-if="tab === 'Response'"
			:detail="detail"
			@select="(id) => emit('select', id)"
		/>
		<RunToolCall
			v-else-if="tab === 'Call'"
			:detail="detail"
			@select="(id) => emit('select', id)"
		/>
		<div v-else-if="tab === 'Usage'" class="px-4 pb-4 pt-2">
			<RunFactList :facts="detail.usage" />
			<p class="mt-2.5 text-xs leading-[18px] text-gray-500">
				Input counts include cached tokens, as ATIF requires. Values Processa does not know
				read Not recorded, never 0.
			</p>
		</div>
		<div v-else-if="tab === 'Content'" class="p-4">
			<div class="mb-1.5 text-xs text-gray-500">{{ detail.contentLabel }}</div>
			<p class="whitespace-pre-wrap break-words text-[13px] leading-5 text-gray-700">
				{{ detail.text || "(no text)" }}
			</p>
		</div>
		<div v-else-if="tab === 'Raw'" class="p-4">
			<div class="mb-1.5 text-xs text-gray-500">{{ detail.rawLabel }}</div>
			<pre
				class="max-h-[560px] overflow-auto whitespace-pre-wrap break-words rounded-lg bg-gray-900 px-3.5 py-3 font-mono text-[11px] leading-[17px] text-gray-100"
				>{{ detail.raw }}</pre>
		</div>
		<div v-else class="flex flex-col gap-2.5 px-4 pb-4 pt-2">
			<RunFactList :facts="detail.facts" />
			<p v-if="detail.note" class="text-xs leading-[18px] text-gray-600">
				{{ detail.note }}
			</p>
			<Button
				v-if="detail.kind === 'child'"
				variant="solid"
				class="w-fit rounded-full"
				@click="$router.push(`/processa/runs/${detail.child.id}`)"
			>
				Open {{ detail.child.agent }}'s run
			</Button>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button, TabButtons } from "frappe-ui";
import { computed, ref, watch } from "vue";
import RunFactList from "@/components/Run/RunFactList/RunFactList.vue";
import RunStepRequest from "@/components/Run/RunStepRequest/RunStepRequest.vue";
import RunStepResponse from "@/components/Run/RunStepResponse/RunStepResponse.vue";
import RunToolCall from "@/components/Run/RunToolCall/RunToolCall.vue";

const props = defineProps({
	detail: { type: Object, required: true },
});
const emit = defineEmits(["back", "step", "select"]);
const tab = ref(props.detail.tabs[0]);
const tabs = computed(() => props.detail.tabs.map((label) => ({ label })));

watch(
	() => props.detail.heading,
	() => {
		if (!props.detail.tabs.includes(tab.value)) tab.value = props.detail.tabs[0];
	},
);

function copyRaw() {
	return navigator.clipboard.writeText(props.detail.raw);
}
</script>
