<template>
	<section
		class="wb"
		:class="`wb--${block.state}`"
	>
		<button
			type="button"
			class="wb-head"
			:aria-expanded="!block.collapsed"
			@click="emit('toggle')"
		>
			<span class="wb-avatar">{{ initials }}</span>
			<span class="wb-title">{{ block.title }}</span>
			<span
				v-if="block.collapsed"
				class="wb-count"
			>{{ countLabel }}</span>
			<Badge
				class="wb-badge"
				:theme="badge.theme"
				:label="badge.label"
			/>
			<svg
				class="wb-chevron"
				:class="{ 'wb-chevron--open': !block.collapsed }"
				viewBox="0 0 24 24"
				width="14"
				height="14"
				fill="none"
				stroke="currentColor"
				stroke-width="2"
				stroke-linecap="round"
				stroke-linejoin="round"
				aria-hidden="true"
			>
				<path d="m6 9 6 6 6-6" />
			</svg>
		</button>
		<div
			v-if="!block.collapsed"
			class="wb-body"
		>
			<div
				v-if="block.brief"
				class="wb-brief"
			>
				<div class="wb-brief-label">{{ __("Brief from ProsAlly:") }}</div>
				<div class="wb-brief-text">{{ block.brief }}</div>
			</div>
			<WorkBlockStep
				v-for="(row, index) in block.rows"
				:key="index"
				:row="row"
			/>
			<div
				v-if="block.note"
				class="wb-note"
				role="status"
			>{{ block.note }}</div>
			<div
				v-if="block.state === 'failed' && block.reason"
				class="wb-reason"
			>{{ block.reason }}</div>
		</div>
	</section>
</template>

<script setup>
import { Badge } from "frappe-ui";
import { computed, onBeforeUnmount, ref, watch } from "vue";
import { agentName, clock, duration, stepCount } from "@/utils/workBlocks";
import WorkBlockStep from "../WorkBlockStep/WorkBlockStep.vue";

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s;

const props = defineProps({ block: { type: Object, required: true } });
const emit = defineEmits(["toggle"]);

const now = ref(Date.now());
let timer = null;

watch(
	() => props.block.state,
	(state) => {
		clearInterval(timer);
		if (state === "working") timer = setInterval(() => { now.value = Date.now(); }, 1000);
	},
	{ immediate: true },
);
onBeforeUnmount(() => clearInterval(timer));

const initials = computed(() => agentName(props.block.agent).slice(0, 1).toUpperCase());
const countLabel = computed(() => __("{0} steps").replace("{0}", stepCount(props.block)));
const badge = computed(() => {
	const { state, elapsedMs, startedAt } = props.block;
	if (state === "done") {
		return { theme: "green", label: __("Done in {0}").replace("{0}", duration(elapsedMs ?? now.value - startedAt)) };
	}
	if (state === "failed") return { theme: "red", label: __("Failed") };
	if (state === "stopped") return { theme: "gray", label: __("Stopped") };
	return { theme: "blue", label: __("Working, {0}").replace("{0}", clock(now.value - startedAt)) };
});
</script>

<style scoped>
.wb { align-self: stretch; min-width: 0; max-width: 100%; box-sizing: border-box; border: 1px solid var(--sg3, #e5e7eb);
	border-radius: 10px; background: var(--sw, #fff); overflow: hidden; }
.wb-head { display: flex; align-items: center; gap: 8px; width: 100%; padding: 8px 10px; border: 0;
	background: transparent; cursor: pointer; text-align: left; min-width: 0; }
.wb-avatar { flex: none; width: 20px; height: 20px; border-radius: 99px; background: var(--sg3, #e5e7eb);
	color: var(--ig6, #1f2937); font-size: 11px; font-weight: 600; display: inline-flex; align-items: center;
	justify-content: center; }
.wb-title { flex: 1 1 auto; min-width: 0; font-size: 12.5px; font-weight: 600; color: var(--ig6, #1f2937);
	overflow-wrap: anywhere; }
.wb-badge { flex: none; white-space: nowrap; }
.wb-count { flex: none; font-size: 11px; color: var(--ig5, #6b7280); }
.wb-chevron { flex: none; color: var(--ig5, #6b7280); transform: rotate(-90deg); transition: transform 0.15s; }
.wb-chevron--open { transform: none; }
.wb-body { padding: 0 10px 10px; min-width: 0; }
.wb-brief { margin: 0 0 6px; padding: 8px 10px; border-radius: 8px; background: #f3f3f3; min-width: 0; }
.wb-brief-label { font-size: 11px; font-weight: 600; color: var(--ig5, #6b7280); }
.wb-brief-text { font-size: 12px; white-space: pre-wrap; overflow-wrap: anywhere; color: var(--ig6, #1f2937); }
.wb-note { margin-top: 4px; padding: 5px 8px; border-radius: 6px; background: var(--blue-bg, #dbeafe);
	color: var(--blue-ink, #1d4ed8); font-size: 12px; overflow-wrap: anywhere; }
.wb-reason { margin-top: 4px; padding: 5px 8px; border-radius: 6px; background: var(--red-bg, #fee2e2);
	color: var(--red-ink, #b91c1c); font-size: 12px; overflow-wrap: anywhere; }
:global([data-theme="dark"]) .wb-brief { background: #2b2b2b; }
</style>
