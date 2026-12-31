from datetime import timedelta

from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError

GROUP = 'rotana_inline_backdate.group_backdate'


class RotanaBackdateTools(models.AbstractModel):
    _name = 'rotana.backdate.tools'
    _description = 'Backdate Tools'

    def _rotana_day(self, date):
        return fields.Datetime.context_timestamp(self, date).date()

    def _rotana_effective(self, date):
        """A standard Odoo date (order date, accounting date...) is a backdate
        when it is before today and the user is allowed to back-date."""
        if not date or self.env.su or not self.env.user.has_group(GROUP):
            return False
        return date if self._rotana_day(date) < fields.Date.context_today(self) else False

    def _rotana_check_period(self, date, sale=False, purchase=False):
        """Day limit and accounting lock dates, checked when the date is applied."""
        for record in self:
            company = record.company_id or self.env.company
            day = record._rotana_day(date)
            limit = company.rotana_backdate_max_days
            if limit and (fields.Date.context_today(record) - day).days > limit:
                raise UserError(_('%(name)s: the backdate can be at most %(days)s days old.',
                                  name=record.display_name, days=limit))
            violations = company._get_lock_date_violations(
                day, fiscalyear=True, sale=sale, purchase=purchase, tax=False, hard=True)
            if violations:
                raise UserError(_('%(name)s: %(day)s is in a locked period (locked until %(lock)s).',
                                  name=record.display_name, day=day,
                                  lock=max(v[0] for v in violations)))

    def _rotana_log(self, date):
        self.env['rotana.backdate.log'].sudo().create([{
            'name': record.display_name,
            'res_model': record._name,
            'res_id': record.id,
            'company_id': (record.company_id or self.env.company).id,
            'user_id': self.env.uid,
            'backdate': date,
        } for record in self])


class RotanaBackdateMixin(models.AbstractModel):
    """For documents that have no editable standard date."""
    _name = 'rotana.backdate.mixin'
    _inherit = 'rotana.backdate.tools'
    _description = 'Inline Backdate'

    rotana_backdate = fields.Datetime(
        string='Backdate', copy=False, tracking=True,
        help='Leave empty to use the current date and time.')

    @api.constrains('rotana_backdate')
    def _check_rotana_backdate(self):
        for record in self.filtered('rotana_backdate'):
            if record.rotana_backdate > fields.Datetime.now() + timedelta(minutes=5):
                raise ValidationError(_('The backdate cannot be in the future.'))
            if not self.env.su and not self.env.user.has_group(GROUP):
                raise ValidationError(_('You are not allowed to set a backdate.'))
