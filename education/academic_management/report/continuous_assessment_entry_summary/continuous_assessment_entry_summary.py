import frappe
from frappe import _


def execute(filters=None):
    filters = filters or {}
    columns = get_columns(filters)
    data = get_data(filters, columns)
    return columns, data


def get_components(filters):
    """Return distinct assessment components matching the filters, ordered."""
    conditions = ["cae.docstatus = 1"]
    values = {}

    if filters.get("module_enrolment_key"):
        conditions.append("cae.module_enrolment_key = %(module_enrolment_key)s")
        values["module_enrolment_key"] = filters["module_enrolment_key"]

    if filters.get("tutor"):
        conditions.append("cae.tutor = %(tutor)s")
        values["tutor"] = filters["tutor"]

    where_clause = " AND ".join(conditions)

    rows = frappe.db.sql(
        f"""
        SELECT DISTINCT cae.assessment_component
        FROM `tabContinuous Assessment Entry` cae
        WHERE {where_clause}
          AND cae.assessment_component IS NOT NULL
          AND cae.assessment_component != ''
        ORDER BY cae.assessment_component
        """,
        values,
        as_dict=True,
    )
    return [r.assessment_component for r in rows]


def get_columns(filters):
    columns = [
        {
            "label": _("Student"),
            "fieldname": "student",
            "fieldtype": "Link",
            "options": "Student",
            "width": 140,
        },
        {
            "label": _("Student Name"),
            "fieldname": "student_name",
            "fieldtype": "Data",
            "width": 180,
        },
        {
            "label": _("Programme"),
            "fieldname": "programme",
            "fieldtype": "Link",
            "options": "Programme",
            "width": 150,
        },
        {
            "label": _("Module"),
            "fieldname": "module",
            "fieldtype": "Link",
            "options": "Module",
            "width": 120,
        },
    ]

    # Dynamic columns: one per assessment component
    for comp in get_components(filters):
        # fieldname must be a valid python identifier-ish key
        safe = frappe.scrub(comp)  # e.g. "Assignment 1" -> "assignment_1"
        columns.append(
            {
                "label": _(comp),
                "fieldname": f"comp_{safe}",
                "fieldtype": "Float",
                "precision": 2,
                "width": 130,
            }
        )

    # Optional total column
    columns.append(
        {
            "label": _("Total Weightage Achieved"),
            "fieldname": "total_weightage_achieved",
            "fieldtype": "Float",
            "precision": 2,
            "width": 180,
        }
    )

    return columns


def get_data(filters, columns):
    conditions = ["cae.docstatus = 1"]
    values = {}

    if filters.get("module_enrolment_key"):
        conditions.append("cae.module_enrolment_key = %(module_enrolment_key)s")
        values["module_enrolment_key"] = filters["module_enrolment_key"]

    if filters.get("tutor"):
        conditions.append("cae.tutor = %(tutor)s")
        values["tutor"] = filters["tutor"]

    where_clause = " AND ".join(conditions)

    rows = frappe.db.sql(
        f"""
        SELECT
            em.student                      AS student,
            em.student_name                 AS student_name,
            cae.programme                   AS programme,
            cae.module                      AS module,
            cae.assessment_component        AS assessment_component,
            em.marks_obtained               AS marks_obtained,
            em.weightage_achieved           AS weightage_achieved
        FROM
            `tabContinuous Assessment Entry` cae
        INNER JOIN
            `tabExam Marks` em ON em.parent = cae.name
        WHERE
            {where_clause}
        ORDER BY
            em.student_name, cae.assessment_component
        """,
        values,
        as_dict=True,
    )

    # Build pivot: student -> {component_field: value}
    pivot = {}
    order = []  # preserve student order

    for r in rows:
        key = (r.student, r.module)
        if key not in pivot:
            pivot[key] = {
                "student": r.student,
                "student_name": r.student_name,
                "programme": r.programme,
                "module": r.module,
                "total_weightage_achieved": 0.0,
            }
            order.append(key)

        safe = frappe.scrub(r.assessment_component or "")
        field = f"comp_{safe}"

        # If multiple entries for same component/student, sum the marks
        existing = pivot[key].get(field, 0) or 0
        pivot[key][field] = existing + (r.marks_obtained or 0)

        # Total weightage achieved
        pivot[key]["total_weightage_achieved"] += r.weightage_achieved or 0

    # Ensure every row has every component field (None if missing)
    comp_fields = [c["fieldname"] for c in columns if c["fieldname"].startswith("comp_")]
    data = []
    for key in order:
        row = pivot[key]
        for f in comp_fields:
            row.setdefault(f, None)
        data.append(row)

    return data