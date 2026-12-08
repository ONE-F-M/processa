"""The fast Testing Agent actions (answered in one round trip by the sandbox Job session) and what each takes."""

# Fast spec tools exist only in a sandbox Job session (the HTTP /tool_call path does not know them). A page capture can take
# up to 60 seconds in the sandbox, so its answer is waited for longer than the 60 seconds every other fast tool gets.
SPEC_TOOL_ACTIONS = frozenset({
	"write_spec", "browser_snapshot", "trigger_job", "seed_docs", "seed_context", "call_method", "get_value", "model_mode",
	"load_process_map", "run_patch",
})

# The fast actions a map can call as a connector operation: what each takes besides the shared fields. A list or object may
# arrive as JSON text, since a map field is text.
FAST_ACTION_ARGS = {
	"write_spec": ("file", "content"),
	"browser_snapshot": ("url", "role"),
	"trigger_job": ("method",),
	"seed_docs": ("docs",),
	"seed_context": ("doctypes",),
	"call_method": ("method", "kwargs", "role"),
	"get_value": ("doctype", "fields", "filters", "limit"),
	"model_mode": ("mode",),
}
# Arguments a map may leave empty: the sandbox has its own default for each (no kwargs, Administrator, no filter, 20 rows).
OPTIONAL_ARGS = {"call_method": frozenset({"kwargs", "role"}), "get_value": frozenset({"filters", "limit"})}
NEEDS_RUN_ID = frozenset(FAST_ACTION_ARGS) - {"trigger_job"}
JSON_ARGS = frozenset({"docs", "doctypes", "kwargs", "fields", "filters"})
