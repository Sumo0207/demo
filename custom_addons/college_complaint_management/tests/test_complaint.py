from psycopg2 import IntegrityError

from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged
from odoo.tools import mute_logger


class _CollegeComplaintTestBase(TransactionCase):
    """Shared user and category fixtures aligned with college.complaint models."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.Complaint = cls.env['college.complaint']
        cls.Category = cls.env['college.complaint.category']

        cls.unprivileged_user = new_test_user(
            cls.env,
            login='ccms_unprivileged',
            groups='base.group_user',
            name='Unprivileged User',
            email='unprivileged@college.edu',
        )
        cls.student_user = new_test_user(
            cls.env,
            login='ccms_student_1',
            groups='college_complaint_management.group_complaint_student',
            name='Student One',
            email='student1@college.edu',
        )
        cls.other_student_user = new_test_user(
            cls.env,
            login='ccms_student_2',
            groups='college_complaint_management.group_complaint_student',
            name='Student Two',
            email='student2@college.edu',
        )
        cls.staff_user = new_test_user(
            cls.env,
            login='ccms_staff_1',
            groups='college_complaint_management.group_complaint_staff',
            name='Staff One',
            email='staff1@college.edu',
        )
        cls.other_staff_user = new_test_user(
            cls.env,
            login='ccms_staff_2',
            groups='college_complaint_management.group_complaint_staff',
            name='Staff Two',
            email='staff2@college.edu',
        )
        cls.admin_user = new_test_user(
            cls.env,
            login='ccms_admin',
            groups='college_complaint_management.group_complaint_admin',
            name='Complaint Admin',
            email='admin@college.edu',
        )

        cls.category_academic = cls.Category.with_user(cls.admin_user).create({
            'name': 'Academic Test',
            'code': 'ACAD_TEST',
        })
        cls.category_hostel = cls.Category.with_user(cls.admin_user).create({
            'name': 'Hostel Test',
            'code': 'HOST_TEST',
        })

    def _create_complaint(self, user=None, **overrides):
        """Create a valid college.complaint record as the specified user."""
        actor = user or self.student_user
        vals = {
            'student_name': actor.name,
            'student_email': actor.email or 'student@college.edu',
            'student_phone': '+91-9876543210',
            'title': 'Wi-Fi outage in Lab 3',
            'description': 'No internet connectivity on lab workstations since 9 AM.',
            'category_id': self.category_academic.id,
            'priority': 'medium',
        }
        vals.update(overrides)
        return self.Complaint.with_user(actor).create(vals)


@tagged('post_install', '-at_install')
class TestCollegeComplaintSecurity(_CollegeComplaintTestBase):
    """Verify security groups, model ACLs, record rules, and sequence XML IDs."""

    def test_01_security_and_sequence_xml_ids_exist(self):
        required_xml_ids = [
            'college_complaint_management.res_groups_privilege_college_complaint',
            'college_complaint_management.group_complaint_student',
            'college_complaint_management.group_complaint_staff',
            'college_complaint_management.group_complaint_admin',
            'college_complaint_management.rule_complaint_student_own',
            'college_complaint_management.rule_complaint_staff_assigned',
            'college_complaint_management.rule_complaint_admin_all',
            'college_complaint_management.seq_college_complaint',
        ]
        for xml_id in required_xml_ids:
            self.assertTrue(self.env.ref(xml_id, raise_if_not_found=False), f'Missing XML ID: {xml_id}')

    def test_02_unprivileged_user_blocked(self):
        complaint = self._create_complaint(user=self.student_user)
        with self.assertRaises(AccessError):
            self.Complaint.with_user(self.unprivileged_user).search([])
        with self.assertRaises(AccessError):
            complaint.with_user(self.unprivileged_user).read(['title'])
        with self.assertRaises(AccessError):
            self._create_complaint(user=self.unprivileged_user, title='Blocked Create')
        with self.assertRaises(AccessError):
            self.Category.with_user(self.unprivileged_user).search([])

    def test_03_student_access_own_complaints_only(self):
        own_complaint = self._create_complaint(user=self.student_user, title='Own Lab Issue')
        other_complaint = self._create_complaint(user=self.other_student_user, title='Other Student Issue')

        visible = self.Complaint.with_user(self.student_user).search([])
        self.assertIn(own_complaint, visible)
        self.assertNotIn(other_complaint, visible)

        with self.assertRaises(AccessError):
            other_complaint.with_user(self.student_user).read(['title'])
        with self.assertRaises(AccessError):
            own_complaint.with_user(self.student_user).write({'state': 'resolved'})
        with self.assertRaises(AccessError):
            own_complaint.with_user(self.student_user).unlink()

    def test_04_student_and_staff_cannot_modify_categories(self):
        for actor in (self.student_user, self.staff_user):
            self.assertIn(self.category_academic, self.Category.with_user(actor).search([]))
            with self.assertRaises(AccessError):
                self.Category.with_user(actor).create({'name': f'Blocked-{actor.login}'})
            with self.assertRaises(AccessError):
                self.category_academic.with_user(actor).write({'name': 'Tampered'})
            with self.assertRaises(AccessError):
                self.category_academic.with_user(actor).unlink()

    def test_05_staff_access_assigned_complaints_only(self):
        assigned_staff_1 = self._create_complaint(user=self.student_user, title='Assigned Staff 1')
        assigned_staff_2 = self._create_complaint(user=self.student_user, title='Assigned Staff 2')
        unassigned = self._create_complaint(user=self.other_student_user, title='Unassigned')

        assigned_staff_1.with_user(self.admin_user).write({'assigned_user_id': self.staff_user.id})
        assigned_staff_2.with_user(self.admin_user).write({'assigned_user_id': self.other_staff_user.id})

        staff_visible = self.Complaint.with_user(self.staff_user).search([])
        self.assertIn(assigned_staff_1, staff_visible)
        self.assertNotIn(assigned_staff_2, staff_visible)
        self.assertNotIn(unassigned, staff_visible)

        assigned_staff_1.with_user(self.staff_user).action_start_progress()
        self.assertEqual(assigned_staff_1.state, 'in_progress')

        with self.assertRaises(AccessError):
            assigned_staff_2.with_user(self.staff_user).write({'state': 'in_progress'})
        with self.assertRaises(AccessError):
            unassigned.with_user(self.staff_user).read(['title'])
        with self.assertRaises(AccessError):
            assigned_staff_1.with_user(self.staff_user).unlink()

    def test_06_admin_full_access(self):
        c1 = self._create_complaint(user=self.student_user, title='Admin Access 1')
        c2 = self._create_complaint(user=self.other_student_user, title='Admin Access 2')

        all_complaints = self.Complaint.with_user(self.admin_user).search([])
        self.assertIn(c1, all_complaints)
        self.assertIn(c2, all_complaints)

        c1.with_user(self.admin_user).write({'assigned_user_id': self.staff_user.id})
        c1.with_user(self.admin_user).action_resolve()
        self.assertEqual(c1.state, 'resolved')

        temp_cat = self.Category.with_user(self.admin_user).create({'name': 'Temp Category'})
        temp_cat.with_user(self.admin_user).write({'name': 'Updated Temp Category'})
        temp_cat.with_user(self.admin_user).unlink()
        c2.with_user(self.admin_user).unlink()


@tagged('post_install', '-at_install')
class TestCollegeComplaintWorkflow(_CollegeComplaintTestBase):
    """Verify sequence generation, validations, state workflow, and live dashboard stats."""

    def test_01_complaint_creation_and_sequence(self):
        c1 = self._create_complaint(title='Broken bench in Room 101')
        c2 = self._create_complaint(title='Fan noise in Room 102')

        self.assertTrue(c1.complaint_id)
        self.assertNotEqual(c1.complaint_id, 'New')
        self.assertTrue(c1.complaint_id.startswith('CMP/'))
        self.assertNotEqual(c1.complaint_id, c2.complaint_id)
        self.assertEqual(c1.state, 'new')
        self.assertEqual(c1.student_user_id, self.student_user)
        self.assertTrue(c1.submission_date)

    @mute_logger('odoo.sql_db')
    def test_02_required_fields_validation(self):
        for blank_field in ('student_name', 'title', 'description'):
            with self.subTest(field=blank_field), self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    self._create_complaint(**{blank_field: '   '})

        with self.assertRaises((ValidationError, IntegrityError)):
            with self.env.cr.savepoint():
                self._create_complaint(category_id=False)

    def test_03_email_and_phone_validation(self):
        for bad_email in ('not-an-email', 'missing@', '@college.edu', 'bad email@college.edu'):
            with self.subTest(email=bad_email), self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    self._create_complaint(student_email=bad_email, title=f'Email test {bad_email}')

        for bad_phone in ('12345', 'abc-9876543'):
            with self.subTest(phone=bad_phone), self.assertRaises(ValidationError):
                with self.env.cr.savepoint():
                    self._create_complaint(student_phone=bad_phone, title=f'Phone test {bad_phone}')

    def test_04_duplicate_prevention_and_reopen_creation(self):
        first = self._create_complaint(
            student_email='dup.student@college.edu',
            title='Duplicate AC Issue',
        )
        with self.assertRaises(ValidationError):
            with self.env.cr.savepoint():
                self._create_complaint(
                    student_email='DUP.STUDENT@college.edu',
                    title='duplicate ac issue',
                )

        first.with_user(self.admin_user).action_resolve()
        second = self._create_complaint(
            student_email='dup.student@college.edu',
            title='Duplicate AC Issue',
        )
        self.assertNotEqual(first.id, second.id)

    def test_05_workflow_transitions_and_complaint_id_immutability(self):
        complaint = self._create_complaint(title='Library Printer Jam')
        self.assertFalse(complaint.resolution_date)

        with self.assertRaises(ValidationError):
            complaint.with_user(self.admin_user).write({'complaint_id': 'CMP/9999/9999'})

        complaint.with_user(self.admin_user).write({'assigned_user_id': self.staff_user.id})
        complaint.with_user(self.staff_user).action_start_progress()
        self.assertEqual(complaint.state, 'in_progress')

        complaint.with_user(self.staff_user).action_resolve()
        self.assertEqual(complaint.state, 'resolved')
        self.assertTrue(complaint.resolution_date)

        with self.assertRaises(UserError):
            complaint.with_user(self.admin_user).action_reject()

        # Reopening a resolved complaint to in_progress clears resolution_date.
        complaint.with_user(self.admin_user).action_start_progress()
        self.assertEqual(complaint.state, 'in_progress')
        self.assertFalse(complaint.resolution_date)

        rejected = self._create_complaint(title='Rejected Request Test')
        rejected.with_user(self.admin_user).action_reject()
        self.assertEqual(rejected.state, 'rejected')
        self.assertTrue(rejected.resolution_date)
        rejected.with_user(self.admin_user).action_reset_to_new()
        self.assertEqual(rejected.state, 'new')
        self.assertFalse(rejected.resolution_date)

    def test_06_live_dashboard_statistics_orm(self):
        self._create_complaint(user=self.student_user, title='Dash New', priority='high')
        c_prog = self._create_complaint(
            user=self.student_user,
            title='Dash Progress',
            category_id=self.category_hostel.id,
        )
        c_res = self._create_complaint(user=self.other_student_user, title='Dash Resolved')
        c_rej = self._create_complaint(user=self.other_student_user, title='Dash Rejected')

        c_prog.with_user(self.admin_user).action_start_progress()
        c_res.with_user(self.admin_user).action_resolve()
        c_rej.with_user(self.admin_user).action_reject()

        admin_stats = self.Complaint.with_user(self.admin_user).get_dashboard_stats(recent_limit=5)
        self.assertEqual(
            admin_stats['total_complaints'],
            admin_stats['new_complaints']
            + admin_stats['in_progress_complaints']
            + admin_stats['resolved_complaints']
            + admin_stats['rejected_complaints'],
        )
        self.assertGreaterEqual(admin_stats['new_complaints'], 1)
        self.assertGreaterEqual(admin_stats['in_progress_complaints'], 1)
        self.assertGreaterEqual(admin_stats['resolved_complaints'], 1)
        self.assertGreaterEqual(admin_stats['rejected_complaints'], 1)
        self.assertGreaterEqual(admin_stats['high_priority_complaints'], 1)

        # Student dashboard stats are scoped by student record rules.
        student_stats = self.Complaint.with_user(self.student_user).get_dashboard_stats(recent_limit=5)
        self.assertEqual(student_stats['total_complaints'], 2)
        self.assertEqual(student_stats['new_complaints'], 1)
        self.assertEqual(student_stats['in_progress_complaints'], 1)
        self.assertEqual(student_stats['resolved_complaints'], 0)
        self.assertEqual(student_stats['rejected_complaints'], 0)

    @mute_logger('odoo.sql_db')
    def test_07_category_uniqueness_and_counts(self):
        with self.assertRaises((ValidationError, IntegrityError)):
            with self.env.cr.savepoint():
                self.Category.with_user(self.admin_user).create({'name': 'academic test'})

        self._create_complaint(title='Count Open', category_id=self.category_hostel.id)
        done = self._create_complaint(title='Count Closed', category_id=self.category_hostel.id)
        done.with_user(self.admin_user).action_resolve()

        self.category_hostel.invalidate_recordset(['complaint_count', 'open_complaint_count'])
        self.assertGreaterEqual(self.category_hostel.complaint_count, 2)
        self.assertGreaterEqual(self.category_hostel.open_complaint_count, 1)
        self.assertGreater(self.category_hostel.complaint_count, self.category_hostel.open_complaint_count)
