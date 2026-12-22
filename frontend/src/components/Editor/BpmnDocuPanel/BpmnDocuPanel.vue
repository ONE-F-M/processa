<script setup>
import { inject, ref, watch } from "vue";
import DocuCanvas from "@/components/Docu/DocuCanvas/DocuCanvas.vue";
import { EDITOR_KEY } from "@/composables/Editor/useEditorState";

const ed = inject(EDITOR_KEY);
const { docuPanel, docuProcessContext, onDocuApplied } = ed;

// A child DocType opened from the form, shown over it until Back.
const childDoctype = ref("");
watch(
	() => [docuPanel.value.element?.id, docuPanel.value.attr, docuPanel.value.show],
	() => (childDoctype.value = ""),
);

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
		:open="docuPanel.show && !childDoctype"
		:element="docuPanel.element"
		:doctype="docuPanel.doctype"
		:attr="docuPanel.attr"
		:process-context="docuProcessContext"
		@applied="onDocuApplied"
		@deleted="onDocuDeleted"
		@close="docuPanel.show = false"
		@open-doctype="childDoctype = $event"
	/>
	<DocuCanvas
		v-if="docuPanel.element && childDoctype"
		:key="childDoctype"
		nested
		:doctype="childDoctype"
		:process-context="docuProcessContext"
		@open-doctype="childDoctype = $event"
		@deleted="childDoctype = ''"
		@close="childDoctype = ''"
	/>
</template>
