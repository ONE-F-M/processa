<template>
	<div class="pa-wrap">
		<ProsAllyThreadList
			v-if="ready && canList && historyOpen"
			:threads="threads"
			:loading="threadsLoading"
			:error="threadsError"
			:has-more="hasMore"
			:active="activeThread"
			:answering="answering"
			@open="openThread"
			@new="startNewChat"
			@more="loadMore"
		/>
		<div class="pa-chat">
		<AgentChatPanel
			ref="chat"
			v-if="ready"
			:key="panelKey"
			agent-id="prosally_agent"
			:conversation="activeThread"
			variant="docked"
			layout="conversation"
			:apply-targets="['apply-diagram', 'apply-script', 'apply-schema', 'apply-field-changes']"
			:context="turnContext"
			:context-provider="withCanvasXml"
			:host-context-line="hostContextLine"
			:cards="prosAllyCardRegistry"
			@choice="onChoice"
			@turn-sent="onTurnSent"
			@turn-complete="onTurnComplete"
			@conversation="onConversation"
			@card-action="onCardAction"
		>
			<template #header-actions>
				<Button
					v-if="canList"
					class="ml-auto"
					size="sm"
					:variant="historyOpen ? 'subtle' : 'ghost'"
					:title="historyOpen ? __('Hide past chats') : __('Show past chats')"
					@click="toggleHistory"
				>
					<template #icon><Icon icon="lucide:history" class="h-4 w-4" /></template>
				</Button>
				<button class="pa-close" :title="__('Close')" @click="$emit('close')">✕</button>
			</template>
		</AgentChatPanel>
		</div>
	</div>
</template>

<script setup>
// ProsAllyPanel — rebuilt on the shared AgentChatPanel +
// DiagramPreviewCard. 796 lines of bespoke chat became this wrapper: the
// panel owns transcript/composer/lifecycle (create on first message,
// end_chat_conversation on close, resume support); the wrapper owns only
// what is genuinely ProsAlly's — the editor context each turn carries and
// what "apply" means on this surface.
//
// Deliberate behavior change: proposed diagrams arrive
// as onefm.bpmn_preview and render as a preview card — the canvas updates
// only when the user applies, never sight-unseen. The removal gate is the
// same card with mode=pending_removal; its confirm lives on the card.
//
// Greeting and composer placeholder come from the prosally_agent
// configuration; the process-specific line rides as
// host-context, exactly as the old hardcoded greeting composed it.
import { computed, provide, ref, watch } from "vue";
import { Button } from "frappe-ui";
import { Icon } from "@iconify/vue";
import AgentChatPanel from "@/components/Chat/AgentChatPanel/AgentChatPanel.vue";
import ProsAllyThreadList from "@/components/ProsAlly/ProsAllyThreadList/ProsAllyThreadList.vue";
import { CARD_HOST, useProsAllyCards } from "@/composables/ProsAlly/useProsAllyCards";
import { useProsAllyThreads } from "@/composables/ProsAlly/useProsAllyThreads";
import { useResumedConversation } from "@/composables/useResumedConversation";
import { prosAllyCardRegistry } from "@/utils/cardRegistry";

const props = defineProps({
	processName: { type: String, default: "" },
	diagramName: { type: String, default: "" },
	getCanvasXml: { type: Function, default: null },
	getScopeId: { type: Function, default: null },
	getLintIssues: { type: Function, default: null },
	linkScript: { type: Function, default: () => false },
	saveStatus: { type: String, default: "" },
});

const cards = useProsAllyCards({
	process: () => props.processName,
	getCanvasXml: () => props.getCanvasXml?.(),
	linkScript: (stepId, scriptName) => props.linkScript(stepId, scriptName),
});
provide(CARD_HOST, cards.host);

const emit = defineEmits(["close", "bpmn-generated"]);

const { conversation, ready } = useResumedConversation({
	processName: () => props.processName,
	diagramName: () => props.diagramName,
});

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s;

