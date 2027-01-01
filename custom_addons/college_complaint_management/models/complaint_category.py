# pyrefly: ignore[missing-import]
from odoo import _, api, fields, models
# pyrefly: ignore[missing-import]
from odoo.exceptions import ValidationError


class ComplaintCategory(models.Model):
    _name = 'college.complaint.category'
    _description = 'Complaint Category'
    _rec_name = 'name'
    _rec_names_search = ['name', 'code']
    _order = 'sequence asc, name asc, id asc'

    name = fields.Char(
        string='Category Name',
        required=True,
        index=True,
    )
    code = fields.Char(
        string='Code',
        index=True,
    )
    description = fields.Text(
        string='Description',
    )
    sequence = fields.Integer(
        string='Sequence',
        default=10,
    )
    active = fields.Boolean(
        string='Active',
        default=True,
    )
    color = fields.Integer(
        string='Color Index',
        default=0,
    )
    complaint_ids = fields.One2many(
        comodel_name='college.complaint',
        inverse_name='category_id',
        string='Complaints',
    )
    complaint_count = fields.Integer(
        string='Total Complaints',
        compute='_compute_complaint_count',
    )
    open_complaint_count = fields.Integer(
        string='Open Complaints',
        compute='_compute_complaint_count',
    )

    _name_unique = models.UniqueIndex(
        '(lower(btrim(name)))',
        'Complaint category name must be unique.',
    )
    _code_unique = models.UniqueIndex(
        "(lower(btrim(code))) WHERE code IS NOT NULL AND btrim(code) <> ''",
        'Complaint category code must be unique.',
    )

    @api.constrains('name')
    def _check_name(self):
        for record in self:
            if not record.name or not record.name.strip():
                raise ValidationError(_('Category Name cannot be empty.'))

    def _compute_complaint_count(self):
        saved_ids = [record.id for record in self if record.id]
        total_by_category = {}
        open_by_category = {}

        if saved_ids:
            Complaint = self.env['college.complaint']
            total_groups = Complaint._read_group(
                domain=[('category_id', 'in', saved_ids)],
                groupby=['category_id'],
                aggregates=['__count'],
            )
            total_by_category = {
                category.id: count
                for category, count in total_groups
                if category
            }

            open_groups = Complaint._read_group(
                domain=[
                    ('category_id', 'in', saved_ids),
                    ('state', 'in', ('new', 'in_progress')),
                ],
                groupby=['category_id'],
                aggregates=['__count'],
            )
            open_by_category = {
                category.id: count
                for category, count in open_groups
                if category
            }

        for record in self:
            record.complaint_count = total_by_category.get(record.id, 0)
            record.open_complaint_count = open_by_category.get(record.id, 0)

    @staticmethod
    def _normalize_vals(vals):
        normalized = dict(vals)
        if 'name' in normalized and isinstance(normalized['name'], str):
            normalized['name'] = normalized['name'].strip()
        if 'code' in normalized:
            code_val = normalized['code']
            if isinstance(code_val, str):
                code_clean = code_val.strip().upper()
                normalized['code'] = code_clean or False
        if 'description' in normalized and isinstance(normalized['description'], str):
            normalized['description'] = normalized['description'].strip()
        return normalized

    @api.model_create_multi
    def create(self, vals_list):
        cleaned_vals = [self._normalize_vals(vals) for vals in vals_list]
        return super().create(cleaned_vals)

    def write(self, vals):
        return super().write(self._normalize_vals(vals))

    def action_view_complaints(self):
        self.ensure_one()
        return {
            'type': 'ir.actions.act_window',
            'name': _('Complaints - %(category)s', category=self.name),
            'res_model': 'college.complaint',
            'view_mode': 'list,form',
            'domain': [('category_id', '=', self.id)],
            'context': {'default_category_id': self.id},
        }
