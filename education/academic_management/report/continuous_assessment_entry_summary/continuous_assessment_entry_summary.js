frappe.query_reports["Continuous Assessment Entry Summary"] = {
    filters: [
        {
            fieldname: "module_enrolment_key",
            label: __("Module Enrolment Key"),
            fieldtype: "Data",
            width: 240,
        },
        {
            fieldname: "tutor",
            label: __("Tutor"),
            fieldtype: "Link",
            options: "Instructor",
            width: 160,
        },
    ],
};