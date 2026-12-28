from odoo.exceptions import AccessError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestUpgradeReadiness(TransactionCase):

    def _results(self):
        action = self.env["upgrade.readiness"].action_check()
        check = self.env["upgrade.readiness"].browse(action["res_id"])
        return check, {line.name: line for line in check.line_ids}

    def test_problems_are_found(self):
        Module = self.env["ir.module.module"]
        Module.create({"name": "no_code_here", "state": "installed", "license": "LGPL-3"})
        Module.create({"name": "paid_thing", "state": "installed", "license": "OEEL-1"})
        check, results = self._results()
        self.assertEqual(results["Modules without code"].status, "blocker")
        self.assertIn("no_code_here", results["Modules without code"].detail)
        self.assertEqual(results["Enterprise modules"].status, "blocker")
        self.assertIn("paid_thing", results["Enterprise modules"].detail)
        # a Community module that carries the Enterprise licence label
        self.assertNotIn("account_payment_term", results["Enterprise modules"].detail)
        self.assertGreaterEqual(check.blocker_count, 2)
        self.assertNotIn("Module base", results)

    def test_fields_added_by_hand(self):
        model = self.env["ir.model"]._get("res.partner")
        values = {"model_id": model.id, "ttype": "char", "field_description": "Test"}
        before = self._results()[1]["Fields added by hand"].detail
        self.env["ir.model.fields"].create({**values, "name": "x_plan99_id"})
        self.assertEqual(self._results()[1]["Fields added by hand"].detail, before)
        self.env["ir.model.fields"].create({**values, "name": "x_shoe_size"})
        self.assertEqual(self._results()[1]["Fields added by hand"].status, "warning")

    def test_full_upgrader_button_opens_a_new_tab(self):
        action = self._results()[0].action_get_upgrader()
        self.assertEqual((action["type"], action["target"]), ("ir.actions.act_url", "new"))
        self.assertTrue(action["url"].startswith("https://github.com/"))

    def test_only_admin(self):
        clerk = new_test_user(self.env, "readiness_clerk", groups="base.group_user")
        with self.assertRaises(AccessError):
            self.env["upgrade.readiness"].with_user(clerk).action_check()
