"""The Testing Agent's newer tools are offered to its agents and run: two gaps left by the patches that added them.

1. They wrote the tools into the "Testing Agent v1" map's XML and never recompiled. A live run reads the compiled copy, so the agents
   were offered only the tools that were there before: no load_process_map, model_mode, call_method, get_value, run_pr_tests or run_patch.
2. Five of the tool scripts (Call Method, Get Value, Load Process Map, Model Mode, Run Patch) read git_branch from the model's
   arguments with no fallback. The map has no such variable, only base_branch, so every call was refused. The older scripts
   already fall back to base_branch (sandbox_tools_fall_back_to_base_branch), and this gives these the same."""

import frappe

from processa.agents_sandbox.sandbox.map_tools import MAP_NAME

OLD = 'git_branch = (task_data.get("git_branch") or "").strip()'
NEW = 'git_branch = (task_data.get("git_branch") or task_data.get("base_branch") or "").strip()'


def with_fallback(script: str) -> str:
	"""The script with its git_branch line falling back to base_branch; one that already does is returned as it is."""
	return script.replace(OLD, NEW)


def execute():
	for name in frappe.get_all("Server Script", filters={"script": ["like", "%" + OLD + "%"]}, pluck="name"):
		script = frappe.db.get_value("Server Script", name, "script")
		frappe.db.set_value("Server Script", name, "script", with_fallback(script))
	if not frappe.db.exists("BPMN Process Model", MAP_NAME):
		return
	from processa.api.deploy import compile_process_model

	try:
		compile_process_model(MAP_NAME)
	except Exception:
		frappe.log_error(title="testing_agent_new_tools_are_offered_and_run: recompile failed", message=frappe.get_traceback())
