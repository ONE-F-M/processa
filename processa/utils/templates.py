# Copyright (c) 2026, one-fm and contributors
"""Jinja rendering for text that comes from maps, emails and connectors: only the functions listed here can run."""

from datetime import date, datetime, timedelta
from decimal import Decimal

import frappe
from frappe import _
from frappe.model.base_document import BaseDocument
from frappe.utils.jinja import get_jinja_hooks, set_filters
from jinja2 import DebugUndefined, TemplateError, TemplateSyntaxError, nodes
from jinja2.runtime import LoopContext, Macro
from jinja2.sandbox import SandboxedEnvironment, SecurityError, safe_range
from jinja2.utils import Cycler, Joiner, Namespace

APPROVED = (
	"_",
	"frappe.db.get_value",
	"frappe.utils.fmt_money",
	"frappe.utils.format_date",
	"frappe.utils.format_datetime",
	"frappe.utils.formatdate",
	"frappe.utils.get_url",
	"frappe.utils.get_url_to_form",
	"frappe.utils.now",
	"frappe.utils.now_datetime",
	"frappe.utils.nowdate",
)
# Document methods a template may call: both only read the record it was given.
DOC_METHODS = ("get", "get_formatted")
_PLAIN_TYPES = (str, int, float, Decimal, list, tuple, dict, set, date, datetime, timedelta, LoopContext, Cycler)
_SAFE_GLOBALS = (range, safe_range, dict, Namespace, Cycler, Joiner)


class ApprovedEnvironment(SandboxedEnvironment):
	"""A Jinja sandbox that calls only approved functions, plain-value methods and macros."""

	def __init__(self, **options):
		super().__init__(**options)
		set_filters(self)
		methods, filters = get_jinja_hooks()
		self.globals.update(methods or {})
		self.filters.update(filters or {})
		namespace = _namespace()
		self.globals["frappe"] = namespace
		self.globals["_"] = _
		self.approved = {
			_,
			*(methods or {}).values(),
			namespace.db.get_value,
			*namespace.utils.values(),
		}

	def is_safe_callable(self, obj) -> bool:
		if isinstance(obj, Macro) or obj in _SAFE_GLOBALS or (callable(obj) and _hashable(obj) in self.approved):
			return True
		owner = getattr(obj, "__self__", None)
		if isinstance(owner, BaseDocument):
			return obj.__name__ in DOC_METHODS
		return isinstance(owner, _PLAIN_TYPES) and super().is_safe_callable(obj)


def render_template(text: str, context: dict | None = None) -> str:
	"""Render a map, email or connector template."""
	if not text:
		return ""
	environment = ApprovedEnvironment(undefined=DebugUndefined)
	try:
		# The caller's own "frappe" entry never reaches the template.
		return environment.from_string(text).render(
			{key: value for key, value in (context or {}).items() if key != "frappe"}
		)
	except TemplateError as error:
		if isinstance(error, SecurityError):
			frappe.log_error(title="Template call refused", message=f"{error}\n\n{text}")
		frappe.throw(
			title=_("Jinja Template Error"),
			msg=f"<pre>{frappe.utils.escape_html(text)}</pre><pre>{frappe.utils.escape_html(str(error))}</pre>",
		)


def refused_calls(text: str) -> list[str]:
	"""The calls in a template that reach frappe or a document and are not approved."""
	try:
		tree = SandboxedEnvironment().parse(text)
	except TemplateSyntaxError:
		return []
	refused = []
	for call in tree.find_all(nodes.Call):
		parts, node = [], call.node
		while isinstance(node, nodes.Getattr):
			parts.append(node.attr)
			node = node.node
		if not isinstance(node, nodes.Name) or not parts:
			continue
		name = ".".join([node.name, *reversed(parts)])
		if (node.name == "frappe" and name not in APPROVED) or (
			node.name in ("doc", "instance") and len(parts) == 1 and parts[0] not in DOC_METHODS
		):
			refused.append(name)
	return refused


def _hashable(obj):
	return obj if type(obj).__hash__ else None


def _namespace():
	"""The frappe object a template sees; a preview also checks the user may read what it looks up."""

	def get_value(doctype, filters=None, fieldname="name", as_dict=False):
		if frappe.flags.template_preview:
			frappe.has_permission(
				doctype, "read", doc=filters if isinstance(filters, str) else None, throw=True
			)
		return frappe.db.get_value(doctype, filters, fieldname, as_dict=as_dict)

	utils = [name.removeprefix("frappe.utils.") for name in APPROVED if name.startswith("frappe.utils.")]
	return frappe._dict(
		db=frappe._dict(get_value=get_value),
		session=frappe._dict(user=frappe.session.user),
		utils=frappe._dict({name: getattr(frappe.utils, name) for name in utils}),
	)
