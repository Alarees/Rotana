# -*- coding: utf-8 -*-
from collections import defaultdict
from datetime import date, datetime, time, timedelta

import pytz

from odoo import _, api, fields, models
from odoo.exceptions import AccessError, UserError

MAX_DAILY_DAYS = 92      # أكثر من ذلك نجمّع شهرياً
MAX_RANGE_DAYS = 3660
TOP_N = 7
DASHBOARD_GROUP = 'rotana_management_dashboard.group_rotana_dashboard_manager'


class _Converter(object):
    """محوّل عملات: يحوّل كل مبلغ بسعر تاريخه، ويسجّل العملات التي لا يوجد لها سعر صرف
    بدل أن يفترض 1 مقابل 1 بصمت."""

    def __init__(self, env, target):
        self.env = env
        self.target = target
        self._rates = {}
        self._available = {}
        self._missing = {}

    def _has_rate(self, currency, company):
        # عملة الشركة نفسها سعرها 1 بالتعريف؛ غيرها يلزمه سجل سعر واحد على الأقل
        if currency == company.currency_id:
            return True
        key = (currency.id, company.id)
        if key not in self._available:
            self._available[key] = bool(self.env['res.currency.rate'].sudo().search_count(
                [('currency_id', '=', currency.id), ('company_id', 'in', [company.id, False])],
                limit=1))
        return self._available[key]

    def rate(self, currency, company, at_date):
        """سعر التحويل إلى العملة المستهدفة بتاريخ at_date، أو None إذا لم يوجد سعر صرف."""
        if currency == self.target:
            return 1.0
        for cur in (currency, self.target):
            if not self._has_rate(cur, company):
                self._missing[(currency.id, company.id)] = {
                    'currency': currency.name,
                    'target': self.target.name,
                    'company': company.name,
                    'missing': cur.name,
                }
                return None
        key = (currency.id, company.id, at_date)
        if key not in self._rates:
            self._rates[key] = self.env['res.currency']._get_conversion_rate(
                currency, self.target, company, at_date)
        return self._rates[key]

    def warnings(self):
        return sorted(self._missing.values(), key=lambda w: (w['company'], w['currency']))


