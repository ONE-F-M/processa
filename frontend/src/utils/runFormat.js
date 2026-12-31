import { dayjs } from "../dayjs.js"
import { fmtCompact, fmtInt } from "./formatters.js"

export { fmtInt as fmtNum, fmtCurrency as fmtCost } from "./formatters.js"

export const NOT_RECORDED = "Not recorded"
export const STATUS_THEMES = { Success: "green", Error: "red", Running: "blue", Suspended: "orange" }
export const GOALS = { Achieved: "Achieved", "Not Achieved": "Not achieved" }

export const fmtK = (value) => fmtCompact(value).replace("K", "k")
export const plural = (count, word) => `${fmtInt(count)} ${word}${count === 1 ? "" : "s"}`
export const agentLabel = (run) => run.agent_configuration || run.bpmn_label || run.bpmn_id || ""
export const fmtStarted = (value) => (value ? dayjs(value).format("D MMM, HH:mm") : "")

export function fmtMs(ms) {
	ms = ms || 0
	if (ms >= 3600000) return (ms / 3600000).toFixed(1) + "h"
	if (ms >= 60000) return (ms / 60000).toFixed(1) + "m"
	if (ms >= 1000) return (ms / 1000).toFixed(ms >= 10000 ? 0 : 1) + "s"
	return fmtInt(ms) + "ms"
}

export function prettyJson(v) {
	if (v == null || v === "") return ""
	if (typeof v === "object") return JSON.stringify(v, null, 2)
	try {
		return JSON.stringify(JSON.parse(v), null, 2)
	} catch {
		return String(v)
	}
}
