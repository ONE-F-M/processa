<template>
	<CardShell :title="title" :done="done || !!doneAction" :done-text="reviewDoneText(doneAction) || (done ? 'Done' : '')">
		<p v-if="value.summary" class="pfd-summary">{{ value.summary }}</p>
		<ul class="pfd-list">
			<li v-for="change in value.changes" :key="`${change.fieldname}-${change.property}`">
				<code>{{ change.fieldname }}</code> {{ change.property }}: {{ change.value }}
			</li>
		</ul>
		<p v-if="error" class="pfd-error">{{ error }}</p>
		<ProsAllyCardPrompt
			v-if="correcting && !done"
			placeholder="What should change?"
			@submit="correct"
			@cancel="correcting = false"
		/>
		<template #actions>
			<ActionButton label="Apply" kind="solid" :disabled="busy || applying || done" @press="apply" />
			<ActionButton label="Correct" kind="subtle" :disabled="busy || done" @press="correcting = true" />
			<ActionButton label="Reject" kind="ghost" :disabled="busy || done" @press="$emit('action', 'reject')" />
		</template>
	</CardShell>
</template>

<script setup>
// Changes to existing fields of one form that a delegated step proposed; Apply checks write on the DocType.
import { computed, inject, ref } from "vue";
import ActionButton from "@/components/Chat/Primitives/ActionButton/ActionButton.vue";
import CardShell from "@/components/Chat/Primitives/CardShell/CardShell.vue";
import ProsAllyCardPrompt from "@/components/ProsAlly/ProsAllyCardPrompt/ProsAllyCardPrompt.vue";
import { CARD_HOST } from "@/composables/ProsAlly/useProsAllyCards";
import { reviewDoneText } from "@/utils/reviewCards";
import { serverMessage } from "@/utils/serverMessage.js";

const props = defineProps({
	value: { type: Object, required: true },
	busy: { type: Boolean, default: false },
	done: { type: Boolean, default: false },
	doneAction: { type: String, default: "" },
});
const emit = defineEmits(["action"]);

const host = inject(CARD_HOST);
const applying = ref(false);
const error = ref("");
const correcting = ref(false);

const title = computed(() => `Field changes - ${props.value.doctype}`);

async function apply() {
	applying.value = true;
	error.value = "";
	try {
		await host.applyFields(props.value);
		emit("action", "apply-field-changes");
	} catch (e) {
		error.value = serverMessage(e);
	} finally {
		applying.value = false;
	}
}

function correct(text) {
	correcting.value = false;
	emit("action", "correct", { text, label: title.value });
}
</script>

<style scoped>
.pfd-summary { margin: 0 0 8px; font-size: 13px; overflow-wrap: anywhere; }
.pfd-list { margin: 0; padding-left: 18px; font-size: 13px; overflow-wrap: anywhere; }
.pfd-error { margin: 8px 0 0; font-size: 13px; color: #b91c1c; overflow-wrap: anywhere; }
</style>