// Past chats on this diagram, the same way Logix and Docu show theirs: the newest thread reopens as before,
// and the History button opens the list beside the chat. Opening a thread or a new chat remounts the panel;
// the panel naming its own new thread keeps it mounted.
const canList = computed(() => Boolean(props.processName && props.diagramName));
const historyOpen = ref(false);
const picked = ref(null); // null until the user picks: the resumed thread stays open
const activeThread = computed(() => picked.value ?? conversation.value);
const answering = ref(false);
const panelKey = ref(0);
const {
	threads,
	loading: threadsLoading,
	error: threadsError,
	hasMore,
	reload,
	loadMore,
} = useProsAllyThreads(() => ({ process: props.processName, diagram: props.diagramName }));

function toggleHistory() {
	historyOpen.value = !historyOpen.value;
	if (historyOpen.value) reload();
}

// A new or continued thread moves to the top, so a list on screen is refreshed.
function refreshIfOpen() {
	if (historyOpen.value) reload();
}

function openThread(name) {
	if (answering.value || name === activeThread.value) return;
	picked.value = name;
	panelKey.value += 1;
}

function startNewChat() {
	if (answering.value || !activeThread.value) return;
	picked.value = "";
	panelKey.value += 1;
}

function onConversation(name) {
	picked.value = name;
	refreshIfOpen();
}

function onTurnSent() {
	planAfterSave.value = false;
	confirmedAction.value = "";
	answering.value = true;
}

function onTurnComplete() {
	confirmedAction.value = "";
	answering.value = false;
	refreshIfOpen();
}

// CONFIRM intents: the map expects the approved action back as
// context.confirmed_action on the very next turn. The panel emits `choice`
// synchronously before sending, so staging it here reaches that turn.
const confirmedAction = ref("");

const hostContextLine = computed(() =>
	props.processName
		? `How would you like me to assist in defining the **${props.processName}** process on Processa?`
		: ""
);

const turnContext = computed(() => ({
	process_name: props.processName || "",
	diagram_name: props.diagramName || "",
	confirmed_action: confirmedAction.value || "",
}));

// The live canvas XML must be read per turn — the saved model may be stale
// while the designer edits (same rule the legacy panel followed).
async function withCanvasXml() {
	if (!props.getCanvasXml) return {};
	try {
		return {
			current_xml: ((await props.getCanvasXml()) || "").trim(),
			scope_id: props.getScopeId ? props.getScopeId() : "",
			lint_issues: props.getLintIssues ? await props.getLintIssues() : [],
		};
	} catch {
		return {};
	}
}

const chat = ref(null);

// An applied diagram is planned once the editor has saved it.
const planAfterSave = ref(false);
watch(
	() => props.saveStatus,
	(status) => {
		if (!planAfterSave.value || status !== "Saved") return;
		planAfterSave.value = false;
		chat.value?.send(__("Plan the work for every step"), { confirmed_action: "BUILD_ALL" });
	},
);

function ask(text) {
	return chat.value?.send(text);
}

defineExpose({ ask });

function onChoice({ option, actionIntent }) {
	confirmedAction.value = option.toLowerCase().startsWith("yes") ? actionIntent : "";
}

function onCardAction(event) {
	const { name, action, value, confirm, fail } = event;
	if (name !== "onefm.bpmn_preview") return cards.onCardAction(event);
	if (action !== "apply-diagram") return;
	if (!value.bpmn_xml) {
		fail("The proposed diagram was empty, so nothing was applied.");
		return;
	}
	emit("bpmn-generated", value.bpmn_xml);
	confirm();
	planAfterSave.value = true;
}
</script>

<style scoped>
.pa-wrap { display: flex; height: 100%; min-height: 0; }
.pa-chat { display: flex; flex: 1; flex-direction: column; min-width: 0; min-height: 0; }
.pa-wrap :deep(.acp) { height: 100%; }
.pa-close { border: none; background: none; color: #7c7c7c; cursor: pointer; font-size: 14px; margin-left: 8px; }
:global([data-theme="dark"]) .pa-close { color: #808080; }
</style>
