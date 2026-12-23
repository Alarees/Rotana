import json
from collections import OrderedDict
from datetime import datetime, time

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError
from odoo.tools.misc import formatLang

LIMIT = 20000
MAX_COLUMNS = 30
MAX_DEPTH = 3
SKIP_TYPES = ('binary', 'html', 'image', 'properties', 'properties_definition', 'json', 'reference')
SKIP_PREFIXES = ('message_', 'activity_', 'website_message', 'access_', 'rating_')
NO_SUM = {
    'price_unit', 'discount', 'sequence', 'currency_rate', 'margin_percent',
    'price_reduce', 'price_reduce_taxexcl', 'price_reduce_taxinc',
    'price_unit_product_uom', 'price_unit_discounted', 'technical_price_unit',
}
MIXED = '—'


class RotanaReportDashboard(models.AbstractModel):
    """Generic engine. Department modules extend ``_dashboard_definitions``.

    A definition looks like::

        defs['purchase'] = {
            'enabled_field': 'show_purchase_dashboard',      # Boolean on res.company
            'redirect_action': 'purchase.purchase_rfq',      # opened when disabled
            'reports': OrderedDict(key=report_def, ...),
        }

    and a report_def::

        {'model', 'title', 'domain', 'date_field', 'name_field', 'company_field',
         'group', 'group_prefix', 'grand_label', 'default', 'labels',
         'exclude_flags'}
    """
    _name = 'rotana.report.dashboard'
    _description = 'Report Dashboard Engine'

    # ------------------------------------------------------------------
    # definitions
    # ------------------------------------------------------------------
    def _dashboard_definitions(self):
        return OrderedDict()

    def _dash_def(self, dashboard):
        ddef = self._dashboard_definitions().get(dashboard)
        if not ddef:
            raise UserError(_("Unknown dashboard."))
        return ddef

    def _report_def(self, dashboard, key):
        rdef = self._dash_def(dashboard)['reports'].get(key)
        if not rdef:
            raise UserError(_("Unknown report."))
        return rdef

    def _check_enabled(self, dashboard):
        ddef = self._dash_def(dashboard)
        if not self.env.company[ddef['enabled_field']]:
            raise AccessError(_("This dashboard is not enabled for the current company."))

    # ------------------------------------------------------------------
    # field / path helpers
    # ------------------------------------------------------------------
    def _can_read_model(self, model_name):
        try:
            Model = self.env[model_name]
        except KeyError:
            return False
        try:
            return Model.has_access('read')
        except AttributeError:
            return Model.check_access_rights('read', raise_exception=False)

    def _can_read_field(self, Model, field):
        check = getattr(Model, '_has_field_access', None)
        if check:
            try:
                return check(field, 'read')
            except Exception:
                return True
        return True

    def _eligible(self, Model, field):
        return (
            field.type not in SKIP_TYPES
            and not field.name.startswith(SKIP_PREFIXES)
            and not field.name.startswith('__')
            and self._can_read_field(Model, field)
        )

    def _walk(self, model_name, path):
        names = path.split('.')
        if len(names) > MAX_DEPTH:
            raise UserError(_("Field path is too deep: %s", path))
        Model = self.env[model_name]
        chain = []
        for i, name in enumerate(names):
            field = Model._fields.get(name)
            if not field or not self._eligible(Model, field):
                raise UserError(_("Field not available: %s", path))
            chain.append((Model, field))
            if i < len(names) - 1:
                if field.type != 'many2one' or not self._can_read_model(field.comodel_name):
                    raise UserError(_("Field not available: %s", path))
                Model = self.env[field.comodel_name]
        return chain

    def _clean_paths(self, model_name, paths, strict=False):
        clean = []
        for path in paths or []:
            path = (path or '').strip()
            if not path or path in clean:
                continue
            try:
                self._walk(model_name, path)
            except UserError:
                if strict:
                    raise
                continue
            clean.append(path)
        if len(clean) > MAX_COLUMNS:
            if strict:
                raise UserError(_("Too many columns (max %s).", MAX_COLUMNS))
            clean = clean[:MAX_COLUMNS]
        return clean

    def _clean_for(self, rdef, paths, strict=False):
        """Like _clean_paths, but provider (custom) reports only expose their own columns."""
        if not rdef.get('provider'):
            return self._clean_paths(rdef['model'], paths, strict=strict)
        clean = []
        for path in paths or []:
            path = (path or '').strip()
            if not path or path in clean:
                continue
            if path not in rdef['columns']:
                if strict:
                    raise UserError(_("Field not available: %s", path))
                continue
            clean.append(path)
        return clean

    def _get_user_paths(self, dashboard, key):
        rdef = self._report_def(dashboard, key)
        pref = self.env['rotana.report.dashboard.pref'].search([
            ('user_id', '=', self.env.uid), ('dashboard', '=', dashboard),
            ('report_key', '=', key)], limit=1)
        if pref:
            try:
                paths = self._clean_for(rdef, json.loads(pref.paths))
            except ValueError:
                paths = []
            if paths:
                return paths
        return self._clean_for(rdef, rdef['default'])

    def _field_string(self, model_name, fname):
        """Translated (user language) label of a field."""
        info = self.env[model_name].fields_get([fname], ['string']).get(fname) or {}
        return info.get('string') or fname

    def _path_label(self, rdef, chain, path):
        # labels always come from the field definitions, so they follow the user's language
        src = rdef.get('label_from', {}).get(path)
        if src:
            return self._field_string(*src)
        override = rdef.get('labels', {}).get(path)
        if override:
            return override
        parts = []
        for Model, field in chain:
            info = Model.fields_get([field.name], ['string']).get(field.name, {})
            parts.append(info.get('string') or field.string or field.name)
        if len(parts) > 1 and chain[-1][1].name in ('name', 'display_name'):
            parts = parts[:-1]
        return ' / '.join(parts)

    @staticmethod
    def _dig(record, path):
        cur = record
        for name in path.split('.'):
            if not cur:
                return cur
            cur = cur[name]
        return cur

    # ------------------------------------------------------------------
    # domain
    # ------------------------------------------------------------------
    def _day_bounds(self, date_from, date_to):
        try:
            d_from = fields.Date.from_string(date_from)
            d_to = fields.Date.from_string(date_to)
        except (ValueError, TypeError):
            raise UserError(_("Invalid date."))
        if not d_from or not d_to:
            raise UserError(_("Please choose the date range."))
        if d_from > d_to:
            raise UserError(_("The start date must not be after the end date."))
        tz = pytz.timezone(self.env.context.get('tz') or self.env.user.tz or 'UTC')
        start = tz.localize(datetime.combine(d_from, time.min)).astimezone(pytz.utc).replace(tzinfo=None)
        end = tz.localize(datetime.combine(d_to, time.max)).astimezone(pytz.utc).replace(tzinfo=None)
        return start, end

    def _domain(self, rdef, date_from, date_to):
        start, end = self._day_bounds(date_from, date_to)
        Model = self.env[rdef['model']]
        domain = list(rdef.get('domain', []))
        domain += [
            (rdef['date_field'], '>=', start),
            (rdef['date_field'], '<=', end),
            (rdef.get('company_field', 'company_id'), '=', self.env.company.id),
        ]
        for flag in rdef.get('exclude_flags', ()):
            if flag in Model._fields:
                domain.append((flag, '=', False))
        return domain

    # ------------------------------------------------------------------
    # cell formatting
    # ------------------------------------------------------------------
    def _format(self, rec, field):
        val = rec[field.name]
        t = field.type
        if t in ('float', 'monetary'):
            n = float(val or 0.0)
            return {'d': formatLang(self.env, n, digits=2), 'n': n}
        if t == 'integer':
            n = int(val or 0)
            return {'d': str(n), 'n': float(n)}
        if t == 'boolean':
            return {'d': _('Yes') if val else _('No'), 'n': None}
        if t == 'date':
            return {'d': val.strftime('%Y-%m-%d') if val else '', 'n': None}
        if t == 'datetime':
            if not val:
                return {'d': '', 'n': None}
            local = fields.Datetime.context_timestamp(self, val)
            fmt = '%Y-%m-%d' if field.name in ('date_order', 'date_approve') else '%Y-%m-%d %H:%M'
            return {'d': local.strftime(fmt), 'n': None}
        if t == 'many2one':
            return {'d': (val.display_name or '') if val else '', 'n': None}
        if t == 'selection':
            return {'d': dict(field._description_selection(self.env)).get(val, '') if val else '', 'n': None}
        if t in ('one2many', 'many2many'):
            names = val[:5].mapped('display_name')
            return {'d': ', '.join(names) + ('…' if len(val) > 5 else ''), 'n': None}
        return {'d': str(val) if val else '', 'n': None}

    def _cell(self, record, chain):
        cur = record
        for _model, field in chain[:-1]:
            cur = cur[field.name]
            if not cur:
                return {'d': '', 'n': None}
        try:
            return self._format(cur, chain[-1][1])
        except AccessError:
            return {'d': '', 'n': None}

    def _totals(self, rows, currencies, columns, label):
        out = []
        for i, col in enumerate(columns):
            if col['summable']:
                if col['per_currency'] and len(set(currencies)) > 1:
                    out.append({'d': MIXED, 'n': None})
                else:
                    total = sum((r[i]['n'] or 0.0) for r in rows)
                    out.append({'d': formatLang(self.env, total, digits=2), 'n': total})
            elif i == 0:
                out.append({'d': label, 'n': None})
            else:
                out.append({'d': '', 'n': None})
        return out

    # ------------------------------------------------------------------
    # public API
    # ------------------------------------------------------------------
    @api.model
    def get_config(self, dashboard):
        ddef = self._dash_def(dashboard)
        company = self.env.company
        return {
            'enabled': bool(company[ddef['enabled_field']]),
            'company': company.name,
            'redirect_action': ddef.get('redirect_action'),
            'reports': [{'key': k, 'title': v['title']} for k, v in ddef['reports'].items()],
        }

    @api.model
    def build_report(self, dashboard, report_key, date_from, date_to):
        self._check_enabled(dashboard)
        rdef = self._report_def(dashboard, report_key)
        if rdef.get('provider'):
            return self._build_custom(dashboard, report_key, rdef, date_from, date_to)
        Model = self.env[rdef['model']]
        paths = self._get_user_paths(dashboard, report_key)
        chains = [self._walk(rdef['model'], p) for p in paths]
        columns = []
        for path, chain in zip(paths, chains):
            field = chain[-1][1]
            summable = (len(chain) == 1 and field.type in ('float', 'monetary', 'integer')
                        and field.name not in NO_SUM)
            columns.append({
                'path': path,
                'label': self._path_label(rdef, chain, path),
                'summable': summable,
                # amounts in the document currency can only be added when the
                # rows share one currency; *_cc fields use the company currency
                'per_currency': bool(summable and field.type == 'monetary'
                                     and (getattr(field, 'currency_field', None) or 'currency_id') == 'currency_id'),
            })

        records = Model.search(self._domain(rdef, date_from, date_to), limit=LIMIT + 1)
        truncated = len(records) > LIMIT
        records = records[:LIMIT]
        records = records.sorted(key=lambda r: (
            self._dig(r, rdef['date_field']) or datetime.min,
            self._dig(r, rdef['name_field']) or '', r.id))

        has_cur = 'currency_id' in Model._fields
        gfield = rdef.get('group')
        buckets = OrderedDict()
        for rec in records:
            if gfield:
                grp = rec[gfield]
                key = grp.id
                label = rdef.get('group_prefix', '') + (grp.display_name or '')
            else:
                key, label = 0, ''
            buckets.setdefault(key, {'label': label, 'records': []})['records'].append(rec)

        groups, all_rows, all_cur = [], [], []
        for bucket in sorted(buckets.values(), key=lambda b: b['label']):
            rows, currs = [], []
            for rec in bucket['records']:
                rows.append([self._cell(rec, chain) for chain in chains])
                currs.append(rec['currency_id'].id if has_cur else 0)
            all_rows.extend(rows)
            all_cur.extend(currs)
            has_totals = bool(gfield) and any(c['summable'] for c in columns)
            groups.append({
                'label': bucket['label'],
                'rows': rows,
                'has_totals': has_totals,
                'totals': self._totals(rows, currs, columns, _("Total")) if has_totals else [],
            })

        return {
            'dashboard': dashboard,
            'key': report_key,
            'title': rdef['title'],
            'date_from': date_from,
            'date_to': date_to,
            'company': self.env.company.name,
            'columns': columns,
            'groups': groups,
            'has_grand': any(c['summable'] for c in columns),
            'grand': self._totals(all_rows, all_cur, columns, rdef['grand_label']),
            'count': len(records),
            'truncated': truncated,
        }

    def _build_custom(self, dashboard, report_key, rdef, date_from, date_to):
        """Report whose rows are computed by ``rdef['provider']`` (aggregated data).

        The provider returns a list of dicts::

            {'group_key', 'group_label', 'unit_key', 'values': {path: str|float|None}}
        """
        paths = self._get_user_paths(dashboard, report_key)
        defs = rdef['columns']
        columns = [{
            'path': p,
            'label': rdef.get('labels', {}).get(p) or defs[p]['label'],
            'summable': bool(defs[p].get('summable')),
            # quantities can only be added when all rows share one unit
            'per_currency': bool(defs[p].get('summable') and defs[p].get('per_unit')),
        } for p in paths]
        items = getattr(self, rdef['provider'])(rdef, date_from, date_to)

        buckets = OrderedDict()
        for item in items:
            bucket = buckets.setdefault(
                item['group_key'], {'label': item['group_label'], 'rows': [], 'keys': []})
            row = []
            for p in paths:
                val = item['values'].get(p)
                if isinstance(val, float):
                    row.append({'d': formatLang(self.env, val, digits=defs[p].get('digits', 3)), 'n': val})
                else:
                    row.append({'d': '' if val is None else str(val), 'n': None})
            bucket['rows'].append(row)
            bucket['keys'].append(item.get('unit_key', 0))

        groups, all_rows, all_keys = [], [], []
        any_sum = any(c['summable'] for c in columns)
        for bucket in sorted(buckets.values(), key=lambda b: b['label']):
            all_rows.extend(bucket['rows'])
            all_keys.extend(bucket['keys'])
            has_totals = bool(rdef.get('group_totals', True)) and any_sum
            groups.append({
                'label': bucket['label'],
                'rows': bucket['rows'],
                'has_totals': has_totals,
                'totals': self._totals(bucket['rows'], bucket['keys'], columns, _("Total")) if has_totals else [],
            })
        show_grand = bool(rdef.get('show_grand')) and any_sum
        return {
            'dashboard': dashboard,
            'key': report_key,
            'title': rdef['title'],
            'date_from': date_from,
            'date_to': date_to,
            'company': self.env.company.name,
            'columns': columns,
            'groups': groups,
            'has_grand': show_grand,
            'grand': self._totals(all_rows, all_keys, columns, rdef.get('grand_label', '')) if show_grand else [],
            'count': len(all_rows),
            'truncated': False,
        }

    @api.model
    def get_report(self, dashboard, report_key, date_from, date_to):
        return self.build_report(dashboard, report_key, date_from, date_to)

    @api.model
    def get_available_fields(self, dashboard, report_key, parent_path=''):
        self._check_enabled(dashboard)
        rdef = self._report_def(dashboard, report_key)
        if rdef.get('provider'):
            return {'crumbs': [], 'fields': [{
                'name': path, 'path': path,
                'label': rdef.get('labels', {}).get(path) or cdef['label'],
                'full_label': rdef.get('labels', {}).get(path) or cdef['label'],
                'type': cdef.get('type', 'char'), 'drill': False,
            } for path, cdef in rdef['columns'].items()]}
        crumbs, labels = [], []
        if parent_path:
            chain = self._walk(rdef['model'], parent_path)
            last = chain[-1][1]
            if last.type != 'many2one':
                raise UserError(_("This field has no sub-fields."))
            Model = self.env[last.comodel_name]
            acc = []
            for name, (M, f) in zip(parent_path.split('.'), chain):
                acc.append(name)
                info = M.fields_get([f.name], ['string']).get(f.name, {})
                labels.append(info.get('string') or f.name)
                crumbs.append({'path': '.'.join(acc), 'label': info.get('string') or f.name})
        else:
            Model = self.env[rdef['model']]
        depth = len(parent_path.split('.')) if parent_path else 0
        desc = Model.fields_get(attributes=['string', 'type', 'relation'])
        out = []
        for name, field in Model._fields.items():
            info = desc.get(name)
            if not info or not self._eligible(Model, field):
                continue
            path = f'{parent_path}.{name}' if parent_path else name
            out.append({
                'name': name,
                'path': path,
                'label': info['string'],
                'full_label': ' / '.join(labels + [info['string']]),
                'type': field.type,
                'drill': (field.type == 'many2one' and depth + 1 < MAX_DEPTH
                          and self._can_read_model(field.comodel_name)),
            })
        out.sort(key=lambda f: f['label'])
        return {'fields': out, 'crumbs': crumbs}

    @api.model
    def save_columns(self, dashboard, report_key, paths):
        self._check_enabled(dashboard)
        rdef = self._report_def(dashboard, report_key)
        clean = self._clean_for(rdef, paths, strict=True)
        if not clean:
            raise UserError(_("Select at least one column."))
        Pref = self.env['rotana.report.dashboard.pref']
        pref = Pref.search([('user_id', '=', self.env.uid), ('dashboard', '=', dashboard),
                            ('report_key', '=', report_key)], limit=1)
        if pref:
            pref.write({'paths': json.dumps(clean)})
        else:
            Pref.create({'user_id': self.env.uid, 'dashboard': dashboard,
                         'report_key': report_key, 'paths': json.dumps(clean)})
        return clean

    @api.model
    def reset_columns(self, dashboard, report_key):
        self._check_enabled(dashboard)
        self._report_def(dashboard, report_key)
        self.env['rotana.report.dashboard.pref'].search([
            ('user_id', '=', self.env.uid), ('dashboard', '=', dashboard),
            ('report_key', '=', report_key)]).unlink()
        return True
