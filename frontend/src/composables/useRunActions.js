import { frappeRequest } from "frappe-ui";
import { computed, ref } from "vue";
import { useCurrentUser } from "@/composables/useCurrentUser";
import { atifFile } from "@/utils/runAtif";

const FACTORY = "processa.ai_agent_evals.eval_case_factory";

// The header actions of the Run page; a failed action reports beside its button and leaves the run on screen.
export function useRunActions(detail, model) {
	const { currentRoles } = useCurrentUser();
	const busy = ref("");
	const actionError = ref("");
	const createdExampleFor = ref("");
	const run = computed(() => (detail.value ? detail.value.run : null));
	const isSystemManager = computed(() => currentRoles.value.includes("System Manager"));
	const canCreateCase = computed(
		() => !busy.value && Boolean(run.value) && ["Success", "Error"].includes(run.value.status),
	);
	const canCreateExample = computed(
		() =>
			!busy.value &&
			Boolean(run.value) &&
			run.value.status === "Success" &&
			Boolean(run.value.agent_configuration),
	);

	async function call(action, method) {
		busy.value = action;
		actionError.value = "";
		try {
			return await frappeRequest({
				url: `${FACTORY}.${method}`,
				method: "POST",
				params: { run_name: run.value.name },
			});
		} catch (e) {
			actionError.value = e.message || String(e);
			return null;
		} finally {
			busy.value = "";
		}
	}

	async function createEvalCase() {
		const name = await call("case", "create_eval_case_from_run");
		if (name) window.open(`/app/ai-eval-case/${name}`, "_blank");
	}

	async function createExample() {
		const result = await call("example", "create_example_from_run");
		if (result) createdExampleFor.value = result.configuration;
	}

	function downloadAtif() {
		const url = URL.createObjectURL(
			new Blob([atifFile(model.value)], { type: "application/jsonl" }),
		);
		const link = document.createElement("a");
		link.href = url;
		link.download = `${run.value.name}.atif.jsonl`;
		link.click();
		URL.revokeObjectURL(url);
	}

	async function copyText(text) {
		actionError.value = "";
		try {
			await navigator.clipboard.writeText(text);
		} catch (e) {
			actionError.value = `Could not copy: ${e.message || e}`;
		}
	}

	function copyRunId() {
		return copyText(run.value.name);
	}

	return {
		actionError,
		createdExampleFor,
		isSystemManager,
		canCreateCase,
		canCreateExample,
		createEvalCase,
		createExample,
		downloadAtif,
		copyRunId,
		copyText,
	};
}
