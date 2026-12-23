<template>
	<DocTypeSchemaCard
		review
		:value="value"
		:busy="busy || applying"
		:done="done"
		:done-action="doneAction"
		:surface-type="surfaceType"
		:artifact-type="artifactType"
		:can-apply="canApply"
		:apply-disabled="isNew && !(app && module)"
		@action="onAction"
		@correct="mode = 'correct'"
	>
		<template #extra>
			<p v-if="isNew && !done" class="pfc-place">
				<template v-if="app && module && !changing">
					App and module: {{ app }} / {{ module }}
					<button class="pfc-link" @click="changing = true">Change</button>
				</template>
				<template v-else>
					<select v-model="app" class="pfc-pick" aria-label="App">
						<option value="">App</option>
						<option v-for="name in apps" :key="name" :value="name">{{ name }}</option>
					</select>
					<select v-model="module" class="pfc-pick" aria-label="Module">
						<option value="">Module</option>
						<option v-for="name in modules" :key="name" :value="name">{{ name }}</option>
					</select>
					<button v-if="app && module" class="pfc-link" @click="changing = false">Done</button>
				</template>
			</p>
			<p v-if="notice" class="pfc-notice">{{ notice }}</p>
			<p v-if="error" class="pfc-error">{{ error }}</p>
			<ProsAllyCardPrompt
				v-if="mode === 'correct' && !done"
				placeholder="What should change?"
				@submit="correct"
				@cancel="mode = ''"
			/>
		</template>
	</DocTypeSchemaCard>
</template>

<script setup>
// A form a delegated step proposed: it names the app and module of a new form and applies through apply_doctype.
import { computed, inject, onMounted, ref, watch } from "vue";
import DocTypeSchemaCard from "@/components/Chat/Cards/DocTypeSchemaCard/DocTypeSchemaCard.vue";
import ProsAllyCardPrompt from "@/components/ProsAlly/ProsAllyCardPrompt/ProsAllyCardPrompt.vue";
import { CARD_HOST, formOutcome } from "@/composables/ProsAlly/useProsAllyCards";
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
const app = ref("");
const module = ref("");
const apps = ref([]);
const modules = ref([]);
const changing = ref(false);
const applying = ref(false);
const notice = ref("");
const error = ref("");
const mode = ref("");

const isNew = computed(() => !props.value.exists);
const formName = computed(() => props.value.doctype_ir?.doctype_name || props.value.doctype_ir?.name || "");

onMounted(async () => {
	if (!isNew.value || props.done) return;
	const ir = props.value.doctype_ir || {};
	const place = ir.app && ir.module ? ir : await host.defaultPlacement();
	app.value = place.app || "";
	module.value = place.module || "";
	apps.value = (await host.apps()) || [];
});

watch(app, async (name) => {
	const rows = name ? await host.modules(name) : [];
	modules.value = (rows || []).map((row) => row.name);
	if (!modules.value.includes(module.value)) module.value = "";
});

async function onAction(action, payload) {
	if (action !== "apply-schema") return emit("action", action, payload);
	applying.value = true;
	notice.value = error.value = "";
	try {
		const result = await host.applyForm(props.value.doctype_ir, { app: app.value, module: module.value });
		reportOutcome(result, payload);
	} catch (e) {
		error.value = serverMessage(e);
	} finally {
		applying.value = false;
	}
}

function reportOutcome(result, payload) {
	const outcome = formOutcome(result);
	if (outcome.action) {
		emit("action", outcome.action, outcome.action === "apply-schema" ? payload : result);
		return;
	}
	notice.value = outcome.notice;
	if (outcome.placement) changing.value = true;
}

function correct(text) {
	mode.value = "";
	emit("action", "correct", { text, label: `Proposed fields - ${formName.value}` });
}
</script>

<style scoped>
.pfc-place { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 8px 0 0; font-size: 13px; }
.pfc-pick { height: 28px; padding: 0 6px; font-size: 13px; border: 1px solid #e2e2e2; border-radius: 8px;
	background: #fff; color: #383838; max-width: 100%; }
.pfc-link { padding: 0; border: none; background: none; color: #1d4ed8; font-size: 13px; cursor: pointer; }
.pfc-notice { margin: 8px 0 0; font-size: 13px; color: #9a4b00; overflow-wrap: anywhere; }
.pfc-error { margin: 8px 0 0; font-size: 13px; color: #b91c1c; overflow-wrap: anywhere; }
:global([data-theme="dark"]) .pfc-pick { background: #1c1c1c; border-color: #343434; color: #d4d4d4; }
</style>
