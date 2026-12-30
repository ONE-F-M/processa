const KEY = "processa_instance_list_state"

export function loadInstanceListState(storage = window.sessionStorage) {
	try {
		const parsed = JSON.parse(storage.getItem(KEY))
		return parsed && typeof parsed === "object" ? parsed : {}
	} catch {
		return {}
	}
}

export function saveInstanceListState(state, storage = window.sessionStorage) {
	try {
		storage.setItem(KEY, JSON.stringify(state))
	} catch {
		// Storage is unavailable (private mode or quota); filters just are not retained.
	}
}

// The list route for one process model, as the editor's "View Process Instances" opens it.
export function instancesRouteFor(processModel) {
	return { name: "InstanceList", query: { process_model: processModel } }
}

// A process_model in the URL starts a fresh list showing every instance of that model;
// without one the list resumes the saved state.
export function initialInstanceListState(saved, query = {}) {
	const processModel = query.process_model
	if (typeof processModel === "string" && processModel) return { processModel }
	return saved
}
