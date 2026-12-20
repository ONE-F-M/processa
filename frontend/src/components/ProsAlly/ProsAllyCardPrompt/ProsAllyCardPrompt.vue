<template>
	<div class="pcp">
		<textarea v-model="text" class="pcp-input" rows="3" :placeholder="placeholder" />
		<div class="pcp-actions">
			<ActionButton
				label="Send"
				kind="solid"
				:disabled="!text.trim() || busy"
				@press="$emit('submit', text.trim())"
			/>
			<ActionButton
				label="Cancel"
				kind="ghost"
				@press="$emit('cancel')"
			/>
		</div>
	</div>
</template>

<script setup>
// A small text box under a card: the correction to send, or the reason for an approval request.
import { ref } from "vue";
import ActionButton from "@/components/Chat/Primitives/ActionButton/ActionButton.vue";

defineProps({
	placeholder: { type: String, default: "" },
	busy: { type: Boolean, default: false },
});
defineEmits(["submit", "cancel"]);

const text = ref("");
</script>

<style scoped>
.pcp { display: flex; flex-direction: column; gap: 6px; margin-top: 8px; }
.pcp-input { width: 100%; resize: vertical; padding: 6px 8px; font-size: 13px; border: 1px solid #e2e2e2;
	border-radius: 8px; background: #fff; color: #383838; }
.pcp-actions { display: flex; flex-wrap: wrap; gap: 6px; }
:global([data-theme="dark"]) .pcp-input { background: #1c1c1c; border-color: #343434; color: #d4d4d4; }
</style>
