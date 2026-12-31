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
        this.requestId = 0;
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
            search: "",
            filters: {},
            sort: null,
            column: null,
            draft: {},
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

    // plain copy of the search / filter / sort options sent to the server
    get options() {
        return JSON.parse(JSON.stringify({
            search: this.state.search.trim(),
            filters: Object.values(this.state.filters),
            sort: this.state.sort,
        }));
    }

    async loadReport() {
        const requestId = ++this.requestId;
        this.state.loading = true;
        try {
            const report = await this.orm.call(
                "rotana.report.dashboard",
                "get_report",
                [this.dashboard, this.state.active, this.state.dateFrom, this.state.dateTo],
                { context: { rd_options: this.options } }
            );
            // ignore answers that arrive after a newer request
            if (requestId === this.requestId) {
                this.state.report = report;
            }
        } finally {
            this.state.loading = false;
        }
    }

    resetOptions() {
        clearTimeout(this.searchTimer);
        this.state.search = "";
        this.state.filters = {};
        this.state.sort = null;
        this.state.column = null;
    }

    async selectTab(key) {
        this.state.active = key;
        this.state.panelOpen = false;
        this.resetOptions();
        await this.loadReport();
    }

    async setToday() {
        const today = isoDate(new Date());
        this.state.dateFrom = today;
        this.state.dateTo = today;
        await this.loadReport();
    }

    async setYesterday() {
        const day = new Date();
        day.setDate(day.getDate() - 1);
        this.state.dateFrom = isoDate(day);
        this.state.dateTo = isoDate(day);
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
                    options: this.options,
                }),
            },
        });
    }

    // ---- search, filters, sorting --------------------------------------
    onSearch(ev) {
        this.state.search = ev.target.value;
        clearTimeout(this.searchTimer);
        this.searchTimer = setTimeout(() => this.loadReport(), 400);
    }

    openColumn(col) {
        const flt = this.state.filters[col.path] || {};
        const isList = flt.op === "in";
        this.state.draft = {
            op: flt.op || "between",
            value: isList ? "" : flt.value || "",
            value2: flt.value2 || "",
            selected: isList ? [...flt.value] : [],
            query: "",
        };
        this.state.column = col;
    }

    get choices() {
        const query = (this.state.draft.query || "").trim().toLowerCase();
        return (this.state.column.choices || [])
            .filter((v) => !query || v.toLowerCase().includes(query))
            .slice(0, 100);
    }

    toggleChoice(value) {
        const selected = this.state.draft.selected;
        const index = selected.indexOf(value);
        if (index < 0) {
            selected.push(value);
        } else {
            selected.splice(index, 1);
        }
    }

    async applyFilter() {
        const col = this.state.column;
        const draft = this.state.draft;
        const base = { path: col.path, label: col.label };
        let filter = null;
        if (col.kind === "choice" && col.choices.length) {
            if (draft.selected.length) {
                filter = { ...base, op: "in", value: [...draft.selected] };
            }
        } else if (col.kind === "number" || col.kind === "date") {
            if (draft.value !== "" || draft.value2 !== "") {
                const op = col.kind === "date" ? "between" : draft.op;
                filter = { ...base, op, value: draft.value, value2: draft.value2 };
            }
        } else if (draft.value) {
            filter = { ...base, op: "contains", value: draft.value };
        }
        if (filter) {
            this.state.filters[col.path] = filter;
        } else {
            delete this.state.filters[col.path];
        }
        this.state.column = null;
        await this.loadReport();
    }

    async removeFilter(path) {
        delete this.state.filters[path];
        this.state.column = null;
        await this.loadReport();
    }

    async setSort(dir) {
        this.state.sort = dir ? { path: this.state.column.path, dir } : null;
        this.state.column = null;
        await this.loadReport();
    }

    async clearAll() {
        this.resetOptions();
        await this.loadReport();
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

    // forget filters / sorting of columns that are no longer shown
    pruneOptions(paths) {
        for (const path of Object.keys(this.state.filters)) {
            if (!paths.includes(path)) {
                delete this.state.filters[path];
            }
        }
        if (this.state.sort && !paths.includes(this.state.sort.path)) {
            this.state.sort = null;
        }
    }

    async saveColumns() {
        const paths = this.state.edit.map((c) => c.path);
        await this.orm.call("rotana.report.dashboard", "save_columns", [
            this.dashboard,
            this.state.active,
            paths,
        ]);
        this.pruneOptions(paths);
        this.state.panelOpen = false;
        await this.loadReport();
    }

    async resetColumns() {
        await this.orm.call("rotana.report.dashboard", "reset_columns", [this.dashboard, this.state.active]);
        this.resetOptions();
        this.state.panelOpen = false;
        await this.loadReport();
    }
}

registry.category("actions").add("rotana_reports_dashboard.dashboard", RotanaReportsDashboard);
