<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { getGithubOrgs, publishZip } from '@/lib/api'
import { getAuth } from '@/auth/github'

const props = defineProps<{
  zipBlob: Blob | null
  suggestedName?: string | null
}>()

const authed = computed(() => !!getAuth().accessToken)

const repoName = ref(props.suggestedName || '')
const description = ref('')
const isPrivate = ref(true)
const defaultBranch = ref('main')
const includeActions = ref(true)

const owners = ref<Array<{ value: string; label: string }>>([])
const owner = ref<string>('') // blank => user account

const publishing = ref(false)
const resultUrl = ref<string | null>(null)
const error = ref<string | null>(null)

onMounted(async () => {
  try {
    const orgs = await getGithubOrgs()
    owners.value = [{ value: '', label: '(My account)' }, ...orgs.map(o => ({ value: o.login, label: o.login })) ]
    if (!owner.value) owner.value = owners.value[0]?.value || ''
    if (!repoName.value && props.suggestedName) repoName.value = props.suggestedName
  } catch (e: any) {
    // Non-fatal: user may have no orgs or not authenticated
    console.warn('orgs fetch failed', e?.message || e)
  }
})

async function onPublish() {
  if (!props.zipBlob) {
    error.value = 'No build artifact found. Generate the project first.'
    return
  }
  if (!authed.value) {
    error.value = 'Sign in with GitHub first.'
    return
  }
  error.value = null
  publishing.value = true
  resultUrl.value = null
  try {
    const resp = await publishZip(repoName.value, props.zipBlob, {
      private: isPrivate.value,
      description: description.value || undefined,
      owner: owner.value || undefined,
      defaultBranch: defaultBranch.value,
      addActions: includeActions.value,
    })
    resultUrl.value = resp.html_url
  } catch (e: any) {
    error.value = e?.response?.data || e?.message || 'Publish failed'
  } finally {
    publishing.value = false
  }
}
</script>

<template>
  <div class="card p-4 mt-6">
    <h3 class="text-lg font-semibold mb-2">Publish to GitHub</h3>
    <p class="helptext mb-4">
      Create a new repository and push the generated project. You must be signed in with GitHub.
    </p>

    <div class="grid md:grid-cols-2 gap-4">
      <div class="grid gap-1">
        <label class="label">Repository owner</label>
        <select class="input" v-model="owner">
          <option v-for="o in owners" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
        <p class="helptext">Choose an organization or your personal account.</p>
      </div>

      <div class="grid gap-1">
        <label class="label">Repository name</label>
        <input class="input" v-model="repoName" placeholder="my-awesome-cli" />
        <p class="helptext">Will be created under the selected owner.</p>
      </div>

      <div class="grid gap-1">
        <label class="label">Visibility</label>
        <select class="input" v-model="isPrivate">
          <option :value="true">Private</option>
          <option :value="false">Public</option>
        </select>
        <p class="helptext">Private repositories require the <code>repo</code> scope.</p>
      </div>

      <div class="grid gap-1">
        <label class="label">Default branch</label>
        <input class="input" v-model="defaultBranch" placeholder="main" />
        <p class="helptext">Will push the initial commit to this branch.</p>
      </div>

      <div class="md:col-span-2 grid gap-1">
        <label class="label">Description</label>
        <input class="input" v-model="description" placeholder="Short description (optional)" />
        <p class="helptext">Shown on the GitHub repository page.</p>
      </div>

      <div class="md:col-span-2">
        <label class="inline-flex items-center gap-2">
          <input type="checkbox" v-model="includeActions" />
          <span>Include GitHub Actions CI workflow</span>
        </label>
        <p class="helptext">Adds <code>.github/workflows/ci.yml</code> that installs Poetry, runs tests, and builds.</p>
      </div>
    </div>

    <div class="mt-4 flex items-center gap-2">
      <button class="btn btn-primary" :disabled="publishing" @click="onPublish">
        <span v-if="publishing">Publishing…</span>
        <span v-else>Publish to GitHub</span>
      </button>
      <span v-if="resultUrl" class="text-green-700">
        ✅ Published: <a :href="resultUrl" target="_blank" class="underline">{{ resultUrl }}</a>
      </span>
    </div>

    <div v-if="error" class="mt-3 rounded bg-red-50 text-red-700 p-3">{{ error }}</div>
  </div>
</template>
