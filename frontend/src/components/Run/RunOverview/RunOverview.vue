<template>
	<div>
		<div class="flex items-center gap-1.5 px-3 pt-2.5">
			<Button
				variant="ghost"
				class="rounded-full xl:hidden"
				label="Back to steps"
				@click="emit('back')"
			>
				<template #icon>
					<Icon icon="lucide:arrow-left" class="h-4 w-4" />
				</template>
			</Button>
			<h2 class="px-1.5 py-2 text-base font-semibold">Run overview</h2>
		</div>
		<div class="overflow-x-auto border-b border-gray-200 px-4 pb-2 pt-1">
			<TabButtons
				:model-value="tab"
				:buttons="tabs"
				@update:model-value="(value) => emit('tab', value)"
			/>
		</div>
		<div v-if="tab === 'Overview'" class="flex flex-col gap-5 p-4">
			<div>
				<h3 class="mb-2 text-sm font-semibold">Errors</h3>
				<div
					v-if="!model.problems.length"
					class="flex items-center gap-2 text-[13px] text-green-700"
				>
					<Icon icon="lucide:circle-check" class="h-4 w-4" />No failed steps or tool
					calls in this run.
				</div>
				<div v-else class="flex flex-wrap items-center gap-2 text-[13px]">
					<span
						class="font-medium"
						:class="model.counts.errors ? 'text-red-700' : 'text-amber-700'"
						>{{ summary }}</span
					>
					<span class="grow"></span>
					<Button class="rounded-full" @click="emit('tab', 'Problems')"
						>Open Problems</Button
					>
				</div>
			</div>
			<div>
				<h3 class="mb-2 text-sm font-semibold">Result</h3>
				<div class="text-[13px]">
					<span class="font-medium">{{ model.goal.label }}</span>
					<span v-if="model.goal.basis" class="text-gray-600"
						>: {{ model.goal.basis }}</span
					>
				</div>
				<Badge v-if="model.goal.noFinalTool" theme="orange" class="mt-1.5"
					>Ended without its final tool</Badge
				>
				<p
					v-if="model.goal.answer"
					class="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-gray-50 px-3 py-2 text-[13px] text-gray-700"
				>
					{{ model.goal.answer }}
				</p>
			</div>
			<div>
				<h3 class="mb-1 text-sm font-semibold">Tool calls</h3>
				<p v-if="!model.toolSummary.length" class="text-[13px] text-gray-500">
					This run called no tools.
				</p>
				<button
					v-for="tool in model.toolSummary"
					:key="tool.name"
					type="button"
					class="flex min-h-10 w-full items-center justify-between border-b border-gray-100 text-left hover:bg-gray-50"
					@click="emit('select', tool.first)"
				>
					<span class="font-mono text-[13px]">{{ tool.name }}</span>
					<span
						class="text-[13px]"
						:class="tool.bad ? 'text-red-700' : 'text-gray-500'"
						>{{ tool.count }}</span
					>
				</button>
			</div>
			<div>
				<h3 class="mb-1 text-sm font-semibold">Run</h3>
				<RunFactList :facts="model.facts" />
			</div>
			<div>
				<h3 class="mb-1.5 text-sm font-semibold">Linked runs</h3>
				<p v-if="!model.children.length" class="text-[13px] leading-5 text-gray-600">
					This run started no other runs.
				</p>
				<div
					v-for="child in model.children"
					:key="child.id"
					class="flex items-start gap-2 border-b border-gray-100 py-2"
					:class="`c${child.id}` === selection ? 'bg-blue-50' : ''"
				>
					<button
						type="button"
						class="flex min-w-0 flex-1 gap-2 text-left"
						@click="emit('select', `c${child.id}`)"
					>
						<Icon
							icon="lucide:git-branch"
							class="mt-0.5 h-4 w-4 shrink-0 text-cyan-700"
						/>
						<span class="flex min-w-0 flex-col gap-0.5">
							<span class="flex flex-wrap items-center gap-1.5">
								<span class="text-[13px] font-medium">{{ child.agent }}</span>
								<Badge :theme="STATUS_THEMES[child.status] || 'gray'">{{
									child.status
								}}</Badge>
							</span>
							<span class="text-xs text-gray-500">
								<span class="font-mono">{{ child.id }}</span
								>, {{ child.reason
								}}{{
									child.via ? ` from ${child.via}` : ", no matching tool call"
								}}
							</span>
							<span class="text-xs text-gray-600"
								>{{ child.tokens }} tokens, {{ child.cost }}</span
							>
						</span>
					</button>
					<Button
						class="shrink-0 rounded-full"
						@click="$router.push(`/processa/runs/${child.id}`)"
						>Open run</Button
					>
				</div>
			</div>
		</div>
		<RunProblems
			v-else-if="tab === 'Problems'"
			:problems="model.problems"
			:summary="summary"
			:active="problemIndex"
			@select="(index) => emit('problem', index)"
			@step="(delta) => emit('problem-step', delta)"
		/>
		<RunTranscript
			v-else-if="tab === 'Transcript'"
			:messages="transcript"
			@select="(id) => emit('select', id)"
		/>
		<div v-else class="p-4">
			<div class="mb-1.5 text-xs text-gray-500">ATIF trajectory, .atif.jsonl</div>
			<pre
				class="max-h-[560px] overflow-auto whitespace-pre-wrap break-words rounded-lg bg-gray-900 px-3.5 py-3 font-mono text-[11px] leading-[17px] text-gray-100"
				>{{ raw }}</pre>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Badge, Button, TabButtons } from "frappe-ui";
import { computed } from "vue";
import RunFactList from "@/components/Run/RunFactList/RunFactList.vue";
import RunProblems from "@/components/Run/RunProblems/RunProblems.vue";
import RunTranscript from "@/components/Run/RunTranscript/RunTranscript.vue";
import { atifTrajectory } from "@/utils/runAtif";
import { plural } from "@/utils/runDetail";
import { transcriptView } from "@/utils/runDetailViews";

const STATUS_THEMES = { Success: "green", Error: "red", Running: "blue", Suspended: "orange" };

const props = defineProps({
	model: { type: Object, required: true },
	tab: { type: String, required: true },
	selection: { type: String, default: "" },
	problemIndex: { type: Number, default: -1 },
});
const emit = defineEmits(["tab", "select", "back", "problem", "problem-step"]);

const tabs = computed(() =>
	["Overview", "Problems", "Transcript", "Raw"].map((value) => ({
		value,
		label:
			value === "Problems" && props.model.problems.length
				? `Problems (${props.model.problems.length})`
				: value,
	})),
);
const summary = computed(() => {
	const { errors, warnings } = props.model.counts;
	return `${plural(errors, "error")}, ${plural(warnings, "warning")}`;
});
const transcript = computed(() => transcriptView(props.model));
const raw = computed(() => JSON.stringify(atifTrajectory(props.model), null, 2));
</script>
