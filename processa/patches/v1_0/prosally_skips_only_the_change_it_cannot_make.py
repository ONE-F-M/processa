"""ProsAlly skips only the change it cannot make, and can take the default mark off a path."""

import frappe

from processa.patches.v1_0.prosally_scope_modify_to_subprocess import apply_edits

LIBRARY_EDITS = (
	(
		'def apply_operations(ir: dict, operations: list) -> tuple[dict | None, str]:\n\t"""(ir with every operation applied, "") or (None, which operation failed and why); ir itself never changes.\n\n\tA lane an operation gives by name is replaced by its id in that operation."""\n\timport copy\n\n\tedited = copy.deepcopy(ir)\n\tfor number, operation in enumerate(operations, 1):\n\t\tproblem = (\n\t\t\t_apply(edited, operation) if isinstance(operation, dict) else frappe._("it is not an operation")\n\t\t)\n\t\tif problem:\n\t\t\treturn None, frappe._(\'Change {0} ({1} "{2}") could not be made: {3}.\').format(\n\t\t\t\tnumber,\n\t\t\t\toperation.get("op", "") if isinstance(operation, dict) else "",\n\t\t\t\t_label(operation),\n\t\t\t\tproblem,\n\t\t\t)\n\treturn edited, ""\n',
		'def apply_operations(ir: dict, operations: list) -> tuple[dict | None, str]:\n\t"""(ir with the operations that can be made applied, one plain line for each that was skipped).\n\n\tThe ir is None only when operations were given and none could be made; ir itself never changes."""\n\tedited, applied, skipped = apply_operations_partial(ir, operations)\n\tif operations and not applied:\n\t\treturn None, "\\n".join(skipped)\n\treturn edited, "\\n".join(skipped)\n\n\ndef apply_operations_partial(ir: dict, operations: list) -> tuple[dict, list, list[str]]:\n\t"""(ir with each operation that can be made applied, those operations, one plain line per skipped one).\n\n\tAn operation that cannot be made leaves the diagram as it was. A lane an operation gives by name is\n\treplaced by its id in that operation."""\n\timport copy\n\n\tedited = copy.deepcopy(ir)\n\tapplied, skipped = [], []\n\tfor operation in operations:\n\t\ttrial = copy.deepcopy(edited)\n\t\tproblem = (\n\t\t\t_apply(trial, operation) if isinstance(operation, dict) else frappe._("it is not an operation")\n\t\t)\n\t\tif problem:\n\t\t\tskipped.append(\n\t\t\t\tfrappe._("I skipped the change to {0}: {1}.").format(_label(edited, operation), problem)\n\t\t\t)\n\t\telse:\n\t\t\tedited = trial\n\t\t\tapplied.append(operation)\n\treturn edited, applied, skipped\n',
	),
	(
		'\t\t"set_condition": _set_condition,\n',
		'\t\t"set_condition": _set_condition,\n\t\t"remove_default": _remove_default,\n',
	),
	(
		'\tif not condition:\n\t\treturn frappe._("the condition is empty")\n',
		'\tif not condition and flow.get("default"):\n\t\treturn _remove_default(ir, operation)\n\tif not condition:\n\t\treturn frappe._("the condition is empty")\n',
	),
	(
		'def _ends_problem(',
		'def _remove_default(ir: dict, operation: dict) -> str:\n\tflow = _by_id(ir["flows"], operation.get("id"))\n\tif not flow:\n\t\treturn frappe._("there is no arrow with the id {0}").format(operation.get("id"))\n\tif not flow.get("default"):\n\t\treturn frappe._("it is not the default path")\n\tif not flow.get("condition"):\n\t\treturn frappe._("it needs a condition before it can stop being the default path")\n\tflow.pop("default")\n\treturn ""\n\n\ndef _ends_problem(',
	),
	(
		'def _label(operation) -> str:\n\treturn (\n\t\t(operation.get("name") or operation.get("id") or "")\n\t\tif isinstance(operation, dict)\n\t\telse str(operation)\n\t)\n',
		'def _label(ir: dict, operation) -> str:\n\t"""What the operation is about, in the names the diagram shows; never an id or an operation name."""\n\tif not isinstance(operation, dict):\n\t\treturn frappe._("a change")\n\tflow = _by_id(ir["flows"], operation.get("id"))\n\tif flow:\n\t\tsource, target = _by_id(ir["nodes"], flow["from"]), _by_id(ir["nodes"], flow["to"])\n\t\tif not (source and target and source.get("name") and target.get("name")):\n\t\t\treturn frappe._("a path")\n\t\tends = frappe._(\'from "{0}" to "{1}"\').format(source["name"], target["name"])\n\t\tif flow.get("name"):\n\t\t\treturn frappe._(\'the path "{0}" {1}\').format(flow["name"], ends)\n\t\treturn frappe._("the path {0}").format(ends)\n\tif operation.get("op") == "add":\n\t\tif operation.get("name"):\n\t\t\treturn frappe._(\'the new element "{0}"\').format(operation["name"])\n\t\treturn frappe._("a new element")\n\tnode = _by_id(ir["nodes"], operation.get("id"))\n\tif node:\n\t\tif node.get("name"):\n\t\t\treturn frappe._(\'the step "{0}"\').format(node["name"])\n\t\treturn frappe._("a step")\n\tlane = _by_id(ir["lanes"], operation.get("id"))\n\tif lane:\n\t\treturn frappe._(\'the lane "{0}"\').format(lane["name"])\n\treturn frappe._("a step, path or lane")\n',
	),
)
REPLY_EDITS = (
	(
		'\t\telif op == "set_condition" and operation.get("default") and target in defaults:',
		'\t\telif op == "remove_default" or (\n\t\t\top == "set_condition" and not operation.get("default") and not operation.get("condition")\n\t\t):\n\t\t\tlines.append(frappe._("Removed the default mark from {0}.").format(path(target)))\n\t\t\tdefaults.discard(target)\n\t\telif op == "set_condition" and operation.get("default") and target in defaults:',
	),
)
TOOL_EDITS = (
	(
		'        _ops_ir, _ops_failed = _ir_lib.apply_operations(_ops_base, _ops_reply["operations"])\n        if _ops_failed:\n            _early = [_o for _o in _ops_reply["operations"] if isinstance(_o, dict) and _o.get("op") == "add" and _o.get("type") != "sequenceFlow"]\n            _ops_ir, _ops_failed = _ir_lib.apply_operations(_ops_base, _early + [_o for _o in _ops_reply["operations"] if _o not in _early])\n        _skipped = [str(_s) for _s in _ops_reply.get("skipped") or [] if not (_replies.layout_asks(str(_s)) or "crossing" in str(_s).lower())]\n        _applied_ops = list(_ops_reply["operations"])\n',
		'        _ops_ir, _applied_ops, _not_made = _ir_lib.apply_operations_partial(_ops_base, _ops_reply["operations"])\n        if _not_made:\n            _early = [_o for _o in _ops_reply["operations"] if isinstance(_o, dict) and _o.get("op") == "add" and _o.get("type") != "sequenceFlow"]\n            _retry = _ir_lib.apply_operations_partial(_ops_base, _early + [_o for _o in _ops_reply["operations"] if _o not in _early])\n            if len(_retry[1]) > len(_applied_ops):\n                _ops_ir, _applied_ops, _not_made = _retry\n        _skipped = [str(_s) for _s in _ops_reply.get("skipped") or [] if not (_replies.layout_asks(str(_s)) or "crossing" in str(_s).lower())]\n        if _applied_ops:\n            _skipped = _skipped + _not_made\n        else:\n            _ops_ir, _ops_failed = None, " ".join(_not_made)\n',
	),
	(
		'            _fixed, _why = _ir_lib.apply_operations(ir_dict, _fix.get("operations") or [])\n            if _fixed:\n                _applied_ops = _applied_ops + (_fix.get("operations") or [])\n            raw = json.dumps(_fixed or ir_dict)\n',
		'            _fixed, _done, _why = _ir_lib.apply_operations_partial(ir_dict, _fix.get("operations") or [])\n            _applied_ops = _applied_ops + _done\n            raw = json.dumps(_fixed)\n',
	),
	(
		' Name the step or arrow as it appears on the diagram, or say the change another way.',
		' Say the change another way.',
	),
)

