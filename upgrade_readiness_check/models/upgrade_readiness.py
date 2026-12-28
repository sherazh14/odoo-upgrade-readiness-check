import os
import re
import shutil
import sys

import odoo
from odoo import _, api, fields, models
from odoo.modules import get_module_path
from odoo.tools import config, human_size

# the PayPal.me page behind the Donate button; no button is shown while this is empty
DONATE_URL = ""
UPGRADER_URL = "https://github.com/sherazh14/odoo-upgrade-manager"


class UpgradeReadiness(models.TransientModel):
    _name = "upgrade.readiness"
    _description = "Upgrade Readiness Check"

    line_ids = fields.One2many("upgrade.readiness.line", "check_id", readonly=True)
    blocker_count = fields.Integer(compute="_compute_counts")
    warning_count = fields.Integer(compute="_compute_counts")
    donate_url = fields.Char(compute="_compute_donate_url")

    @api.depends("line_ids.status")
    def _compute_counts(self):
        for check in self:
            statuses = check.line_ids.mapped("status")
            check.blocker_count = statuses.count("blocker")
            check.warning_count = statuses.count("warning")

    def _compute_donate_url(self):
        self.donate_url = DONATE_URL

    def _compute_display_name(self):
        self.display_name = _("Upgrade Readiness")

    @api.model
    def action_check(self):
        check = self.create({"line_ids": [
            fields.Command.create({"name": name, "status": status, "detail": detail})
            for name, status, detail in self._checks()]})
        return {
            "type": "ir.actions.act_window", "name": _("Upgrade Readiness"), "res_model": self._name,
            "res_id": check.id, "view_mode": "form", "target": "current"}

    def action_get_upgrader(self):
        return {"type": "ir.actions.act_url", "url": UPGRADER_URL, "target": "new"}

    def action_donate(self):
        return {"type": "ir.actions.act_url", "url": DONATE_URL, "target": "new"}

    def _checks(self):
        """List of (check, status, detail). Everything here only reads."""
        return [*self._check_modules(), *self._check_data(), *self._check_server()]

    def _is_custom(self, module):
        path = get_module_path(module.name, display_warning=False)
        root = os.path.dirname(os.path.dirname(os.path.realpath(odoo.__file__)))
        return not path or os.path.realpath(os.path.dirname(path)) not in (
            os.path.join(root, "addons"), os.path.join(root, "odoo", "addons"))

    def _check_modules(self):
        modules = self.env["ir.module.module"].search([("state", "!=", "uninstalled"), ("state", "!=", "uninstallable")])
        installed = modules.filtered(lambda m: m.state == "installed" and m.name != "upgrade_readiness_check")
        enterprise = installed.filtered(
            # a few Community modules carry the Enterprise licence label too
            lambda m: m.name == "web_enterprise" or (m.license or "").startswith("OEEL") and self._is_custom(m))
        lost = installed.filtered(lambda m: not get_module_path(m.name, display_warning=False))
        custom = (installed - enterprise - lost).filtered(self._is_custom)
        busy = modules.filtered(lambda m: m.state != "installed")

        def names(records):
            return ", ".join(sorted(records.mapped("name")))

        yield (_("Enterprise modules"), "blocker" if enterprise else "ok",
               _("Community upgrade tools do not cover these: %s", names(enterprise)) if enterprise else _("None installed"))
        yield (_("Modules without code"), "blocker" if lost else "ok",
               _("Installed, but not found on this server: %s", names(lost)) if lost else _("All installed modules were found"))
        yield (_("Unfinished module changes"), "blocker" if busy else "ok",
               _("Finish or cancel these first: %s", names(busy)) if busy else _("None waiting"))
        for module in custom.sorted("name"):
            yield (_("Module %s", module.name), "warning", _(
                "Needs an Odoo 19 version. Author: %(author)s, installed version: %(version)s",
                author=module.author or _("unknown"), version=module.latest_version or _("unknown")))
        if not custom:
            yield _("Custom and third-party modules"), "ok", _("None installed")

    def _check_data(self):
        # Odoo itself adds an x_plan<number>_id field for each analytic plan
        manual = len(self.env["ir.model.fields"].search([("state", "=", "manual")]).filtered(
            lambda field: not re.fullmatch(r"x_plan\d+_id", field.name)))
        yield (_("Fields added by hand"), "warning" if manual else "ok",
               _("%s custom fields: test the screens and reports that use them", manual) if manual else _("None"))
        if "pos.session" in self.env:
            sessions = self.env["pos.session"].search([("state", "!=", "closed")])
            yield (_("Point of Sale sessions"), "blocker" if sessions else "ok",
                   _("Close these first: %s", ", ".join(sessions.mapped("name"))) if sessions else _("All closed"))

    def _check_server(self):
        cr = self.env.cr
        python = "%s.%s" % sys.version_info[:2]
        yield (_("Python version"), "ok" if sys.version_info >= (3, 10) else "blocker",
               _("Python %s. Odoo 19 needs 3.10 or newer", python))
        version = cr._cnx.server_version
        yield (_("PostgreSQL version"), "ok" if version >= 130000 else "blocker",
               _("PostgreSQL %s. Odoo 19 needs 13 or newer", version // 10000))
        cr.execute("SELECT rolcreatedb OR rolsuper FROM pg_roles WHERE rolname = current_user")
        may_create = cr.fetchone()[0]
        yield (_("Permission to create a test copy"), "ok" if may_create else "warning",
               _("The database user may create databases") if may_create
               else _("The database user may not create databases, so it cannot make a copy to rehearse on"))
        cr.execute("SELECT pg_database_size(current_database())")
        size, free = cr.fetchone()[0], shutil.disk_usage(config["data_dir"]).free
        # a backup and a working copy next to the live database, plus room to work
        needed = 3 * size + 10 * 1024 ** 3
        yield (_("Free disk space"), "ok" if free >= needed else "warning", _(
            "Database: %(size)s, free: %(free)s, recommended: %(needed)s",
            size=human_size(size), free=human_size(free), needed=human_size(needed)))


class UpgradeReadinessLine(models.TransientModel):
    _name = "upgrade.readiness.line"
    _description = "Upgrade Readiness Result"

    check_id = fields.Many2one("upgrade.readiness", "Readiness", required=True, ondelete="cascade")
    name = fields.Char("Check", required=True)
    status = fields.Selection(
        [("ok", "Ready"), ("warning", "Needs work"), ("blocker", "Blocks the upgrade")], required=True)
    detail = fields.Char("Details")
