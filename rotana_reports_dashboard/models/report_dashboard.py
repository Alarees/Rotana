from odoo import api, models


class ReportRotanaDashboard(models.AbstractModel):
    _name = 'report.rotana_reports_dashboard.report_rotana_dashboard'
    _description = 'Report Dashboard PDF'

    @api.model
    def _get_report_values(self, docids, data=None):
        data = data or {}
        result = self.env['rotana.report.dashboard'].build_report(
            data.get('dashboard'), data.get('report_key'),
            data.get('date_from'), data.get('date_to'))
        return {
            'doc_ids': [],
            'doc_model': 'rotana.report.dashboard',
            'docs': [],
            'result': result,
            'company': self.env.company,
            'rtl': self.env['res.lang']._lang_get(self.env.lang or 'en_US').direction == 'rtl',
        }
