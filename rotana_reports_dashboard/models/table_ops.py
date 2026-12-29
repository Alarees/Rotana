"""Search, column filters and sorting applied to the computed report rows.

The options travel in the context key ``rd_options``::

    {'search': str, 'sort': {'path', 'dir'},
     'filters': [{'path', 'op', 'value', 'value2'}]}

so the screen, the PDF and the Excel file always show the same data.
"""
import unicodedata

from odoo import _, api, models

MAX_CHOICES = 300


def _norm(text):
    """Case, accent and Arabic-spelling insensitive form of a text."""
    text = unicodedata.normalize('NFKD', str(text or '')).casefold()
    text = ''.join(c for c in text if not unicodedata.combining(c) and c != '\u0640')
    return text.translate(str.maketrans('\u0629\u0649', '\u0647\u064a')).strip()


def _num(value):
    try:
        return float(str(value).replace(',', ''))
    except (TypeError, ValueError):
        return None


def _match(cell, flt, kind):
    op, value, value2 = flt.get('op'), flt.get('value'), flt.get('value2')
    if op == 'in':
        return cell['d'] in (value or [])
    if op == 'contains':
        return _norm(value) in _norm(cell['d'])
    if kind == 'date':
        day = cell['d'][:10]
        return bool(day) and (not value or day >= value) and (not value2 or day <= value2)
    number = cell['n']
    if number is None:
        return False
    low, high = _num(value), _num(value2)
    if op == 'eq':
        return low is None or abs(number - low) < 0.005
    if op == 'gt':
        return low is None or number > low
    if op == 'lt':
        return low is None or number < low
    return (low is None or number >= low) and (high is None or number <= high)


def _sort_key(cell):
    if cell['n'] is not None:
        return (0, cell['n'], '')
    return (1, 0, _norm(cell['d']))


class RotanaReportDashboard(models.AbstractModel):
    _inherit = 'rotana.report.dashboard'

    def _get_user_paths(self, dashboard, key):
        paths = super()._get_user_paths(dashboard, key)
        extra = self.env.context.get('rd_extra_paths') or []
        return paths + [p for p in extra if p not in paths]

    def _column_kind(self, rdef, path):
        if rdef.get('provider'):
            if rdef['columns'][path].get('type') == 'float':
                return 'number'
            return 'choice' if path in ('product_id', 'warehouse_id', 'uom_id', 'categ_id') else 'text'
        ftype = self._walk(rdef['model'], path)[-1][1].type
        if ftype in ('float', 'monetary', 'integer'):
            return 'number'
        if ftype in ('date', 'datetime'):
            return 'date'
        if ftype in ('many2one', 'selection', 'boolean'):
            return 'choice'
        return 'text'

    def _search_paths(self, rdef):
        """Columns the search box looks into (grouped order reports use the group title)."""
        if rdef.get('provider'):
            return [p for p in ('product_id', 'default_code', 'warehouse_id') if p in rdef['columns']]
        return [] if rdef.get('group') else ['partner_id', 'name']

    @api.model
    def build_report(self, dashboard, report_key, date_from, date_to):
        options = self.env.context.get('rd_options') or {}
        rdef = self._report_def(dashboard, report_key)
        term = _norm(options.get('search'))
        filters = options.get('filters') or []
        sort = options.get('sort') or {}

        extra, search_paths, key_path = [], [], None
        if term or filters:
            # hidden helper columns: searched fields + currency / unit (for totals)
            if rdef.get('provider'):
                key_path = 'uom_id' if 'uom_id' in rdef['columns'] else None
            elif 'currency_id' in self.env[rdef['model']]._fields:
                key_path = 'currency_id'
            search_paths = self._search_paths(rdef)
            extra = self._clean_for(rdef, search_paths + ([key_path] if key_path else []))

        this = self.with_context(rd_extra_paths=extra)
        result = super(RotanaReportDashboard, this).build_report(dashboard, report_key, date_from, date_to)

        columns = result['columns']
        index = {col['path']: i for i, col in enumerate(columns)}
        visible = len(self.with_context(rd_extra_paths=[])._get_user_paths(dashboard, report_key))

        for i, col in enumerate(columns[:visible]):
            col['kind'] = self._column_kind(rdef, col['path'])
            if col['kind'] == 'choice':
                values = sorted({row[i]['d'] for grp in result['groups'] for row in grp['rows']})
                col['choices'] = values if len(values) <= MAX_CHOICES else []

        if not (term or filters or sort):
            return result

        active = [(index[f['path']], f) for f in filters
                  if f.get('path') in index and index[f['path']] < visible]
        search_at = [index[p] for p in search_paths if p in index]
        key_at = index.get(key_path)
        sort_at = index.get(sort.get('path'))
        prefix = rdef.get('group_prefix', '')

        def keys_of(rows):
            return [row[key_at]['d'] if key_at is not None else 0 for row in rows]

        groups, all_rows = [], []
        for grp in result['groups']:
            rows = grp['rows']
            if term:
                label = grp['label'][len(prefix):] if grp['label'].startswith(prefix) else grp['label']
                if not (grp['label'] and term in _norm(label)):
                    rows = [r for r in rows if any(term in _norm(r[i]['d']) for i in search_at)]
            rows = [r for r in rows
                    if all(_match(r[i], f, columns[i]['kind']) for i, f in active)]
            if not rows:
                continue
            if sort_at is not None and sort_at < visible:
                rows = sorted(rows, key=lambda r: _sort_key(r[sort_at]), reverse=sort.get('dir') == 'desc')
            if (term or filters) and grp['has_totals']:
                grp['totals'] = self._totals(rows, keys_of(rows), columns, _("Total"))
            grp['rows'] = rows
            groups.append(grp)
            all_rows.extend(rows)

        if term or filters:
            if result['has_grand']:
                result['grand'] = self._totals(
                    all_rows, keys_of(all_rows), columns, rdef.get('grand_label', ''))
            result['count'] = len(all_rows)

        # drop the hidden helper columns
        for grp in groups:
            grp['rows'] = [r[:visible] for r in grp['rows']]
            grp['totals'] = grp['totals'][:visible]
        result['groups'] = groups
        result['columns'] = columns[:visible]
        result['grand'] = result['grand'][:visible]
        return result
