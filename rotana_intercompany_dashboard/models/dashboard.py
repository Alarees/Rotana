from collections import OrderedDict, defaultdict

from odoo import _, fields, models
from odoo.exceptions import AccessError

GROUP = 'rotana_intercompany_dashboard.group_intercompany_user'
PRICE_TOLERANCE = 0.02
QTY_TOLERANCE = 0.001


class RotanaReportDashboard(models.AbstractModel):
    _inherit = 'rotana.report.dashboard'

    def _dashboard_definitions(self):
        defs = super()._dashboard_definitions()
        is_dc = self.env.company.rotana_ic_role == 'distribution'

        def num(label, per_unit=False):
            return {'label': label, 'type': 'float', 'summable': True,
                    'per_unit': per_unit, 'digits': 2}

        columns = OrderedDict([
            ('default_code', {'label': self._field_string('product.product', 'default_code'), 'type': 'char'}),
            ('product_id', {'label': _("Product"), 'type': 'char'}),
            ('uom_id', {'label': self._field_string('product.template', 'uom_id'), 'type': 'char'}),
            ('sale_qty', num(_("Sales Qty"), True)),
            ('sale_amount', num(_("Sales Amount"))),
            ('sale_inv_qty', num(_("Invoiced Sales Qty"), True)),
            ('sale_inv_amount', num(_("Invoiced Sales Amount"))),
            ('pur_qty', num(_("Purchase Qty"), True)),
            ('pur_amount', num(_("Purchase Amount"))),
            ('pur_inv_qty', num(_("Billed Purchase Qty"), True)),
            ('pur_inv_amount', num(_("Billed Purchase Amount"))),
            ('diff_qty', num(_("Order Qty Difference"), True)),
            ('diff_inv_qty', num(_("Invoiced Qty Difference"), True)),
            ('diff_inv_amount', num(_("Invoiced Amount Difference"))),
            ('note', {'label': _("Difference Note"), 'type': 'char'}),
        ])
        sales = ['sale_qty', 'sale_amount', 'sale_inv_qty', 'sale_inv_amount']
        purchases = ['pur_qty', 'pur_amount', 'pur_inv_qty', 'pur_inv_amount']
        ordered = purchases + sales if is_dc else sales + purchases
        defs['intercompany'] = {
            'enabled_field': 'show_intercompany_dashboard',
            'redirect_action': False,
            'reports': OrderedDict([
                ('reconciliation', {
                    'title': _("Purchases vs Center Sales") if is_dc else _("Sales vs Center Purchases"),
                    'provider': '_intercompany_rows',
                    'group_totals': True,
                    'show_grand': True,
                    'grand_label': "Grand Total",
                    'columns': columns,
                    'default': ['default_code', 'product_id', 'uom_id'] + ordered
                    + ['diff_qty', 'diff_inv_amount', 'note'],
                }),
            ]),
        }
        return defs

    # ------------------------------------------------------------------
    # Data. The scope is decided only by the server (current company and its
    # role); nothing from the client selects a company or a partner. sudo() is
    # used to read the counterpart side, always restricted to the pair, and only
    # aggregated figures are returned.
    # ------------------------------------------------------------------
    def _intercompany_rows(self, rdef, date_from, date_to):
        company = self.env.company
        role = company.rotana_ic_role
        if not role or not self.env.user.has_group(GROUP):
            raise AccessError(_("You are not allowed to open this dashboard."))
        other_role = 'distribution' if role == 'production' else 'production'
        counterparts = self.env['res.company'].sudo().search([('rotana_ic_role', '=', other_role)])

        totals = defaultdict(lambda: defaultdict(float))
        for other in counterparts:
            own = company.sudo()
            prod, dc = (own, other) if role == 'production' else (other, own)
            self._ic_collect(totals, other.id, prod, dc, date_from, date_to)

        products = self.env['product.product'].sudo().with_context(display_default_code=False).browse(
            list({key[1] for key in totals}))
        product_by_id = {p.id: p for p in products}
        names = {c.id: c.name for c in counterparts}
        prefix = _("Distribution Center: ") if role == 'production' else _("Production Center: ")

        items = []
        for key in sorted(totals, key=lambda k: (
                names[k[0]], product_by_id[k[1]].default_code or '', product_by_id[k[1]].display_name)):
            product = product_by_id[key[1]]
            data = totals[key]
            values = {
                name: float(data[name]) for name in (
                    'sale_qty', 'sale_amount', 'sale_inv_qty', 'sale_inv_amount',
                    'pur_qty', 'pur_amount', 'pur_inv_qty', 'pur_inv_amount')
            }
            values.update({
                'default_code': product.default_code or '',
                'product_id': product.display_name,
                'uom_id': product.uom_id.name,
                'diff_qty': values['sale_qty'] - values['pur_qty'],
                'diff_inv_qty': values['sale_inv_qty'] - values['pur_inv_qty'],
                'diff_inv_amount': values['sale_inv_amount'] - values['pur_inv_amount'],
            })
            values['note'] = self._ic_note(values)
            items.append({
                'group_key': key[0],
                'group_label': prefix + names[key[0]],
                'unit_key': product.uom_id.id,
                'values': values,
            })
        return items

    def _ic_collect(self, totals, key, prod, dc, date_from, date_to):
        """Add the figures of one (production, distribution) pair."""
        start, end = self._day_bounds(date_from, date_to)
        env = self.sudo().env
        rate_date = fields.Date.from_string(date_to)

        self._ic_add(totals, key, 'sale', env['sale.order.line'], [
            ('company_id', '=', prod.id),
            ('order_id.partner_id', 'child_of', dc.partner_id.id),
            ('state', '=', 'sale'),
            ('order_id.date_order', '>=', start),
            ('order_id.date_order', '<=', end),
            ('display_type', '=', False),
            ('is_downpayment', '=', False),
        ], 'product_uom_qty', prod, rate_date)

        self._ic_add(totals, key, 'pur', env['purchase.order.line'], [
            ('company_id', '=', dc.id),
            ('order_id.partner_id', 'child_of', prod.partner_id.id),
            ('state', '=', 'purchase'),
            ('order_id.date_order', '>=', start),
            ('order_id.date_order', '<=', end),
            ('display_type', '=', False),
        ], 'product_qty', dc, rate_date)

        invoices = (
            ('sale_inv', prod, dc.partner_id, 'out_invoice', 'out_refund'),
            ('pur_inv', dc, prod.partner_id, 'in_invoice', 'in_refund'),
        )
        for metric, company, partner, invoice_type, refund_type in invoices:
            for move_type, sign in ((invoice_type, 1), (refund_type, -1)):
                self._ic_add(totals, key, metric, env['account.move.line'], [
                    ('company_id', '=', company.id),
                    ('move_id.partner_id', 'child_of', partner.id),
                    ('move_id.move_type', '=', move_type),
                    ('move_id.state', '=', 'posted'),
                    ('move_id.invoice_date', '>=', date_from),
                    ('move_id.invoice_date', '<=', date_to),
                    ('display_type', '=', 'product'),
                ], 'quantity', company, rate_date, sign)

    def _ic_add(self, totals, key, metric, Model, domain, qty_field, company, rate_date, sign=1):
        groups = Model._read_group(
            domain + [('product_id', '!=', False)],
            ['product_id', 'product_uom_id', 'currency_id'],
            [f'{qty_field}:sum', 'price_subtotal:sum'])
        for product, uom, currency, qty, amount in groups:
            if uom and uom != product.uom_id:
                qty = uom._compute_quantity(qty, product.uom_id, round=False)
            if currency and currency != company.currency_id:
                amount = currency._convert(amount, company.currency_id, company, rate_date)
            line = totals[(key, product.id)]
            line[f'{metric}_qty'] += sign * qty
            line[f'{metric}_amount'] += sign * amount

    def _ic_note(self, v):
        notes = []
        if min(v['sale_amount'], v['pur_amount'], v['sale_inv_amount'], v['pur_inv_amount']) < 0:
            notes.append(_("Negative amount, check prices"))
        if abs(v['diff_qty']) > QTY_TOLERANCE:
            notes.append(_("Sales and purchase orders differ"))
        if v['diff_inv_qty'] > QTY_TOLERANCE:
            notes.append(_("Purchase bills missing"))
        elif v['diff_inv_qty'] < -QTY_TOLERANCE:
            notes.append(_("Billed purchases exceed invoiced sales"))
        if v['sale_qty'] - v['sale_inv_qty'] > QTY_TOLERANCE:
            notes.append(_("Sales not fully invoiced"))
        if v['sale_inv_qty'] > QTY_TOLERANCE and v['pur_inv_qty'] > QTY_TOLERANCE:
            sale_price = v['sale_inv_amount'] / v['sale_inv_qty']
            bill_price = v['pur_inv_amount'] / v['pur_inv_qty']
            if sale_price and abs(sale_price - bill_price) / abs(sale_price) > PRICE_TOLERANCE:
                notes.append(_("Price difference"))
        return ' | '.join(notes) or _("Matched")
