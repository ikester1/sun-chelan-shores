"""Build-selected storage boundary; algorithms do not choose operating-system mechanisms.

Bind the existing target-selected primitives once. Native builds select Advantech
and retain the Linux implementation without simulator imports or per-write dispatch.
"""

from core.target_selection import storage_for

_storage = storage_for({})
lock_file = _storage.lock_file
replace_durable = _storage.replace_durable
require_ram_filesystem = _storage.require_ram_filesystem
write_text_report = _storage.write_text_report
write_fixed_snapshot = _storage.write_fixed_snapshot