class RotanaManagementDashboard(models.AbstractModel):
    """مصدر بيانات لوحة الإدارة.

    - المبيعات = أوامر البيع المؤكدة (sale.order بالحالة sale).
    - المبالغ = amount_total (شاملة الضريبة) محوّلة إلى عملة الشركة الحالية للمستخدم.
    - كل طلب يُحوَّل بسعر صرف تاريخه (يوم الطلب، أو آخر يوم في شهره عند الفترات الطويلة). عند غياب سعر الصرف
      لا تُحتسب المبالغ ويُرجَع تنبيه (warnings) بدل افتراض 1 مقابل 1.
    - external_only (الافتراضي True): تُستبعد المبيعات والمديونيات التي عميلها شركة من روتانا نفسها (أو جهة اتصال تابعة لها).
    - المديونيات = رصيد حسابات الذمم المدينة (asset_receivable) المرحّلة حتى نهاية الفترة (من القيود، لا من الفواتير).
    - السداد = صافي دائن حسابات الذمم من القيود العامة (move_type = entry: دفعات/كشوف بنك/تسويات)
      خلال الفترة، دون اشتراط مطابقة الفواتير.
    - العرض الموحّد: الشركة الأم تُظهر مبيعاتها + مبيعات كل فروعها (دون تكرار في الإجماليات).
    - القراءة بـ sudo بعد التحقق من الصلاحية وتقييد الشركات بشركات المستخدم المسموحة.
    """
    _name = 'rotana.management.dashboard'
    _description = 'Rotana Management Dashboard Data'

    # ------------------------------------------------------------------ helpers
    def _check_dashboard_access(self):
        # الوصول حصراً لأعضاء مجموعة لوحة الإدارة (حتى مديرو النظام لا يملكونه افتراضياً)
        if not self.env.user.has_group(DASHBOARD_GROUP):
            raise AccessError(_("ليست لديك صلاحية الوصول إلى لوحة الإدارة."))

    @api.model
    def has_dashboard_access(self):
        """هل المستخدم الحالي عضو في مجموعة لوحة الإدارة؟ (تستخدمها الواجهة لعرض شاشة «لا صلاحية»)."""
        return bool(self.env.user.has_group(DASHBOARD_GROUP))

    # ---- التحقق من المدخلات القادمة من العميل (RPC) ----
    @staticmethod
    def _clean_id(value):
        if isinstance(value, bool) or not isinstance(value, int):
            raise UserError(_("معرّف الشركة غير صالح."))
        return value

    @classmethod
    def _clean_ids(cls, values):
        """None / فارغ = كل الشركات المسموحة؛ وإلا قائمة أعداد صحيحة."""
        if values in (None, False, ''):
            return None
        if not isinstance(values, (list, tuple)):
            raise UserError(_("قائمة الشركات غير صالحة."))
        return [cls._clean_id(v) for v in values]

    @staticmethod
    def _clean_date(value, label):
        if not value:
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        if not isinstance(value, str):
            raise UserError(_("تاريخ %s غير صالح.", label))
        try:
            return fields.Date.to_date(value)
        except (ValueError, TypeError):
            raise UserError(_("تاريخ %s غير صالح.", label))

    def _allowed_companies(self, company_ids=None):
        companies = self.env.user.company_ids
        if company_ids:
            wanted = set(company_ids)
            companies = companies.filtered(lambda c: c.id in wanted)
        return companies

    def _parse_dates(self, date_from, date_to):
        d_from = self._clean_date(date_from, _("البداية")) or fields.Date.context_today(self)
        d_to = self._clean_date(date_to, _("النهاية")) or d_from
        if d_to < d_from:
            d_from, d_to = d_to, d_from
        if (d_to - d_from).days > MAX_RANGE_DAYS:
            raise UserError(_("الفترة المحددة طويلة جداً."))
        tz = pytz.timezone(self.env.user.tz or 'UTC')

        def to_utc(day):
            return tz.localize(datetime.combine(day, time.min)).astimezone(pytz.utc).replace(tzinfo=None)

        return d_from, d_to, to_utc(d_from), to_utc(d_to + timedelta(days=1))

    @staticmethod
    def _make_buckets(d_from, d_to, granularity):
        buckets = []
        if granularity == 'day':
            day = d_from
            while day <= d_to:
                buckets.append(day)
                day += timedelta(days=1)
        else:
            day = d_from.replace(day=1)
            while day <= d_to:
                buckets.append(day)
                day = (day.replace(day=28) + timedelta(days=4)).replace(day=1)
        return buckets

    def _converter(self, target_currency):
        return _Converter(self.env, target_currency)

    @staticmethod
    def _granularity(d_from, d_to):
        return 'day' if ((d_to - d_from).days + 1) <= MAX_DAILY_DAYS else 'month'

    @staticmethod
    def _bucket_rate_date(day, granularity, period_to):
        """تاريخ سعر الصرف لمجموعة: اليوم نفسه، أو آخر يوم في الشهر (بحدّ نهاية الفترة)."""
        if granularity == 'day':
            return day
        month_end = (day.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
        return min(month_end, period_to)

    def _internal_partner_ids(self):
        """شركاء شركات روتانا وجهات الاتصال التابعة لهم (لاستبعاد العمليات داخل المجموعة)."""
        companies = self.env['res.company'].sudo().search([])
        partners = self.env['res.partner'].sudo().with_context(active_test=False).search(
            [('id', 'child_of', companies.partner_id.ids)])
        return partners.ids

    @staticmethod
    def _children_map(companies):
        """خريطة {id الشركة الأم: [ids الفروع المباشرة]} ضمن الشركات المسموحة فقط."""
        allowed_ids = set(companies.ids)
        children = defaultdict(list)
        for company in companies:
            parent = company.parent_id
            if parent and parent.id in allowed_ids:
                children[parent.id].append(company.id)
        return children

    @staticmethod
    def _descendants(children, company_id):
        result, stack = [], list(children.get(company_id, []))
        while stack:
            cid = stack.pop()
            result.append(cid)
            stack.extend(children.get(cid, []))
        return result

    def _scope(self, company_ids, consolidated):
        """الشركات المطلوبة (+ فروعها في العرض الموحّد). يرجع (scope, children)."""
        allowed = self.env.user.company_ids.sorted('id')
        selected = self._allowed_companies(company_ids)
        children = self._children_map(allowed)
        scope_ids = set(selected.ids)
        if consolidated:
            for cid in selected.ids:
                scope_ids.update(self._descendants(children, cid))
        return allowed.filtered(lambda c: c.id in scope_ids), children, allowed

    @staticmethod
    def _sum_stats(stats, ids):
        total = sum((stats.get(i) or {}).get('total', 0.0) for i in ids)
        orders = sum((stats.get(i) or {}).get('orders', 0) for i in ids)
        return total, orders

    def _orders_domain(self, companies, start, end, external_only=True):
        domain = [
            ('state', '=', 'sale'),
            ('company_id', 'in', companies.ids),
            ('date_order', '>=', start),
            ('date_order', '<', end),
        ]
        if external_only:
            domain.append(('partner_id', 'not in', self._internal_partner_ids()))
        return domain

    def _aggregate(self, companies, start, end, conv, granularity, period_to,
                   external_only=True, with_series=False):
        """يرجع (totals, series):
        totals[company_id] = {'total', 'orders'}
        series[company_id][bucket_date] = amount
        كل مجموعة (عملة + يوم/شهر) تُحوَّل بسعر تاريخها؛ ما لا سعر له يُستبعد ويُسجَّل في conv.
        """
        Order = self.env['sale.order'].sudo().with_context(tz=self.env.user.tz or 'UTC')
        domain = self._orders_domain(companies, start, end, external_only)

        totals = defaultdict(lambda: {'total': 0.0, 'orders': 0})
        series = defaultdict(lambda: defaultdict(float))
        rows = Order._read_group(
            domain, ['company_id', 'currency_id', 'date_order:%s' % granularity],
            ['amount_total:sum', '__count'])
        for company, currency, bucket, amount, count in rows:
            if not bucket:
                continue
            day = bucket.date() if isinstance(bucket, datetime) else bucket
            rate = conv.rate(currency, company, self._bucket_rate_date(day, granularity, period_to))
            if rate is None:
                continue
            value = (amount or 0.0) * rate
            item = totals[company.id]
            item['total'] += value
            item['orders'] += count
            if with_series:
                series[company.id][day] += value
        return totals, series

    @staticmethod
    def _growth(current, previous):
        if not previous:
            return None
        return round((current - previous) / abs(previous) * 100.0, 1)

    def _currency_info(self, currency):
        return {
            'symbol': currency.symbol,
            'name': currency.name,
            'position': currency.position,
            'decimals': currency.decimal_places,
        }

    # ------------------------------------------------------------- public API
    @api.model
    def get_sales_overview(self, date_from, date_to, company_ids=None, consolidated=True,
                           external_only=True):
        """consolidated=True: بطاقة الشركة الأم تجمع مبيعاتها مع كل فروعها.
        الإجماليات العامة والرسوم (own_*) لا تكرر الحساب أبداً.
        external_only=True: تُستبعد الطلبات التي عميلها شركة من روتانا."""
        self._check_dashboard_access()
        company_ids = self._clean_ids(company_ids)
        consolidated = bool(consolidated)
        external_only = bool(external_only)
        scope, children, all_companies = self._scope(company_ids, consolidated)

        d_from, d_to, start, end = self._parse_dates(date_from, date_to)
        granularity = self._granularity(d_from, d_to)
        buckets = self._make_buckets(d_from, d_to, granularity)
        prev_to = d_from - timedelta(days=1)

        target_currency = self.env.company.currency_id
        conv = self._converter(target_currency)

        current, series = self._aggregate(
            scope, start, end, conv, granularity, d_to, external_only, with_series=True)
        previous, _unused = self._aggregate(
            scope, start - (end - start), start, conv, granularity, prev_to, external_only)

        # الإجماليات = مبيعات كل شركة بذاتها (بدون تكرار)
        grand_total, grand_orders = self._sum_stats(current, scope.ids)
        prev_total, _o = self._sum_stats(previous, scope.ids)

        scope_ids = set(scope.ids)
        rows = []
        for company in scope:
            if consolidated:
                ids = [company.id] + [i for i in self._descendants(children, company.id) if i in scope_ids]
            else:
                ids = [company.id]
            total, orders = self._sum_stats(current, ids)
            prev, _o = self._sum_stats(previous, ids)
            own_total, own_orders = self._sum_stats(current, [company.id])
            rows.append({
                'id': company.id,
                'name': company.name,
                'is_parent': len(ids) > 1,
                'branches': len(ids) - 1,
                'total': round(total, 2),
                'orders': orders,
                'avg': round(total / orders, 2) if orders else 0.0,
                'share': round(total / grand_total * 100.0, 1) if grand_total else 0.0,
                'prev_total': round(prev, 2),
                'growth': self._growth(total, prev),
                'series': [round(sum(series[i].get(b, 0.0) for i in ids), 2) for b in buckets],
                # مبيعات الشركة بذاتها فقط (للمخطط الدائري ومخطط المقارنة)
                'own_total': round(own_total, 2),
                'own_orders': own_orders,
                'own_series': [round(series[company.id].get(b, 0.0), 2) for b in buckets],
            })

        return {
            'currency': self._currency_info(target_currency),
            'all_companies': [{'id': c.id, 'name': c.name} for c in all_companies],
            'consolidated': bool(consolidated),
            'external_only': external_only,
            'companies': rows,
            'granularity': granularity,
            'buckets': [b.isoformat() for b in buckets],
            'totals': {
                'total': round(grand_total, 2),
                'orders': grand_orders,
                'avg': round(grand_total / grand_orders, 2) if grand_orders else 0.0,
                'prev_total': round(prev_total, 2),
                'growth': self._growth(grand_total, prev_total),
            },
            'warnings': conv.warnings(),
        }

    @api.model
    def get_company_details(self, company_id, date_from, date_to, consolidated=True,
                            external_only=True):
        self._check_dashboard_access()
        company_id = self._clean_id(company_id)
        consolidated = bool(consolidated)
        external_only = bool(external_only)
        scope, children, _all = self._scope([company_id], consolidated)
        company = scope.filtered(lambda c: c.id == company_id)
        if not company:
            raise AccessError(_("لا تملك صلاحية على هذه الشركة."))

        d_from, d_to, start, end = self._parse_dates(date_from, date_to)
        granularity = self._granularity(d_from, d_to)
        buckets = self._make_buckets(d_from, d_to, granularity)
        prev_to = d_from - timedelta(days=1)

        target_currency = self.env.company.currency_id
        conv = self._converter(target_currency)

        current, series = self._aggregate(
            scope, start, end, conv, granularity, d_to, external_only, with_series=True)
        previous, _unused = self._aggregate(
            scope, start - (end - start), start, conv, granularity, prev_to, external_only)
        total, orders = self._sum_stats(current, scope.ids)
        prev, _o = self._sum_stats(previous, scope.ids)

        Order = self.env['sale.order'].sudo()
        domain = self._orders_domain(scope, start, end, external_only)

        def top(rows, name_fn):
            """rows: (company, record, currency, bucket|None, amount, count).
            bucket=None (بنود الطلبات) تُحوَّل بسعر آخر يوم في الفترة."""
            acc = {}
            for comp, rec, currency, bucket, amount, count in rows:
                if bucket:
                    day = bucket.date() if isinstance(bucket, datetime) else bucket
                    at = self._bucket_rate_date(day, granularity, d_to)
                else:
                    at = d_to
                rate = conv.rate(currency, comp, at)
                if rate is None:
                    continue
                item = acc.setdefault(rec.id or 0, {'name': name_fn(rec), 'value': 0.0, 'count': 0})
                item['value'] += (amount or 0.0) * rate
                item['count'] += count
            items = sorted(acc.values(), key=lambda i: i['value'], reverse=True)[:TOP_N]
            for item in items:
                item['value'] = round(item['value'], 2)
            return items

        def name_of(rec):
            return rec.display_name if rec else _("غير محدد")

        date_group = 'date_order:%s' % granularity
        customers = top(Order._read_group(
            domain, ['company_id', 'partner_id', 'currency_id', date_group],
            ['amount_total:sum', '__count']), name_of)
        salespeople = top(Order._read_group(
            domain, ['company_id', 'user_id', 'currency_id', date_group],
            ['amount_total:sum', '__count']), name_of)

        Line = self.env['sale.order.line'].sudo()
        line_domain = [
            ('order_id.state', '=', 'sale'),
            ('order_id.company_id', 'in', scope.ids),
            ('order_id.date_order', '>=', start),
            ('order_id.date_order', '<', end),
            ('display_type', '=', False),
        ]
        if external_only:
            line_domain.append(('order_id.partner_id', 'not in', self._internal_partner_ids()))
        line_rows = Line._read_group(
            line_domain, ['company_id', 'product_id', 'currency_id'], ['price_total:sum', '__count'])
        products = top(
            [(comp, rec, cur, None, amount, count) for comp, rec, cur, amount, count in line_rows],
            lambda rec: rec.display_name if rec else _("بدون منتج"))

        return {
            'company': {'id': company.id, 'name': company.name, 'branches': len(scope) - 1},
            'currency': self._currency_info(target_currency),
            'external_only': external_only,
            'granularity': granularity,
            'buckets': [b.isoformat() for b in buckets],
            'series': [round(sum(series[i].get(b, 0.0) for i in scope.ids), 2) for b in buckets],
            'totals': {
                'total': round(total, 2),
                'orders': orders,
                'avg': round(total / orders, 2) if orders else 0.0,
                'prev_total': round(prev, 2),
                'growth': self._growth(total, prev),
            },
            'products': products,
            'customers': customers,
            'salespeople': salespeople,
            'warnings': conv.warnings(),
        }

    # ------------------------------------------------------------ branches screen
    def _ar_domain(self, companies, external_only=False):
        domain = [
            ('account_id.account_type', '=', 'asset_receivable'),
            ('parent_state', '=', 'posted'),
            ('company_id', 'in', companies.ids),
        ]
        if external_only:
            domain.append(('partner_id', 'not in', self._internal_partner_ids()))
        return domain

    def _branch_figures(self, companies, d_from, d_to, start, end, conv, granularity,
                        external_only=True):
        """يرجع (sales, debt, paid) لكل شركة بعملة التقرير.
        sales/paid خلال الفترة، debt رصيد حتى d_to.
        المبيعات تُحوَّل بسعر تاريخ كل طلب؛ المديونية والسداد بسعر آخر يوم في الفترة.
        المديونية والمسدَّد يستثنيان ذمم شركات روتانا نفسها عند external_only."""
        Line = self.env['account.move.line'].sudo()
        sales, _unused = self._aggregate(
            companies, start, end, conv, granularity, d_to, external_only)

        debt = defaultdict(float)
        domain = self._ar_domain(companies, external_only) + [('date', '<=', d_to)]
        for company, balance in Line._read_group(domain, ['company_id'], ['balance:sum']):
            rate = conv.rate(company.currency_id, company, d_to)
            if rate is None:
                continue
            debt[company.id] += (balance or 0.0) * rate

        paid = defaultdict(float)
        # المسدَّد = كل رصيد دائن على ذمم العملاء: قيود اليومية (تشمل الدفعات والتسويات
        # والقيد الافتتاحي) + الإشعارات الدائنة. الفواتير (out_invoice) لا تدخل لأن مدينها ليس سداداً.
        domain = self._ar_domain(companies, external_only) + [
            ('move_id.move_type', 'in', ('entry', 'out_refund')),
            ('date', '>=', d_from),
            ('date', '<=', d_to),
        ]
        for company, credit, debit in Line._read_group(
                domain, ['company_id'], ['credit:sum', 'debit:sum']):
            rate = conv.rate(company.currency_id, company, d_to)
            if rate is None:
                continue
            paid[company.id] += ((credit or 0.0) - (debit or 0.0)) * rate
        return sales, debt, paid

    @api.model
    def get_branches_overview(self, date_from, date_to, company_ids=None, external_only=True):
        self._check_dashboard_access()
        company_ids = self._clean_ids(company_ids)
        external_only = bool(external_only)
        all_companies = self.env.user.company_ids.sorted('id')
        companies = self._allowed_companies(company_ids).sorted('id')

        d_from, d_to, start, end = self._parse_dates(date_from, date_to)
        days = (d_to - d_from).days + 1
        prev_to = d_from - timedelta(days=1)
        prev_from = prev_to - timedelta(days=days - 1)
        p_from, p_to, p_start, p_end = self._parse_dates(prev_from, prev_to)
        granularity = self._granularity(d_from, d_to)

        target_currency = self.env.company.currency_id
        conv = self._converter(target_currency)

        sales, debt, paid = self._branch_figures(
            companies, d_from, d_to, start, end, conv, granularity, external_only)
        p_sales, p_debt, p_paid = self._branch_figures(
            companies, p_from, p_to, p_start, p_end, conv, granularity, external_only)

        rows = []
        for company in companies:
            cid = company.id
            s_val = (sales.get(cid) or {}).get('total', 0.0)
            s_prev = (p_sales.get(cid) or {}).get('total', 0.0)
            d_val, d_prev = debt.get(cid, 0.0), p_debt.get(cid, 0.0)
            p_val, p_prev = paid.get(cid, 0.0), p_paid.get(cid, 0.0)
            rows.append({
                'id': cid,
                'name': company.name,
                'sales': round(s_val, 2),
                'debt': round(d_val, 2),
                'paid': round(p_val, 2),
                'sales_growth': self._growth(s_val, s_prev),
                'debt_growth': self._growth(d_val, d_prev),
                'paid_growth': self._growth(p_val, p_prev),
                'collection_rate': round(p_val / s_val * 100.0, 1) if s_val else None,
            })

        tot_s = sum(r['sales'] for r in rows)
        tot_d = sum(r['debt'] for r in rows)
        tot_p = sum(r['paid'] for r in rows)
        prev_s = sum((p_sales.get(c.id) or {}).get('total', 0.0) for c in companies)
        prev_d = sum(p_debt.get(c.id, 0.0) for c in companies)
        prev_p = sum(p_paid.get(c.id, 0.0) for c in companies)

        return {
            'currency': self._currency_info(target_currency),
            'all_companies': [{'id': c.id, 'name': c.name} for c in all_companies],
            'external_only': external_only,
            'companies': rows,
            'totals': {
                'sales': round(tot_s, 2),
                'debt': round(tot_d, 2),
                'paid': round(tot_p, 2),
                'sales_growth': self._growth(tot_s, prev_s),
                'debt_growth': self._growth(tot_d, prev_d),
                'paid_growth': self._growth(tot_p, prev_p),
                'collection_rate': round(tot_p / tot_s * 100.0, 1) if tot_s else None,
            },
            'warnings': conv.warnings(),
        }
