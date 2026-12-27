# Incoming SMS Hook: Evidence and Uncertainty

Installed firmware behavior still requires a controlled probe.

## Conclusion

Current vendor guidance describes six words. Older publications describe seven.
Both specify a limit beyond the examples, but neither establishes what the
ICR-3241W firmware supplies. Documentation can change independently of firmware.

Shell scripts can read beyond nine arguments with `${10}`, `shift` or a loop over
`"$@"`. Only the caller’s code or a controlled probe can establish what it passes.

## Sources Reviewed

1. [Current shell-scripting guide](https://icr.advantech.com/docs/application-guides/extending-router-functionality-shell-scripting.html#handling-incoming-sms-with-a-custom-script).
   The parameter-description list, separate from the example, explicitly describes
   first-six-word arguments, splitting on spaces/equals, uppercase conversion and
   unused ninth argument. A later warning repeats the limit. Vendor documentation,
   not observation of our hardware.
2. Advantech APP-0126-EN, May 30, 2025, section 3.1, printed page 11 / PDF page 18,
   [vendor-authored PDF mirrored by Integral System](https://blog.integral-system.fr/wp-content/uploads/2025/06/extending-router-functionality-20250530.pdf).
   Explicit parameter description instead says first SEVEN words. Later email
   forwarding warning is qualified (might/may); do not treat it as stronger than
   the explicit interface description or as implementation proof.
3. [Vendor-authored Commands and Scripts for v2/v3 routers, section 2.3, printed page 65](https://support.elmark.com.pl/advantech/pdf/bb/instrukcje_konfiguracji/Komendy_i_skrypty.pdf).
   The description of what Mobile WAN daemon passes explicitly identifies a
   maximum of seven message words, not merely seven example substitutions.
4. Search-indexed vendor ICR-2[0456]00 configuration manuals (6.4.2/6.4.3/6.5.4)
   likewise state maximum seven words. Some original PDF URLs now redirect to a
   router index, so these snippets are supporting leads, not directly inspected
   current manuals. Do not cite them as fetched model-specific implementation proof.
5. [AT-SMS guide](https://icr.advantech.com/docs/application-guides/at-commands.html):
   read/list/delete and text/PDU modes are documented alternatives. Native SMS
   processing deletes messages after invoking the hook; do not race a separate
   inbox reader against it. Full-body fidelity and concatenation still need testing.

## Supporting Source Evidence

The [reviewed SDK and reference applications](../../targets/advantech/README.md#v3-sdk-and-reference-applications)
did not supply a full-message callback.
They are packaging/helper sources, not the proprietary firmware SMS handler;
these scoped findings do not prove that no richer supported API exists.

[Elsist's 2018 Conel discussion](https://support.elsist.biz/forums/topic/connessione-a-router-conel-ur5i-v2-in-tcp-per-gestione-sms/)
and [PLCtalk's 2020 AT-SMS discussion](https://www.plctalk.net/forums/threads/schneider-tm241-at-commands-via-ethernet.124089/)
discuss sending commands across TCP. In the Conel discussion an interactive
send worked while PLC integration failed. Neither thread establishes ICR-3241W
hook word counts, concatenation or delivery. Keep the firmware hook as the
single receiver and qualify it with the actual sender, phone and service.

## Next Step Before Selecting a More Complex Receiver

On the delivered ICR-3241W, record firmware and install a temporary RAM-only hook
that records argument count and EVERY argument, not just arguments 3 through 9.
Use private volatile storage and synthetic test messages, not real subscriber data.
Verify the output directory is on the RAM filesystem first. A diagnostic
handler body (installation/startup setup intentionally omitted):

```sh
#!/bin/sh
umask 077
{
    printf 'argc=%s\n' "$#"
    n=1
    for arg do
        printf 'arg[%s]=<%s>\n' "$n" "$arg"
        n=$((n + 1))
    done
} >> /tmp/septic-monitor/sms-hook-probe.txt
```

Use several short single-segment messages containing more than ten labeled words,
mixed case, repeated whitespace and equals signs. This separates token-count
behavior from multipart assembly. Inspect whether remaining text is in additional
arguments or a combined final argument. Verify missing/empty arguments, Unicode
and multipart separately if needed. Check any documented alternate body channel;
do not assume stdin or an environment variable supplies it or block reading stdin.
Restore the chosen handler after the experiment and retain no real SMS data.

This is a future test proposal, not something executed or installed. If the hook
supplies all needed text, keep the simple path. If it actually discards required
text, investigate vendor-supported full-text access or AT-SMS. Seek vendor
clarification if six/seven or other behaviors remain inconsistent. Any new receive path requires owner design/implementation approval.

## Implemented Receive Model

[core/sms_receive.py](../../core/sms_receive.py) defines the single six-word,
uppercase, spaces/equals model used by simulation and guide fixtures. The phone
composer may accept longer input; it does not bypass the receive transformation.
The native hook forwards every argument actually supplied by firmware. The
all-arguments hardware probe remains open in [hardware bring-up](hardware-bring-up.md#pending-verify-full-sms-hook-arguments).
