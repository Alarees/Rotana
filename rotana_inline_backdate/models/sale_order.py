from odoo import api, fields, models


class SaleOrder(models.Model):
    _name = 'sale.order'
    _inherit = ['sale.order', 'rotana.backdate.tools']

    rotana_backdated = fields.Boolean(copy=False, readonly=True)
    rotana_show_warning = fields.Boolean(compute='_compute_rotana_show_warning')

    @api.depends('date_order', 'state')
    @api.depends_context('uid')
    def _compute_rotana_show_warning(self):
        for order in self:
            order.rotana_show_warning = bool(
                order.state in ('draft', 'sent') and order._rotana_effective(order.date_order))

    def action_confirm(self):
        # The order date is the backdate. Standard Odoo overwrites it on
        # confirmation, so keep it here and restore it afterwards.
        dated = {}
        for order in self:
            date = order._rotana_effective(order.date_order)
            if date:
                order._rotana_check_period(date, sale=True)
                dated[order] = date
        res = super().action_confirm()
        for order, date in dated.items():
            if order.state == 'sale':
                order.write({'date_order': date, 'rotana_backdated': True})
                pickings = order.picking_ids.filtered(lambda p: p.state not in ('done', 'cancel'))
                pickings.sudo().write({'rotana_backdate': date})
                order._rotana_log(date)
        return res

    def _prepare_invoice(self):
        vals = super()._prepare_invoice()
        if self.rotana_backdated:
            day = self._rotana_day(self.date_order)
            vals['invoice_date'] = day
            # With payment terms the due date is computed from invoice_date
            if not vals.get('invoice_payment_term_id'):
                vals['invoice_date_due'] = day
        return vals
