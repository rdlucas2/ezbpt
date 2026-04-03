<script setup lang="ts">
import { ref, computed, onMounted } from 'vue'
import TemplatePicker from '@/components/TemplatePicker.vue'
import QuestionsForm from '@/components/QuestionsForm.vue'
import { getAuth, handleGithubRedirect, signOutGithub, startGithubLogin } from '@/auth/github'

const selected = ref<string | null>(null)
const backendUrl = computed(() => (import.meta.env.VITE_API_URL ?? 'http://localhost:8000'))
const auth = ref(getAuth())

onMounted(async () => {
  const result = await handleGithubRedirect()
  if (result) auth.value = result
})

function login() { startGithubLogin() }
function logout() { signOutGithub(); auth.value = getAuth() }
</script>

<template>
  <div class="mx-auto max-w-5xl p-6 space-y-6">
    <header class="flex items-center justify-between">
      <div class="flex items-center gap-3">
        <h1 class="text-2xl font-bold">Boilerplate Generator</h1>
        <span v-if="auth.isAuthenticated" class="text-xs rounded-full bg-green-100 text-green-800 px-2 py-0.5">
          <template v-if="auth.profile">
            <img :src="auth.profile.avatar_url" alt="" class="inline-block h-4 w-4 rounded-full mr-1" />
            {{ auth.profile.login }}
          </template>
          <template v-else>GitHub connected</template>
        </span>
      </div>
      <div class="flex items-center gap-2">
        <a class="text-sm text-sky-700 hover:underline" href="https://copier.readthedocs.io/" target="_blank" rel="noreferrer">Powered by Copier</a>
        <div class="w-px h-5 bg-gray-300 mx-2" />
        <button v-if="!auth.isAuthenticated" class="btn btn-secondary" @click="login">Sign in with GitHub</button>
        <button v-else class="btn btn-secondary" @click="logout">Sign out</button>
      </div>
    </header>

    <TemplatePicker v-model="selected" />
    <QuestionsForm :templateName="selected" />

    <footer class="text-center text-xs text-gray-500 pt-8">
      <p>Backend: <code>{{ backendUrl }}</code></p>
    </footer>
  </div>
</template>
