from odoo import api, models


class AccountMove(models.Model):
    _inherit = 'account.move'

    @api.model_create_multi
    def create(self, vals_list):
        day = self.env.context.get('rotana_entry_date')
        if day:
            vals_list = [dict(vals, date=day) for vals in vals_list]
        return super().create(vals_list)
