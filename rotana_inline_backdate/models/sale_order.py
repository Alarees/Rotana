from odoo import models


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'rotana.backdate.mixin']

    def action_confirm(self):
        dated = self.filtered('rotana_backdate')
        dated._rotana_check_period(sale=True)
        res = super().action_confirm()
        for order in dated.filtered(lambda o: o.state == 'sale'):
            order.write({'date_order': order.rotana_backdate})
            pickings = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
            pickings.sudo().write({'rotana_backdate': order.rotana_backdate})
            order._rotana_log()
        return res

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.rotana_backdate:
            vals['invoice_date'] = self._rotana_day()
        return vals
