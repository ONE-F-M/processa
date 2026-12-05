import { ref } from "vue"
import { frappeRequest } from "frappe-ui"
import { serverMessage } from "@/utils/serverMessage"

// Delegated-task progress of an Orchestrator run (processa.api.instances.get_orchestrator_progress).
// `progress` is {} when the run has no delegated task; `error` holds the server message on failure.
export function useOrchestratorProgress() {
	const progress = ref({})
	const loading = ref(false)
	const error = ref("")

	async function loadProgress(instanceName) {
		loading.value = true
		error.value = ""
		try {
			const res = await frappeRequest({
				url: "/api/method/processa.api.instances.get_orchestrator_progress",
				method: "POST",
				params: { instance_name: instanceName },
			})
			progress.value = res || {}
		} catch (e) {
			progress.value = {}
			error.value = serverMessage(e)
		} finally {
			loading.value = false
		}
	}

	return { progress, loading, error, loadProgress }
}
