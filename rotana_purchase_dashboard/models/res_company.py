from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    show_purchase_dashboard = fields.Boolean(string='Show Purchase Dashboard Reports')
