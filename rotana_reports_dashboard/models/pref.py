from odoo import fields, models


class RotanaReportDashboardPref(models.Model):
    _name = 'rotana.report.dashboard.pref'
    _description = 'Report Dashboard Column Preference'

    user_id = fields.Many2one(
        'res.users', required=True, ondelete='cascade', index=True,
        default=lambda self: self.env.uid)
    dashboard = fields.Char(required=True, index=True)
    report_key = fields.Char(required=True)
    paths = fields.Text(required=True, help='JSON list of field paths, in display order')
