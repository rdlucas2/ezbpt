function base64url(bytes: ArrayBuffer) {
  return btoa(String.fromCharCode(...new Uint8Array(bytes)))
    .replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
}
async function sha256(input: string) {
  const data = new TextEncoder().encode(input)
  const digest = await crypto.subtle.digest('SHA-256', data)
  return base64url(digest)
}
function randomString(len = 64) {
  const arr = new Uint8Array(len)
  crypto.getRandomValues(arr)
  return Array.from(arr, b => ('0' + b.toString(16)).slice(-2)).join('')
}

export type AuthState = {
  isAuthenticated: boolean
  code?: string
  accessToken?: string
  profile?: any
}

const STORAGE_KEY = 'gh_auth'
function load() { try { return JSON.parse(localStorage.getItem(STORAGE_KEY) || '{}') } catch { return {} } }
function save(s: AuthState) { localStorage.setItem(STORAGE_KEY, JSON.stringify(s)) }

export function getAuth(): AuthState { return load() }

export async function startGithubLogin() {
  const clientId = import.meta.env.VITE_GH_CLIENT_ID
  const redirectUri = import.meta.env.VITE_GH_REDIRECT_URI || window.location.origin
  const scope = import.meta.env.VITE_GH_SCOPE || 'repo user:email'
  if (!clientId) throw new Error('Missing VITE_GH_CLIENT_ID')

  const state = randomString(24)
  const verifier = randomString(64)
  const challenge = await sha256(verifier)
  sessionStorage.setItem('gh_oauth_state', state)
  sessionStorage.setItem('gh_oauth_verifier', verifier)

  const params = new URLSearchParams({
    client_id: clientId,
    redirect_uri: redirectUri,
    scope,
    state,
    response_type: 'code',
    code_challenge: challenge,
    code_challenge_method: 'S256'
  })
  window.location.href = `https://github.com/login/oauth/authorize?${params.toString()}`
}

export async function handleGithubRedirect(): Promise<AuthState | null> {
  const url = new URL(window.location.href)
  const code = url.searchParams.get('code')
  const state = url.searchParams.get('state')
  if (!code || !state) return null

  // Clean URL
  url.searchParams.delete('code'); url.searchParams.delete('state')
  window.history.replaceState({}, '', url.toString())

  const expected = sessionStorage.getItem('gh_oauth_state')
  const verifier = sessionStorage.getItem('gh_oauth_verifier')
  sessionStorage.removeItem('gh_oauth_state')
  sessionStorage.removeItem('gh_oauth_verifier')
  if (!expected || state !== expected) throw new Error('OAuth state mismatch')

  // Exchange via backend (recommended)
  const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
  const redirectUri = import.meta.env.VITE_GH_REDIRECT_URI || window.location.origin
  const resp = await fetch(`${API_BASE}/auth/github/exchange`, {
    method: 'POST',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ code, code_verifier: verifier || undefined, redirect_uri: redirectUri })
  })
  if (!resp.ok) {
    const text = await resp.text()
    throw new Error(`GitHub exchange failed: ${text}`)
  }
  const data = await resp.json() as { access_token: string; user: any }
  const auth: AuthState = { isAuthenticated: true, code, accessToken: data.access_token, profile: data.user }
  save(auth)
  return auth
}

export function signOutGithub() { save({ isAuthenticated: false }) }

export function attachAuthHeaders(headers: Record<string, string>) {
  const auth = getAuth()
  const token = auth?.accessToken
  if (token) {
    // Axios normalizes header names; HTTP headers are case-insensitive.
    headers['X-GitHub-Token'] = token
  }
}
