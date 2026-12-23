from odoo import fields, models


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    show_trade_summary_dashboard = fields.Boolean(
        related='company_id.show_trade_summary_dashboard', readonly=False)
