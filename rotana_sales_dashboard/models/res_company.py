from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    show_sales_dashboard = fields.Boolean(string='Show Sales Dashboard Reports')
