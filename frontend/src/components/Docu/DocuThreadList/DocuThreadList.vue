<template>
	<div class="flex h-full flex-col gap-3 p-3">
		<div class="flex items-center justify-between gap-2">
			<span class="text-base font-semibold text-ink-gray-9">{{ __("Past chats") }}</span>
			<Button
				variant="solid"
				@click="emit('new')"
			>
				{{ __("New chat") }}
			</Button>
		</div>
		<p v-if="error" class="text-sm text-ink-red-3">{{ error }}</p>
		<p v-else-if="loading" class="text-sm text-ink-gray-5">{{ __("Loading...") }}</p>
		<ul v-else class="flex flex-col gap-2 overflow-y-auto">
			<li
				v-for="row in rows"
				:key="row.name"
			>
				<button
					class="w-full rounded-md border border-outline-gray-2 p-2 text-left hover:bg-surface-gray-2"
					@click="emit('open', row.name)"
				>
					<div class="truncate text-sm font-medium text-ink-gray-9">{{ row.label }}</div>
					<div class="text-xs text-ink-gray-5">{{ __("Started") }}: {{ row.started }}</div>
					<div class="text-xs text-ink-gray-5">{{ __("Last activity") }}: {{ row.last }}</div>
				</button>
			</li>
		</ul>
	</div>
</template>

<script setup>
import { computed } from "vue";
import { Button } from "frappe-ui";

const __ = window.__ && typeof window.__ === "function" ? window.__ : (s) => s;

const props = defineProps({
	threads: { type: Array, default: () => [] },
	loading: { type: Boolean, default: false },
	error: { type: String, default: "" },
});
const emit = defineEmits(["open", "new"]);

function formatStamp(value) {
	const date = value ? new Date(value) : null;
	return date && !Number.isNaN(date.getTime()) ? date.toLocaleString() : "";
}

const rows = computed(() =>
	props.threads.map((t) => ({
		name: t.name,
		label: t.title || __("Untitled chat"),
		started: formatStamp(t.creation),
		last: formatStamp(t.last_updated || t.creation),
	})),
);
</script>
