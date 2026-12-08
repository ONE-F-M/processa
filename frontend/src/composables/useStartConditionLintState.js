import { frappeRequest } from "frappe-ui";

import {
	hasStartConditionResult,
	startCondition,
	storeStartConditionResults,
} from "@/bpmn/lint/startConditionState.js";

const RELINT_DELAY_MS = 800;

/** Asks the server about unchecked start conditions, or all with refresh; true when any answer arrived. */
export async function loadStartConditionResults(found, { refresh = false } = {}) {
	const unchecked = ({ doctype, condition }) => !hasStartConditionResult(doctype, condition);
	const wanted = refresh ? found : found.filter(unchecked);
	if (!wanted.length) {
		return false;
	}
	const answers = await frappeRequest({
		url: "/api/method/processa.api.lookups.check_start_conditions",
		method: "GET",
		params: { conditions: JSON.stringify(wanted) },
	});
	storeStartConditionResults(wanted, answers);
	return true;
}

function startConditions(modeler) {
	return modeler
		.get("elementRegistry")
		.getAll()
		.map((element) => startCondition(element.businessObject))
		.filter(Boolean);
}

/** Keeps the start condition lint current: every condition on import, new ones after edits. */
export function watchStartConditionLint(modeler) {
	const eventBus = modeler.get("eventBus");
	const linting = modeler.get("linting");
	let timer = null;

	async function refresh(refreshAll) {
		try {
			if (await loadStartConditionResults(startConditions(modeler), { refresh: refreshAll })) {
				linting.update();
			}
		} catch {
			// A user who cannot edit process models gets no answers, so the rule stays quiet.
		}
	}

	// A map opened again asks again, so a field added to a DocType since the last check is known.
	eventBus.on("import.done", () => refresh(true));
	eventBus.on("commandStack.changed", () => {
		clearTimeout(timer);
		timer = setTimeout(() => refresh(false), RELINT_DELAY_MS);
	});
}
