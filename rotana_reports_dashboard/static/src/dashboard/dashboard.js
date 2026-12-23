/** @odoo-module **/
import { Component, onMounted, onWillStart, useState } from "@odoo/owl";
import { registry } from "@web/core/registry";
import { useService } from "@web/core/utils/hooks";
import { download } from "@web/core/network/download";

function isoDate(d) {
    return d.toLocaleDateString("en-CA");
}

export class RotanaReportsDashboard extends Component {
    static template = "rotana_reports_dashboard.Dashboard";
    static props = ["*"];

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        const act = this.props.action || {};
        this.dashboard = (act.params && act.params.dashboard) || (act.context && act.context.dashboard);
        const today = isoDate(new Date());
        this.state = useState({
            config: null,
            active: null,
            dateFrom: today,
            dateTo: today,
            report: null,
            loading: false,
            panelOpen: false,
            edit: [],
            level: { parent: "", crumbs: [], fields: [], search: "" },
        });
        onWillStart(async () => {
            this.state.config = await this.orm.call("rotana.report.dashboard", "get_config", [this.dashboard]);
            if (this.state.config.enabled) {
                const first = this.state.config.reports[0];
                this.state.active = first ? first.key : null;
                if (this.state.active) {
                    await this.loadReport();
                }
            }
        });
        onMounted(() => {
            if (!this.state.config.enabled) {
                const target = this.state.config.redirect_action;
                if (target) {
                    this.action.doAction(target, { clearBreadcrumbs: true });
                }
            }
        });
    }

    async loadReport() {
        this.state.loading = true;
        try {
            this.state.report = await this.orm.call("rotana.report.dashboard", "get_report", [
                this.dashboard,
                this.state.active,
                this.state.dateFrom,
                this.state.dateTo,
            ]);
        } finally {
            this.state.loading = false;
        }
    }

    async selectTab(key) {
        this.state.active = key;
        this.state.panelOpen = false;
        await this.loadReport();
    }

    async setToday() {
        const today = isoDate(new Date());
        this.state.dateFrom = today;
        this.state.dateTo = today;
        await this.loadReport();
    }

    async setMonth() {
        const now = new Date();
        this.state.dateFrom = isoDate(new Date(now.getFullYear(), now.getMonth(), 1));
        this.state.dateTo = isoDate(new Date(now.getFullYear(), now.getMonth() + 1, 0));
        await this.loadReport();
    }

    exportReport(fmt) {
        return download({
            url: `/rotana_reports/export/${fmt}`,
            data: {
                payload: JSON.stringify({
                    dashboard: this.dashboard,
                    report_key: this.state.active,
                    date_from: this.state.dateFrom,
                    date_to: this.state.dateTo,
                }),
            },
        });
    }

    // ---- column chooser -------------------------------------------------
    async togglePanel() {
        if (this.state.panelOpen) {
            this.state.panelOpen = false;
            return;
        }
        this.state.edit = this.state.report.columns.map((c) => ({ path: c.path, label: c.label }));
        await this.openLevel("");
        this.state.panelOpen = true;
    }

    async openLevel(parent) {
        const res = await this.orm.call("rotana.report.dashboard", "get_available_fields", [
            this.dashboard,
            this.state.active,
            parent,
        ]);
        this.state.level = { parent, crumbs: res.crumbs, fields: res.fields, search: "" };
    }

    get filteredFields() {
        const s = this.state.level.search.trim().toLowerCase();
        return this.state.level.fields.filter(
            (f) => !s || f.label.toLowerCase().includes(s) || f.name.includes(s)
        );
    }

    isSelected(path) {
        return this.state.edit.some((c) => c.path === path);
    }

    addField(f) {
        if (!this.isSelected(f.path)) {
            this.state.edit.push({ path: f.path, label: f.full_label });
        }
    }

    removeColumn(index) {
        this.state.edit.splice(index, 1);
    }

    moveColumn(index, delta) {
        const target = index + delta;
        if (target < 0 || target >= this.state.edit.length) {
            return;
        }
        const [item] = this.state.edit.splice(index, 1);
        this.state.edit.splice(target, 0, item);
    }

    async saveColumns() {
        await this.orm.call("rotana.report.dashboard", "save_columns", [
            this.dashboard,
            this.state.active,
            this.state.edit.map((c) => c.path),
        ]);
        this.state.panelOpen = false;
        await this.loadReport();
    }

    async resetColumns() {
        await this.orm.call("rotana.report.dashboard", "reset_columns", [this.dashboard, this.state.active]);
        this.state.panelOpen = false;
        await this.loadReport();
    }
}

registry.category("actions").add("rotana_reports_dashboard.dashboard", RotanaReportsDashboard);
