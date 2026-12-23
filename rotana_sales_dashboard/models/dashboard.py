from collections import OrderedDict

from odoo import _, models

# Column labels are taken from the field definitions (so they follow the user's
# language); these two paths point to the header fields of the sale order.
LINE_LABEL_FROM = {
    'order_id.name': ('sale.order', 'name'),
    'order_id.date_order': ('sale.order', 'date_order'),
}
LINE_BASE = {
    'model': 'sale.order.line',
    'domain': [('order_id.state', '=', 'sale'), ('display_type', '=', False)],
    'date_field': 'order_id.date_order',
    'name_field': 'order_id.name',
    'company_field': 'company_id',
    'exclude_flags': ('is_downpayment', 'is_optional'),
    'label_from': LINE_LABEL_FROM,
}


class RotanaReportDashboard(models.AbstractModel):
    _inherit = 'rotana.report.dashboard'

    def _dashboard_definitions(self):
        defs = super()._dashboard_definitions()
        defs['sales'] = {
            'enabled_field': 'show_sales_dashboard',
            'redirect_action': 'sale.action_quotations_with_onboarding',
            'reports': OrderedDict([
                ('invoices', {
                    'model': 'sale.order',
                    'title': _("Sales Invoices"),
                    'domain': [('state', '=', 'sale')],
                    'date_field': 'date_order',
                    'name_field': 'name',
                    'company_field': 'company_id',
                    'group': None,
                    'grand_label': _("Total Sales Invoices"),
                    'default': ['name', 'partner_id', 'date_order', 'amount_total'],
                }),
                ('items', dict(
                    LINE_BASE,
                    title=_("Sales by Item"),
                    group='product_id',
                    group_prefix=_("Item: "),
                    grand_label=_("Total of all items"),
                    default=['order_id.name', 'order_partner_id', 'order_id.date_order',
                             'product_uom_id', 'product_uom_qty', 'price_unit', 'price_subtotal'],
                )),
                ('customers', dict(
                    LINE_BASE,
                    title=_("Sales by Customer"),
                    group='order_partner_id',
                    group_prefix=_("Customer: "),
                    grand_label=_("Total of all customers"),
                    default=['order_id.name', 'product_id', 'order_id.date_order',
                             'product_uom_id', 'product_uom_qty', 'price_unit', 'price_subtotal'],
                )),
            ]),
        }
        return defs
