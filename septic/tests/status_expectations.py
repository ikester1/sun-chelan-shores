"""Identify reassurance and its scope in delivered SMS independently of the formatter.

A NORMAL heading alone can also accompany details that preclude reassurance.
Presentation tests independently check complete reports.
"""

REASSURANCE = "Everything looks good"
LOCAL_HEALTHY = f"{REASSURANCE}."
BOTH_HEALTHY = f"{REASSURANCE} at both stations."
LOCAL_STATUS = f"NORMAL\n  {LOCAL_HEALTHY}"
LIFT_WEEKLY = f"NORMAL\n  {REASSURANCE} at Lift Station."
