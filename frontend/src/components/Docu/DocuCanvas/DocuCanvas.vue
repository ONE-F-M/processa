<template>
	<Teleport to="body">
		<div v-show="open" class="dc-overlay">
			<div class="dc-window">
				<div class="dc-window-header">
					<div class="dc-window-title">
						<span class="dc-badge">Docu</span>
						<span class="dc-subtitle">DocType Builder</span>
						<span v-if="dtName" class="dc-dt-chip" :title="dtName">{{ dtName }}</span>
					</div>
					<button
						v-if="canDeleteSaved"
						class="dc-icon-btn"
						:title="__('Delete DocType')"
						@click="showDelete = true"
					>
						<Icon icon="lucide:trash-2" class="w-4 h-4" />
					</button>
					<button class="dc-icon-btn" title="Close" @click="emit('close')">
						<Icon icon="lucide:x" class="w-4 h-4" />
					</button>
				</div>
				<div class="dc-root">
					<div class="dc-chat-panel">
						<DocuThreadList
							v-if="showThreadList"
							:threads="threads"
							:loading="threadsLoading"
							:error="threadsError"
							@open="openThread"
							@new="startThread"
						/>
						<template v-else>
							<div v-if="threads.length" class="flex items-center gap-2 border-b border-outline-gray-2 p-2">
								<Button @click="showHistory">{{ __("Past chats") }}</Button>
								<Button @click="startThread">{{ __("New chat") }}</Button>
							</div>
							<AgentChatPanel
								:key="chatKey"
								agent-id="docu_agent"
								variant="docked"
								layout="conversation"
								:apply-targets="['apply-schema', 'apply-script']"
								:conversation="conversation"
								:context="docuTurnContext"
								:context-provider="autosave.flushAutosave"
								:host-context-line="hostContextLine"
								:cards="cardRegistry"
								@card-action="onDocuCardAction"
								@conversation="onConversation"
								@turn-complete="reloadAfterTurn"
							/>
						</template>
					</div>
					<div class="dc-builder-panel" :inert="!canChange">
						<div class="dc-view-tabs">
							<button
								class="dc-view-tab"
								:class="{ active: view === 'form' }"
								@click="view = 'form'"
							>
								Form
							</button>
							<button
								class="dc-view-tab"
								:class="{ active: view === 'settings' }"
								@click="view = 'settings'"
							>
								Settings
							</button>
						</div>
						<template v-if="view === 'form'">
							<div class="dc-builder-topbar">
								<div class="dc-form-name">
									<input
										v-model="dtName"
										class="dc-name-input"
										placeholder="DocType name (e.g. Vehicle Inspection)"
										@focus="selectForm()"
									/>
								</div>
								<DocuRename />
							</div>
							<DocuFormCanvas />
						</template>
						<DocuSettingsView v-else />
					</div>
					<DocuPropertiesPanel />
				</div>
				<DocuChangesPreview />
				<DocuApplyBar />
				<DocuDeleteDialog
					v-model="showDelete"
					:doctype="savedName"
					@deleted="onDeleted"
				/>
			</div>
		</div>
	</Teleport>
</template>

<script setup>
import {
	computed,
	getCurrentScope,
	nextTick,
	onBeforeUnmount,
	onMounted,
	provide,
	ref,
	watch,
} from "vue";
import { Icon } from "@iconify/vue";
import { Button } from "frappe-ui";
import AgentChatPanel from "@/components/Chat/AgentChatPanel/AgentChatPanel.vue";
import DocuApplyBar from "@/components/Docu/DocuApplyBar/DocuApplyBar.vue";
import DocuChangesPreview from "@/components/Docu/DocuChangesPreview/DocuChangesPreview.vue";
import DocuDeleteDialog from "@/components/Docu/DocuDeleteDialog/DocuDeleteDialog.vue";
import DocuFormCanvas from "@/components/Docu/DocuFormCanvas/DocuFormCanvas.vue";
import DocuPropertiesPanel from "@/components/Docu/DocuPropertiesPanel/DocuPropertiesPanel.vue";
import DocuRename from "@/components/Docu/DocuRename/DocuRename.vue";
import DocuSettingsView from "@/components/Docu/DocuSettingsView/DocuSettingsView.vue";
import DocuThreadList from "@/components/Docu/DocuThreadList/DocuThreadList.vue";
import { DOCU_KEY } from "@/composables/Docu/useDocu";
import { useDocuAutosave } from "@/composables/Docu/useDocuAutosave";
import { useDocuChat } from "@/composables/Docu/useDocuChat";
import { useDocuHistory } from "@/composables/Docu/useDocuHistory";
import { useDocuIr } from "@/composables/Docu/useDocuIr";
import { useDocuRename } from "@/composables/Docu/useDocuRename";
import { useDocuSettings } from "@/composables/Docu/useDocuSettings";
import { useDocuThreads } from "@/composables/Docu/useDocuThreads";
import { useDocuTree } from "@/composables/Docu/useDocuTree";
import { cardRegistry } from "@/utils/cardRegistry";
import { serverMessage } from "@/utils/serverMessage.js";

const __ = window.__ && typeof window.__ === "function" ? window.__ : (s) => s;

