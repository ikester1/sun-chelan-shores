"""Render only setup forms. No external assets or saved network details."""

SHELL = """<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fixture setup</title><style>
*{box-sizing:border-box}body{background:#eff5f3;color:#172f35;font:16px/1.45 system-ui;
margin:24px auto;padding:0 16px;max-width:520px}h1{margin:0;font-size:29px}
h2{font-size:20px;margin:0 0 10px}small{font-weight:700;color:#076352;letter-spacing:1px}
section{padding:18px;background:white;border-radius:12px;margin:16px 0}
input,select,button,textarea{display:block;font:inherit;border:1px solid #839c98;padding:10px;
border-radius:7px;width:100%;margin:4px 0 12px}input[type=checkbox]{display:inline;
width:auto;margin-right:6px}button{background:#096653;color:white;font-weight:600;
border:0;margin:12px 0 0}details button{background:#873527}summary{font-weight:650}
#reveal{margin-left:15px}.key{position:relative;display:block}
#entry,#dots{font:16px/24px monospace;white-space:pre;overflow:hidden}
#entry{resize:none;color:transparent;caret-color:#172f35}
#entry::selection{color:transparent;background:#c6e6e1}
#dots{position:absolute;inset:11px;pointer-events:none}
#reveal:checked~.key #entry{color:#172f35}
#reveal:checked~.key #dots{display:none}
</style><small>SEPTIC MONITOR TEST FIXTURE</small><h1>Fixture setup</h1>"""


# WebKit can offer a generated password even for CSS-masked inputs. Draw only dots
# in the overlay. The form still works with scripts disabled via the Show checkbox.
ENTRY_SCRIPT = b"""
const entry=document.getElementById("entry"),dots=document.getElementById("dots");
function paint(){
  dots.textContent=String.fromCharCode(8226).repeat(Array.from(entry.value).length);
  dots.scrollLeft=entry.scrollLeft;
}
entry.addEventListener("input",paint);
entry.addEventListener("scroll",paint);
entry.addEventListener("keydown",e=>{if(e.key==="Enter")e.preventDefault()});
window.addEventListener("pagehide",()=>{entry.value="";paint()});
paint();
"""


def _escape(text):
    """Keep nearby network names inert even if they look like HTML."""
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


def _confirm(form, action, title, warning, button):
    """Require a second gesture and an explicit acknowledgement before any deletion."""
    return (
        "<section><details><summary>"
        + title
        + "</summary>"
        + form
        + "<p>"
        + warning
        + '</p><label><input required type="checkbox" name="confirm" value="yes">'
        + 'I understand</label><button name="action" value="'
        + action
        + '">'
        + button
        + "</button></form></details></section>"
    )


def render(role: str | None, names: list, token: str, notice: str, k9: bool, saved: bool) -> str:
    """Keep network replacement, handoff and role reset independent."""
    form = (
        '<form method="post" action="/apply"><input type="hidden" name="token" value="'
        + token
        + '">'
    )
    options = "".join("<option>" + _escape(name) + "</option>" for name in names)
    if role is None:
        return (
            SHELL.replace("Fixture setup", "Bench Test Wi-Fi setup")
            + "<p>All test signals off. Connect the Pico to your private Wi-Fi.</p><strong>"
            + notice
            + "</strong>"
            + _network(form, options, False, "Connect and restart")
        )
    if role.startswith("service-"):
        return (
            SHELL
            + "<p>Testing paused. All test signals are off. Keep the rear power adapter unplugged.</p><strong>"
            + notice
            + "</strong>"
            + _network(form, options, saved, "Restart with other Wi-Fi")
        )
    lift = "Lift Station (Lakeside)"
    here, other = (lift, "Sand Filter") if role == "lakeside" else ("Sand Filter", lift)
    reconnect = (
        "<section><h2>Keep current Wi-Fi</h2>"
        + form
        + '<button name="action" value="exit">Restart with saved Wi-Fi</button></form></section>'
        if saved
        else ""
    )
    mode = (
        "Leave the rear power adapter and the input module unplugged. Standby signals return on restart."
        if k9
        else "Outputs disconnected."
    )
    return (
        SHELL
        + "<p>Simulation · <b>"
        + here
        + "</b> · "
        + mode
        + "</p><strong>"
        + notice
        + "</strong>"
        + _confirm(
            form,
            "switch",
            "Switch to " + other,
            "Switching erases the saved experiment and history and resets the tank. Wi-Fi stays the same. Match the monitor to the new simulation before use.",
            "Erase and switch to " + other,
        )
        + reconnect
        + _network(form, options, saved, "Restart with other Wi-Fi")
        + _confirm(
            form,
            "forget",
            "Forget Wi-Fi",
            "Remove saved Wi-Fi and time zone. Your simulation choice and history stay the same.",
            "Forget this network",
        )
    )


def _network(form, options, saved, button):
    """Use the same private credential entry in both setup modes."""
    return (
        ("<section><h2>Join a network</h2>" if saved else "<section><h2>Connect to Wi-Fi</h2>")
        + "<p>This setup network is open. Anyone nearby could read the password you enter or change settings. Use a private location.</p>"
        + form
        + '<label>2.4 GHz network<select name="network"><option value="">Choose a network</option>'
        + options
        + '</select></label><label>Or type the network name<input name="manual" maxlength="32" autocomplete="off" autocorrect="off" autocapitalize="none" spellcheck="false"></label>'
        + '<label for="entry">Wi-Fi Password</label>'
        + '<input type="checkbox" id="reveal" autocomplete="off"><label for="reveal">Show</label>'
        + '<span class="key"><textarea id="entry" rows="1" name="access" autocomplete="off" autocapitalize="none" autocorrect="off" spellcheck="false" required minlength="8" maxlength="63"></textarea>'
        + '<span id="dots" aria-hidden="true"></span></span><script defer src="/entry.js"></script>'
        + '<input type="hidden" name="action" value="join">'
        + '<button type="submit" value="join">'
        + button
        + "</button></form></section>"
    )
