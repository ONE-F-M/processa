<template>
	<div
		v-if="hasProgress"
		class="flex flex-wrap items-center gap-x-4 gap-y-1 bg-white border border-gray-200 text-gray-700 text-sm px-4 py-2.5 mx-4 mt-2 rounded-lg"
	>
		<Icon icon="lucide:bot" class="w-4 h-4 text-gray-500" />
		<span class="font-semibold">Delegated to {{ progress.agent || "-" }}</span>
		<Badge v-if="progress.state" :label="progress.state" theme="blue" size="sm" />
		<span class="text-gray-500">Last sandbox call: {{ lastCallLabel }}</span>
		<span v-if="progress.branch" class="text-gray-500">
			Branch: <span class="font-mono text-gray-700">{{ progress.branch }}</span>
		</span>
		<Badge v-if="progress.possibly_stuck" label="Possibly stuck" theme="orange" size="sm" />
	</div>
</template>

<script setup>
import { computed, onMounted } from "vue"
import { Badge } from "frappe-ui"
import { Icon } from "@iconify/vue"
import { dayjs } from "@/dayjs"
import { useOrchestratorProgress } from "@/composables/useOrchestratorProgress"

const props = defineProps({
	instanceName: { type: String, required: true },
})

const { progress, loadProgress } = useOrchestratorProgress()

const hasProgress = computed(() => Object.keys(progress.value).length > 0)
const lastCallLabel = computed(() =>
	progress.value.seconds_since_last_call != null
		? dayjs().subtract(progress.value.seconds_since_last_call, "second").fromNow()
		: "none yet"
)

onMounted(() => loadProgress(props.instanceName))
</script>