const props = defineProps({
	element: { type: Object, default: null },
	doctype: { type: String, default: "" },
	attr: { type: String, default: "" },
	processContext: { type: Object, default: null },
	open: { type: Boolean, default: true },
});
const emit = defineEmits(["close", "applied", "deleted"]);
const scope = getCurrentScope();

const settings = useDocuSettings({ doctype: props.doctype, onChange });
const tree = useDocuTree();
const ir = useDocuIr({ tree, settings });
const history = useDocuHistory({ currentIr: ir.currentIr, loadIr: ir.loadIr });
const autosave = useDocuAutosave({
	dtName: settings.dtName,
	contentCount: tree.contentCount,
	currentIr: ir.currentIr,
	appliedName: ir.appliedName,
	baseModified: ir.baseModified,
	loadIr: ir.loadIr,
	isRestoring: history.isRestoring,
	emit,
});
const chat = useDocuChat({
	props,
	dtName: settings.dtName,
	dtApp: settings.dtApp,
	dtModule: settings.dtModule,
	loadIr: ir.loadIr,
	baseModified: ir.baseModified,
	autosave,
});

const rename = useDocuRename({
	dtName: settings.dtName,
	appliedName: ir.appliedName,
	baseModified: ir.baseModified,
	flushAutosave: autosave.flushAutosave,
	emit,
});

provide(DOCU_KEY, { ...settings, ...tree, ...ir, ...autosave, ...chat, ...rename });

const { dtName, dtApp, dtModule, dtAutoname, isChild, dtSettings, loadRoles, loadModules } =
	settings;
const { view, tabs, selectForm, buildTree } = tree;
const { canChange } = autosave;
const { docuTurnContext, hostContextLine, onDocuCardAction } = chat;
const {
	threads,
	loading: threadsLoading,
	error: threadsError,
	showList: showThreadList,
	conversation,
	chatKey,
	initThreads,
	showHistory,
	openThread,
	startThread,
	onConversation,
} = useDocuThreads({ props });

// Only a DocType that already exists on the site can be deleted; the server decides whether it may be.
const showDelete = ref(false);
const savedName = computed(() => ir.appliedName.value || props.doctype || "");
const canDeleteSaved = computed(() => canChange.value && Boolean(savedName.value));

function onDeleted(res) {
	// Stop saving first: a pending autosave would create the DocType again.
	autosave.stopTimers();
	try {
		localStorage.removeItem(`docu-unsaved:${savedName.value}`);
	} catch {
		/* storage blocked - nothing to clear */
	}
	emit("deleted", res);
	emit("close");
}

// Show a failed reload in the save bar.
async function reloadAfterTurn() {
	try {
		// The reloaded form is the saved one; saving it again could collide with the next request's edit.
		if (await ir.reloadIfChangedElsewhere(dtName.value)) {
			await nextTick();
			autosave.stopTimers();
		}
	} catch (e) {
		autosave.saveError.value = serverMessage(e);
		autosave.saveState.value = "error";
	}
}

function onChange() {
	history.scheduleSnapshot();
	autosave.scheduleAutosave();
}

function stopPolling() {
	history.stopTimers();
	autosave.stopTimers();
	window.removeEventListener("keydown", history.onGlobalKeydown, true);
}

// Undo/redo shortcuts belong to the diagram while the canvas is hidden.
watch(
	() => props.open,
	(open) => {
		if (open) window.addEventListener("keydown", history.onGlobalKeydown, true);
		else window.removeEventListener("keydown", history.onGlobalKeydown, true);
	},
);

onBeforeUnmount(() => {
	stopPolling();
	document.body.classList.remove("docu-open");
});

onMounted(async () => {
	document.body.classList.add("docu-open");
	buildTree([]); // start with an empty tab/section/column so the canvas is usable
	selectForm();
	loadModules(); // populate the app and module pickers (fire-and-forget)
	loadRoles(); // populate the permission-rule role picker
	await autosave.loadCanChange();
	if (props.doctype) {
		initThreads(); // past chats for this DocType; none leaves the empty chat open
		// A doctype is already selected on the shape: load its form builder view.
		await ir.loadSchema(props.doctype);
		chat.loadChildChanges(ir.currentIr()); // the columns of each child table on the saved form
		const stored = autosave.readUnsaved();
		if (stored && stored !== JSON.stringify(ir.currentIr()))
			autosave.unsavedDesign.value = stored;
	}

	// Undo/redo: seed the baseline snapshot, then record on every edit.
	nextTick(() => {
		history.recordSnapshot();
		// Registered after an await, so it joins the component's scope to stop on unmount.
		scope.run(() =>
			watch(
				[tabs, dtName, dtApp, dtModule, dtAutoname, isChild, dtSettings],
				() => {
					history.scheduleSnapshot();
					autosave.scheduleAutosave();
				},
				{ deep: true },
			),
		);
	});
	window.addEventListener("keydown", history.onGlobalKeydown, true);
});
</script>

<style scoped src="./DocuCanvas.css"></style>

<style>
body.docu-open #headlessui-portal-root {
	position: relative;
	z-index: 2100;
}
body.docu-open .dialog-overlay {
	z-index: 2100 !important;
}
</style>
