<template>
	<div class="flex flex-wrap items-center gap-2">
		<div class="w-full max-w-sm flex-1 basis-64 [&_input]:rounded-full">
			<TextInput
				type="search"
				size="md"
				variant="outline"
				placeholder="Search run, agent, error or instance"
				aria-label="Search runs"
				:model-value="filters.search"
				:debounce="400"
				@update:model-value="(value) => emit('change', 'search', value)"
			>
				<template #prefix>
					<Icon icon="lucide:search" class="h-4 w-4 text-gray-500" />
				</template>
			</TextInput>
		</div>
		<div
			class="flex w-full items-center gap-2 overflow-x-auto pb-1 md:w-auto md:flex-wrap md:overflow-visible md:pb-0"
		>
			<Button
				variant="outline"
				class="shrink-0 rounded-full"
				:theme="filters.errorsOnly ? 'red' : 'gray'"
				:aria-pressed="filters.errorsOnly"
				@click="emit('change', 'errorsOnly', !filters.errorsOnly)"
			>
				<template #prefix>
					<Icon icon="lucide:circle-alert" class="h-3.5 w-3.5" />
				</template>
				With trouble only
			</Button>
			<Dropdown v-for="menu in menus" :key="menu.key" :options="menu.options">
				<Button variant="outline" class="shrink-0 rounded-full">
					<span class="text-gray-500">{{ menu.label }}:</span>
					<span class="ml-1 font-medium">{{ menu.value }}</span>
					<template #suffix>
						<Icon icon="lucide:chevron-down" class="h-3.5 w-3.5 text-gray-600" />
					</template>
				</Button>
			</Dropdown>
			<Button
				v-if="filters.instance"
				variant="outline"
				class="shrink-0 rounded-full"
				:aria-label="`Clear instance ${filters.instance}`"
				@click="emit('change', 'instance', '')"
			>
				<span class="text-gray-500">Instance:</span>
				<span class="ml-1 font-mono text-xs font-medium">{{ filters.instance }}</span>
				<template #suffix>
					<Icon icon="lucide:x" class="h-3.5 w-3.5 text-gray-600" />
				</template>
			</Button>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button, Dropdown, TextInput } from "frappe-ui";
import { computed } from "vue";
import { ORIGINS, SORTS, STARTED } from "@/utils/runsList";

const props = defineProps({
	filters: { type: Object, required: true },
	options: { type: Object, required: true },
});
const emit = defineEmits(["change"]);

function named(values) {
	return [{ label: "All", value: "" }, ...values.map((value) => ({ label: value, value }))];
}

const menus = computed(() =>
	[
		{ key: "agent", label: "Agent", choices: named(props.options.agents) },
		{ key: "status", label: "Status", choices: named(props.options.statuses) },
		{ key: "origin", label: "Origin", choices: ORIGINS },
		{ key: "user", label: "User", choices: named(props.options.users) },
		{ key: "model", label: "Model", choices: named(props.options.models) },
		{ key: "started", label: "Started", choices: STARTED },
		{ key: "sort", label: "Sort", choices: SORTS },
	].map(({ key, label, choices }) => ({
		key,
		label,
		value:
			choices.find((choice) => choice.value === props.filters[key])?.label ||
			props.filters[key],
		options: choices.map((choice) => ({
			label: choice.label,
			onClick: () => emit("change", key, choice.value),
		})),
	})),
);
</script>
