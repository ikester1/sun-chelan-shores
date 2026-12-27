# ICR-3241W Internal Storage and Endurance

## Capacity

The [ICR-3200 specifications](https://icr.advantech.com/docs/manuals/6.6.2/icr-3200/parameters.html)
list 838 MB for Router Apps, 512 MB for user data and 512 MB of RAM.
The [Advantech partition table](https://icr.advantech.com/docs/application-guides/extending-router-functionality-constraints.html)
matches those allocations to v3 with eMMC. Verify the installed device and
filesystem before relying on this capacity. The design uses internal storage
for the full Python 3 and pduSMS apps, monitor, guides and installation data.

## Writes and Recovery

[Counter snapshots](../../core/counter_snapshots.py) alternate two fixed-length
records. Validate the sequence and checksum and flush the new generation before
relying on it. Retain the other generation for recovery. See
[Linux storage](../../core/linux_storage.py) for file and flush operations.
The monitor saves counters every 12 hours, even when idle. An orderly
shutdown skips a write if the saved totals are unchanged.
Over 25 years that is about 18,263 scheduled opportunities. Other writes include
orderly shutdown, settings, subscriptions, alert transitions, recovery state,
filesystem housekeeping, firmware and app updates. Keep transient work in RAM.

A saved file is not a physical erase count. Filesystem metadata, the eMMC
controller, internal caching, temperature, retention and write amplification
affect lifetime. Two files can share a failure domain. No device-specific
endurance guarantee or 25-year life has been established. Maintain an off-device
backup. [Emergency reset](https://icr.advantech.com/docs/firmware/6.6.2/release-notes.html)
can erase applications, data and certificates.

## Read-Only Verification on the Router

Record the hardware and firmware versions and inspect the mounts and available
space before and after installation. On the bench, where supported, use

```sh
cat /proc/mounts
df -k /opt /var/data /tmp
ls /sys/block/mmcblk*/device/
```

Identify the backing partition for each directory. If exposed, record the
eMMC manufacturer, device name, life estimates and pre-end-of-life status in
the equipment records. Ask Advantech for the fitted part, rated endurance,
temperature and retention conditions, write-cache flush guarantees and
supported update procedure. Avoid destructive wear tests. Record the actual
[storage and power-cut results](hardware-bring-up.md#storage-power-loss-and-replacement--pending-hardware)
before hardware acceptance.
