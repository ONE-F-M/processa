<template>
	<div class="flex h-full flex-col bg-gray-50">
		<div
			class="flex h-12 shrink-0 items-center justify-between border-b bg-white px-4 text-[13px] md:px-10"
		>
			<span class="font-medium text-gray-900">Runs</span>
			<Badge theme="blue" size="lg">ATIF v2.0</Badge>
		</div>
		<main
			class="flex flex-1 flex-col gap-4 overflow-auto px-4 pb-10 pt-4 md:px-10 md:pb-12 md:pt-7"
		>
			<div>
				<h1
					class="font-display text-[24px] font-bold italic leading-[30px] text-gray-900 md:text-[30px] md:leading-[38px]"
				>
					Runs
				</h1>
				<p class="mt-1 text-sm text-gray-500">
					Every agent run, saved in the open ATIF v2.0 format.
				</p>
			</div>
			<RunsDayChart
				:days="days"
				:from-date="fromDate"
				:to-date="toDate"
				:total="total"
				:errors="errors"
				:window-label="windowLabel"
			/>
			<RunsFilterBar :filters="filters" :options="options" @change="setFilter" />
			<ErrorMessage v-if="error" :message="error" />
			<div class="md:rounded-2xl md:border md:border-gray-200 md:bg-white">
				<div class="hidden overflow-x-auto md:block">
					<RunsTable
						:rows="rows"
						:selected="selected"
						:all-selected="allSelected"
						@toggle="toggleRun"
						@toggle-all="toggleAll"
					/>
				</div>
				<div class="md:hidden">
					<RunsCardList :rows="rows" />
				</div>
				<p v-if="isEmpty" class="px-1 py-3 text-sm text-gray-500 md:px-4 md:py-5">
					No runs match these filters.
				</p>
				<div
					class="mt-3 flex items-center gap-1 text-[13px] text-gray-500 md:mt-0 md:border-t md:border-gray-100 md:px-4 md:py-3"
				>
					<span class="mr-auto">{{ rangeLabel }}</span>
					<Button
						variant="outline"
						class="rounded-full"
						label="Previous page"
						:disabled="isFirstPage"
						@click="goToPage(page - 1)"
					>
						<template #icon>
							<Icon icon="lucide:chevron-left" class="h-3.5 w-3.5" />
						</template>
					</Button>
					<Button
						variant="outline"
						class="rounded-full"
						label="Next page"
						:disabled="isLastPage"
						@click="goToPage(page + 1)"
					>
						<template #icon>
							<Icon icon="lucide:chevron-right" class="h-3.5 w-3.5" />
						</template>
					</Button>
				</div>
			</div>
			<p class="text-xs leading-[18px] text-gray-500">
				Cost shows "{{ NOT_RECORDED }}" when the model has no price. Trouble shows the run
				error code, or how many tool calls failed.
			</p>
		</main>
	</div>
</template>

<script setup>
import { Icon } from "@iconify/vue";
import { Badge, Button, ErrorMessage } from "frappe-ui";
import { computed, onMounted } from "vue";
import RunsCardList from "@/components/Runs/RunsCardList/RunsCardList.vue";
import RunsDayChart from "@/components/Runs/RunsDayChart/RunsDayChart.vue";
import RunsFilterBar from "@/components/Runs/RunsFilterBar/RunsFilterBar.vue";
import RunsTable from "@/components/Runs/RunsTable/RunsTable.vue";
import { useRunsList } from "@/composables/useRunsList";
import { NOT_RECORDED } from "@/utils/runFormat";

const {
	filters,
	options,
	page,
	pageCount,
	loading,
	error,
	rows,
	total,
	errors,
	days,
	fromDate,
	toDate,
	rangeLabel,
	selected,
	allSelected,
	load,
	loadOptions,
	setFilter,
	goToPage,
	toggleRun,
	toggleAll,
} = useRunsList();

const isFirstPage = computed(() => page.value <= 1 || loading.value);
const isLastPage = computed(() => page.value >= pageCount.value || loading.value);
const isEmpty = computed(() => !loading.value && !rows.value.length);
const windowLabel = computed(() =>
	filters.started === "all" ? "" : `the last ${filters.started} days`,
);

onMounted(() => {
	loadOptions();
	load();
});
</script>
