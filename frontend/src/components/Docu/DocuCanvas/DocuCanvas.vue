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
					<button
						class="dc-icon-btn"
						:title="nested ? __('Back') : __('Close')"
						@click="close"
					>
						<Icon :icon="nested ? 'lucide:arrow-left' : 'lucide:x'" class="w-4 h-4" />
					</button>
				</div>
				<div class="dc-root">
					<div class="dc-chat-panel">
						<DocuThreadChat
							:context="docuTurnContext"
							:context-provider="autosave.flushAutosave"
							:host-context-line="hostContextLine"
							:cards="cardRegistry"
							@card-action="onDocuCardAction"
							@turn-complete="reloadAfterTurn"
						/>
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
				<DocuDeleteDialog v-model="showDelete" :doctype="savedName" @deleted="onDeleted" />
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
import DocuApplyBar from "@/components/Docu/DocuApplyBar/DocuApplyBar.vue";
import DocuChangesPreview from "@/components/Docu/DocuChangesPreview/DocuChangesPreview.vue";
import DocuDeleteDialog from "@/components/Docu/DocuDeleteDialog/DocuDeleteDialog.vue";
import DocuFormCanvas from "@/components/Docu/DocuFormCanvas/DocuFormCanvas.vue";
import DocuPropertiesPanel from "@/components/Docu/DocuPropertiesPanel/DocuPropertiesPanel.vue";
import DocuRename from "@/components/Docu/DocuRename/DocuRename.vue";
import DocuSettingsView from "@/components/Docu/DocuSettingsView/DocuSettingsView.vue";
import DocuThreadChat from "@/components/Docu/DocuThreadChat/DocuThreadChat.vue";
import { DOCU_KEY } from "@/composables/Docu/useDocu";
import { useDocuAutosave } from "@/composables/Docu/useDocuAutosave";
import { useDocuChat } from "@/composables/Docu/useDocuChat";
import { useDocuHistory } from "@/composables/Docu/useDocuHistory";
import { useDocuIr } from "@/composables/Docu/useDocuIr";
import { useDocuRename } from "@/composables/Docu/useDocuRename";
import { useDocuSettings } from "@/composables/Docu/useDocuSettings";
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
	nested: { type: Boolean, default: false },
});
const emit = defineEmits(["close", "applied", "deleted", "open-doctype"]);
let openedChild = false;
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

provide(DOCU_KEY, { ...settings, ...tree, ...ir, ...autosave, ...chat, ...rename, openDoctype });

const { dtName, dtApp, dtModule, dtAutoname, isChild, dtSettings, loadRoles, loadModules } =
	settings;
const { view, tabs, selectForm, buildTree } = tree;
const { canChange } = autosave;
const { docuTurnContext, hostContextLine, onDocuCardAction } = chat;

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

// Save first, so a child table added just now exists before it is opened.
async function openDoctype(name) {
	await autosave.flushAutosave();
	openedChild = true;
	emit("open-doctype", name);
}

// A nested view unmounts on close, so its pending save runs first.
async function close() {
	if (props.nested) await autosave.flushAutosave();
	emit("close");
}

// Re-read the form, so a later save cannot send the child's old columns back.
async function reloadAfterChild() {
	openedChild = false;
	if (autosave.saveState.value !== "error") {
		await ir.loadSchema(dtName.value);
		await nextTick();
		autosave.stopTimers();
	}
	await chat.loadChildChanges(ir.currentIr());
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
		if (open && openedChild) reloadAfterChild();
		if (open) window.addEventListener("keydown", history.onGlobalKeydown, true);
		else window.removeEventListener("keydown", history.onGlobalKeydown, true);
	},
);

onBeforeUnmount(() => {
	stopPolling();
	if (!props.nested) document.body.classList.remove("docu-open");
});

onMounted(async () => {
	document.body.classList.add("docu-open");
	buildTree([]); // start with an empty tab/section/column so the canvas is usable
	selectForm();
	loadModules(); // populate the app and module pickers (fire-and-forget)
	loadRoles(); // populate the permission-rule role picker
	await autosave.loadCanChange();
	if (props.doctype) {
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
