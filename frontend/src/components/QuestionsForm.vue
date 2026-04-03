<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import type { TemplateQuestion } from '@/types'
import { getTemplateQuestions, generateProject, downloadBlob } from '@/lib/api'
import { getAuth } from '@/auth/github'
import PublishPanel from '@/components/PublishPanel.vue'

const props = defineProps<{ templateName: string | null }>()

const loading = ref(false)
const questions = ref<TemplateQuestion[]>([])
const values = reactive<Record<string, unknown>>({})
const projectDir = ref('')
const submitting = ref(false)
const error = ref<string | null>(null)

// Guard against template meta-keys accidentally showing as inputs
const RESERVED_KEYS = new Set(['type', 'help', 'default', 'choices'])
const visibleQuestions = computed(() => questions.value.filter(q => !RESERVED_KEYS.has(q.key)))

async function load() {
  error.value = null
  if (!props.templateName) {
    questions.value = []
    return
  }
  loading.value = true
  try {
    questions.value = await getTemplateQuestions(props.templateName)
    // initialize values with defaults
    for (const k of Object.keys(values)) delete values[k]
    for (const q of questions.value) {
      if (RESERVED_KEYS.has(q.key)) continue
      if (q.type === 'bool') { values[q.key] = (q.default as boolean) ?? false }
      else if (q.type === 'int') { values[q.key] = Number(q.default ?? 0) }
      else { values[q.key] = q.default ?? '' }
    }
    // sensible project dir default templateName with unique timestamp suffix
    projectDir.value = props.templateName + '-' + Date.now()
  } catch (e: any) {
    error.value = e?.message || String(e)
  } finally {
    loading.value = false
  }
}

onMounted(load)
watch(() => props.templateName, load)

const ready = computed(() => !!props.templateName && questions.value.length > 0)

function labelFor(key: string) {
  return key.replace(/_/g, ' ').replace(/\b\w/g, (m) => m.toUpperCase())
}

const lastZip = ref<Blob | null>(null)

async function onSubmit() {
  if (!props.templateName) return
  submitting.value = true
  error.value = null
  try {
    const payload = {
      template: props.templateName,
      project_dir_name: projectDir.value || props.templateName,
      answers: { ...values },
      defaults: true,
      trust_template: true
    }
    const { filename, blob } = await generateProject(payload)
    lastZip.value = blob 
    downloadBlob(filename, blob)
  } catch (e: any) {
    error.value = e?.response?.data?.detail || e?.message || 'Generation failed'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <div class="card p-4">
    <div class="mb-4">
      <h2 class="text-lg font-semibold">Configure template</h2>
      <p class="helptext">Answer the template's questions. Defaults are prefilled.</p>
    </div>

    <div v-if="!props.templateName" class="text-gray-500">Pick a template to continue.</div>

    <div v-else>
      <div v-if="loading" class="text-gray-500">Loading questions…</div>
      <div v-else>
        <div class="mb-4">
          <label class="label">Project directory name</label>
          <input class="input" v-model="projectDir" placeholder="my-project" />
          <p class="helptext">This becomes the top-level folder name inside the ZIP.</p>
        </div>

        <div class="grid gap-4">
          <div v-for="q in visibleQuestions" :key="q.key" class="grid gap-1">
            <label class="label" :for="q.key">{{ labelFor(q.key) }}</label>

            <!-- Boolean toggle -->
            <template v-if="q.type === 'bool'">
              <label class="inline-flex items-center gap-2">
                <input type="checkbox" :id="q.key" v-model="(values[q.key] as boolean)" />
                <span class="text-sm">Enable</span>
              </label>
            </template>

            <!-- Choice select -->
            <template v-else-if="q.choices">
              <select class="input" :id="q.key" v-model="values[q.key]">
                <option v-for="(val, label) in q.choices" :key="String(label)" :value="val as any">{{ label }}</option>
              </select>
            </template>

            <!-- Text input (default) -->
            <template v-else>
              <input class="input" :id="q.key" v-model="(values[q.key] as string)" :placeholder="String(q.default ?? '')" />
            </template>

            <p class="helptext">{{ q.help ?? ' ' }}</p>
          </div>
        </div>

        <div v-if="error" class="mt-4 rounded-lg bg-red-50 p-3 text-red-700">{{ error }}</div>

        <div class="mt-6 flex gap-2">
          <button class="btn btn-primary" :disabled="submitting || !ready" @click="onSubmit">
            <span v-if="submitting">Generating…</span>
            <span v-else>Generate ZIP</span>
          </button>
          <button class="btn btn-secondary" :disabled="submitting" @click="load">Reload Questions</button>
        </div>
      </div>
    </div>
  </div>
  <PublishPanel v-if="lastZip" :zipBlob="lastZip" :suggestedName="projectDir || templateName"/>
</template>