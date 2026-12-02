<template>
	<div class="space-y-2">
		<div class="text-xs font-medium text-ink-gray-5">Link Filters</div>
		<div v-for="(row, i) in rows" :key="i" class="flex items-center gap-1">
			<FormControl
				:model-value="row[1]"
				type="select"
				:options="fieldOptions"
				class="w-28"
				@update:model-value="edit(i, 1, $event)"
			/>
			<FormControl
				:model-value="row[2]"
				type="select"
				:options="LINK_FILTER_OPERATORS"
				class="w-20"
				@update:model-value="edit(i, 2, $event)"
			/>
			<FormControl
				:model-value="shown(row[3])"
				type="text"
				class="flex-1"
				@update:model-value="edit(i, 3, $event)"
			/>
			<Button variant="ghost" icon-left="trash-2" @click="remove(i)" />
		</div>
		<p v-if="loadError" class="text-xs text-ink-red-3">{{ loadError }}</p>
		<Button variant="subtle" :disabled="!target" @click="add">Add filter</Button>
		<p class="link-filters-hint text-xs text-ink-gray-5">
			Only {{ target || "linked" }} records that match every filter are offered. Separate
			several values with commas.
		</p>
	</div>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { Button, FormControl, frappeRequest } from "frappe-ui";
import { serverMessage } from "@/utils/serverMessage.js";
import { DOCU_API } from "@/utils/docuApi";
import { STRUCTURAL } from "@/utils/docuFieldDefs";
import {
	LINK_FILTER_OPERATORS,
	parseLinkFilters,
	stringifyLinkFilters,
} from "@/utils/docuLinkFilters";

const props = defineProps({
	modelValue: { type: String, default: "" },
	target: { type: String, default: "" },
});
const emit = defineEmits(["update:modelValue"]);

const LIST_OPERATORS = ["in", "not in", "between"];
const targetFields = ref([]);
const loadError = ref("");
const rows = computed(() => parseLinkFilters(props.modelValue));
// A filter already saved on a field the target no longer lists stays visible, so it can be changed or removed.
const fieldOptions = computed(() => [
	...new Set([...targetFields.value, ...rows.value.map((row) => row[1]).filter(Boolean)]),
]);

watch(() => props.target, loadTargetFields, { immediate: true });

async function loadTargetFields(target) {
	targetFields.value = [];
	loadError.value = "";
	if (!target) return;
	try {
		const res = await frappeRequest({
			url: `${DOCU_API}get_doctype_schema`,
			params: { doctype: target },
		});
		targetFields.value = (res?.doctype_ir?.fields || [])
			.filter((f) => f.fieldname && !STRUCTURAL.has(f.fieldtype))
			.map((f) => f.fieldname);
	} catch (e) {
		loadError.value = serverMessage(e);
	}
}

function shown(value) {
	return Array.isArray(value) ? value.join(", ") : (value ?? "");
}

function typed(operator, text) {
	return LIST_OPERATORS.includes(operator) ? text.split(",").map((part) => part.trim()) : text;
}

function save(next) {
	emit("update:modelValue", stringifyLinkFilters(next));
}

function add() {
	save([...rows.value, [props.target, targetFields.value[0] || "", "=", ""]]);
}

function remove(i) {
	save(rows.value.filter((_, at) => at !== i));
}

function edit(i, at, value) {
	const next = rows.value.map((row) => [...row]);
	next[i][at] = value;
	next[i][3] = typed(next[i][2], shown(next[i][3]));
	save(next);
}
</script>

<style scoped src="./DocuLinkFilters.css"></style>
