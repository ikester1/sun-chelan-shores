# Local Service Access

Approved policy: open on-site Wi-Fi, public information and guide downloads,
protected installation changes. The Service Password is the cellular router's
administrator password. SMS-granted Monitor Administrator permission is separate.
Keep the password stable after commissioning and retain two credential records;
there is no application password-change or SMS-transfer feature.

## Native Boundary

The visitor listener binds the commissioned LAN address/port 8080 and permits
only names-only subscriber, System Status and Health views, PDF-guide downloads and same-origin bounded status and communication checks. The public header lists the local
station and its text number first. A second row shows the configured partner
and its number even if the link check is unavailable. A standalone monitor
shows only the local row. Subscriber numbers require Service Sign-In. Other paths
and writes fail closed. Service pages run under the vendor HTTPS server with
`www/.htpasswd` linked to `/etc/htpasswd`. The CGI checks `REMOTE_USER` against
`admin_users` (root by default) before serving state or dispatching changes;
mutations also need the current CSRF token. No independent monitor password is
stored.

The ICR-3241W provides the open local Wi-Fi network. Its management interface requires authentication. Commissioning must test anonymous/non-admin rejection on
all service routes, access-point management, router services and firewall rules.
Verify HTTPS sign-in and the authenticated CGI identity on actual firmware.
Simulator sign-in practices a bounded station-specific browser session without storing real credentials; its
local development APIs are not a security acceptance substitute.

## Commissioning and Recovery

Use the modem's initial password-change prompt to establish the recorded Service
Password. Verify password requirements and expiration policy on installed firmware;
do not assume a permanent default password or bypass the vendor policy. Keep its
factory-label credentials and a modem configuration backup with the HOA service records. Actual secrets remain outside Git.

If credentials are lost, first consult the service contact/backup custodian or an
already provisioned alternate administrator/key. If no access remains, the
maintainer must plan a model/firmware-matched configuration reset and restoration.
A normal reboot does not recover a password. Emergency reset can remove installed
apps and user data and is not the ordinary password-recovery procedure.

Sources: [Advantech account/reset documentation](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/administration.html),
[initial login](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/introduction.html),
and [Router App authentication](https://icr.advantech.com/docs/application-guides/extending-router-functionality-router-apps.html).
These are documentary findings; field acceptance remains open.

## Cellular Test

**Test Loopback** sends a text to the connected monitor’s own number.
With a configured partner, **Test Link to Lift Station** or **Test Link to
Sand Filter** checks the round trip between monitors. Both tests run locally
without sign-in. A loopback success alone cannot confirm delivery to another phone.

**Text a Subscriber** appears only after Service Sign-In. Choose a current subscriber,
then choose **Send TEST Message to This Phone**. The recipient replies TEST
within five minutes and receives an acknowledgment. Sending a test leaves
subscriptions unchanged. Recording commissioning evidence remains separate.

## Guided Setup

The public landing page shows the connection and a single **Set Up This Monitor**
action. **Continue Setup** resumes an assigned unit. The public view exposes
neither phone lists nor approval codes. Service Sign-In opens the next question.
The monitor asks for its own cellular number only if missing. Choosing the
station fixes the label and selects the corresponding equipment profile.
The simulator checks the selected panel and can suggest the peer’s number.

For the first monitor, enter the administrator’s name and cellphone number plus
an optional site. **Finish Setup** saves the subscription and permission together.
For a second monitor, select **Yes, connect to it**, use the existing station’s
number and choose **Connect**. The page names the station whose administrator
can approve the addition. **Prepare Approval Text** opens a draft in the phone’s
messaging app. A registered administrator of the existing station reviews the
draft and sends it. **Use another administrator’s phone** shows the destination
and one-time text for a different phone. The existing site
and subscriber list carry over. See [enrollment](pairing-lifecycle.md).
If the request expires, correct the number or link and retry. Service access
remains necessary to initiate pairing or removal.

Once the first administrator or enrollment is complete, monitoring starts
when runtime prerequisites allow. Use **Plumber Visit** for a dated suspension
or early cancellation and **Maintenance** for pump settings. Equipment settings
hold panel timing and reset output polarity. Record field checks separately.
[Hardware acceptance](hardware-bring-up.md) is independent of enrollment.
A configured unit keeps its usual **Settings** and **Add or Remove Monitor** paths.

## Compact Phone Lists

The protected service subscriber list and virtual-phone identity picker share packaged row markup:
phone number, clipped subscription name and Admin badge in stable columns. The
status-on dot retains the periodic-message preference in the protected list,
with explanatory hover text. The simulator stages identity selections until Use
Phone; Cancel or Escape makes no identity/subscription change. Other Number accepts
an arbitrary valid number without subscribing it. Its footer stays outside the
scrolling list. Administrator flags in handset metadata are simulator-only. Public LIST is the names-only
[shared report](cellphone-message-presentation.md#list-rows), not this number-bearing control.

The connected panel determines the station label in web pages, pairing,
notifications and phone-list recovery. Set the optional site name in Station
and site. Enrollment copies it to the new monitor. For an existing pair,
update the site on each monitor separately.

The shared phone-row fragment is inlined by core/web_pages.py for both native
visitor/CGI pages and simulated phones; no extra asset route or external dependency
is required. It adds one cached immutable presentation fragment, no threads or
monitor-loop I/O. Simulator identity changes remain outside installed logic.


## First Administrator and Safe Departure

Only the service-authenticated local interface can appoint an SMS administrator
when none remain. No text confirmation or sole-subscriber shorthand bypasses this.
Existing administrators grant/revoke by SMS. Before any service or SMS removal or
revocation leaves no administrators, show the site-visit consequence and require
explicit confirmation. Recheck current roles and membership on confirmation.
Ordinary self-unsubscription remains immediate; STOP follows identical safeguards.
Service credentials and public read access are otherwise unchanged.


## Status Parity and Returning from Service

Public System Status and service Overview use the shared fresh-request assessment in `core/homeowner_status.py`, rather than formatting cached peer evidence without a request outcome or reading a saved text report. Web polls never start another exchange. Text output, weekly delivery, queued-reply revalidation and the 30-second deadline remain unchanged. Keep genuine detail differences: local Health tables and protected configuration details. Check wiring and document the installation at the equipment.

The protected CGI's `?access=check` returns only a Boolean identity result after vendor authentication. CORS permits only `http://SERVER_ADDR:8080`, with credentials and no caching; other origins are rejected. Missing vendor identity never grants access. TLS trust, cached credentials, firmware challenges and browser policies may prevent a quiet fetch; the portal then makes no signed-in/out claim. Actual firmware/iPhone testing must establish whether the probe is quiet and useful, and whether navigating back retains access. No native account/session manager is invented.

The service header's Return to Monitor targets the same station's HTTP port 8080 portal. Stock modem pages retain browser Back navigation. Guide download routes are allowlisted and public and send attachment disposition; no embedded PDF viewer is provided.
