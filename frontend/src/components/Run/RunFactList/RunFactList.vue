<template>
	<dl>
		<div
			v-for="fact in facts"
			:key="fact.label"
			class="flex min-h-9 items-center justify-between gap-3 border-b border-gray-100 py-1 text-[13px]"
		>
			<dt class="shrink-0 text-gray-500">{{ fact.label }}</dt>
			<dd
				class="break-words text-right"
				:class="[
					fact.mono ? 'font-mono text-xs' : '',
					TONES[fact.tone] || 'text-gray-900',
				]"
			>
				{{ fact.value }}
			</dd>
		</div>
	</dl>
</template>

<script setup>
const TONES = {
	red: "text-red-700",
	orange: "text-amber-700",
	green: "text-green-700",
	blue: "text-blue-700",
};

defineProps({
	facts: { type: Array, required: true },
});
</script>
