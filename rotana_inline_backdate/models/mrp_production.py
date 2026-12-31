from odoo import models


class MrpProduction(models.Model):
    _name = 'mrp.production'
    _inherit = ['mrp.production', 'rotana.backdate.mixin']

    def button_mark_done(self):
        dated = self.filtered('rotana_backdate')
        if not dated:
            return super().button_mark_done()
        res = True
        if self - dated:
            res = super(MrpProduction, self - dated).button_mark_done()
            if isinstance(res, dict):
                return res
        for production in dated:
            date = production.rotana_backdate
            production._rotana_check_period(date)
            res = super(MrpProduction, production.with_context(
                rotana_backdate=date,
                force_period_date=production._rotana_day(date))).button_mark_done()
            if production.state == 'done':
                production.write({'date_finished': date})
                production._rotana_log(date)
            elif isinstance(res, dict):
                # consumption / backorder wizard: the user finishes it first
                return res
        return res

    def _post_labour(self):
        # The standard labour entry is always dated today
        date = self.env.context.get('rotana_backdate')
        records = self.with_context(rotana_entry_date=self._rotana_day(date)) if date else self
        return super(MrpProduction, records)._post_labour()
