"""The Script Import Categories every site starts with, and the Application Manager role."""

import frappe

MODULE = "Module"
FUNCTION = "Frappe function"
BUILTIN = "Builtin"
SYNTAX = "Syntax"


def _rows(kind, *names, any_object=0):
	return [{"dotted_name": name, "kind": kind, "match_on_any_object": any_object} for name in names]


# Names in everyday use that change nothing outside the script's own data and documents.
SAFE_BUILTINS = (
	"str", "len", "isinstance", "bool", "dict", "list", "int", "float", "tuple", "frozenset", "bytes",
	"range", "any", "all", "enumerate", "next", "iter", "map", "filter", "zip", "sorted", "reversed", "sum",
	"max", "min", "abs", "round", "repr", "chr", "super", "Exception", "ValueError", "TypeError", "NameError",
	"KeyError", "IndexError", "OSError", "ImportError", "SyntaxError",
)
SAFE_FRAPPE = (
	"frappe.get_all", "frappe.get_cached_doc", "frappe.get_cached_value", "frappe.get_single",
	"frappe.db.get_single_value", "frappe.db.count", "frappe.get_meta", "frappe.get_roles",
	"frappe.has_permission", "frappe.msgprint", "frappe.bold", "frappe.log_error", "frappe.get_traceback",
	"frappe.get_message_log", "frappe.get_installed_apps", "frappe.defaults.get_global_default", "frappe._dict",
	"frappe.PermissionError", "frappe.ValidationError", "frappe.exceptions.DoesNotExistError",
	"frappe.model.default_fields", "frappe.model.table_fields", "frappe.model.child_table_fields",
	"frappe.model.optional_fields", "frappe.model.display_fieldtypes", "frappe.model.document.Document",
	"frappe.model.workflow.apply_workflow", "frappe.desk.form.assign_to.get", "frappe.desk.form.assign_to.add",
	"frappe.desk.form.assign_to.remove",
	"frappe.desk.doctype.notification_log.notification_log.enqueue_create_notification",
	"frappe.utils.strip_html", "frappe.utils.escape_html", "frappe.utils.to_markdown", "frappe.utils.md_to_html",
	"frappe.utils.today", "frappe.utils.now", "frappe.utils.add_to_date", "frappe.utils.get_datetime",
	"frappe.utils.get_time", "frappe.utils.time_diff_in_seconds", "frappe.utils.format_datetime",
	"frappe.utils.get_year_start", "frappe.utils.get_url", "frappe.utils.get_url_to_form",
	"frappe.utils.get_fullname", "frappe.utils.sbool", "frappe.utils.pdf.get_pdf",
	"frappe.utils.add_months", "frappe.utils.add_years", "frappe.utils.date_diff", "frappe.utils.month_diff",
	"frappe.utils.time_diff_in_hours", "frappe.utils.get_first_day", "frappe.utils.get_last_day",
	"frappe.utils.formatdate", "frappe.utils.format_date", "frappe.utils.get_date_str",
	"frappe.utils.get_datetime_in_timezone", "frappe.utils.convert_utc_to_system_timezone",
	"frappe.utils.get_link_to_form", "frappe.utils.urlencode", "frappe.utils.sha256_hash",
	"frappe.utils.validate_email_address", "frappe.utils.fmt_money",
	"frappe.utils.html_utils.unescape_html", "frappe.utils.user.get_users_with_role", "frappe.generate_hash",
	"frappe.format", "frappe.unscrub", "frappe.form_dict.get", "frappe.get_value", "frappe.db.get_values",
	"frappe.db.get_list", "frappe.db.has_column", "frappe.defaults.get_user_default", "frappe.defaults.get_defaults",
	"frappe.DoesNotExistError", "frappe.QueryDeadlockError", "frappe.query_builder.DocType",
	"frappe.query_builder.Field", "frappe.query_builder.Case", "frappe.query_builder.functions",
)
# Method names of text, collections, dates, patterns, documents and queries; "set" also covers the builtin.
SAFE_METHODS = (
	"get", "strip", "lstrip", "rstrip", "split", "rsplit", "splitlines", "partition", "rpartition", "join",
	"format", "lower", "upper", "title", "startswith", "endswith", "removeprefix", "removesuffix", "replace",
	"find", "rfind", "index", "encode", "decode", "zfill", "isdigit", "isupper", "append", "extend", "add",
	"update", "pop", "remove", "discard", "clear", "setdefault", "items", "keys", "values", "fromkeys", "sort",
	"reverse", "search", "match", "sub", "findall", "finditer", "group", "groups", "start", "end",
	"date", "isoformat", "strftime", "total_seconds", "astimezone", "utcnow", "insert", "save", "submit",
	"reload", "delete", "as_dict", "set", "add_comment", "check_permission", "has_field", "get_field",
	"get_table_fields", "get_label", "get_content", "set_new_name", "select", "where", "groupby", "on",
	"isin", "notin", "as_", "run",
	"left_join", "inner_join", "orderby", "distinct", "count", "having", "limit", "columns", "between", "like",
	"isnull", "isnotnull", "when", "weekday", "isoweekday", "isocalendar", "issubset", "isascii",
	"most_common", "ratio", "hexdigest", "cancel", "get_url", "is_new", "has_value_changed",
	"get_doc_before_save", "load_doc_before_save",
)

