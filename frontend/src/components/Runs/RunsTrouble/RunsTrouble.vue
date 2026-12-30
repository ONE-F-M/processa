<template>
	<span v-if="trouble" class="inline-flex items-center gap-1 font-medium text-red-700">
		<Icon icon="lucide:circle-alert" class="h-3.5 w-3.5 shrink-0" />
		<span :class="trouble.isCode ? 'font-mono text-xs' : 'text-[13px]'">{{
			trouble.text
		}}</span>
	</span>
	<span v-else-if="showNone" class="text-gray-500">None</span>
</template>

<script setup>
import { Icon } from "@iconify/vue";

defineProps({
	trouble: { type: Object, default: null },
	showNone: { type: Boolean, default: true },
});
</script>
