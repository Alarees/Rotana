from odoo import fields, models


class ResCompany(models.Model):
    _inherit = 'res.company'

    rotana_backdate_max_days = fields.Integer(string='Backdate Limit (days)', default=0)


class ResConfigSettings(models.TransientModel):
    _inherit = 'res.config.settings'

    rotana_backdate_max_days = fields.Integer(
        related='company_id.rotana_backdate_max_days', readonly=False)