CATEGORIES = [
	{
		"category_name": "Python basics",
		"allowed_by_default": 1,
		"description": "Standard library modules that only work on data in memory.",
		"names": _rows(
			MODULE,
			"json",
			"re",
			"datetime",
			"time",
			"math",
			"decimal",
			"collections",
			"itertools",
			"functools",
			"textwrap",
			"uuid",
			"hashlib",
			"base64",
			"html",
			"copy",
			"typing",
			"dataclasses",
			"enum",
			"string",
			"difflib",
			"csv",
			"unicodedata",
			"urllib.parse",
		),
	},
	{
		"category_name": "Frappe records",
		"allowed_by_default": 1,
		"description": "Reading and writing documents through the Frappe API, which checks permissions.",
		"names": _rows(
			FUNCTION,
			"frappe.get_doc",
			"frappe.new_doc",
			"frappe.get_list",
			"frappe.db.get_value",
			"frappe.db.exists",
			"frappe.qb",
			"frappe.throw",
			"frappe._",
			"frappe.session.user",
			*SAFE_FRAPPE,
		),
	},
	{
		"category_name": "Frappe helpers",
		"allowed_by_default": 1,
		"description": "Frappe conversion and date helpers with no side effects.",
		"names": _rows(
			FUNCTION,
			"frappe.utils.flt",
			"frappe.utils.cint",
			"frappe.utils.cstr",
			"frappe.utils.getdate",
			"frappe.utils.add_days",
			"frappe.utils.nowdate",
			"frappe.utils.now_datetime",
			"frappe.parse_json",
			"frappe.as_json",
			"frappe.scrub",
		),
	},
	{
		"category_name": "Language features",
		"allowed_by_default": 1,
		"description": "Python constructs and builtins that ordinary scripts use.",
		"names": _rows(SYNTAX, "def", "lambda", "while", "class")
		+ _rows(BUILTIN, "hasattr", "type", "id", "classmethod", "staticmethod", *SAFE_BUILTINS),
	},
	{
		"category_name": "Object methods",
		"allowed_by_default": 1,
		"description": "Method names scripts may call on text, collections, dates, documents and queries.",
		"names": _rows(FUNCTION, *SAFE_METHODS, any_object=1),
	},
	{
		"category_name": "Scripts on this map",
		"allowed_by_default": 1,
		"description": "import_script for a library Server Script on the same process.",
		"names": _rows(BUILTIN, "import_script"),
	},
	{
		"category_name": "Processa backend",
		"allowed_by_default": 0,
		"description": "Processa's own Python code and the workflow engine underneath it.",
		"sanctioned_alternative": "A Server Script tool or BPMN Connector operation that does the same job.",
		"names": _rows(MODULE, "processa", "SpiffWorkflow"),
	},
	{
		"category_name": "ONE FM apps",
		"allowed_by_default": 0,
		"description": "Python code of the other apps on the bench.",
		"sanctioned_alternative": "The Frappe API on the DocTypes those apps own.",
		"names": _rows(MODULE, "one_fm", "onefm_mcp", "erpnext", "hrms"),
	},
	{
		"category_name": "Installed third-party",
		"allowed_by_default": 0,
		"description": "Packages installed on the bench, listed one by one.",
		"names": _rows(MODULE, "dateutil", "bs4", "yaml", "pytz", "cloudscraper", "praw", "feedparser"),
	},
	{
		"category_name": "Network",
		"allowed_by_default": 0,
		"description": "Anything that sends data off the site: HTTP, sockets and the Frappe request helpers. "
		"Use a BPMN Connector operation where one exists.",
		"sanctioned_alternative": "A BPMN Connector operation, or frappe.integrations.utils.make_post_request with approval.",
		"names": _rows(
			MODULE,
			"requests",
			"httpx",
			"aiohttp",
			"urllib.request",
			"urllib3",
			"http.client",
			"socket",
			"ssl",
			"websocket",
			"ftplib",
			"telnetlib",
		)
		+ _rows(
			FUNCTION,
			"frappe.integrations.utils.make_get_request",
			"frappe.integrations.utils.make_post_request",
			"frappe.integrations.utils.make_put_request",
			"frappe.integrations.utils.make_request",
			"frappe.utils.get_request_session",
		),
	},
	{
		"category_name": "Email and notifications",
		"allowed_by_default": 0,
		"description": "Sending mail and pushing messages to browsers.",
		"sanctioned_alternative": "A Notification or an Email step on the map.",
		"names": _rows(FUNCTION, "frappe.sendmail", "frappe.publish_realtime")
		+ _rows(MODULE, "smtplib", "imaplib", "poplib"),
	},
	{
		"category_name": "Database direct",
		"allowed_by_default": 0,
		"description": "Writes and SQL that skip document validation and permissions.",
		"sanctioned_alternative": "frappe.get_doc and doc.save, or frappe.qb for reads.",
		"names": _rows(
			FUNCTION,
			"frappe.db.sql",
			"frappe.db.sql_ddl",
			"frappe.db.multisql",
			"frappe.db.set_value",
			"frappe.db.delete",
			"frappe.db.commit",
			"frappe.db.bulk_insert",
		)
		+ _rows(FUNCTION, "sql", "db_set", any_object=1)
		+ _rows(SYNTAX, "destructive_sql"),
	},
	{
		"category_name": "Concurrency",
		"allowed_by_default": 0,
		"description": "Threads, processes and background jobs started from a script.",
		"sanctioned_alternative": "A timer or a separate step on the map.",
		"names": _rows(MODULE, "asyncio", "threading", "concurrent", "multiprocessing")
		+ _rows(FUNCTION, "frappe.enqueue"),
	},
	{
		"category_name": "Shell and processes",
		"allowed_by_default": 0,
		"description": "The operating system, the interpreter and shell commands.",
		"names": _rows(MODULE, "os", "sys", "subprocess", "signal", "pty", "atexit", "platform", "webbrowser")
		+ _rows(FUNCTION, "frappe.utils.execute_in_shell"),
	},
	{
		"category_name": "Files on the server",
		"allowed_by_default": 0,
		"description": "Reading and writing files on the server's disk.",
		"sanctioned_alternative": "The File DocType.",
		"names": _rows(BUILTIN, "open")
		+ _rows(MODULE, "io", "pathlib", "shutil", "tempfile", "glob")
		+ _rows(FUNCTION, "frappe.get_site_path"),
	},
	{
		"category_name": "Dynamic code and reflection",
		"allowed_by_default": 0,
		"description": "Running code built from text and reaching objects by name. "
		"A script approved for this category can reach anything, because the check cannot see through it.",
		"names": _rows(
			BUILTIN,
			"exec",
			"eval",
			"compile",
			"__import__",
			"getattr",
			"setattr",
			"delattr",
			"globals",
			"locals",
			"vars",
			"dir",
		)
		+ _rows(
			MODULE,
			"importlib",
			"pkgutil",
			"types",
			"inspect",
			"dis",
			"gc",
			"traceback",
			"pickle",
			"marshal",
			"shelve",
			"dill",
			"cloudpickle",
			"ast",
			"builtins",
			"runpy",
			"code",
			"codeop",
			"timeit",
			"pdb",
			"bdb",
			"operator",
			"ctypes",
			"cffi",
			"mmap",
		)
		+ _rows(FUNCTION, "frappe.get_attr", "frappe.get_module", "frappe.call", "frappe.safe_eval")
		+ _rows(SYNTAX, "dunder_attribute", "dunder_subscript", "import_star"),
	},
	{
		"category_name": "Secrets",
		"allowed_by_default": 0,
		"description": "Site configuration, passwords and environment variables.",
		"names": _rows(
			FUNCTION,
			"frappe.conf",
			"frappe.local.conf",
			"frappe.get_site_config",
			"frappe.get_common_site_config",
			"frappe.get_conf",
			"frappe.utils.password.get_decrypted_password",
		)
		+ _rows(FUNCTION, "get_password", any_object=1)
		+ _rows(MODULE, "os.environ"),
	},
	{
		"category_name": "Identity and permissions",
		"allowed_by_default": 0,
		"description": "Acting as another user, granting roles and skipping permission checks.",
		"names": _rows(FUNCTION, "frappe.flags", "frappe.set_user", "frappe.cache")
		+ _rows(FUNCTION, "ignore_permissions", "add_roles", "db_update", any_object=1)
		+ _rows(SYNTAX, "permission_kwarg", "session_write"),
	},
	{
		"category_name": "Size limits",
		"allowed_by_default": 0,
		"description": "Multiplying by a constant above the threshold, which can exhaust memory.",
		"threshold": 50000,
		"names": _rows(SYNTAX, "large_multiplication"),
	},
]


def add_safe_names():
	"""Add each safe name that no category lists yet to its starting category."""
	listed = set(frappe.get_all("Script Import Category Name", pluck="dotted_name"))
	safe = {*SAFE_BUILTINS, *SAFE_FRAPPE, *SAFE_METHODS}
	for category in CATEGORIES:
		new = [row for row in category["names"] if row["dotted_name"] in safe - listed]
		if not new:
			continue
		if not frappe.db.exists("Script Import Category", category["category_name"]):
			frappe.get_doc({"doctype": "Script Import Category", **category, "names": new}).insert()
			continue
		doc = frappe.get_doc("Script Import Category", category["category_name"])
		doc.extend("names", new)
		doc.save()


def seed_script_import_categories():
	"""Create the role and each category that does not exist yet; existing categories are left as they are."""
	if not frappe.db.exists("Role", "Application Manager"):
		frappe.get_doc({"doctype": "Role", "role_name": "Application Manager", "desk_access": 1}).insert()
	for category in CATEGORIES:
		if not frappe.db.exists("Script Import Category", category["category_name"]):
			frappe.get_doc({"doctype": "Script Import Category", **category}).insert()
