# Copyright (c) 2025, Frappe Technologies Pvt. Ltd. and contributors
# For license information, please see license.txt

import frappe
from frappe.model.document import Document
import json


class ExaminationMarksEntry(Document):
    def validate(self):
        self.set_from_module_enrolment_key()
        self.fetch_weightage()
        self.calculate_weightage_achieved()
        self.validate_marks()

  
    def set_from_module_enrolment_key(self):
        if not self.module_enrolment_key:
            return

        candidate_fields = [
            "college",
            "tutor",
            "programme",
            "academic_year",
            "academic_term",
            "module",
            # "semester" — intentionally omitted (not on MEK)
        ]

        mek_meta = frappe.get_meta("Module Enrolment Key")
        existing_fields = [
            f for f in candidate_fields if mek_meta.has_field(f)
        ]

        if not existing_fields:
            return

        mek = frappe.db.get_value(
            "Module Enrolment Key",
            self.module_enrolment_key,
            existing_fields,
            as_dict=True,
        )

        if not mek:
            frappe.throw(
                f"Module Enrolment Key <b>{self.module_enrolment_key}</b> not found."
            )

        for field in existing_fields:
            if not self.get(field) and mek.get(field):
                self.set(field, mek.get(field))

        if self.tutor and not self.tutor_name:
            self.tutor_name = frappe.db.get_value(
                "Employee", self.tutor, "employee_name"
            )

    # ------------------------------------------------------------------
    # Weightage lookup — identical to CA Entry.fetch_weightage
    # ------------------------------------------------------------------
    def fetch_weightage(self):
        if not (
            self.college
            and self.academic_term
            and self.programme
            and self.module
            and self.assessment_component
        ):
            return

        weightage = frappe.db.sql(
            """
            SELECT mai.weightage
            FROM `tabModule Assessment Item` mai
            INNER JOIN `tabModule Assessment Criteria` mac
                ON mai.parent = mac.name
            WHERE mac.college = %s
              AND mac.academic_term = %s
              AND mac.programme = %s
              AND mac.module = %s
              AND mai.assessment_name = %s
            """,
            (
                self.college,
                self.academic_term,
                self.programme,
                self.module,
                self.assessment_component,
            ),
            as_dict=1,
        )

        if len(weightage) > 0:
            self.weightage = weightage[0].weightage

    # ------------------------------------------------------------------
    # Per-row weightage_achieved — identical to CA Entry
    # ------------------------------------------------------------------
    def calculate_weightage_achieved(self):
        for item in self.items:
            if not (item.marks_obtained and self.total_marks):
                continue

            result = frappe.db.sql(
                """
                SELECT mai.weightage
                FROM `tabModule Assessment Item` mai
                INNER JOIN `tabModule Assessment Criteria` mac
                    ON mai.parent = mac.name
                WHERE mac.college = %s
                  AND mac.academic_term = %s
                  AND mac.programme = %s
                  AND mac.module = %s
                  AND mai.assessment_name = %s
                """,
                (
                    self.college,
                    self.academic_term,
                    self.programme,
                    self.module,
                    self.assessment_component,
                ),
            )

            if not result:
                frappe.throw(
                    "Weightage not defined for this configuration"
                )

            weightage = result[0][0] or 0
            item.weightage = weightage
            item.weightage_achieved = (
                (item.marks_obtained / self.total_marks) * weightage
            )

    # ------------------------------------------------------------------
    # Marks validation
    # ------------------------------------------------------------------
    def validate_marks(self):
        for item in self.items:
            if (item.marks_obtained or 0) > (self.total_marks or 0):
                frappe.throw(
                    f"Row {item.idx}: Marks Obtained cannot be greater than "
                    f"Total Marks ({self.total_marks})."
                )

    # ------------------------------------------------------------------
    # ON SUBMIT — create assessment ledger
    # ------------------------------------------------------------------
    def on_submit(self):
        self.check_earlier_assesment()
        self.create_assessment_ledger()

    # ------------------------------------------------------------------
    # ON CANCEL — cancel assessment ledger
    # ------------------------------------------------------------------
    def on_cancel(self):
        self.ignore_linked_doctypes = (
            "Assessment Ledger",
        )
        self.cancel_assessment_entry()

    def cancel_assessment_entry(self):
        for i in self.items:
            assessment_ledger = frappe.db.get_value(
                "Assessment Ledger",
                {
                    "reference_name": self.name,
                },
                "name"
            )

            if assessment_ledger:
                frappe.db.sql(
                    '''
                    UPDATE `tabAssessment Ledger`
                    SET is_cancelled = 1
                    WHERE name = %s
                    ''',
                    (assessment_ledger,)
                )

        frappe.db.commit()

    def check_earlier_assesment(self):
        for i in self.items:
            assessment_ledger = frappe.db.get_value(
                "Assessment Ledger",
                {
                    "student": i.student,
                    "assessment_component": self.assessment_component,
                    "module": self.module,
                    "has_reassessment": 0
                },
                "name"
            )

            if assessment_ledger:
                frappe.db.sql(
                    '''
                    UPDATE `tabAssessment Ledger`
                    SET has_reassessment = 1
                    WHERE name = %s
                    ''',
                    (assessment_ledger,)
                )

        frappe.db.commit()

    def create_assessment_ledger(self):
        for i in self.items:
            programme = frappe.get_value("Student", {"name": i.student}, "programme")

            # Prepare ledger data
            ledger_data = {
                "doctype": "Assessment Ledger",
                "student": i.student,
                "posting_date": self.posting_date,
                "student_name": i.student_name,
                "academic_year": self.academic_year,
                "academic_term": self.academic_term,
                "marks_obtained": i.marks_obtained,
                "semester": self.semester,
                "passing_marks": self.passing_marks,
                "total_marks": self.total_marks,
                "reference_type": self.doctype,
                "reference_name": self.name,
                "has_reassessment": 0,
                "college": self.college,
                "programme": programme,
                "module": self.module,
                "assessment_component": self.assessment_component,
                "assessment_weightage": i.weightage,
                "weightage_achieved": i.weightage_achieved,
                "tutor": self.tutor,
                "tutor_name": self.tutor_name
            }

            doc = frappe.get_doc(ledger_data)

            doc.insert(ignore_permissions=True)

            doc.submit()

            frappe.db.set_value(
                "Examination Review Application",
                i.examination_review_link,
                {"marks_awarded": 1}
            )

        frappe.msgprint(
            f"Assessment Ledger created and submitted for {self.module} - {self.assessment_component}"
        )


