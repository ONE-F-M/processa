# Copyright (c) 2026, one-fm and contributors
"""A lock that lets one import, deploy or disable run on a map at a time."""

import hashlib
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils.synchronization import LockTimeoutError, filelock


@contextmanager
def map_lock(process_id: str):
	"""Hold the lock of one map, keyed on its process id because an import can rename the map; refuse at once if it is held."""
	try:
		with filelock(_map_lock_name(process_id), timeout=0):
			yield
	except LockTimeoutError:
		frappe.throw(_("Another import, deploy or disable is running on this map. Try again when it finishes."))


def _map_lock_name(process_id: str) -> str:
	"""A digest of the process id, because the lock name becomes a filename."""
	return f"bpmn-map-{hashlib.sha1(process_id.encode()).hexdigest()[:16]}"
