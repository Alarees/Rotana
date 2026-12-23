from collections import OrderedDict

from odoo import _, models

LINE_LABEL_FROM = {
    'order_id.name': ('purchase.order', 'name'),
}
LINE_BASE = {
    'model': 'purchase.order.line',
    'domain': [('state', '=', 'purchase'), ('display_type', '=', False)],
    'date_field': 'date_order',
    'name_field': 'order_id.name',
    'company_field': 'company_id',
    'exclude_flags': ('is_downpayment',),
    'label_from': LINE_LABEL_FROM,
}


class RotanaReportDashboard(models.AbstractModel):
    _inherit = 'rotana.report.dashboard'

    def _dashboard_definitions(self):
        defs = super()._dashboard_definitions()
        defs['purchase'] = {
            'enabled_field': 'show_purchase_dashboard',
            'redirect_action': 'purchase.purchase_rfq',
            'reports': OrderedDict([
                ('invoices', {
                    'model': 'purchase.order',
                    'title': _("Purchase Orders"),
                    'domain': [('state', '=', 'purchase')],
                    'date_field': 'date_order',
                    'name_field': 'name',
                    'company_field': 'company_id',
                    'group': None,
                    'grand_label': _("Total Purchase Orders"),
                    'default': ['name', 'partner_id', 'date_order', 'currency_id',
                                'amount_total', 'amount_total_cc'],
                }),
                ('items', dict(
                    LINE_BASE,
                    title=_("Purchases by Item"),
                    group='product_id',
                    group_prefix=_("Item: "),
                    grand_label=_("Total of all items"),
                    default=['order_id.name', 'partner_id', 'date_order', 'currency_id',
                             'product_uom_id', 'product_qty', 'price_unit',
                             'price_subtotal', 'price_total_cc'],
                )),
                ('suppliers', dict(
                    LINE_BASE,
                    title=_("Purchases by Supplier"),
                    group='partner_id',
                    group_prefix=_("Supplier: "),
                    grand_label=_("Total of all suppliers"),
                    default=['order_id.name', 'product_id', 'date_order', 'currency_id',
                             'product_uom_id', 'product_qty', 'price_unit',
                             'price_subtotal', 'price_total_cc'],
                )),
            ]),
        }
        return defs
