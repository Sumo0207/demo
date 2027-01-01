import re

# pyrefly: ignore[missing-import]
from odoo import _, api, fields, models
# pyrefly: ignore[missing-import]
from odoo.exceptions import UserError, ValidationError

EMAIL_REGEX = re.compile(r'^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$')
PHONE_ALLOWED_REGEX = re.compile(r'^[+\d\s().-]+$')

PRIORITY_SELECTION = [
    ('low', 'Low'),
    ('medium', 'Medium'),
    ('high', 'High'),
]

STATE_SELECTION = [
    ('new', 'New'),
    ('in_progress', 'In Progress'),
    ('resolved', 'Resolved'),
    ('rejected', 'Rejected'),
]

STATE_LABELS = dict(STATE_SELECTION)
PRIORITY_LABELS = dict(PRIORITY_SELECTION)

OPEN_STATES = {'new', 'in_progress'}
TERMINAL_STATES = {'resolved', 'rejected'}

ALLOWED_STATE_TRANSITIONS = {
    'new': {'in_progress', 'resolved', 'rejected'},
    'in_progress': {'resolved', 'rejected', 'new'},
    'resolved': {'in_progress'},
    'rejected': {'new'},
}

MAX_RECENT_COMPLAINTS_LIMIT = 50


def _escape_like(value):
    return value.replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')


