<template>
	<div
		v-if="banner"
		:role="banner.tone === 'red' ? 'alert' : 'status'"
		class="flex flex-wrap items-center gap-2.5 rounded-xl border px-3.5 py-2.5 text-[13px]"
		:class="
			banner.tone === 'red'
				? 'border-red-200 bg-red-50 text-red-800'
				: 'border-amber-300 bg-amber-50 text-amber-900'
		"
	>
		<Icon
			:icon="banner.tone === 'red' ? 'lucide:circle-x' : 'lucide:triangle-alert'"
			class="h-4 w-4 shrink-0"
		/>
		<span class="min-w-60 flex-1 break-words">
			<span v-if="banner.code" class="mr-2 font-mono text-xs font-semibold">{{
				banner.code
			}}</span
			>{{ banner.text }}
		</span>
		<Button variant="outline" class="rounded-full" @click="emit('show-problems')"
			>Show problems</Button
		>
	</div>
	<div class="grid grid-cols-2 gap-2 md:grid-cols-3 md:gap-3 xl:grid-cols-6">
		<div
			v-for="card in cards"
			:key="card.label"
			class="min-w-0 rounded-2xl border border-gray-200 bg-white px-4 py-3.5"
		>
			<div class="text-[13px] font-medium text-gray-900">{{ card.label }}</div>
			<div
				class="mt-1.5 text-2xl tabular-nums"
				:class="card.bad ? 'text-red-700' : 'text-gray-900'"
			>
				{{ card.value }}
			</div>
			<div class="mt-0.5 text-xs text-gray-500">{{ card.note }}</div>
			<div v-if="card.extra" class="text-xs text-gray-500">{{ card.extra }}</div>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button } from "frappe-ui";

defineProps({
	banner: { type: Object, default: null },
	cards: { type: Array, required: true },
});
const emit = defineEmits(["show-problems"]);
</script>
