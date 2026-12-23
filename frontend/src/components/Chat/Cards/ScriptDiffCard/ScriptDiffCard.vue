<template>
	<CardShell :title="title" :done="done || !!doneAction" :done-text="doneText">
		<template #head-extra><slot name="head-extra" /></template>
		<DiffView v-if="value.diff" :diff="value.diff" />
		<CodeBlock v-else :code="value.modified_script" />
		<slot name="extra" />
		<template #actions>
			<template v-if="review">
				<ActionButton v-if="canApply" label="Apply" kind="solid" :disabled="busy || done"
					@press="$emit('action', 'apply-script', value)" />
				<ActionButton label="Correct" kind="subtle" :disabled="busy || done" @press="$emit('correct')" />
				<ActionButton label="Reject" kind="ghost" :disabled="busy || done" @press="$emit('action', 'reject')" />
			</template>
			<template v-else>
				<ActionButton v-if="canApply" label="Apply to editor" kind="solid" :disabled="busy || done"
					@press="$emit('action', 'apply-script', value)" />
				<ActionButton label="Discard" kind="ghost" :disabled="busy || done" @press="$emit('action', 'dismiss')" />
			</template>
		</template>
		<template #expanded>
			<DiffView v-if="value.diff" :diff="value.diff" />
			<CodeBlock v-else :code="value.modified_script" />
		</template>
	</CardShell>
</template>
<script setup>
// ScriptDiffCard = CardShell[DiffView|CodeBlock, Actions].
// Renders onefm.script_diff. Apply reaches the editor through the host.
import { computed } from "vue";
import { reviewDoneText } from "@/utils/reviewCards";
import ActionButton from "../../Primitives/ActionButton/ActionButton.vue";
import CardShell from "../../Primitives/CardShell/CardShell.vue";
import CodeBlock from "../../Primitives/CodeBlock/CodeBlock.vue";
import DiffView from "../../Primitives/DiffView/DiffView.vue";

const props = defineProps({
	value: { type: Object, required: true },
	busy: { type: Boolean, default: false },
	done: { type: Boolean, default: false },
	doneAction: { type: String, default: "" },
	surfaceType: { type: String, default: "" },
	artifactType: { type: String, default: "" },
	// Apply-capability handshake: false = this host has no script editor,
	// so the card is a preview (Discard stays; Apply would be a dead end).
	canApply: { type: Boolean, default: true },
	// A proposal the person reviews: Apply, Correct or Reject.
	review: { type: Boolean, default: false },
});
const doneText = computed(() => {
	if (props.review) return reviewDoneText(props.doneAction) || (props.done ? "Done" : "");
	return ({ "apply-script": "Applied — editor updated", dismiss: "Discarded — the script is unchanged" })[props.doneAction] || (props.done ? "Done" : "");
});
defineEmits(["action", "correct"]);
const title = computed(() => {
	const target = props.value.apply_target || props.value.suggested_name;
	return `Script change${target ? ` — ${target}` : ""}`;
});
</script>
