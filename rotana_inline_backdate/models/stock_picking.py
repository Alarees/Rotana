from odoo import models


class StockPicking(models.Model):
    _name = 'stock.picking'
    _inherit = ['stock.picking', 'rotana.backdate.mixin']

    def _action_done(self):
        dated = self.filtered('rotana_backdate')
        if not dated:
            return super()._action_done()
        for picking in dated:
            picking._rotana_check_period(picking.rotana_backdate)
        res = True
        if self - dated:
            res = super(StockPicking, self - dated)._action_done()
        for picking in dated:
            date = picking.rotana_backdate
            # force_period_date is the accounting date of stock journal entries
            res = super(StockPicking, picking.with_context(
                rotana_backdate=date, force_period_date=picking._rotana_day(date)))._action_done()
            picking.write({'date_done': date})
            picking._rotana_log(date)
        return res
