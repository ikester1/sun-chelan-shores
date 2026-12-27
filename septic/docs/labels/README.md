# Equipment Labels

The two codes on the **Septic Monitor** sticker have different jobs.
The first joins the open local network `Septic Monitor`. The second opens
`http://192.168.1.1:8080/` directly. A visitor can use both without internet
access, DNS or a cloud redirect. The page identifies the site and station.

Every installation uses the same sticker and payloads. Keep credentials,
site names and station roles off the artwork. When testing two monitors on
the bench, disable the unwanted access point.

The [proof and preview](../../../guides/README.md#equipment-labels) are for
commissioning. Before final printing, verify offline joining, both scans,
local addressing and coverage on an actual iPhone and ICR-3241W. Automatic
page opening is optional.

## Regenerate and Review

From the repository root with the document toolchain:

```sh
python3 septic/docs/labels/monitor_wifi.py septic/build/labels/septic-monitor-wifi-proof.pdf
```

[monitor_wifi.py](monitor_wifi.py) imports the [common connection identity](../../core/local_access.py).
It encodes `WIFI:T:nopass;S:Septic Monitor;;` and `http://192.168.1.1:8080/`.
Render a preview and check both codes; print at actual size (4 × 2.5 inches).
Replace the indexed proof and preview only after review. Do not issue site or
station variants. Keep passwords and subscriber information off the label.
See [deployment](../deployment.md) for commissioning and protected service access.

For an optional independent raster check, install developer-only `zxing-cpp==3.1.1`
and Pillow, then decode the PNG with `zxingcpp.read_barcodes(Image.open(path))`.
Expect exactly the two payloads above. This does not replace printed-label/iPhone
acceptance and adds no dependency to monitor installations.
