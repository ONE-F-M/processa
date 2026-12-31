<template>
	<div
		role="alert"
		class="flex items-start gap-2 rounded-lg bg-red-50 px-3 py-2.5 text-[13px] text-red-800"
	>
		<Icon icon="lucide:circle-x" class="mt-0.5 h-4 w-4 shrink-0 text-red-700" />
		<span class="min-w-0">
			<span class="block font-mono text-xs font-semibold">{{ error.code }}</span>
			<span class="mt-0.5 block break-words leading-[19px]">{{ error.message }}</span>
		</span>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";

defineProps({
	error: { type: Object, required: true },
});
</script>
