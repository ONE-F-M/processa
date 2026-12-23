<template>
	<ScriptDiffCard
		review
		:value="value"
		:busy="busy || applying"
		:done="done"
		:done-action="doneAction"
		:surface-type="surfaceType"
		:artifact-type="artifactType"
		:can-apply="canApply"
		@action="onAction"
		@correct="mode = 'correct'"
	>
		<template #head-extra>
			<span
				v-if="badge"
				class="psc-badge"
				:class="`psc-badge--${badge.tone}`"
			>
				{{ badge.text }}
			</span>
		</template>
		<template #extra>
			<p v-if="error" class="psc-error">{{ error }}</p>
			<p v-if="requested" class="psc-note">Approval requested</p>
			<button
				v-else-if="flagged.length && doneAction === 'apply-script'"
				class="psc-link"
				@click="mode = 'approve'"
			>
				Request approval
			</button>
			<ProsAllyCardPrompt
				v-if="mode === 'correct' && !done"
				placeholder="What should change?"
				@submit="correct"
				@cancel="mode = ''"
			/>
			<ProsAllyCardPrompt
				v-if="mode === 'approve'"
				placeholder="Why does this script need these items?"
				:busy="security.requesting.value"
				@submit="approve"
				@cancel="mode = ''"
			/>
		</template>
	</ScriptDiffCard>
</template>

<script setup>
// A script a delegated step proposed, with Apply, Correct and Reject and the security check of the saved script.
import { computed, inject, ref, watch } from "vue";
import ScriptDiffCard from "@/components/Chat/Cards/ScriptDiffCard/ScriptDiffCard.vue";
import ProsAllyCardPrompt from "@/components/ProsAlly/ProsAllyCardPrompt/ProsAllyCardPrompt.vue";
import { useLogixScriptSecurity } from "@/composables/Logix/useLogixScriptSecurity";
import { CARD_HOST, scriptNameFor } from "@/composables/ProsAlly/useProsAllyCards";
import { serverMessage } from "@/utils/serverMessage.js";

const props = defineProps({
	value: { type: Object, required: true },
	busy: { type: Boolean, default: false },
	done: { type: Boolean, default: false },
	doneAction: { type: String, default: "" },
	surfaceType: { type: String, default: "" },
	artifactType: { type: String, default: "" },
	canApply: { type: Boolean, default: true },
});
const emit = defineEmits(["action"]);

const host = inject(CARD_HOST);
const security = useLogixScriptSecurity();
const applying = ref(false);
const error = ref("");
const mode = ref("");
const requested = ref(false);

const context = computed(() => ({
	process: host.process(),
	element_id: props.value.step_id,
	element_name: props.value.step_id,
}));
const flagged = computed(() => (security.lint.value?.findings || []).filter((f) => !f.approved));
const badge = computed(() => {
	if (!security.lint.value) return null;
	return flagged.value.length
		? { tone: "warn", text: `Needs approval: ${flagged.value[0].name}` }
		: { tone: "ok", text: "No flagged items" };
});

function checkSaved() {
	security.runLint({
		code: props.value.modified_script,
		scriptName: scriptNameFor(props.value),
		processContext: context.value,
	});
}

watch(() => props.doneAction, (action) => action === "apply-script" && checkSaved(), { immediate: true });

async function onAction(action, payload) {
	if (action !== "apply-script") return emit("action", action, payload);
	applying.value = true;
	error.value = "";
	try {
		await host.applyScript(props.value);
		emit("action", action, payload);
	} catch (e) {
		error.value = serverMessage(e);
	} finally {
		applying.value = false;
	}
}

function correct(text) {
	mode.value = "";
	emit("action", "correct", { text, label: `Script change - ${scriptNameFor(props.value)}` });
}

async function approve(reason) {
	const raised = await security.requestApproval({
		scriptName: scriptNameFor(props.value),
		processContext: context.value,
		reason,
	});
	if (!raised) {
		error.value = security.requestError.value;
		return;
	}
	mode.value = "";
	requested.value = true;
	checkSaved();
}
</script>

<style scoped>
.psc-badge { margin-left: auto; padding: 1px 8px; border-radius: 10px; font-size: 12px; }
.psc-badge--warn { background: #fff1e0; color: #9a4b00; }
.psc-badge--ok { background: #e3f6e8; color: #1d6b34; }
.psc-error { margin: 8px 0 0; color: #b91c1c; font-size: 13px; overflow-wrap: anywhere; }
.psc-note { margin: 8px 0 0; font-size: 13px; color: #6b6b6b; }
.psc-link { margin-top: 8px; padding: 0; border: none; background: none; color: #1d4ed8; font-size: 13px; cursor: pointer; }
:global([data-theme="dark"]) .psc-badge--warn { background: #3a2a14; color: #f5b26b; }
:global([data-theme="dark"]) .psc-badge--ok { background: #16301e; color: #7fd69a; }
</style>
