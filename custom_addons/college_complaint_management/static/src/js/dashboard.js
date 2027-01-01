import { Component, onWillStart, proxy, useProps } from "@odoo/owl";
import { _t } from "@web/core/l10n/translation";
import { registry } from "@web/core/registry";
import { user } from "@web/core/user";
import { useService } from "@web/core/utils/hooks";
import { standardActionServiceProps } from "@web/webclient/actions/action_plugin";

const STATE_META = {
    new: { label: "New", badgeClass: "o_ccms_badge_new" },
    in_progress: { label: "In Progress", badgeClass: "o_ccms_badge_in_progress" },
    resolved: { label: "Resolved", badgeClass: "o_ccms_badge_resolved" },
    rejected: { label: "Rejected", badgeClass: "o_ccms_badge_rejected" },
};

const PRIORITY_META = {
    high: { label: "High", badgeClass: "o_ccms_priority_high", barClass: "o_ccms_bar_high" },
    medium: { label: "Medium", badgeClass: "o_ccms_priority_medium", barClass: "o_ccms_bar_medium" },
    low: { label: "Low", badgeClass: "o_ccms_priority_low", barClass: "o_ccms_bar_low" },
};

const EMPTY_STATS = {
    total_complaints: 0,
    new_complaints: 0,
    in_progress_complaints: 0,
    resolved_complaints: 0,
    rejected_complaints: 0,
    high_priority_complaints: 0,
    category_stats: [],
    priority_stats: [],
    recent_complaints: [],
};

export class CollegeComplaintDashboard extends Component {
    static template = "college_complaint_management.Dashboard";
    props = useProps(standardActionServiceProps);

    setup() {
        this.orm = useService("orm");
        this.action = useService("action");
        this.notification = useService("notification");

        this.env.config?.setDisplayName(_t("Complaint Dashboard"));

        this.state = proxy({
            loading: true,
            refreshing: false,
            error: null,
            lastUpdated: "",
            isAdmin: false,
            isStaff: false,
            stats: { ...EMPTY_STATS },
        });

        onWillStart(async () => {
            try {
                const [isAdmin, isStaff] = await Promise.all([
                    user.hasGroup("college_complaint_management.group_complaint_admin"),
                    user.hasGroup("college_complaint_management.group_complaint_staff"),
                ]);
                this.state.isAdmin = Boolean(isAdmin);
                this.state.isStaff = Boolean(isStaff);
            } catch {
                this.state.isAdmin = false;
                this.state.isStaff = false;
            }
            await this.loadStats();
        });
    }

    async loadStats(showToast = false) {
        if (this.state.loading) {
            this.state.error = null;
        } else {
            this.state.refreshing = true;
            this.state.error = null;
        }

        try {
            const data = await this.orm.call(
                "college.complaint",
                "get_dashboard_stats",
                [],
                { recent_limit: 8 }
            );
            this.state.stats = {
                total_complaints: data?.total_complaints ?? 0,
                new_complaints: data?.new_complaints ?? 0,
                in_progress_complaints: data?.in_progress_complaints ?? 0,
                resolved_complaints: data?.resolved_complaints ?? 0,
                rejected_complaints: data?.rejected_complaints ?? 0,
                high_priority_complaints: data?.high_priority_complaints ?? 0,
                category_stats: Array.isArray(data?.category_stats) ? data.category_stats : [],
                priority_stats: Array.isArray(data?.priority_stats) ? data.priority_stats : [],
                recent_complaints: Array.isArray(data?.recent_complaints) ? data.recent_complaints : [],
            };
            this.state.lastUpdated = this._formatCurrentTime();
            if (showToast) {
                this.notification.add(_t("Dashboard statistics refreshed."), {
                    type: "success",
                });
            }
        } catch (err) {
            this.state.error = err?.data?.message || err?.message || _t("Unable to load dashboard statistics from Odoo.");
            this.notification.add(this.state.error, {
                type: "danger",
                title: _t("Dashboard Load Failed"),
            });
        } finally {
            this.state.loading = false;
            this.state.refreshing = false;
        }
    }

    get openCount() {
        return (this.state.stats.new_complaints || 0) + (this.state.stats.in_progress_complaints || 0);
    }

    get resolutionRate() {
        const total = this.state.stats.total_complaints || 0;
        if (!total) {
            return 0;
        }
        return Math.round(((this.state.stats.resolved_complaints || 0) / total) * 100);
    }

    get roleLabel() {
        if (this.state.isAdmin) {
            return _t("Administrator View");
        }
        if (this.state.isStaff) {
            return _t("Staff Assigned View");
        }
        return _t("Student View");
    }

