from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import ValidationError
from odoo.tests import TransactionCase, tagged


@tagged('post_install', '-at_install')
class TestInlineBackdate(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(user=cls.env.ref('base.user_admin'))
        cls.product = cls.env['product.product'].create({'name': 'Backdate item', 'is_storable': True})
        cls.partner = cls.env['res.partner'].create({'name': 'Vendor'})
        cls.past = fields.Datetime.now().replace(hour=10, minute=0, second=0, microsecond=0) - timedelta(days=10)
        cls.location = cls.env['stock.warehouse'].search(
            [('company_id', '=', cls.env.company.id)], limit=1).lot_stock_id

    def _purchase(self):
        return self.env['purchase.order'].create({
            'partner_id': self.partner.id,
            'date_order': self.past,
            'order_line': [Command.create({
                'product_id': self.product.id, 'product_qty': 5, 'price_unit': 10})],
        })

    def test_purchase_to_bill(self):
        order = self._purchase()
        order.button_confirm()
        if order.state == 'to approve':
            order.button_approve()
        picking = order.picking_ids
        self.assertEqual(order.date_approve, self.past)
        self.assertEqual(picking.rotana_backdate, self.past)
        picking.move_ids.quantity = 5
        picking.move_ids.picked = True
        picking.button_validate()
        self.assertEqual(picking.date_done, self.past)
        self.assertEqual(picking.move_ids.date, self.past)
        order.action_create_invoice()
        self.assertEqual(order.invoice_ids.invoice_date, self.past.date())

    def test_inventory_adjustment(self):
        quant = self.env['stock.quant'].with_context(inventory_mode=True).create({
            'product_id': self.product.id, 'location_id': self.location.id,
            'inventory_quantity': 3, 'accounting_date': self.past.date()})
        quant.action_apply_inventory()
        move = self.env['stock.move'].search([('product_id', '=', self.product.id)])
        self.assertEqual(move.date.date(), self.past.date())

    def test_scrap(self):
        scrap = self.env['stock.scrap'].create({
            'product_id': self.product.id, 'scrap_qty': 1,
            'location_id': self.location.id, 'date_done': self.past})
        scrap.do_scrap()
        self.assertEqual(scrap.date_done, self.past)
        self.assertEqual(scrap.move_ids.date, self.past)

    def test_future_date_rejected(self):
        production = self.env['mrp.production'].create({'product_id': self.product.id})
        with self.assertRaises(ValidationError):
            production.rotana_backdate = fields.Datetime.now() + timedelta(days=1)
