from collections import OrderedDict, defaultdict

from odoo import _, models
from odoo.tools import float_is_zero

NO_WAREHOUSE = 0


class RotanaReportDashboard(models.AbstractModel):
    _inherit = 'rotana.report.dashboard'

    def _dashboard_definitions(self):
        defs = super()._dashboard_definitions()
        fs = self._field_string
        defs['inventory'] = {
            'enabled_field': 'show_inventory_dashboard',
            'redirect_action': 'stock.stock_picking_type_action',
            'reports': OrderedDict([
                ('quantities', {
                    'title': _("Item Quantities by Warehouse"),
                    'provider': '_inventory_quantities_rows',
                    'group_totals': True,
                    'show_grand': False,   # units differ between items
                    'grand_label': '',
                    'columns': OrderedDict([
                        # labels of real fields follow the user's language
                        ('default_code', {'label': fs('product.product', 'default_code'), 'type': 'char'}),
                        ('product_id', {'label': _("Product"), 'type': 'char'}),
                        ('uom_id', {'label': fs('product.template', 'uom_id'), 'type': 'char'}),
                        ('opening', {'label': _("Opening Balance"), 'type': 'float',
                                     'summable': True, 'per_unit': True}),
                        ('qty_in', {'label': _("In"), 'type': 'float',
                                    'summable': True, 'per_unit': True}),
                        ('qty_out', {'label': _("Out"), 'type': 'float',
                                     'summable': True, 'per_unit': True}),
                        ('balance', {'label': _("Balance"), 'type': 'float',
                                     'summable': True, 'per_unit': True}),
                        ('warehouse_id', {'label': _("Warehouse"), 'type': 'char'}),
                        ('categ_id', {'label': fs('product.template', 'categ_id'), 'type': 'char'}),
                        ('barcode', {'label': fs('product.product', 'barcode'), 'type': 'char'}),
                    ]),
                    'default': ['default_code', 'product_id', 'uom_id',
                                'opening', 'qty_in', 'qty_out', 'balance'],
                }),
            ]),
        }
        return defs

    # ------------------------------------------------------------------
    def _inventory_quantities_rows(self, rdef, date_from, date_to):
        """One row per (warehouse, product) that moved during the period
        or has a non-zero balance at the end of it.

        in  = quantity entering an internal location of the warehouse from outside it
        out = quantity leaving an internal location of the warehouse to outside it
        opening = (in - out) of all done moves before date_from
        balance = opening + in - out
        Internal locations that belong to no warehouse are grouped apart.
        """
        start, end = self._day_bounds(date_from, date_to)
        MoveLine = self.env['stock.move.line']
        base = [
            ('state', '=', 'done'),
            ('company_id', '=', self.env.company.id),
            ('product_id.is_storable', '=', True),
        ]

        def wh_of(loc):
            """Warehouse bucket of an internal location, None if not internal."""
            if loc.usage != 'internal':
                return None
            return loc.warehouse_id.id or NO_WAREHOUSE

        def collect(domain):
            """-> {(wh, product): [in, out]}"""
            out = defaultdict(lambda: [0.0, 0.0])
            groups = MoveLine._read_group(
                domain, ['product_id', 'location_id', 'location_dest_id'],
                ['quantity_product_uom:sum'])
            for product, src, dst, qty in groups:
                s, d = wh_of(src), wh_of(dst)
                if d is not None and d != s:
                    out[(d, product.id)][0] += qty
                if s is not None and s != d:
                    out[(s, product.id)][1] += qty
            return out

        period = collect(base + [('date', '>=', start), ('date', '<=', end)])
        before = collect(base + [('date', '<', start)])

        # show items that moved in the period or still have stock, so the
        # warehouse total of the balance column covers all of its stock
        keys = []
        for key in set(period) | set(before):
            q_in, q_out = period.get(key, (0.0, 0.0))
            b_in, b_out = before.get(key, (0.0, 0.0))
            moved = not (float_is_zero(q_in, 6) and float_is_zero(q_out, 6))
            if moved or not float_is_zero(b_in - b_out + q_in - q_out, 6):
                keys.append(key)

        products = self.env['product.product'].browse(list({k[1] for k in keys})).with_context(
            display_default_code=False)
        product_by_id = {p.id: p for p in products}
        warehouses = {w.id: w for w in self.env['stock.warehouse'].browse(
            list({k[0] for k in keys if k[0]}))}

        items = []
        for wh_id, prod_id in sorted(keys, key=lambda k: (
                k[0], product_by_id[k[1]].default_code or '', product_by_id[k[1]].display_name)):
            product = product_by_id[prod_id]
            q_in, q_out = period.get((wh_id, prod_id), (0.0, 0.0))
            b_in, b_out = before.get((wh_id, prod_id), (0.0, 0.0))
            opening = b_in - b_out
            wh_name = warehouses[wh_id].name if wh_id else _("Locations without warehouse")
            items.append({
                'group_key': wh_id,
                'group_label': _("Warehouse: %s", wh_name) if wh_id else wh_name,
                'unit_key': product.uom_id.id,
                'values': {
                    'default_code': product.default_code or '',
                    'product_id': product.display_name,
                    'uom_id': product.uom_id.name,
                    'opening': float(opening),
                    'qty_in': float(q_in),
                    'qty_out': float(q_out),
                    'balance': float(opening + q_in - q_out),
                    'warehouse_id': wh_name,
                    'categ_id': product.categ_id.complete_name or '',
                    'barcode': product.barcode or '',
                },
            })
        return items
