from odoo import api, fields, models


class PurchaseOrder(models.Model):
    _name = 'purchase.order'
    _inherit = ['purchase.order', 'rotana.backdate.tools']

    rotana_backdated = fields.Boolean(copy=False, readonly=True)
    rotana_show_warning = fields.Boolean(compute='_compute_rotana_show_warning')

    @api.depends('date_order', 'state')
    @api.depends_context('uid')
    def _compute_rotana_show_warning(self):
        for order in self:
            order.rotana_show_warning = bool(
                order.state in ('draft', 'sent', 'to approve')
                and order._rotana_effective(order.date_order))

    def button_approve(self, force=False):
        dated = {}
        for order in self:
            date = order._rotana_effective(order.date_order)
            if date:
                order._rotana_check_period(date, purchase=True)
                dated[order] = date
        res = super().button_approve(force=force)
        for order, date in dated.items():
            if order.state == 'purchase':
                order.write({'date_order': date, 'date_approve': date, 'rotana_backdated': True})
                pickings = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
                pickings.sudo().write({'rotana_backdate': date})
                order._rotana_log(date)
        return res

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.rotana_backdated:
            day = self._rotana_day(self.date_order)
            vals.update(invoice_date=day, date=day)
            if not vals.get('invoice_payment_term_id'):
                vals['invoice_date_due'] = day
        return vals
