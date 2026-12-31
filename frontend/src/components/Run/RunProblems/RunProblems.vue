<template>
	<div class="px-4 pb-4 pt-3">
		<div class="flex min-h-11 items-center gap-1">
			<span class="grow text-[13px] text-gray-600">{{ summary }}</span>
			<Tooltip text="Previous problem (Shift+E)">
				<Button class="rounded-full" @click="emit('step', -1)">
					<template #prefix>
						<Icon icon="lucide:chevron-left" class="h-3.5 w-3.5" />
					</template>
					Previous
				</Button>
			</Tooltip>
			<Tooltip text="Next problem (E)">
				<Button class="rounded-full" @click="emit('step', 1)">
					Next
					<template #suffix>
						<Icon icon="lucide:chevron-right" class="h-3.5 w-3.5" />
					</template>
				</Button>
			</Tooltip>
		</div>
		<p v-if="!problems.length" class="mt-2 text-[13px] text-green-700">
			No problems in this run.
		</p>
		<button
			v-for="(problem, index) in problems"
			:key="`${problem.target}-${problem.title}`"
			type="button"
			class="flex w-full items-start gap-2.5 rounded-lg border-b border-gray-100 px-2 py-2.5 text-left hover:bg-gray-50"
			:class="index === active ? '!bg-blue-50' : ''"
			:aria-pressed="index === active"
			@click="emit('select', index)"
		>
			<Icon
				:icon="problem.level === 'error' ? 'lucide:circle-x' : 'lucide:triangle-alert'"
				class="mt-0.5 h-4 w-4 shrink-0"
				:class="problem.level === 'error' ? 'text-red-700' : 'text-amber-700'"
			/>
			<span class="min-w-0">
				<span class="block text-[13px] font-medium">{{ problem.title }}</span>
				<span class="mt-0.5 block break-words text-xs leading-[18px] text-gray-600">{{
					problem.detail
				}}</span>
			</span>
		</button>
		<p class="mt-2.5 text-xs text-gray-500">
			Press E for the next problem and Shift+E for the previous one.
		</p>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button, Tooltip } from "frappe-ui";

defineProps({
	problems: { type: Array, required: true },
	summary: { type: String, required: true },
	active: { type: Number, default: -1 },
});
const emit = defineEmits(["select", "step"]);
</script>
