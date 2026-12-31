import { frappeRequest } from "frappe-ui";
import { computed, reactive, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import { dayjs } from "@/dayjs";
import { errorText } from "@/utils/evalFormat";
import { fmtInt } from "@/utils/formatters";
import { DAY, toRunRow } from "@/utils/runsList";

const API = "/api/method/processa.api.insights.";
const PAGE_LENGTH = 25;
const DEFAULTS = { origin: "production", sort: "newest" };
const defaultStarted = (instance) => (instance ? "all" : "90");

// The Runs list: filters kept in the page link, one page of runs, and the runs per day for the same filters.
export function useRunsList() {
	const route = useRoute();
	const router = useRouter();
	const query = route.query;

	const filters = reactive({
		search: query.q || "",
		agent: query.agent || "",
		status: query.status || "",
		origin: query.origin || DEFAULTS.origin,
		user: query.user || "",
		model: query.model || "",
		instance: query.instance || "",
		errorsOnly: query.errors === "1",
		started: query.started || defaultStarted(query.instance),
		sort: query.sort || DEFAULTS.sort,
	});
	const page = ref(Math.max(Number(query.page) || 1, 1));
	const loading = ref(false);
	const error = ref("");
	const runs = ref([]);
	const total = ref(0);
	const errors = ref(0);
	const days = ref([]);
	const options = ref({ agents: [], users: [], models: [], statuses: [] });
	const selected = ref([]);

	const toDate = dayjs().format(DAY);
	const fromDate = computed(() =>
		filters.started === "all"
			? ""
			: dayjs()
					.subtract(Number(filters.started) - 1, "day")
					.format(DAY),
	);
	const rows = computed(() => runs.value.map(toRunRow));
	const pageCount = computed(() => Math.max(Math.ceil(total.value / PAGE_LENGTH), 1));
	const offset = computed(() => (page.value - 1) * PAGE_LENGTH);
	const rangeLabel = computed(() => {
		if (!total.value) return "No runs";
		const last = Math.min(offset.value + runs.value.length, total.value);
		return `${offset.value + 1} to ${last} of ${fmtInt(total.value)} runs`;
	});
	const allSelected = computed(
		() => runs.value.length > 0 && runs.value.every((r) => selected.value.includes(r.name)),
	);

	function linkQuery() {
		const out = {
			q: filters.search,
			agent: filters.agent,
			status: filters.status,
			origin: filters.origin === DEFAULTS.origin ? "" : filters.origin,
			user: filters.user,
			model: filters.model,
			instance: filters.instance,
			errors: filters.errorsOnly ? "1" : "",
			started: filters.started === defaultStarted(filters.instance) ? "" : filters.started,
			sort: filters.sort === DEFAULTS.sort ? "" : filters.sort,
			page: page.value > 1 ? String(page.value) : "",
		};
		return Object.fromEntries(Object.entries(out).filter(([, value]) => value));
	}

	function listParams() {
		return {
			agent_configuration: filters.agent,
			status: filters.status,
			origin: filters.origin,
			user: filters.user,
			model: filters.model,
			instance: filters.instance,
			from_date: fromDate.value,
			to_date: toDate,
			errors_only: filters.errorsOnly ? 1 : 0,
			search: filters.search,
			order: filters.sort,
			start: offset.value,
			page_length: PAGE_LENGTH,
		};
	}

	async function load() {
		loading.value = true;
		error.value = "";
		router.replace({ query: linkQuery() });
		try {
			const result = await frappeRequest({
				url: `${API}list_runs`,
				method: "POST",
				params: listParams(),
			});
			runs.value = result.runs || [];
			total.value = result.total || 0;
			errors.value = result.errors;
			days.value = result.days;
			if (!runs.value.length && total.value && page.value > 1) return await goToPage(1);
		} catch (e) {
			error.value = errorText(e, String(e));
		} finally {
			loading.value = false;
		}
	}

	async function loadOptions() {
		try {
			options.value = await frappeRequest({
				url: `${API}run_filter_options`,
				method: "POST",
				params: { origin: filters.origin },
			});
		} catch (e) {
			error.value = errorText(e, String(e));
		}
	}

	function setFilter(key, value) {
		filters[key] = value;
		page.value = 1;
		if (key === "origin") loadOptions();
		return load();
	}

	function goToPage(next) {
		page.value = Math.min(Math.max(next, 1), pageCount.value);
		return load();
	}

	function toggleRun(name) {
		selected.value = selected.value.includes(name)
			? selected.value.filter((n) => n !== name)
			: [...selected.value, name];
	}

	function toggleAll() {
		const onPage = runs.value.map((r) => r.name);
		const others = selected.value.filter((n) => !onPage.includes(n));
		selected.value = allSelected.value ? others : [...others, ...onPage];
	}

	return {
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
	};
}
