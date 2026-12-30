<template>
	<div class="flex h-full flex-col bg-gray-50">
		<div
			v-if="loading && !detail"
			class="flex flex-1 items-center justify-center text-sm text-gray-500"
		>
			Loading run
		</div>
		<ErrorMessage v-else-if="!model" :message="error" class="m-6" />
		<div v-else class="flex-1 overflow-auto">
			<RunHeader :detail="detail" :actions="actions" />
			<main class="flex flex-col gap-4 px-4 pb-10 pt-4 md:px-10 md:pb-12">
				<ErrorMessage v-if="error" :message="error" />
				<RunSummary
					:banner="model.banner"
					:cards="model.cards"
					@show-problems="openProblems"
				/>
				<RunTurnList
					v-if="detail.siblings.length > 1"
					:siblings="detail.siblings"
					:current="detail.run.name"
					:errors="turnErrors"
					@open="openTurn"
				/>
				<RunTimeline
					:view="timeline"
					:chart="chart"
					:show="show"
					:cumulative="cumulative"
					@select="select"
					@step="stepBy"
					@chart="(mode) => (chart = mode)"
					@toggle-show="(key) => (show[key] = !show[key])"
					@toggle-cumulative="cumulative = !cumulative"
				/>
				<div class="xl:flex xl:items-start xl:gap-4">
					<section
						aria-label="Steps"
						class="min-w-0 flex-1 overflow-hidden rounded-2xl border border-gray-200 bg-white"
						:class="rightOpen ? 'hidden xl:block' : ''"
					>
						<div class="flex items-center gap-1 border-b border-gray-200 px-3 py-2.5">
							<TabButtons v-model="view" :buttons="VIEWS" />
							<Button
								variant="ghost"
								class="rounded-full xl:hidden"
								@click="showOverview(true)"
								>Run overview</Button
							>
							<div class="grow"></div>
							<Button
								v-if="view === 'Waterfall'"
								variant="ghost"
								class="rounded-full"
								label="Search steps"
								:aria-pressed="searching"
								@click="toggleSearch"
							>
								<template #icon>
									<Icon icon="lucide:search" class="h-4 w-4" />
								</template>
							</Button>
							<Button
								variant="ghost"
								class="hidden rounded-full xl:inline-flex"
								:label="expanded ? 'Show run overview panel' : 'Widen steps panel'"
								@click="expanded = !expanded"
							>
								<template #icon>
									<Icon
										:icon="
											expanded ? 'lucide:minimize-2' : 'lucide:maximize-2'
										"
										class="h-4 w-4"
									/>
								</template>
							</Button>
						</div>
						<RunWaterfall
							v-if="view === 'Waterfall'"
							:rows="rows"
							:axis="axis"
							:legend="legend"
							:selection="selection"
							:searching="searching"
							:query="query"
							:times-missing="model.timesMissing"
							@select="select"
							@toggle="(id) => (collapsed[id] = !collapsed[id])"
							@query="(value) => (query = value)"
						/>
						<RunContext
							v-else
							:view="context"
							@focus="(n) => (contextFocus = n)"
							@select="select"
						/>
					</section>
					<aside
						:aria-label="showDetail ? 'Step detail' : 'Run overview'"
						class="min-w-0 overflow-hidden rounded-2xl border border-gray-200 bg-white xl:w-[420px] xl:shrink-0"
						:class="[rightOpen ? '' : 'hidden xl:block', expanded ? 'xl:hidden' : '']"
					>
						<RunStepDetail
							v-if="showDetail"
							:detail="selected"
							@copy="actions.copyText"
							@back="showOverview()"
							@step="stepBy"
							@select="select"
						/>
						<RunOverview
							v-else
							:model="model"
							:tab="overviewTab"
							:selection="selection"
							:problem-index="problemIndex"
							@tab="(value) => (overviewTab = value)"
							@select="select"
							@back="showOverview()"
							@problem="openProblem"
							@problem-step="goProblem"
						/>
					</aside>
				</div>
			</main>
		</div>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Button, ErrorMessage, TabButtons } from "frappe-ui";
import { computed, reactive, ref, watch } from "vue";
import RunContext from "@/components/Run/RunContext/RunContext.vue";
import RunHeader from "@/components/Run/RunHeader/RunHeader.vue";
import RunOverview from "@/components/Run/RunOverview/RunOverview.vue";
import RunStepDetail from "@/components/Run/RunStepDetail/RunStepDetail.vue";
import RunSummary from "@/components/Run/RunSummary/RunSummary.vue";
import RunTimeline from "@/components/Run/RunTimeline/RunTimeline.vue";
import RunTurnList from "@/components/Run/RunTurnList/RunTurnList.vue";
import RunWaterfall from "@/components/Run/RunWaterfall/RunWaterfall.vue";
import { useRunActions } from "@/composables/useRunActions";
import { useRunDetail } from "@/composables/useRunDetail";
import {
	contextView,
	selectedStepNumber,
	timelineView,
	waterfallAxis,
	waterfallLegend,
	waterfallRows,
} from "@/utils/runDetailViews";

const VIEWS = [{ label: "Waterfall" }, { label: "Context" }];

const {
	loading,
	error,
	detail,
	model,
	selection,
	selected,
	pane,
	rightOpen,
	problemIndex,
	turnErrors,
	select,
	showOverview,
	openTurn,
	goProblem,
} = useRunDetail();
const actions = useRunActions(detail, model);

const view = ref("Waterfall");
const overviewTab = ref("Overview");
const chart = ref("context");
const cumulative = ref(false);
const show = reactive({ user: true, agent: true, tools: true });
const collapsed = ref({});
const searching = ref(false);
const query = ref("");
const contextFocus = ref(0);
const expanded = ref(false);

const showDetail = computed(() => pane.value === "detail" && Boolean(selected.value));
const timeline = computed(() =>
	timelineView(model.value, {
		chart: chart.value,
		selection: selection.value,
		show,
		cumulative: cumulative.value,
	}),
);
const rows = computed(() =>
	waterfallRows(model.value, { collapsed: collapsed.value, query: query.value, show }),
);
const axis = computed(() => waterfallAxis(model.value));
const legend = computed(() => waterfallLegend(model.value));
const context = computed(() =>
	contextView(
		model.value,
		contextFocus.value || selectedStepNumber(model.value, selection.value),
		(detail.value.system_prompt || "").length,
	),
);

watch(selection, () => {
	contextFocus.value = 0;
});
watch(
	() => detail.value && detail.value.run.name,
	() => {
		collapsed.value = {};
		query.value = "";
		searching.value = false;
		overviewTab.value = "Overview";
	},
);

function stepBy(delta) {
	const current =
		selectedStepNumber(model.value, selection.value) ||
		(delta > 0 ? 0 : model.value.count + 1);
	select(`s${Math.min(model.value.count, Math.max(1, current + delta))}`);
}

function toggleSearch() {
	searching.value = !searching.value;
	query.value = "";
}

function openProblems() {
	overviewTab.value = "Problems";
	showOverview(true);
}

function openProblem(index) {
	problemIndex.value = index;
	select(model.value.problems[index].target);
}
</script>
