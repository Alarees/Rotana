from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    show_inventory_dashboard = fields.Boolean(
        related='company_id.show_inventory_dashboard', readonly=False)
