<template>
	<DocuSettingsSection title="Seed Records">
		<div class="dc-seed-scroll">
			<table class="dc-seed-table">
				<thead>
					<tr>
						<th class="dc-seed-no">No.</th>
						<th
							v-for="c in columns"
							:key="c.fieldname"
						>
							{{ c.label || c.fieldname }}
						</th>
						<th class="dc-seed-x"><span class="sr-only">Remove</span></th>
					</tr>
				</thead>
				<tbody>
					<tr
						v-for="(rec, i) in seedRecords"
						:key="i"
					>
						<td class="dc-seed-no">{{ i + 1 }}</td>
						<td
							v-for="c in columns"
							:key="c.fieldname"
						>
							<input
								v-if="c.fieldtype === 'Check'"
								type="checkbox"
								:checked="!!rec[c.fieldname]"
								:aria-label="`${c.label} for record ${i + 1}`"
								@change="setValue(rec, c, $event.target.checked ? 1 : 0)"
							/>
							<select
								v-else-if="c.fieldtype === 'Select'"
								class="dc-prop-input"
								:value="rec[c.fieldname] ?? ''"
								:aria-label="`${c.label} for record ${i + 1}`"
								@change="setValue(rec, c, $event.target.value)"
							>
								<option value=""></option>
								<option
									v-for="o in choices(c)"
									:key="o"
									:value="o"
								>
									{{ o }}
								</option>
							</select>
							<input
								v-else
								class="dc-prop-input"
								:type="inputType(c)"
								:value="rec[c.fieldname] ?? ''"
								:aria-label="`${c.label} for record ${i + 1}`"
								@change="setValue(rec, c, $event.target.value)"
							/>
						</td>
						<td class="dc-seed-x">
							<button
								class="dc-seed-remove"
								:title="`Remove record ${i + 1}`"
								@click="removeSeedRecord(i)"
							>
								Remove
							</button>
						</td>
					</tr>
					<tr v-if="!seedRecords.length">
						<td
							:colspan="columns.length + 2"
							class="dc-seed-empty"
						>
							No records yet. Records added here are created once when the DocType is
							applied and are never overwritten.
						</td>
					</tr>
				</tbody>
			</table>
		</div>
		<button
			class="dc-seed-add"
			:disabled="!columns.length"
			@click="addSeedRecord()"
		>
			Add Row
		</button>
	</DocuSettingsSection>
</template>

<script setup>
import DocuSettingsSection from "@/components/Docu/DocuSettingsSection/DocuSettingsSection.vue";
import { computed } from "vue";
import { STRUCTURAL } from "@/utils/docuFieldDefs";
import { useDocu } from "@/composables/Docu/useDocu";

const NUMBER_TYPES = new Set(["Int", "Float", "Currency", "Percent"]);
const SKIPPED_TYPES = new Set(["Table", "Table MultiSelect", "HTML", "Heading"]);

const { flatten, seedRecords, addSeedRecord, removeSeedRecord, scheduleAutosave } = useDocu();

const columns = computed(() =>
	flatten().filter(
		(f) => f.fieldname && !STRUCTURAL.has(f.fieldtype) && !SKIPPED_TYPES.has(f.fieldtype),
	),
);

function choices(column) {
	return (column.options || "")
		.split("\n")
		.map((o) => o.trim())
		.filter(Boolean);
}

function inputType(column) {
	if (NUMBER_TYPES.has(column.fieldtype)) return "number";
	return column.fieldtype === "Date" ? "date" : "text";
}

function setValue(record, column, value) {
	record[column.fieldname] = NUMBER_TYPES.has(column.fieldtype) && value !== "" ? Number(value) : value;
	scheduleAutosave();
}
</script>

<style scoped src="./DocuSeedRecords.css"></style>
