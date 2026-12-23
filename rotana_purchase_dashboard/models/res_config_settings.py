from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    show_purchase_dashboard = fields.Boolean(
        related='company_id.show_purchase_dashboard', readonly=False)
