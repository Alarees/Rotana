from collections import OrderedDict, defaultdict

from odoo import _, models


class RotanaReportDashboard(models.AbstractModel):
    _inherit = 'rotana.report.dashboard'

    def _dashboard_definitions(self):
        defs = super()._dashboard_definitions()
        fs = self._field_string
        defs['trade_summary'] = {
            'enabled_field': 'show_trade_summary_dashboard',
            # root app menu: no redirect, the dashboard shows a notice when disabled
            'reports': OrderedDict([
                ('summary', {
                    'title': _("Purchase & Sales Summary"),
                    'provider': '_trade_summary_rows',
                    'group_totals': True,
                    'show_grand': False,
                    'grand_label': '',
                    'columns': OrderedDict([
                        ('default_code', {'label': fs('product.product', 'default_code'), 'type': 'char'}),
                        ('product_id', {'label': _("Product"), 'type': 'char'}),
                        ('uom_id', {'label': fs('product.template', 'uom_id'), 'type': 'char'}),
                        ('purchased', {'label': _("Purchased"), 'type': 'float',
                                       'summable': True, 'per_unit': True}),
                        ('received', {'label': _("Received"), 'type': 'float',
                                      'summable': True, 'per_unit': True}),
                        ('purchase_billed', {'label': _("Purchase Billed"), 'type': 'float',
                                             'summable': True, 'per_unit': True}),
                        ('sold', {'label': _("Sold"), 'type': 'float',
                                  'summable': True, 'per_unit': True}),
                        ('delivered', {'label': _("Delivered"), 'type': 'float',
                                       'summable': True, 'per_unit': True}),
                        ('sales_invoiced', {'label': _("Sales Invoiced"), 'type': 'float',
                                            'summable': True, 'per_unit': True}),
                        ('remaining', {'label': _("Remaining (Purchased - Sold)"), 'type': 'float',
                                       'summable': True, 'per_unit': True}),
                        ('pending_receipt', {'label': _("Pending Receipt"), 'type': 'float',
                                             'summable': True, 'per_unit': True}),
                        ('pending_bill', {'label': _("Pending Billing"), 'type': 'float',
                                          'summable': True, 'per_unit': True}),
                        ('pending_delivery', {'label': _("Pending Delivery"), 'type': 'float',
                                              'summable': True, 'per_unit': True}),
                        ('pending_invoice', {'label': _("Pending Invoicing"), 'type': 'float',
                                             'summable': True, 'per_unit': True}),
                        ('categ_id', {'label': fs('product.template', 'categ_id'), 'type': 'char'}),
                        ('barcode', {'label': fs('product.product', 'barcode'), 'type': 'char'}),
                    ]),
                    'default': ['default_code', 'product_id', 'uom_id',
                                'purchased', 'received', 'purchase_billed',
                                'sold', 'delivered', 'sales_invoiced', 'remaining'],
                }),
            ]),
        }
        return defs

    # ------------------------------------------------------------------
    def _trade_summary_rows(self, rdef, date_from, date_to):
        """One row per product (in the product's own unit of measure).

        Orders are selected by *order date* inside the period; received / delivered /
        invoiced are the quantities of those orders up to today.
        Remaining = purchased - sold.
        """
        start, end = self._day_bounds(date_from, date_to)
        company = self.env.company
        PurchaseLine = self.env['purchase.order.line']
        SaleLine = self.env['sale.order.line']
        data = defaultdict(lambda: defaultdict(float))
        products = {}

        def convert(qty, uom, product):
            if not qty:
                return 0.0
            if uom == product.uom_id:
                return float(qty)
            return float(uom._compute_quantity(qty, product.uom_id, round=False))

        def collect(Model, domain, flags, metrics):
            for flag in flags:
                if flag in Model._fields:
                    domain = domain + [(flag, '=', False)]
            groups = Model._read_group(
                domain, ['product_id', 'product_uom_id'],
                [f'{src}:sum' for src in metrics.values()])
            for product, uom, *quantities in groups:
                products[product.id] = product
                for name, qty in zip(metrics, quantities):
                    data[product.id][name] += convert(qty, uom, product)

        if PurchaseLine.has_access('read'):
            collect(PurchaseLine, [
                ('state', '=', 'purchase'), ('display_type', '=', False),
                ('company_id', '=', company.id),
                ('date_order', '>=', start), ('date_order', '<=', end),
                ('product_id.type', '=', 'consu'),
            ], ('is_downpayment',), OrderedDict([
                ('purchased', 'product_qty'), ('received', 'qty_received'),
                ('purchase_billed', 'qty_invoiced')]))
        if SaleLine.has_access('read'):
            collect(SaleLine, [
                ('order_id.state', '=', 'sale'), ('display_type', '=', False),
                ('company_id', '=', company.id),
                ('order_id.date_order', '>=', start), ('order_id.date_order', '<=', end),
                ('product_id.type', '=', 'consu'),
            ], ('is_downpayment', 'is_optional'), OrderedDict([
                ('sold', 'product_uom_qty'), ('delivered', 'qty_delivered'),
                ('sales_invoiced', 'qty_invoiced')]))

        recs = self.env['product.product'].browse(list(products)).with_context(display_default_code=False)
        by_id = {p.id: p for p in recs}
        items = []
        for pid in sorted(by_id, key=lambda i: (by_id[i].default_code or '', by_id[i].display_name)):
            product, d = by_id[pid], data[pid]
            purchased, sold = d['purchased'], d['sold']
            items.append({
                'group_key': product.uom_id.id,
                'group_label': _("Unit: %s", product.uom_id.name),
                'unit_key': product.uom_id.id,
                'values': {
                    'default_code': product.default_code or '',
                    'product_id': product.display_name,
                    'uom_id': product.uom_id.name,
                    'purchased': purchased,
                    'received': d['received'],
                    'purchase_billed': d['purchase_billed'],
                    'sold': sold,
                    'delivered': d['delivered'],
                    'sales_invoiced': d['sales_invoiced'],
                    'remaining': purchased - sold,
                    'pending_receipt': purchased - d['received'],
                    'pending_bill': purchased - d['purchase_billed'],
                    'pending_delivery': sold - d['delivered'],
                    'pending_invoice': sold - d['sales_invoiced'],
                    'categ_id': product.categ_id.complete_name or '',
                    'barcode': product.barcode or '',
                },
            })
        return items
