<template>
	<div
		v-if="row.kind === 'reasoning'"
		class="wbs-reasoning"
	>
		<svg
			class="wbs-brain"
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
			<path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z" />
			<path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z" />
			<path d="M12 5v13" />
		</svg>
		<div class="wbs-reasoning-body">
			<div class="wbs-reasoning-label">{{ __("Reasoning") }}</div>
			<div class="wbs-reasoning-text">{{ row.text }}</div>
		</div>
	</div>
	<div
		v-else
		class="wbs-tool"
	>
		<span
			class="wbs-icon"
			:class="`wbs-icon--${row.state}`"
			:aria-label="row.state === 'done' ? __('Done') : __('Running')"
		>
			<svg
				v-if="row.state === 'done'"
				viewBox="0 0 24 24"
				width="14"
				height="14"
				fill="none"
				stroke="currentColor"
				stroke-width="3"
				stroke-linecap="round"
				stroke-linejoin="round"
				aria-hidden="true"
			>
				<path d="M20 6 9 17l-5-5" />
			</svg>
		</span>
		<div class="wbs-main">
			<code class="wbs-name">{{ row.name }}</code>
			<span
				v-if="row.summary"
				class="wbs-result"
			>{{ row.summary }}</span>
		</div>
		<span class="wbs-time">{{ elapsed }}</span>
	</div>
</template>

<script setup>
import { computed } from "vue";
import { duration } from "@/utils/workBlocks";

const __ = (window.__ && typeof window.__ === "function") ? window.__ : (s) => s;

const props = defineProps({ row: { type: Object, required: true } });

const elapsed = computed(() => duration(props.row.elapsedMs));
</script>

<style scoped>
.wbs-tool { display: flex; align-items: flex-start; gap: 8px; min-width: 0; padding: 3px 0; font-size: 12px; }
.wbs-icon { flex: none; width: 16px; height: 16px; border-radius: 99px; display: inline-flex;
	align-items: center; justify-content: center; box-sizing: border-box; margin-top: 1px; }
.wbs-icon--done { background: var(--green-bg, #dcfce7); color: var(--green-ink, #15803d); }
.wbs-icon--running { border: 2px solid var(--blue-bg, #dbeafe); border-top-color: var(--blue-ink, #1d4ed8);
	animation: wbs-spin 0.8s linear infinite; }
.wbs-main { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
.wbs-name { font-family: ui-monospace, Menlo, monospace; font-size: 11.5px; color: var(--ig6, #1f2937); }
.wbs-result { margin-left: 6px; color: var(--ig5, #6b7280); }
.wbs-time { flex: none; color: var(--ig5, #6b7280); font-size: 11px; font-variant-numeric: tabular-nums; }
.wbs-reasoning { display: flex; gap: 8px; margin: 4px 0; padding: 8px 10px; border-radius: 8px; min-width: 0;
	background: var(--violet-bg, #f5f3ff); color: var(--violet-ink, #6d28d9); }
.wbs-brain { flex: none; margin-top: 1px; }
.wbs-reasoning-body { min-width: 0; }
.wbs-reasoning-label { font-size: 11px; font-weight: 600; }
.wbs-reasoning-text { font-size: 12px; font-style: italic; white-space: pre-wrap; overflow-wrap: anywhere; }
@media (max-width: 480px) { .wbs-time { display: none; } }
@keyframes wbs-spin { to { transform: rotate(360deg); } }
</style>
