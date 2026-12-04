frappe.query_reports["CA Report"] = {
	filters: [
		{
			fieldname: "module_enrolment_key",
			label: __("Module Enrolment Key"),
			fieldtype: "Link",
			options: "Module Enrolment Key",
			reqd: 1,
		},
	],
};