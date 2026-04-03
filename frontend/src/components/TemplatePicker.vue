<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { listTemplates } from '@/lib/api'

const props = defineProps<{ modelValue: string | null }>()
const emit = defineEmits<{ (e: 'update:modelValue', v: string | null): void }>()

const loading = ref(false)
const templates = ref<string[]>([])

onMounted(async () => {
  loading.value = true
  try {
    templates.value = await listTemplates()
  } finally {
    loading.value = false
  }
})

function selectTemplate(v: string) {
  emit('update:modelValue', v)
}
</script>

<template>
  <div class="card p-4">
    <div class="mb-2">
      <h2 class="text-lg font-semibold">Choose a template</h2>
      <p class="helptext">Templates are read from the backend's <code>templates/</code> folder.</p>
    </div>

    <div v-if="loading" class="text-gray-500">Loading templates…</div>
    <div v-else class="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      <button
        v-for="t in templates"
        :key="t"
        class="btn btn-secondary justify-between"
        :class="{ 'ring-2 ring-sky-500': props.modelValue === t }"
        @click="selectTemplate(t)"
      >
        <span class="truncate">{{ t }}</span>
        <span v-if="props.modelValue === t" class="text-sky-600 text-sm">selected</span>
      </button>
    </div>
  </div>
</template>