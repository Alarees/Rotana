# -*- coding: utf-8 -*-
from odoo import fields
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestDashboardFigures(TransactionCase):
    """استبعاد المبيعات الداخلية وتحويل العملات بالسعر الصحيح."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        group = cls.env.ref('rotana_management_dashboard.group_rotana_dashboard_manager')
        cls.company = cls.env.company
        cls.sister = cls.env['res.company'].create({'name': 'Rotana Test Sister'})
        cls.sister.partner_id.write({'company_id': False})
        cls.viewer = cls.env['res.users'].create({
            'name': 'Figures viewer', 'login': 'rmd_figures_viewer', 'tz': 'UTC',
            'company_id': cls.company.id,
            'company_ids': [(6, 0, [cls.company.id, cls.sister.id])],
            'group_ids': [(6, 0, [group.id, cls.env.ref('base.group_user').id])],
        })
        cls.model = cls.env['rotana.management.dashboard'].with_user(cls.viewer)
        cls.customer = cls.env['res.partner'].create({'name': 'Outside customer'})
        cls.product = cls.env['product.product'].create({'name': 'Flour test', 'list_price': 100.0})
        cls.today = fields.Date.today()

    def _order(self, partner, pricelist=None):
        vals = {
            'partner_id': partner.id,
            'company_id': self.company.id,
            'order_line': [(0, 0, {
                'product_id': self.product.id, 'product_uom_qty': 1, 'price_unit': 100.0})],
        }
        if pricelist:
            vals['pricelist_id'] = pricelist.id
        order = self.env['sale.order'].create(vals)
        order.action_confirm()
        return order

    def _overview(self, external_only):
        return self.model.get_sales_overview(
            self.today, self.today, [self.company.id], False, external_only)

    def _total(self, external_only):
        data = self._overview(external_only)
        return next(c['total'] for c in data['companies'] if c['id'] == self.company.id)

    def test_intercompany_orders_are_excluded_by_default(self):
        ext_before, all_before = self._total(True), self._total(False)
        outside = self._order(self.customer)
        inside = self._order(self.sister.partner_id)
        self.assertAlmostEqual(self._total(True) - ext_before, outside.amount_total, places=2)
        self.assertAlmostEqual(
            self._total(False) - all_before, outside.amount_total + inside.amount_total, places=2)

    def test_missing_rate_is_reported_and_not_added_one_to_one(self):
        foreign = self.env['res.currency'].with_context(active_test=False).search(
            [('name', '=', 'AED' if self.company.currency_id.name != 'AED' else 'EUR')], limit=1)
        foreign.active = True
        self.env['res.currency.rate'].search([('currency_id', '=', foreign.id)]).unlink()
        pricelist = self.env['product.pricelist'].create({'name': 'FX test', 'currency_id': foreign.id})
        before = self._total(True)
        self._order(self.customer, pricelist)
        data = self._overview(True)
        row = next(c for c in data['companies'] if c['id'] == self.company.id)
        self.assertAlmostEqual(row['total'], before, places=2)
        self.assertTrue(any(w['currency'] == foreign.name for w in data['warnings']))
