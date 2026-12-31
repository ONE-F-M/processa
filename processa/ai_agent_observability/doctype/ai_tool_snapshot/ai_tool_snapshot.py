# Copyright (c) 2026, one-fm and contributors
# For license information, please see license.txt
"""The tools some run was offered, stored once per distinct list and named by its hash."""

from frappe.model.document import Document


class AIToolSnapshot(Document):
	# begin: auto-generated types
	# This code is auto-generated. Do not modify anything in this block.

	from typing import TYPE_CHECKING

	if TYPE_CHECKING:
		from frappe.types import DF

		agent_configuration: DF.Link | None
		first_seen_at: DF.Datetime | None
		tool_count: DF.Int
		tools: DF.LongText | None
		tools_hash: DF.Data
	# end: auto-generated types
	pass
