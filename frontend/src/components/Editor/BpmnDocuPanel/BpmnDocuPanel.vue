<script setup>
import { inject } from "vue";
import DocuCanvas from "@/components/Docu/DocuCanvas/DocuCanvas.vue";
import { EDITOR_KEY } from "@/composables/Editor/useEditorState";

const ed = inject(EDITOR_KEY);
const { docuPanel, docuProcessContext, onDocuApplied } = ed;

// The DocType is gone: unmount the canvas so nothing can save it back.
function onDocuDeleted() {
	docuPanel.value = { ...docuPanel.value, show: false, element: null };
}
</script>

<template>
	<!-- Docu - AI DocType builder -->
	<DocuCanvas
		v-if="docuPanel.element"
		:key="`${docuPanel.element.id}:${docuPanel.attr}`"
		:open="docuPanel.show"
		:element="docuPanel.element"
		:doctype="docuPanel.doctype"
		:attr="docuPanel.attr"
		:process-context="docuProcessContext"
		@applied="onDocuApplied"
		@deleted="onDocuDeleted"
		@close="docuPanel.show = false"
	/>
</template>
