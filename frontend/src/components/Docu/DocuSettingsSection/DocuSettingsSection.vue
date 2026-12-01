<template>
	<section class="dc-section">
		<button
			v-if="collapsible"
			type="button"
			class="dc-section-head dc-section-toggle"
			:aria-expanded="!collapsed"
			@click="collapsed = !collapsed"
		>
			<span>{{ title }}</span>
			<span class="dc-section-chevron" :class="{ collapsed }" aria-hidden="true"></span>
		</button>
		<div v-else-if="title" class="dc-section-head">{{ title }}</div>
		<div v-show="!collapsed" class="dc-section-body">
			<slot></slot>
		</div>
	</section>
</template>

<script setup>
import { ref } from "vue";

const props = defineProps({
	title: { type: String, default: "" },
	collapsible: { type: Boolean, default: false },
	startCollapsed: { type: Boolean, default: false },
});

const collapsed = ref(props.collapsible && props.startCollapsed);
</script>

<style scoped src="./DocuSettingsSection.css"></style>
