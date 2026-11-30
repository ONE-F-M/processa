<template>
	<Button
		v-if="canChange && dtName.trim()"
		class="dc-rename-trigger"
		size="sm"
		variant="subtle"
		@click="openRename"
	>
		<template #prefix><Icon icon="lucide:pencil" class="w-4 h-4" /></template>
		Rename
	</Button>
	<Dialog
		:model-value="renameOpen"
		:options="{ title: 'Rename DocType', size: 'lg' }"
		@update:model-value="(open) => !open && closeRename()"
	>
		<template #body-content>
			<div class="space-y-3 text-sm text-gray-700">
				<p>
					Renaming <strong>{{ oldName }}</strong> moves its records and updates every
					place that points at it.
				</p>
				<p v-if="blocked" class="text-red-600" role="alert">{{ blocked }}</p>
				<template v-else>
					<TextInput
						v-model="newName"
						placeholder="New name (e.g. Vehicle Inspection)"
					/>
					<ul v-if="problems.length" class="text-red-600 list-disc pl-5" role="alert">
						<li v-for="problem in problems" :key="problem">{{ problem }}</li>
					</ul>
					<div v-else-if="usedIn.length">
						<p class="mb-1 text-gray-500">This will change:</p>
						<ul class="list-disc pl-5">
							<li v-for="row in usedIn" :key="row.label">
								{{ row.label }}: {{ row.count }}
							</li>
						</ul>
					</div>
				</template>
				<p v-if="renameError" class="text-red-600" role="alert">{{ renameError }}</p>
			</div>
		</template>
		<template #actions>
			<div class="flex justify-end gap-2">
				<Button variant="subtle" @click="closeRename">Cancel</Button>
				<Button
					variant="solid"
					:disabled="!canConfirm"
					:loading="renameBusy"
					@click="confirmRename"
				>
					Rename
				</Button>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button, Dialog, TextInput } from "frappe-ui";
import { useDocu } from "@/composables/Docu/useDocu";

const {
	canChange,
	dtName,
	renameOpen,
	oldName,
	newName,
	blocked,
	problems,
	usedIn,
	renameBusy,
	renameError,
	canConfirm,
	openRename,
	closeRename,
	confirmRename,
} = useDocu();
</script>

<style scoped src="./DocuRename.css"></style>