# ----------------------------------------------------------------------
# Whitelisted: fetch students alphabetically
# ----------------------------------------------------------------------
@frappe.whitelist()
def get_students(doc, examination_registration=None):
    """Fetch students alphabetically for the given criteria."""
    if isinstance(doc, str):
        doc = json.loads(doc)

    exam_type = doc.get("exam_type")

    # Re-Assessment / Recheck / Re-Evaluation → use examination_registration
    if exam_type and exam_type != "Semester End Examination":
        if not examination_registration:
            frappe.throw(
                f"Examination Registration is required for {exam_type}."
            )

        data = frappe.db.sql(
            """
            SELECT DISTINCT
                er.student,
                er.student_name,
                er.programme,
                er.name AS review_name
            FROM `tabExamination Registration` er
            WHERE er.name = %s
              AND er.docstatus = 1
            ORDER BY er.student_name ASC
            """,
            (examination_registration,),
            as_dict=True,
        )
        return data

    # Semester End Examination → use Module Enrolment Key
    module_enrolment_key = doc.get("module_enrolment_key")
    if not module_enrolment_key:
        frappe.throw("Please select Module Enrolment Key.")

    data = frappe.db.sql(
        """
        SELECT DISTINCT
            me.student,
            me.student_name
        FROM `tabModule Enrolment` me
        WHERE me.module_enrollment_key = %s
          AND me.docstatus = 1
        ORDER BY me.student_name ASC
        """,
        (module_enrolment_key,),
        as_dict=True,
    )

    for row in data:
        row["programme"] = doc.get("programme")

    return data


@frappe.whitelist()
def get_weightage(college, academic_term, programme, module, assessment_component):
    """Return weightage for the given assessment configuration, or None."""
    rows = frappe.db.sql(
        """
        SELECT mai.weightage
        FROM `tabModule Assessment Item` mai
        INNER JOIN `tabModule Assessment Criteria` mac
            ON mai.parent = mac.name
        WHERE mac.college = %s
          AND mac.academic_term = %s
          AND mac.programme = %s
          AND mac.module = %s
          AND mai.assessment_name = %s
        """,
        (college, academic_term, programme, module, assessment_component),
        as_dict=True,
    )
    if rows and rows[0].get("weightage") is not None:
        return rows[0]["weightage"]
    return None



def backfill_ledgers():
    entries = frappe.get_all(
        "Examination Marks Entry",
        filters={"docstatus": 1},
        fields=["name"],
    )

    for e in entries:
        doc = frappe.get_doc("Examination Marks Entry", e.name)

        if frappe.db.exists("Assessment Ledger", {
            "reference_name": doc.name,
            "docstatus": 1,
        }):
            print(f"SKIP: {doc.name}")
            continue

        # Guard: EME itself must have programme
        if not doc.programme:
            msg = f"{doc.name}: Examination Marks Entry has no programme set"
            print(f"FAIL: {msg}")
            frappe.log_error(title="Ledger backfill: missing programme", message=msg)
            continue

        try:
            for item in doc.items:
                ledger = frappe.get_doc({
                    "doctype": "Assessment Ledger",
                    "student": item.student,
                    "posting_date": doc.posting_date,
                    "student_name": item.student_name,
                    "academic_year": doc.academic_year,
                    "academic_term": doc.academic_term,
                    "marks_obtained": item.marks_obtained,
                    "semester": doc.semester,
                    "passing_marks": doc.passing_marks,
                    "total_marks": doc.total_marks,
                    "reference_type": doc.doctype,
                    "reference_name": doc.name,
                    "has_reassessment": 0,
                    "college": doc.college,
                    "programme": doc.programme,        # <-- from EME, not Student
                    "module": doc.module,
                    "assessment_component": doc.assessment_component,
                    "assessment_weightage": item.weightage,
                    "weightage_achieved": item.weightage_achieved,
                    "tutor": doc.tutor,
                    "tutor_name": doc.tutor_name,
                })
                ledger.insert(ignore_permissions=True)
                ledger.submit()

            frappe.db.commit()
            print(f"OK: {doc.name}")

        except Exception as err:
            frappe.db.rollback()
            frappe.log_error(
                title=f"Ledger backfill failed: {doc.name}",
                message=frappe.get_traceback(),
            )
            print(f"FAILED: {doc.name} — {err}")

    print("Done.")