<template>
	<div class="flex h-full min-h-0 w-full">
		<aside
			v-if="canList && historyOpen"
			data-logix-history
			class="flex w-56 shrink-0 flex-col border-r border-outline-gray-2 bg-surface-gray-1"
			:aria-label="__('Past chats')"
		>
			<header class="flex items-center justify-between gap-2 px-3 py-2">
				<span class="text-sm font-medium text-ink-gray-8">{{ __("Past chats") }}</span>
				<Button size="sm" variant="ghost" :title="switchTitle(__('New chat'))" :disabled="answering" @click="startNewChat">
					<template #icon><Icon icon="lucide:square-pen" class="h-4 w-4" /></template>
				</Button>
			</header>
			<nav class="min-h-0 flex-1 overflow-y-auto px-2 pb-2">
				<p v-if="error" class="px-1 text-xs text-ink-red-4">{{ error }}</p>
				<p v-else-if="!threads.length && !loading" class="px-1 text-xs text-ink-gray-5">
					{{ __("No past chats on this Script Task yet.") }}
				</p>
				<button
					v-for="thread in threads"
					:key="thread.name"
					type="button"
					:disabled="answering"
					:title="answering ? switchTitle('') : undefined"
					class="mb-1 w-full rounded px-2 py-1.5 text-left hover:bg-surface-gray-2 disabled:cursor-not-allowed disabled:opacity-60"
					:class="{ 'bg-surface-gray-3': thread.name === activeThread }"
					:aria-current="thread.name === activeThread ? 'true' : undefined"
					@click="openThread(thread.name)"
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
					@click="loadMore"
				/>
			</nav>
		</aside>
		<div class="flex min-w-0 flex-1 flex-col">
			<AgentChatPanel
				:key="panelKey"
				v-bind="$attrs"
				agent-id="logix_agent"
				variant="docked"
				layout="conversation"
				:apply-targets="['apply-script', 'run-test']"
				:context="turnContext"
				:conversation="activeThread"
				@conversation="onConversation"
				@turn-sent="answering = true"
				@turn-complete="onTurnComplete"
			>
				<template v-if="canList" #header-actions>
					<Button
						class="ml-auto"
						size="sm"
						:variant="historyOpen ? 'subtle' : 'ghost'"
						:title="historyOpen ? __('Hide past chats') : __('Show past chats')"
						@click="toggleHistory"
					>
						<template #icon><Icon icon="lucide:history" class="h-4 w-4" /></template>
					</Button>
				</template>
			</AgentChatPanel>
		</div>
	</div>
</template>

<script setup>
// The Logix chat (the shared AgentChatPanel, docked) with its past threads on one Script Task beside it.
// Opening a thread remounts the shared panel on that conversation, which replays it with timestamps;
// a new chat remounts it with none, so its first turn creates the thread on the server.
import { computed, ref } from "vue";
import { Button } from "frappe-ui";
import { Icon } from "@iconify/vue";
import AgentChatPanel from "@/components/Chat/AgentChatPanel/AgentChatPanel.vue";
import { threadLabel, useLogixThreads } from "@/composables/Logix/useLogixThreads.js";
import { dayjs } from "@/dayjs";

defineOptions({ inheritAttrs: false });

const props = defineProps({
	// The Logix canvas's processContext: process_model and element_id name the Script Task.
	processContext: { type: Object, default: null },
	// The turn context the canvas builds; the Script Task is added so the server links the thread.
	context: { type: Object, default: () => ({}) },
});

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s;

const scope = computed(() => ({
	process_model: props.processContext?.process_model || "",
	script_task_id: props.processContext?.element_id || "",
}));
const turnContext = computed(() => ({ ...props.context, ...scope.value }));
const canList = computed(() => Boolean(scope.value.process_model && scope.value.script_task_id));
// Logix opens on an empty chat with the list closed; the History button opens it and loads it then.
const historyOpen = ref(false);
const activeThread = ref("");
// Switching threads remounts the panel, which would close a turn Logix is still answering.
const answering = ref(false);
const switchTitle = (label) => (answering.value ? __("Wait for Logix to finish answering") : label);
// Bumped only when the user picks a thread or a new chat: the panel naming its own new thread keeps it mounted.
const panelKey = ref(0);

const { threads, loading, error, hasMore, reload, loadMore } = useLogixThreads(() => ({
	processModel: scope.value.process_model,
	scriptTaskId: scope.value.script_task_id,
}));

const formatWhen = (ts) => (dayjs(ts).isValid() ? dayjs(ts).short() : "");
const fromNow = (ts) => (dayjs(ts).isValid() ? dayjs(ts).fromNow() : "");

function toggleHistory() {
	historyOpen.value = !historyOpen.value;
	if (historyOpen.value) reload();
}

// A new or continued thread moves to the top, so a list on screen is refreshed.
function refreshIfOpen() {
	if (historyOpen.value) reload();
}

function onTurnComplete() {
	answering.value = false;
	refreshIfOpen();
}

function openThread(name) {
	if (answering.value || name === activeThread.value) return;
	activeThread.value = name;
	panelKey.value += 1;
}

function startNewChat() {
	if (answering.value || !activeThread.value) return;
	activeThread.value = "";
	panelKey.value += 1;
}

function onConversation(name) {
	activeThread.value = name;
	refreshIfOpen();
}
</script>
