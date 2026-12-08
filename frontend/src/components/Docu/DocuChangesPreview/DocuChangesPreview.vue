<template>
	<ul v-if="childChanges.length" class="dc-child-changes">
		<li v-for="line in childChanges" :key="line">{{ line }}</li>
	</ul>
</template>

<script setup>
import { useDocu } from "@/composables/Docu/useDocu";

const { childChanges } = useDocu();
</script>

<style scoped src="./DocuChangesPreview.css"></style>