    get statusDistribution() {
        const total = this.state.stats.total_complaints || 0;
        const pct = (val) => (total ? Math.round((val / total) * 100) : 0);
        return [
            {
                key: "new",
                label: _t("New"),
                count: this.state.stats.new_complaints || 0,
                pct: pct(this.state.stats.new_complaints || 0),
                barClass: "o_ccms_seg_new",
            },
            {
                key: "in_progress",
                label: _t("In Progress"),
                count: this.state.stats.in_progress_complaints || 0,
                pct: pct(this.state.stats.in_progress_complaints || 0),
                barClass: "o_ccms_seg_in_progress",
            },
            {
                key: "resolved",
                label: _t("Resolved"),
                count: this.state.stats.resolved_complaints || 0,
                pct: pct(this.state.stats.resolved_complaints || 0),
                barClass: "o_ccms_seg_resolved",
            },
            {
                key: "rejected",
                label: _t("Rejected"),
                count: this.state.stats.rejected_complaints || 0,
                pct: pct(this.state.stats.rejected_complaints || 0),
                barClass: "o_ccms_seg_rejected",
            },
        ];
    }

    get categoryItems() {
        const stats = this.state.stats.category_stats || [];
        const total = this.state.stats.total_complaints || 0;
        const maxCount = stats.reduce((max, item) => Math.max(max, item.count || 0), 0);
        return stats.map((item) => ({
            ...item,
            widthPct: maxCount ? Math.max(Math.round(((item.count || 0) / maxCount) * 100), item.count ? 6 : 0) : 0,
            sharePct: total ? Math.round(((item.count || 0) / total) * 100) : 0,
        }));
    }

    get priorityItems() {
        const stats = this.state.stats.priority_stats || [];
        const total = this.state.stats.total_complaints || 0;
        return stats.map((item) => {
            const meta = PRIORITY_META[item.priority] || {
                label: item.label || item.priority,
                badgeClass: "",
                barClass: "o_ccms_bar_medium",
            };
            const sharePct = total ? Math.round(((item.count || 0) / total) * 100) : 0;
            return {
                ...item,
                label: meta.label,
                barClass: meta.barClass,
                badgeClass: meta.badgeClass,
                sharePct,
                widthPct: sharePct ? Math.max(sharePct, 6) : 0,
            };
        });
    }

    getStateLabel(state) {
        return STATE_META[state]?.label || state || "-";
    }

    getStateBadgeClass(state) {
        return STATE_META[state]?.badgeClass || "o_ccms_badge_new";
    }

    getPriorityLabel(priority) {
        return PRIORITY_META[priority]?.label || priority || "-";
    }

    getPriorityBadgeClass(priority) {
        return PRIORITY_META[priority]?.badgeClass || "o_ccms_priority_medium";
    }

    formatDate(sqlDateTime) {
        if (!sqlDateTime) {
            return "-";
        }
        try {
            if (window.luxon?.DateTime) {
                const dt = window.luxon.DateTime.fromSQL(sqlDateTime, { zone: "utc" }).toLocal();
                if (dt.isValid) {
                    return dt.toFormat("dd LLL yyyy, HH:mm");
                }
            }
        } catch {
            // Fall through to raw string formatting
        }
        return String(sqlDateTime).slice(0, 16);
    }

    _formatCurrentTime() {
        try {
            if (window.luxon?.DateTime) {
                return window.luxon.DateTime.now().toFormat("HH:mm:ss");
            }
        } catch {
            // Ignore formatting fallback error
        }
        return new Date().toLocaleTimeString();
    }

    onRefresh() {
        this.loadStats(true);
    }

    openComplaints(domain = [], name = _t("Complaints")) {
        this.action.doAction({
            type: "ir.actions.act_window",
            name,
            res_model: "college.complaint",
            view_mode: "list,kanban,form,graph,pivot",
            views: [
                [false, "list"],
                [false, "kanban"],
                [false, "form"],
                [false, "graph"],
                [false, "pivot"],
            ],
            domain,
            target: "current",
        });
    }

    openNewComplaint() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("New Complaint"),
            res_model: "college.complaint",
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openComplaintRecord(complaintId) {
        if (!complaintId) {
            return;
        }
        this.action.doAction({
            type: "ir.actions.act_window",
            res_model: "college.complaint",
            res_id: complaintId,
            view_mode: "form",
            views: [[false, "form"]],
            target: "current",
        });
    }

    openCategoryComplaints(item) {
        if (!item?.category_id) {
            return;
        }
        this.openComplaints(
            [["category_id", "=", item.category_id]],
            _t("Complaints - %s", item.category_name)
        );
    }

    openPriorityComplaints(item) {
        if (!item?.priority) {
            return;
        }
        this.openComplaints(
            [["priority", "=", item.priority]],
            _t("%s Priority Complaints", item.label)
        );
    }

    openReports() {
        this.action.doAction({
            type: "ir.actions.act_window",
            name: _t("Complaint Reports"),
            res_model: "college.complaint",
            view_mode: "graph,pivot,list,form",
            views: [
                [false, "graph"],
                [false, "pivot"],
                [false, "list"],
                [false, "form"],
            ],
            target: "current",
        });
    }
}

registry.category("actions").add(
    "college_complaint_management.dashboard",
    CollegeComplaintDashboard
);
