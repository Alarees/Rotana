from odoo import fields, models


class StockScrap(models.Model):
    _name = 'stock.scrap'
    _inherit = ['stock.scrap', 'rotana.backdate.tools']

    # Standard "Date" field, editable before validation
    date_done = fields.Datetime(readonly=False, copy=False)

    def do_scrap(self):
        res = True
        for scrap in self:
            date = scrap._rotana_effective(scrap.date_done)
            if not date:
                res = super(StockScrap, scrap).do_scrap()
                continue
            scrap._rotana_check_period(date)
            res = super(StockScrap, scrap.with_context(
                rotana_backdate=date, force_period_date=scrap._rotana_day(date))).do_scrap()
            scrap.date_done = date
            scrap._rotana_log(date)
        return res
