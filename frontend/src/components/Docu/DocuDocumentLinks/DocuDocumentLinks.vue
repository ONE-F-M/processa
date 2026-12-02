<template>
	<DocuSettingsSection title="Connections">
		<div class="dc-conn-scroll">
			<table class="dc-conn-table">
				<thead>
					<tr>
						<th class="dc-conn-no">No.</th>
						<th v-for="col in COLUMNS" :key="col.key">{{ col.label }}</th>
						<th class="dc-conn-x"><span class="sr-only">Remove</span></th>
					</tr>
				</thead>
				<tbody>
					<tr v-for="(row, i) in links" :key="i">
						<td class="dc-conn-no">{{ i + 1 }}</td>
						<td v-for="col in COLUMNS" :key="col.key">
							<input
								v-model="row[col.key]"
								class="dc-prop-input"
								:placeholder="col.placeholder"
								:aria-label="`${col.label} for connection ${i + 1}`"
								@change="scheduleAutosave()"
							/>
						</td>
						<td class="dc-conn-x">
							<button
								class="dc-conn-remove"
								:title="`Remove connection ${i + 1}`"
								@click="removeLink(i)"
							>
								✕
							</button>
						</td>
					</tr>
					<tr v-if="!links.length">
						<td :colspan="COLUMNS.length + 2" class="dc-conn-empty">
							No connections yet. Add one to list related documents on this form.
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<p class="dc-hint">
			Parent DocType and Table Field are only for a link that goes through a child table.
		</p>
		<button class="dc-conn-add" @click="addLink()">Add Row</button>
	</DocuSettingsSection>
</template>

<script setup>
import DocuSettingsSection from "@/components/Docu/DocuSettingsSection/DocuSettingsSection.vue";
import { useDocu } from "@/composables/Docu/useDocu";

const COLUMNS = [
	{ key: "link_doctype", label: "Linked DocType", placeholder: "e.g. Contract" },
	{ key: "link_fieldname", label: "Link Field", placeholder: "e.g. employee" },
	{ key: "group", label: "Group", placeholder: "e.g. Contracts" },
	{ key: "parent_doctype", label: "Parent DocType", placeholder: "" },
	{ key: "table_fieldname", label: "Table Field", placeholder: "" },
];

const { links, addLink, removeLink, scheduleAutosave } = useDocu();
</script>

<style scoped src="./DocuDocumentLinks.css"></style>
