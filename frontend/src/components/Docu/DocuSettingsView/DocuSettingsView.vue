<template>
	<div class="dc-settings-page">
		<div class="dc-settings-card">
			<DocuSettingsSection
				v-for="sec in settingsSections"
				:key="sec.key"
				:title="sec.title"
				:collapsible="sec.collapsible"
				:start-collapsed="sec.collapsible"
			>
				<div v-if="sec.key === 'general'" class="dc-cols dc-identity">
					<div class="dc-col">
						<div class="dc-prop">
							<label>DocType name</label>
							<input
								v-model="dtName"
								class="dc-prop-input"
								placeholder="e.g. Vehicle Inspection"
							/>
						</div>
						<div class="dc-prop">
							<label>App</label>
							<select
								:value="dtApp"
								class="dc-prop-input"
								@change="pickApp($event.target.value)"
							>
								<option value="" disabled>Pick an app</option>
								<option v-for="a in apps" :key="a" :value="a">{{ a }}</option>
							</select>
						</div>
					</div>
					<div class="dc-col">
						<div class="dc-prop">
							<label>Module</label>
							<select v-model="dtModule" class="dc-prop-input" :disabled="!dtApp">
								<option value="" disabled>Pick a module</option>
								<option v-for="m in moduleOptions" :key="m" :value="m">
									{{ m }}
								</option>
							</select>
						</div>
						<label class="fb-prop-check">
							<input v-model="isChild" type="checkbox" />
							<span>Is Child Table (lives inside another DocType)</span>
						</label>
					</div>
				</div>
				<div class="dc-cols">
					<div v-for="(fields, ci) in sec.columns" :key="ci" class="dc-col">
						<template v-if="ci === 0 && sec.key === 'naming'">
							<div class="dc-prop">
								<label>Auto Name</label>
								<input
									v-model="dtAutoname"
									class="dc-prop-input dc-mono"
									placeholder="e.g. field:vehicle_no or format:VI-.#####"
								/>
							</div>
						</template>
						<template v-for="f in fields" :key="f.key">
							<label v-if="f.type === 'check'" class="fb-prop-check">
								<input v-model="dtSettings[f.key]" type="checkbox" />
								<span>{{ f.label }}</span>
							</label>
							<div v-else class="dc-prop">
								<label>{{ f.label }}</label>
								<select
									v-if="f.type === 'select'"
									v-model="dtSettings[f.key]"
									class="dc-prop-input"
								>
									<option v-for="o in f.options" :key="o" :value="o">
										{{ o || "-" }}
									</option>
								</select>
								<input
									v-else-if="f.type === 'int'"
									v-model.number="dtSettings[f.key]"
									type="number"
									class="dc-prop-input"
									placeholder="0"
								/>
								<textarea
									v-else-if="f.type === 'text'"
									v-model="dtSettings[f.key]"
									class="dc-prop-input"
									rows="3"
								></textarea>
								<input
									v-else
									v-model="dtSettings[f.key]"
									class="dc-prop-input"
									:placeholder="f.placeholder || ''"
								/>
							</div>
						</template>
					</div>
				</div>
			</DocuSettingsSection>

			<DocuPermissionRules v-if="!isChild" />

			<DocuDocumentLinks v-if="!isChild" />

			<DocuSeedRecords v-if="!isChild" />

			<p class="dc-hint">
				These settings apply to the whole DocType. Switch to the <strong>Form</strong> tab
				to design its fields.
			</p>
		</div>
	</div>
</template>

<script setup>
import DocuDocumentLinks from "@/components/Docu/DocuDocumentLinks/DocuDocumentLinks.vue";
import DocuPermissionRules from "@/components/Docu/DocuPermissionRules/DocuPermissionRules.vue";
import DocuSeedRecords from "@/components/Docu/DocuSeedRecords/DocuSeedRecords.vue";
import DocuSettingsSection from "@/components/Docu/DocuSettingsSection/DocuSettingsSection.vue";
import { useDocu } from "@/composables/Docu/useDocu";

const {
	dtName,
	dtApp,
	dtModule,
	apps,
	pickApp,
	dtAutoname,
	isChild,
	dtSettings,
	moduleOptions,
	settingsSections,
} = useDocu();
</script>

<style scoped src="./DocuSettingsView.css"></style>
