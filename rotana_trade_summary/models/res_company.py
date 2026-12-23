from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    show_trade_summary_dashboard = fields.Boolean(string='Show Purchase & Sales Summary Dashboard')
