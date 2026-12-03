import { frappeRequest } from "frappe-ui";

import {
	hasStartConditionResult,
	startCondition,
	storeStartConditionResults,
} from "@/bpmn/lint/startConditionState.js";

const RELINT_DELAY_MS = 800;

/** Asks the server about start conditions it has not checked yet; true when any answer arrived. */
export async function loadStartConditionResults(found) {
	const wanted = found.filter(({ doctype, condition }) => !hasStartConditionResult(doctype, condition));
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

	async function refresh() {
		try {
			if (await loadStartConditionResults(startConditions(modeler))) {
				linting.update();
			}
		} catch {
			// A user who cannot edit process models gets no answers, so the rule stays quiet.
		}
	}

	eventBus.on("import.done", refresh);
	eventBus.on("commandStack.changed", () => {
		clearTimeout(timer);
		timer = setTimeout(refresh, RELINT_DELAY_MS);
	});
}
