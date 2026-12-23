<template>
	<aside
		data-prosally-history
		class="flex w-56 shrink-0 flex-col border-r border-outline-gray-2 bg-surface-gray-1"
		:aria-label="__('Past chats')"
	>
		<header class="flex items-center justify-between gap-2 px-3 py-2">
			<span class="text-sm font-medium text-ink-gray-8">{{ __("Past chats") }}</span>
			<Button size="sm" variant="ghost" :title="switchTitle(__('New chat'))" :disabled="answering" @click="emit('new')">
				<template #icon><Icon icon="lucide:square-pen" class="h-4 w-4" /></template>
			</Button>
		</header>
		<nav class="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
			<p v-if="error" class="px-1 text-xs text-ink-red-4">{{ error }}</p>
			<p v-else-if="!threads.length && !loading" class="px-1 text-xs text-ink-gray-5">
				{{ __("No past chats on this diagram yet.") }}
			</p>
			<button
				v-for="thread in threads"
				:key="thread.name"
				type="button"
				:disabled="answering"
				:title="answering ? switchTitle('') : undefined"
				class="mb-1 w-full rounded px-2 py-1.5 text-left hover:bg-surface-gray-2 disabled:cursor-not-allowed disabled:opacity-60"
				:class="{ 'bg-surface-gray-3': thread.name === active }"
				:aria-current="thread.name === active ? 'true' : undefined"
				@click="emit('open', thread.name)"
			>
				<span class="line-clamp-2 text-sm text-ink-gray-8">{{ threadLabel(thread) }}</span>
				<span class="block text-xs text-ink-gray-5" :title="formatWhen(thread.last_activity)">
					{{ __("Last activity") }} {{ fromNow(thread.last_activity) }}
				</span>
				<span class="block text-xs text-ink-gray-5">{{ __("Started") }} {{ formatWhen(thread.started) }}</span>
			</button>
			<Button
				v-if="hasMore"
				class="w-full"
				size="sm"
				variant="subtle"
				:loading="loading"
				:label="__('Show older chats')"
				@click="emit('more')"
			/>
		</nav>
	</aside>
</template>

<script setup>
// The past ProsAlly chats on one diagram, shown beside the chat the same way Logix and Docu show theirs.
import { Button } from "frappe-ui";
import { Icon } from "@iconify/vue";
import { threadLabel } from "@/composables/ProsAlly/useProsAllyThreads.js";
import { dayjs } from "@/dayjs";

const props = defineProps({
	threads: { type: Array, default: () => [] },
	loading: { type: Boolean, default: false },
	error: { type: String, default: "" },
	hasMore: { type: Boolean, default: false },
	active: { type: String, default: "" },
	// Switching threads remounts the chat, which would close a turn ProsAlly is still answering.
	answering: { type: Boolean, default: false },
});
const emit = defineEmits(["open", "new", "more"]);

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s;
const switchTitle = (label) => (props.answering ? __("Wait for ProsAlly to finish answering") : label);
const formatWhen = (ts) => (dayjs(ts).isValid() ? dayjs(ts).short() : "");
const fromNow = (ts) => (dayjs(ts).isValid() ? dayjs(ts).fromNow() : "");
</script>
