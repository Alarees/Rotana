from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    show_inventory_dashboard = fields.Boolean(string='Show Inventory Dashboard Reports')
