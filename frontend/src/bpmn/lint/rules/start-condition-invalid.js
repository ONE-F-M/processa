/** Flags a start condition that does not parse or names a field its trigger DocType lacks; warns only, never blocks deploy. */

import { startConditionResult } from "../startConditionState.js";

export default function () {
	function check(node, reporter) {
		const { doctype, error, unknown_names: unknownNames = [] } = startConditionResult(node) || {};
		if (error) {
			reporter.report(node.id, `Start condition is not a valid expression: ${error}.`);
		}
		for (const name of unknownNames) {
			reporter.report(node.id, `Start condition uses ${name}, which is not a field of ${doctype}.`);
		}
	}

	return { check };
}
