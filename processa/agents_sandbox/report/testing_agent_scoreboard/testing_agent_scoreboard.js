frappe.query_reports["Testing Agent Scoreboard"] = {
	filters: [
		{
			fieldname: "days",
			label: __("Last N Days"),
			fieldtype: "Int",
			default: 30,
		},
		{
			fieldname: "repository",
			label: __("Repository"),
			fieldtype: "Data",
		},
	],
};
