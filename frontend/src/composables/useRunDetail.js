import { frappeRequest } from "frappe-ui";
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from "vue";
import { useRoute, useRouter } from "vue-router";
import { frappeRealtime } from "@/composables/useDiagramCollaboration";
import { buildRunModel } from "@/utils/runDetail";
import { firstSelection } from "@/utils/runDetailViews";
import { selectionDetail } from "@/utils/runStepDetail";

const API = "/api/method/processa.api.insights.get_run_detail";
const RUN_STEP_EVENT = "ai_agent_run_step";
const RUNNING_POLL_MS = 5000;

// One run for the Run page: its data, live updates while it runs, and the selection kept in the page link.
export function useRunDetail() {
	const route = useRoute();
	const router = useRouter();
	const realtime = frappeRealtime();
	const loading = ref(true);
	const error = ref("");
	const detail = ref(null);
	const turnErrors = reactive({});
	const pane = ref(route.query.step ? "detail" : "overview");
	const rightOpen = ref(Boolean(route.query.step));
	const problemIndex = ref(-1);
	let preloaded = null;
	let watchedRun = "";
	let runningPoll = null;

	const model = computed(() => (detail.value ? buildRunModel(detail.value) : null));
	const selection = computed(() => route.query.step || "");
	const selected = computed(() =>
		model.value ? selectionDetail(model.value, selection.value, detail.value) : null,
	);

	function fetchDetail(name) {
		return frappeRequest({ url: API, method: "POST", params: { run_name: name } });
	}

	function highlight(id) {
		return router.replace({ query: { ...route.query, step: id || undefined } });
	}

	function select(id) {
		pane.value = "detail";
		rightOpen.value = true;
		return highlight(id);
	}

	function showOverview(narrow = false) {
		pane.value = "overview";
		rightOpen.value = narrow;
	}

	function selectDefault() {
		if (!model.value || selected.value) return;
		pane.value = "overview";
		highlight(firstSelection(model.value));
	}

	async function load(quiet = false) {
		loading.value = !quiet;
		error.value = "";
		try {
			detail.value = await fetchDetail(route.params.run);
			selectDefault();
		} catch (e) {
			error.value = e.message || String(e);
		} finally {
			loading.value = false;
		}
	}

	async function openTurn(name) {
		if (name === route.params.run) return;
		delete turnErrors[name];
		try {
			preloaded = { name, detail: await fetchDetail(name) };
			await router.push({ path: `/processa/runs/${name}` });
		} catch (e) {
			turnErrors[name] = e.message || String(e);
		}
	}

	function goProblem(delta) {
		const problems = model.value ? model.value.problems : [];
		if (!problems.length) return;
		const from = problemIndex.value < 0 ? (delta > 0 ? -1 : 0) : problemIndex.value;
		problemIndex.value = (from + delta + problems.length) % problems.length;
		select(problems[problemIndex.value].target);
	}

	function onKey(event) {
		const typing =
			["INPUT", "TEXTAREA", "SELECT"].includes(event.target.tagName) ||
			event.target.isContentEditable;
		if (
			typing ||
			event.key.toLowerCase() !== "e" ||
			event.ctrlKey ||
			event.metaKey ||
			event.altKey
		)
			return;
		goProblem(event.shiftKey ? -1 : 1);
	}

	function watchRun(name) {
		if (watchedRun) realtime.unsubscribe("AI Agent Run", watchedRun);
		watchedRun = name || "";
		if (watchedRun) realtime.subscribe("AI Agent Run", watchedRun);
	}

	function onRunStep(message) {
		if (message.run === route.params.run) load(true);
	}

	// A socket that reconnects has left the run's room.
	function rejoinRun() {
		if (watchedRun) realtime.subscribe("AI Agent Run", watchedRun);
	}

	function pollRunningRun() {
		if (detail.value && detail.value.run.status === "Running" && !loading.value) load(true);
	}

	watch(
		() => route.params.run,
		(name) => {
			if (!name) return;
			watchRun(name);
			problemIndex.value = -1;
			showOverview();
			if (preloaded && preloaded.name === name) {
				detail.value = preloaded.detail;
				preloaded = null;
				selectDefault();
			} else {
				load();
			}
		},
	);

	onMounted(() => {
		realtime.on(RUN_STEP_EVENT, onRunStep);
		realtime.on("connect", rejoinRun);
		window.addEventListener("keydown", onKey);
		runningPoll = setInterval(pollRunningRun, RUNNING_POLL_MS);
		watchRun(route.params.run);
		load();
	});

	onBeforeUnmount(() => {
		realtime.off(RUN_STEP_EVENT, onRunStep);
		realtime.off("connect", rejoinRun);
		window.removeEventListener("keydown", onKey);
		clearInterval(runningPoll);
		watchRun("");
	});

	return {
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
	};
}
