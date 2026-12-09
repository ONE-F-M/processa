<template>
	<div class="dc-window-footer">
		<span class="dc-count">{{ contentCount }} field{{ contentCount === 1 ? "" : "s" }}</span>
		<span class="dc-save-status" :class="'st-' + saveState">
			<template v-if="!canChange">Read only: you are not allowed to change forms</template>
			<template v-else-if="saveState === 'saving'">Saving…</template>
			<template v-else-if="saveState === 'saved'"
				>✓ Saved{{ appliedName ? " “" + appliedName + "”" : "" }}</template
			>
			<template v-else-if="saveState === 'error'">⚠ {{ saveError }}</template>
			<template v-else-if="saveState === 'placement'">
				{{ placementQuestion }}
				<button class="dc-option-btn" @click="view = 'settings'">Open Settings</button>
			</template>
			<template v-else>Changes save automatically</template>
		</span>
		<span v-if="saveNotes" class="dc-save-status">{{ saveNotes }}</span>
		<Button v-if="unsavedDesign" size="sm" @click="restoreUnsavedDesign">
			Restore my unsaved design
		</Button>
	</div>
</template>

<script setup>
import { Button } from "frappe-ui";
import { useDocu } from "@/composables/Docu/useDocu";

const {
	contentCount,
	appliedName,
	saveState,
	canChange,
	saveError,
	placementQuestion,
	view,
	saveNotes,
	unsavedDesign,
	restoreUnsavedDesign,
} = useDocu();
</script>

<style scoped src="./DocuApplyBar.css"></style>
