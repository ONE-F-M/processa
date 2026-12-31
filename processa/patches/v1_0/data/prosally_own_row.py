# ruff: noqa: F821 - these are added to a library that imports frappe at the top level.


def _own_row(moved: set, new: dict, old: dict) -> tuple | None:
	"""(old with its lane grown downwards, {step: box}) giving two or more added steps a row of their own."""
	lanes = {new["lane_of"].get(node) for node in moved}
	if len(moved) < 2 or moved & set(old["shapes"]) or len(lanes) != 1:
		return None
	band = old["shapes"].get(lanes.pop())
	cut = band[1] + band[3] if band else max(box[1] + box[3] for box in old["shapes"].values())
	drop = max(new["shapes"][node][3] for node in moved) + _step_gap()
	spots, waiting, x = {}, set(moved), None
	while waiting:
		known = set(old["shapes"]) | set(spots)
		joined = sorted((b, a) for a, b in new["flows"].values() if a in known and b in waiting)
		# A step where paths meet waits for the added steps that lead into it.
		ready = [(b, a) for b, a in joined if all(x in known for x, y in new["flows"].values() if y == b)]
		joined = ready or joined
		if not joined:
			return None
		# The branch is followed from its last step before another one is started.
		node, anchor = next(((b, a) for b, a in joined if a in spots), joined[0])
		if x is None:
			x = old["shapes"][anchor][0] + old["shapes"][anchor][2] + _step_gap()
		width, height = new["shapes"][node][2:]
		spots[node] = (x, cut + (drop - height) / 2, width, height)
		x += width + _step_gap()
		waiting.discard(node)
	return _open_band(old, cut, drop), spots


def _open_band(old: dict, cut: float, drop: float) -> dict:
	"""old with everything from cut downwards moved down by drop, and whatever spans cut made taller."""
	import re

	def lower(match):
		y = float(match[1])
		return f'y="{y + drop if y >= cut else y:g}"'

	shapes, bodies = {}, {}
	for key, body in old["bodies"].items():
		bodies[key] = re.sub(r'\by="(-?[\d.]+)"', lower, body)
	for key, (x, y, width, height) in old["shapes"].items():
		spans = y < cut <= y + height and key in old["lanes"] | old["pools"]
		shapes[key] = (x, y + drop if y >= cut else y, width, height + drop if spans else height)
		if spans:
			taller = _bounds_text(shapes[key]).removesuffix(" />")
			bodies[key] = _bounds_pattern().sub(taller, bodies[key], count=1)
	return {**old, "shapes": shapes, "bodies": bodies}
