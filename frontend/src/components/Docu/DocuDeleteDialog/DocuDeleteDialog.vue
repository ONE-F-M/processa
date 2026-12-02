<template>
	<!-- Rendered inside the canvas, not as a frappe-ui Dialog: the canvas sits at z-index 2000, above any Dialog. -->
	<div
		v-if="modelValue"
		class="dc-delete-overlay fixed inset-0 flex items-center justify-center bg-black/40 p-4"
		@click.self="close"
		@keydown.esc="close"
	>
		<div
			role="dialog"
			aria-modal="true"
			class="w-full max-w-lg space-y-4 rounded-lg bg-white p-5 shadow-xl"
		>
			<h3 class="text-lg font-semibold text-gray-900">{{ __("Delete DocType") }}</h3>
			<div class="space-y-3 text-sm text-gray-700">
				<p v-if="loading">{{ __("Checking what deleting {0} would affect…").replace("{0}", doctype) }}</p>
				<ErrorMessage v-else-if="loadError" :message="loadError" />
				<template v-else-if="preview">
					<p v-if="preview.refusal" class="text-red-600">{{ preview.refusal }}</p>
					<template v-else>
						<p>
							{{
								__("{0} has {1} record(s).")
									.replace("{0}", preview.doctype)
									.replace("{1}", preview.record_count)
							}}
						</p>
						<div v-if="preview.child_doctypes.length">
							<p class="font-medium">{{ __("Its child DocTypes are deleted with it:") }}</p>
							<ul class="list-disc pl-5">
								<li v-for="c in preview.child_doctypes" :key="c.name">
									{{ c.name }} — {{ __("{0} record(s)").replace("{0}", c.record_count) }}
								</li>
							</ul>
						</div>
						<div v-if="references.length">
							<p class="font-medium text-red-600">
								{{ __("Cannot be deleted while it is still in use by:") }}
							</p>
							<ul class="list-disc pl-5">
								<li v-for="(line, i) in references" :key="i">{{ line }}</li>
							</ul>
						</div>
						<div v-else class="rounded border border-red-200 bg-red-50 p-2 text-red-700">
							{{
								__(
									"Deleting {0} permanently removes {1} record(s) and cannot be undone.",
								)
									.replace("{0}", preview.doctype)
									.replace("{1}", preview.total_records)
							}}
						</div>
					</template>
					<FormControl
						v-if="deletable"
						type="checkbox"
						:label="__('Confirm data loss')"
						:model-value="confirmed"
						@update:model-value="(v) => (confirmed = Boolean(v))"
					/>
				</template>
				<ErrorMessage v-if="deleteError" :message="deleteError" />
			</div>
			<div class="flex justify-end gap-2">
				<Button variant="subtle" @click="close">{{ __("Cancel") }}</Button>
				<Button
					variant="solid"
					theme="red"
					:disabled="!canDelete"
					:loading="deleting"
					:title="deletable || loading ? '' : __('This DocType cannot be deleted')"
					@click="onDelete"
				>
					{{ __("Delete") }}
				</Button>
			</div>
		</div>
	</div>
</template>

<script setup>
import { computed, watch } from "vue";
import { Button, ErrorMessage, FormControl } from "frappe-ui";
import { referenceLines, useDocuDelete } from "@/composables/Docu/useDocuDelete";

const __ = window.__ && typeof window.__ === "function" ? window.__ : (s) => s;

const props = defineProps({
	modelValue: { type: Boolean, default: false },
	doctype: { type: String, default: "" },
});
const emit = defineEmits(["update:modelValue", "deleted"]);

const {
	preview,
	loading,
	loadError,
	deleting,
	deleteError,
	confirmed,
	deletable,
	canDelete,
	loadPreview,
	confirmDelete,
	reset,
} = useDocuDelete({ onDeleted: (res) => emit("deleted", res) });

const references = computed(() => referenceLines(preview.value, __));

// Every opening asks the server afresh: the references can change between openings.
watch(
	() => props.modelValue,
	(open) => {
		if (open && props.doctype) loadPreview(props.doctype);
		else reset();
	},
	{ immediate: true },
);

function close() {
	emit("update:modelValue", false);
}

async function onDelete() {
	if (await confirmDelete(props.doctype)) close();
}
</script>

<style scoped src="./DocuDeleteDialog.css"></style>
