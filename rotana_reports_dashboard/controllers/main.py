import io
import json

import xlsxwriter

from odoo import _, http
from odoo.exceptions import UserError
from odoo.http import content_disposition, request

XLSX_MIME = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'


class RotanaReportsDashboardController(http.Controller):

    @http.route('/rotana_reports/export/<string:fmt>', type='http', auth='user', methods=['POST'])
    def export(self, fmt, payload, **kw):
        params = json.loads(payload)
        # a download request does not carry the company switcher selection:
        # read it from the 'cids' cookie, as Odoo's own controllers do
        cids = request.cookies.get('cids', str(request.env.company.id))
        request.update_context(
            allowed_company_ids=[int(c) for c in cids.split('-') if c],
            rd_options=params.get('options') or {})
        result = request.env['rotana.report.dashboard'].build_report(
            params['dashboard'], params['report_key'], params['date_from'], params['date_to'])
        filename = f"{result['title']}_{result['date_from']}_{result['date_to']}"
        if fmt == 'xlsx':
            headers = [('Content-Type', XLSX_MIME),
                       ('Content-Disposition', content_disposition(filename + '.xlsx'))]
            return request.make_response(self._build_xlsx(
                result, request.env['res.lang']._lang_get(request.env.lang or 'en_US').direction == 'rtl'), headers)
        if fmt == 'pdf':
            pdf, _type = request.env['ir.actions.report']._render_qweb_pdf(
                'rotana_reports_dashboard.action_report_rotana_dashboard', [],
                data={'dashboard': params['dashboard'], 'report_key': params['report_key'],
                      'date_from': params['date_from'], 'date_to': params['date_to']})
            headers = [('Content-Type', 'application/pdf'),
                       ('Content-Disposition', content_disposition(filename + '.pdf'))]
            return request.make_response(pdf, headers)
        raise UserError(_("Unknown export format."))

    def _build_xlsx(self, result, rtl=False):
        output = io.BytesIO()
        wb = xlsxwriter.Workbook(output, {'in_memory': True})
        ws = wb.add_worksheet(result['title'][:31])
        if rtl:
            ws.right_to_left()
        f_title = wb.add_format({'bold': True, 'font_size': 14, 'align': 'center'})
        f_head = wb.add_format({'bold': True, 'bg_color': '#D9D9D9', 'border': 1, 'align': 'center'})
        f_group = wb.add_format({'bold': True, 'bg_color': '#EDEDED', 'border': 1})
        f_text = wb.add_format({'border': 1})
        f_num = wb.add_format({'border': 1, 'num_format': '#,##0.00'})
        f_tot_t = wb.add_format({'bold': True, 'border': 1, 'bg_color': '#F2F2F2'})
        f_tot_n = wb.add_format({'bold': True, 'border': 1, 'bg_color': '#F2F2F2', 'num_format': '#,##0.00'})

        cols = result['columns']
        ncols = max(len(cols), 1)
        sub = f"{_('From')} {result['date_from']} {_('To')} {result['date_to']} - {result['company']}"
        for r, text in ((0, result['title']), (1, sub)):
            if ncols > 1:
                ws.merge_range(r, 0, r, ncols - 1, text, f_title)
            else:
                ws.write(r, 0, text, f_title)
        ws.set_column(0, ncols - 1, 20)

        def write_row(r, cells, text_fmt, num_fmt):
            for c, cell in enumerate(cells):
                if cell['n'] is not None:
                    ws.write_number(r, c, cell['n'], num_fmt)
                else:
                    ws.write(r, c, cell['d'], text_fmt)

        row = 3
        for grp in result['groups']:
            if grp['label']:
                if ncols > 1:
                    ws.merge_range(row, 0, row, ncols - 1, grp['label'], f_group)
                else:
                    ws.write(row, 0, grp['label'], f_group)
                row += 1
            for c, col in enumerate(cols):
                ws.write(row, c, col['label'], f_head)
            row += 1
            for cells in grp['rows']:
                write_row(row, cells, f_text, f_num)
                row += 1
            if grp['has_totals']:
                write_row(row, grp['totals'], f_tot_t, f_tot_n)
                row += 1
            row += 1
        if result['has_grand']:
            write_row(row, result['grand'], f_tot_t, f_tot_n)
        wb.close()
        return output.getvalue()
