from odoo import models


class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'rotana.backdate.mixin']

    def button_approve(self, force=False):
        dated = self.filtered('rotana_backdate')
        dated._rotana_check_period(purchase=True)
        res = super().button_approve(force=force)
        for order in dated.filtered(lambda o: o.state == 'purchase'):
            order.write({'date_order': order.rotana_backdate, 'date_approve': order.rotana_backdate})
            pickings = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
            pickings.sudo().write({'rotana_backdate': order.rotana_backdate})
            order._rotana_log()
        return res

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.rotana_backdate:
            day = self._rotana_day()
            vals.update(invoice_date=day, date=day)
        return vals
