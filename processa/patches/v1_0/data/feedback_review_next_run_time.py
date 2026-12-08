# AI Feedback Review - Next Run Time. The next 05:00 UTC after now (today when now is before 05:00 UTC), as an ISO time ending +00:00.
# The +00:00 is required: without it SpiffWorkflow reads the timer's time as Asia/Kuwait local time.
# ruff: noqa: F821
now_utc = frappe.utils.datetime.datetime.utcnow()
next_run = now_utc.replace(hour=5, minute=0, second=0, microsecond=0)
if now_utc >= next_run:
	next_run = next_run + frappe.utils.datetime.timedelta(days=1)
result["next_run_at"] = next_run.strftime("%Y-%m-%dT%H:%M:%S") + "+00:00"
