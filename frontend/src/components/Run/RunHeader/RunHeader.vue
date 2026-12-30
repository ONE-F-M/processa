<template>
	<div
		class="flex h-12 shrink-0 items-center gap-2.5 border-b bg-white px-4 text-[13px] md:px-10"
	>
		<router-link to="/processa/runs" class="text-gray-600 hover:underline">Runs</router-link>
		<span class="text-gray-400">/</span>
		<template v-if="parent">
			<router-link
				:to="`/processa/runs/${parent.name}`"
				class="font-mono text-xs text-blue-600 hover:underline"
			>
				{{ parent.name }}
			</router-link>
			<span class="text-gray-400">/</span>
		</template>
		<span class="font-mono text-xs text-gray-900">{{ run.name }}</span>
		<div class="grow"></div>
		<Badge theme="blue" size="lg">ATIF v2.0</Badge>
	</div>
	<div class="flex flex-wrap items-center justify-between gap-3 px-4 pt-4 md:px-10 md:pt-6">
		<div class="flex min-w-0 flex-wrap items-center gap-3">
			<Button
				variant="ghost"
				class="rounded-full"
				:label="parent ? `Back to ${parentAgent}` : 'Back to all runs'"
				@click="$router.push(parent ? `/processa/runs/${parent.name}` : '/processa/runs')"
			>
				<template #icon>
					<Icon icon="lucide:arrow-left" class="h-5 w-5" />
				</template>
			</Button>
			<h1
				class="font-display text-[22px] font-bold italic leading-7 text-gray-900 md:text-[30px] md:leading-[38px]"
			>
				{{ title }}
			</h1>
			<Badge :theme="STATUS_THEMES[run.status] || 'gray'" size="lg">
				<template #prefix>
					<span class="block h-1.5 w-1.5 rounded-full bg-current"></span>
				</template>
				{{ run.status }}
			</Badge>
			<Badge v-if="run.origin === 'eval'" theme="orange" size="lg">Eval run</Badge>
		</div>
		<div class="flex flex-wrap items-center gap-2">
			<span
				v-if="actions.actionError.value"
				role="alert"
				class="max-w-xs text-xs text-red-700"
			>
				{{ actions.actionError.value }}
			</span>
			<a
				v-if="actions.createdExampleFor.value"
				:href="`/app/ai-agent-configuration/${encodeURIComponent(actions.createdExampleFor.value)}`"
				target="_blank"
				class="text-xs text-green-700 hover:underline"
			>
				Example added (disabled), open {{ actions.createdExampleFor.value }}
			</a>
			<Button variant="outline" class="rounded-full" @click="actions.downloadAtif">
				<template #prefix>
					<Icon icon="lucide:download" class="h-4 w-4" />
				</template>
				<span class="hidden md:inline">Download ATIF</span>
			</Button>
			<Button
				v-if="run.instance"
				variant="solid"
				class="rounded-full"
				@click="$router.push(`/processa/instances/${run.instance}`)"
			>
				<template #prefix>
					<Icon icon="lucide:external-link" class="h-4 w-4" />
				</template>
				Open instance
			</Button>
			<Dropdown :options="menu" placement="right">
				<Button variant="ghost" class="rounded-full" label="More actions">
					<template #icon>
						<Icon icon="lucide:ellipsis-vertical" class="h-5 w-5" />
					</template>
				</Button>
			</Dropdown>
		</div>
	</div>
	<div class="flex flex-wrap gap-x-4 gap-y-1 px-4 pt-2 text-[13px] text-gray-500 md:px-10">
		<span>
			<span class="font-medium text-gray-900">{{
				run.agent_configuration || run.bpmn_label
			}}</span>
			agent
		</span>
		<span class="font-mono text-xs">{{ run.model || detail.agent_model }}</span>
		<span v-if="run.effort">Effort {{ run.effort }}</span>
		<span class="capitalize">{{ run.origin || "production" }}</span>
		<span v-if="run.instance">
			Instance
			<router-link
				:to="`/processa/instances/${run.instance}`"
				class="font-mono text-xs text-blue-600 hover:underline"
			>
				{{ run.instance }}
			</router-link>
		</span>
		<span v-if="run.process_model">{{ run.process_model }}</span>
		<span>Started {{ started }}</span>
		<span v-if="detail.instance && detail.instance.initiated_by"
			>By {{ detail.instance.initiated_by }}</span
		>
		<a
			v-if="detail.conversation"
			:href="`/app/chat-conversation/${detail.conversation.name}`"
			target="_blank"
			class="text-blue-600 hover:underline"
		>
			Conversation {{ detail.conversation.name }}
		</a>
		<router-link
			v-if="parent"
			:to="`/processa/runs/${parent.name}`"
			class="text-blue-600 hover:underline"
		>
			Started by {{ parentAgent }}
		</router-link>
		<a
			v-if="run.eval_case"
			:href="`/app/ai-eval-case/${run.eval_case}`"
			target="_blank"
			class="text-blue-600 hover:underline"
		>
			Eval case {{ run.eval_case }}
		</a>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Badge, Button, Dropdown } from "frappe-ui";
import { computed } from "vue";
import { dayjs } from "@/dayjs";

const STATUS_THEMES = { Success: "green", Error: "red", Running: "blue", Suspended: "orange" };

const props = defineProps({
	detail: { type: Object, required: true },
	actions: { type: Object, required: true },
});

const run = computed(() => props.detail.run);
const parent = computed(() => props.detail.parent);
const parentAgent = computed(() =>
	parent.value
		? parent.value.agent_configuration || parent.value.bpmn_label || parent.value.name
		: "",
);
const title = computed(
	() => run.value.bpmn_label || run.value.agent_configuration || run.value.name,
);
const started = computed(() =>
	run.value.started_at ? dayjs(run.value.started_at).format("D MMM YYYY, HH:mm:ss") : "",
);
const menu = computed(() => {
	const { actions } = props;
	const options = [{ label: "Copy run id", onClick: actions.copyRunId }];
	if (!actions.isSystemManager.value) return options;
	return [
		...options,
		{
			label: "Create eval case",
			onClick: actions.createEvalCase,
			condition: () => actions.canCreateCase.value,
		},
		{
			label: "Create example",
			onClick: actions.createExample,
			condition: () => actions.canCreateExample.value,
		},
		{
			label: "Open in Desk",
			onClick: () => window.open(`/app/ai-agent-run/${run.value.name}`, "_blank"),
		},
	];
});
</script>