class CollegeComplaint(models.Model):
    _name = 'college.complaint'
    _description = 'College Complaint'
    _rec_name = 'complaint_id'
    _rec_names_search = ['complaint_id', 'title', 'student_name', 'student_email']
    _order = 'submission_date desc, id desc'

    complaint_id = fields.Char(
        string='Complaint ID',
        required=True,
        copy=False,
        readonly=True,
        index=True,
        default=lambda self: _('New'),
    )
    student_name = fields.Char(
        string='Student Name',
        required=True,
        index=True,
    )
    student_email = fields.Char(
        string='Student Email',
        required=True,
        index=True,
    )
    student_phone = fields.Char(
        string='Student Phone',
    )
    student_user_id = fields.Many2one(
        comodel_name='res.users',
        string='Student User',
        default=lambda self: self.env.user,
        readonly=True,
        copy=False,
        index=True,
        ondelete='set null',
    )
    title = fields.Char(
        string='Complaint Title',
        required=True,
        index=True,
    )
    description = fields.Text(
        string='Complaint Description',
        required=True,
    )
    category_id = fields.Many2one(
        comodel_name='college.complaint.category',
        string='Complaint Category',
        required=True,
        index=True,
        ondelete='restrict',
    )
    submission_date = fields.Datetime(
        string='Submission Date',
        required=True,
        readonly=True,
        copy=False,
        index=True,
        default=fields.Datetime.now,
    )
    assigned_user_id = fields.Many2one(
        comodel_name='res.users',
        string='Assigned Staff',
        index=True,
        ondelete='set null',
    )
    priority = fields.Selection(
        selection=PRIORITY_SELECTION,
        string='Priority',
        required=True,
        default='medium',
        index=True,
    )
    state = fields.Selection(
        selection=STATE_SELECTION,
        string='Status',
        required=True,
        default='new',
        copy=False,
        index=True,
    )
    resolution_date = fields.Datetime(
        string='Resolution Date',
        readonly=True,
        copy=False,
    )
    resolution_notes = fields.Text(
        string='Resolution Notes',
    )

    _complaint_id_unique = models.Constraint(
        'UNIQUE (complaint_id)',
        'Complaint ID must be unique.',
    )
    _valid_priority = models.Constraint(
        "CHECK (priority IN ('low', 'medium', 'high'))",
        'Invalid complaint priority.',
    )
    _valid_state = models.Constraint(
        "CHECK (state IN ('new', 'in_progress', 'resolved', 'rejected'))",
        'Invalid complaint status.',
    )
    _resolution_after_submission = models.Constraint(
        'CHECK (resolution_date IS NULL OR submission_date IS NULL OR resolution_date >= submission_date)',
        'Resolution date cannot be earlier than the submission date.',
    )
    _open_duplicate_unique = models.UniqueIndex(
        "(lower(btrim(student_email)), lower(btrim(title)), category_id) WHERE state IN ('new', 'in_progress')",
        'An open complaint with the same student email, title, and category already exists.',
    )

    @api.depends('complaint_id', 'title')
    def _compute_display_name(self):
        new_label = _('New')
        for record in self:
            if record.complaint_id and record.complaint_id != new_label:
                record.display_name = f'[{record.complaint_id}] {record.title or ""}'.strip()
            else:
                record.display_name = record.title or new_label

    @api.constrains('student_name', 'title', 'description')
    def _check_required_text_fields(self):
        for record in self:
            if not record.student_name or not record.student_name.strip():
                raise ValidationError(_('Student Name is required and cannot be blank.'))
            if not record.title or not record.title.strip():
                raise ValidationError(_('Complaint Title is required and cannot be blank.'))
            if not record.description or not record.description.strip():
                raise ValidationError(_('Complaint Description is required and cannot be blank.'))

    @api.constrains('student_email')
    def _check_student_email(self):
        for record in self:
            email = (record.student_email or '').strip()
            if not email or not EMAIL_REGEX.match(email):
                raise ValidationError(
                    _(
                        "Invalid email address '%(email)s'. Please enter a valid email (e.g., student@college.edu).",
                        email=record.student_email or '',
                    )
                )

    @api.constrains('student_phone')
    def _check_student_phone(self):
        for record in self:
            if not record.student_phone:
                continue
            phone = record.student_phone.strip()
            if not PHONE_ALLOWED_REGEX.match(phone):
                raise ValidationError(
                    _(
                        "Invalid phone number '%(phone)s'. Use digits and standard separators (+, -, spaces, parentheses).",
                        phone=record.student_phone,
                    )
                )
            digits = re.sub(r'\D', '', phone)
            if len(digits) < 7 or len(digits) > 15:
                raise ValidationError(
                    _(
                        "Invalid phone number '%(phone)s'. Please provide between 7 and 15 digits.",
                        phone=record.student_phone,
                    )
                )

    @api.constrains('student_email', 'title', 'category_id', 'state')
    def _check_duplicate_submission(self):
        for record in self:
            if record.state not in OPEN_STATES:
                continue
            email = (record.student_email or '').strip()
            title = (record.title or '').strip()
            if not email or not title or not record.category_id:
                continue
            # Check via sudo only to detect duplicates without exposing other users' records.
            duplicate_exists = self.sudo().search_count([
                ('id', '!=', record.id),
                ('state', 'in', tuple(OPEN_STATES)),
                ('student_email', '=ilike', _escape_like(email)),
                ('title', '=ilike', _escape_like(title)),
                ('category_id', '=', record.category_id.id),
            ])
            if duplicate_exists:
                raise ValidationError(
                    _(
                        "Duplicate complaint detected: an active complaint titled '%(title)s' "
                        "in category '%(category)s' already exists for '%(email)s'.",
                        title=title,
                        category=record.category_id.name,
                        email=email,
                    )
                )

    @api.constrains('submission_date', 'resolution_date')
    def _check_dates(self):
        for record in self:
            if record.submission_date and record.resolution_date and record.resolution_date < record.submission_date:
                raise ValidationError(
                    _('Resolution date cannot be earlier than the submission date.')
                )

    @staticmethod
    def _normalize_vals(vals):
        normalized = dict(vals)
        if 'student_name' in normalized and isinstance(normalized['student_name'], str):
            normalized['student_name'] = normalized['student_name'].strip()
        if 'student_email' in normalized and isinstance(normalized['student_email'], str):
            normalized['student_email'] = normalized['student_email'].strip().lower()
        if 'student_phone' in normalized and isinstance(normalized['student_phone'], str):
            normalized['student_phone'] = normalized['student_phone'].strip() or False
        if 'title' in normalized and isinstance(normalized['title'], str):
            normalized['title'] = normalized['title'].strip()
        if 'description' in normalized and isinstance(normalized['description'], str):
            normalized['description'] = normalized['description'].strip()
        if 'resolution_notes' in normalized and isinstance(normalized['resolution_notes'], str):
            normalized['resolution_notes'] = normalized['resolution_notes'].strip() or False
        return normalized

    @api.model_create_multi
    def create(self, vals_list):
        now = fields.Datetime.now()
        new_label = _('New')
        cleaned_vals_list = []

        for raw_vals in vals_list:
            vals = self._normalize_vals(raw_vals)

            if not vals.get('student_user_id'):
                vals['student_user_id'] = self.env.user.id

            submission_date = fields.Datetime.to_datetime(vals.get('submission_date')) or now
            vals['submission_date'] = submission_date

            state = vals.get('state') or 'new'
            if state not in STATE_LABELS:
                raise ValidationError(_("Invalid complaint status '%(state)s'.", state=state))
            if state in TERMINAL_STATES and not vals.get('resolution_date'):
                vals['resolution_date'] = max(now, submission_date)
            elif state in OPEN_STATES:
                vals['resolution_date'] = False

            if not vals.get('complaint_id') or vals.get('complaint_id') == new_label:
                sequence = self.env['ir.sequence'].next_by_code('college.complaint')
                if not sequence:
                    raise ValidationError(
                        _(
                            "Complaint ID sequence ('college.complaint') is missing. "
                            "Please configure it in Settings > Technical > Sequences."
                        )
                    )
                vals['complaint_id'] = sequence

            cleaned_vals_list.append(vals)

        return super().create(cleaned_vals_list)

    def _validate_state_transition(self, target_state):
        if target_state not in STATE_LABELS:
            raise ValidationError(_("Invalid complaint status '%(state)s'.", state=target_state))

        for record in self:
            if record.state == target_state:
                continue
            allowed = ALLOWED_STATE_TRANSITIONS.get(record.state, set())
            if target_state not in allowed:
                allowed_labels = ', '.join(
                    STATE_LABELS[s] for s in sorted(allowed)
                ) or _('None')
                raise UserError(
                    _(
                        "Cannot change complaint '%(cid)s' from '%(current)s' to '%(target)s'. "
                        "Allowed transitions: %(allowed)s.",
                        cid=record.complaint_id,
                        current=STATE_LABELS.get(record.state, record.state),
                        target=STATE_LABELS.get(target_state, target_state),
                        allowed=allowed_labels,
                    )
                )

    def write(self, vals):
        vals = self._normalize_vals(vals)

        if 'complaint_id' in vals:
            for record in self:
                if vals['complaint_id'] != record.complaint_id:
                    raise ValidationError(_('Complaint ID cannot be modified after creation.'))

        if 'submission_date' in vals and not vals['submission_date']:
            raise ValidationError(_('Submission Date cannot be cleared.'))

        if 'state' not in vals:
            return super().write(vals)

        target_state = vals['state']
        self._validate_state_transition(target_state)

        same_state_records = self.filtered(lambda r: r.state == target_state)
        changing_records = self - same_state_records

        if same_state_records:
            unchanged_vals = {k: v for k, v in vals.items() if k != 'state'}
            if unchanged_vals:
                super(CollegeComplaint, same_state_records).write(unchanged_vals)

        if changing_records:
            now = fields.Datetime.now()
            if target_state in TERMINAL_STATES:
                explicit_resolution = vals.get('resolution_date')
                for record in changing_records:
                    rec_vals = dict(vals)
                    if not explicit_resolution:
                        sub_dt = fields.Datetime.to_datetime(
                            rec_vals.get('submission_date') or record.submission_date
                        )
                        rec_vals['resolution_date'] = max(now, sub_dt) if sub_dt else now
                    super(CollegeComplaint, record).write(rec_vals)
            else:
                rec_vals = dict(vals)
                rec_vals['resolution_date'] = False
                super(CollegeComplaint, changing_records).write(rec_vals)

        return True

    def _notify(self, title, message, notif_type='success'):
        return {
            'type': 'ir.actions.client',
            'tag': 'display_notification',
            'params': {
                'title': title,
                'message': message,
                'type': notif_type,
                'sticky': False,
                'next': {'type': 'ir.actions.act_window_close'},
            },
        }

    def action_start_progress(self):
        self.write({'state': 'in_progress'})
        return self._notify(
            _('Status Updated'),
            _('Complaint(s) moved to In Progress.'),
            notif_type='info',
        )

    def action_resolve(self):
        self.write({'state': 'resolved'})
        return self._notify(
            _('Complaint Resolved'),
            _('Complaint(s) marked as Resolved and resolution date recorded.'),
            notif_type='success',
        )

    def action_reject(self):
        self.write({'state': 'rejected'})
        return self._notify(
            _('Complaint Rejected'),
            _('Complaint(s) marked as Rejected and resolution date recorded.'),
            notif_type='warning',
        )

    def action_reset_to_new(self):
        self.write({'state': 'new'})
        return self._notify(
            _('Complaint Reopened'),
            _('Complaint(s) reset to New and resolution date cleared.'),
            notif_type='info',
        )

    def action_assign_to_me(self):
        self.write({'assigned_user_id': self.env.user.id})
        return self._notify(
            _('Complaint Assigned'),
            _('Complaint(s) assigned to %(user)s.', user=self.env.user.name),
            notif_type='success',
        )

    @api.model
    def get_status_counts(self):
        groups = self._read_group(
            domain=[],
            groupby=['state'],
            aggregates=['__count'],
        )
        counts = {key: 0 for key, _label in STATE_SELECTION}
        for state, count in groups:
            if state in counts:
                counts[state] = count
        counts['total'] = sum(counts.values())
        return counts

    @api.model
    def get_priority_statistics(self):
        groups = self._read_group(
            domain=[],
            groupby=['priority'],
            aggregates=['__count'],
        )
        count_map = {priority: count for priority, count in groups if priority}
        return [
            {
                'priority': key,
                'label': label,
                'count': count_map.get(key, 0),
            }
            for key, label in PRIORITY_SELECTION
        ]

    @api.model
    def get_category_statistics(self):
        groups = self._read_group(
            domain=[],
            groupby=['category_id'],
            aggregates=['__count'],
        )
        count_map = {
            category.id: count
            for category, count in groups
            if category
        }
        categories = self.env['college.complaint.category'].search(
            [('active', '=', True)],
            order='sequence asc, name asc, id asc',
        )
        stats = [
            {
                'category_id': category.id,
                'category_name': category.name,
                'category_code': category.code or '',
                'count': count_map.pop(category.id, 0),
            }
            for category in categories
        ]
        # Include any archived category that still has complaints visible to this user.
        if count_map:
            archived_categories = self.env['college.complaint.category'].with_context(
                active_test=False
            ).browse(list(count_map.keys()))
            for category in archived_categories:
                stats.append({
                    'category_id': category.id,
                    'category_name': category.name,
                    'category_code': category.code or '',
                    'count': count_map.get(category.id, 0),
                })
        return stats

    @api.model
    def get_recent_complaints(self, limit=5):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            limit = 5
        limit = min(limit, MAX_RECENT_COMPLAINTS_LIMIT)

        records = self.search(
            domain=[],
            order='submission_date desc, id desc',
            limit=limit,
        )
        return [
            {
                'id': rec.id,
                'complaint_id': rec.complaint_id,
                'title': rec.title,
                'student_name': rec.student_name,
                'category_id': rec.category_id.id if rec.category_id else False,
                'category_name': rec.category_id.name if rec.category_id else '',
                'assigned_user_id': rec.assigned_user_id.id if rec.assigned_user_id else False,
                'assigned_user_name': rec.assigned_user_id.name if rec.assigned_user_id else '',
                'priority': rec.priority,
                'state': rec.state,
                'submission_date': fields.Datetime.to_string(rec.submission_date) if rec.submission_date else False,
                'resolution_date': fields.Datetime.to_string(rec.resolution_date) if rec.resolution_date else False,
            }
            for rec in records
        ]

    @api.model
    def get_dashboard_stats(self, recent_limit=5):
        status_counts = self.get_status_counts()
        priority_stats = self.get_priority_statistics()
        high_priority_count = next(
            (item['count'] for item in priority_stats if item['priority'] == 'high'),
            0,
        )
        return {
            'total_complaints': status_counts['total'],
            'new_complaints': status_counts['new'],
            'in_progress_complaints': status_counts['in_progress'],
            'resolved_complaints': status_counts['resolved'],
            'rejected_complaints': status_counts['rejected'],
            'high_priority_complaints': high_priority_count,
            'category_stats': self.get_category_statistics(),
            'priority_stats': priority_stats,
            'recent_complaints': self.get_recent_complaints(limit=recent_limit),
        }
