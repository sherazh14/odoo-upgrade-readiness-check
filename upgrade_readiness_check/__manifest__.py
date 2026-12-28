{
    "name": "Upgrade Readiness Check",
    "version": "17.0.1.0.1",
    "category": "Administration",
    "summary": "See what to fix before you upgrade Odoo Community 17 to 19.",
    "author": "MSH",
    "license": "LGPL-3",
    "depends": ["web"],
    "data": ["security/ir.model.access.csv", "views/upgrade_readiness_views.xml"],
    "images": ["static/description/main_screenshot.png"],
    "application": True,
    "installable": True,
}