# Skip reasons that showed an id, a type code or an operation name. Several occur more than once.
REASONS = (
	('frappe._("it is not one of {0}").format(", ".join(_operations()))', 'frappe._("it is not a change I can make")'),
	('frappe._("it is not an operation")', 'frappe._("it is not a change I can make")'),
	(
		'frappe._("the new element needs an id that is not used yet")',
		'frappe._("it clashes with something already on the diagram")',
	),
	(
		'frappe._("{0} is not a kind of element the diagram can hold").format(kind)',
		'frappe._("the diagram cannot hold that kind of element")',
	),
	(
		'frappe._("{0} is not a kind of step the diagram can hold").format(kind)',
		'frappe._("the diagram cannot hold that kind of step")',
	),
	(
		'frappe._("there is no arrow with the id {0}").format(operation.get("id"))',
		'frappe._("that arrow is not on the diagram")',
	),
	(
		'frappe._("there is no step with the id {0}").format(operation.get("id"))',
		'frappe._("that step is not on the diagram")',
	),
	(
		'frappe._("an arrow can only join steps on the diagram, and {0} is not one").format(end)',
		'frappe._("an arrow can only join steps that are on the diagram")',
	),
	(
		'frappe._("there is no step, arrow or lane called {0} on the diagram").format(element_id)',
		'frappe._("it is not on the diagram")',
	),
	(
		'frappe._("{0} is not one of the diagram\'s lanes: {1}").format(\n\t\t\toperation.get("lane"), ',
		'frappe._("that lane is not on the diagram, whose lanes are {0}").format(\n\t\t\t',
	),
)

# The tool calls what the library adds, so the library is edited first and checked.
EDITS = (
	("ProsAlly: Lib IR", LIBRARY_EDITS, "def apply_operations_partial"),
	("ProsAlly: Lib Replies", REPLY_EDITS, 'op == "remove_default"'),
	("ProsAlly – Tool Modify Process v2", TOOL_EDITS, "apply_operations_partial"),
)


def execute():
	for script, edits, marker in EDITS:
		if frappe.db.exists("Server Script", script):
			apply_edits("Server Script", script, "script", edits, marker)
	if frappe.db.exists("Server Script", "ProsAlly: Lib IR"):
		_plain_reasons()


def _plain_reasons() -> None:
	doc = frappe.get_doc("Server Script", "ProsAlly: Lib IR")
	text = doc.script
	for old, new in REASONS:
		text = text.replace(old, new)
	if text != doc.script:
		doc.script = text
		doc.save(ignore_permissions=True)
