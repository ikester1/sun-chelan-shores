"""The ordered cross-window acceptance journey."""

from tools.browser_checks.recovery import check_reboot_indicator
from tools.browser_checks.link import check_link_controls
from tools.browser_checks.tanks import check_tank_layout, check_presentation_review
from tools.browser_checks.preview import check_homeowner_preview
from tools.browser_checks import dashboard, phones, activity, panels, workspace


# The default journey deliberately shares a running pair, open windows and wall clock.
def check_workspace(browser, bases, configs):
    page = browser.new_page(viewport={"width": 1366, "height": 900})
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    dashboard.router_navigation(bases, page)
    dashboard.station_radios(browser, bases)
    dashboard.visitor_requests(browser, bases)
    left, right, exchange = dashboard.open_workspace(bases, page)
    dashboard.exchange_history(bases, left, exchange, errors)
    phone = phones.handset_launch(page, errors)
    phones.phone_wifi(browser, bases, configs, phone)
    phones.phone_sizing(phone)
    phones.phone_identity(bases, phone)
    phones.phone_submission(phone)
    dashboard.wire_selection(page, exchange)
    activity.speed_controls(page)
    activity.monitor_rates(bases, page)
    activity.occupancy(bases, page)
    activity.pause_and_meter(bases, page, phone, left, exchange)
    water = activity.fast_display(bases, page, left, exchange)
    activity.presets(bases, page, left, water)
    activity.tank_controls(bases, page, left)
    launcher = activity.leak_and_settings(browser, bases, page)
    panels.component_faults(bases, left, right)
    panels.acquisition_faults(bases, page, left)
    panels.service_controls(bases, page, left, right, exchange)
    workspace.select_activity(page)
    workspace.valve_and_scaling(bases, page, left, right)
    workspace.reset(bases, configs, page)
    workspace.guide_windows(page, launcher)
    phones.message_order(browser, bases)
    check_reboot_indicator(browser, bases)
    check_link_controls(browser, bases)
    check_tank_layout(browser, bases)
    check_presentation_review(browser, bases)
    check_homeowner_preview(browser, bases)
    workspace.shutdown(page, errors)
