import frappe
from frappe import _


def execute(filters=None):
    if not filters:
        filters = {}

    if not filters.get("module_enrolment_key"):
        frappe.throw(_("Please select Module Enrolment Key"))

    columns = get_columns(filters)
    data = get_data(filters)
    return columns, data


def get_assessment_components(filters):
    """Fetch distinct assessment components for the given module enrolment key."""
    components = frappe.db.sql(
        """
        SELECT DISTINCT cae.assessment_component
        FROM `tabContinuous Assessment Entry` cae
        WHERE cae.module_enrolment_key = %s
          AND cae.docstatus = 1
        ORDER BY cae.assessment_component ASC
        """,
        (filters.get("module_enrolment_key"),),
        as_dict=True,
    )
    return [c.assessment_component for c in components]


def get_columns(filters):
    columns = [
        {
            "label": _("Student"),
            "fieldname": "student",
            "fieldtype": "Link",
            "options": "Student",
            "width": 120,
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
            "width": 150,
        },
        {
            "label": _("Tutor"),
            "fieldname": "tutor_name",
            "fieldtype": "Data",
            "width": 150,
        },
    ]

    # Dynamically add a column for each assessment component
    for comp in get_assessment_components(filters):
        columns.append(
            {
                "label": _(comp),
                "fieldname": "comp_" + frappe.scrub(comp),
                "fieldtype": "Float",
                "precision": 2,
                "width": 120,
            }
        )

    return columns


def get_data(filters):
    module_enrolment_key = filters.get("module_enrolment_key")

    # One row per student from Module Enrolment (submitted)
    students = frappe.db.sql(
        """
        SELECT DISTINCT
            me.student,
            me.student_name,
            me.program
        FROM `tabModule Enrolment` me
        WHERE me.module_enrollment_key = %s
          AND me.docstatus = 1
        ORDER BY me.student_name ASC
        """,
        (module_enrolment_key,),
        as_dict=True,
    )

    if not students:
        return []

    # All submitted CAE records for this enrolment key
    cae_records = frappe.db.sql(
        """
        SELECT
            cae.name AS cae_name,
            cae.module,
            cae.programme,
            cae.assessment_component,
            cae.tutor_name
        FROM `tabContinuous Assessment Entry` cae
        WHERE cae.module_enrolment_key = %s
          AND cae.docstatus = 1
        """,
        (module_enrolment_key,),
        as_dict=True,
    )

    cae_meta = {r.cae_name: r for r in cae_records}
    marks_map = {}
    module_val = cae_records[0].module if cae_records else None
    tutor_name_val = cae_records[0].tutor_name if cae_records else None

    if cae_records:
        placeholders = ", ".join(["%s"] * len(cae_records))
        marks = frappe.db.sql(
            f"""
            SELECT
                em.student,
                em.parent AS cae_name,
                em.weightage_achieved
            FROM `tabExam Marks` em
            WHERE em.parent IN ({placeholders})
            """,
            tuple(r.cae_name for r in cae_records),
            as_dict=True,
        )

        for m in marks:
            meta = cae_meta.get(m.cae_name)
            if meta:
                marks_map[(m.student, meta.assessment_component)] = m.weightage_achieved

    result = []
    for s in students:
        row = {
            "student": s.student,
            "student_name": s.student_name,
            "programme": s.programme,
            "module": module_val or "",
            "tutor_name": tutor_name_val or "",
        }
        for cae in cae_records:
            row["comp_" + frappe.scrub(cae.assessment_component)] = marks_map.get(
                (s.student, cae.assessment_component), 0
            )
        result.append(row)

    return result