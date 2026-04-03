import axios from 'axios'
import type { TemplateQuestion, GenerateRequest } from '@/types'
import { attachAuthHeaders, getAuth } from '@/auth/github'

const API_BASE = import.meta.env.VITE_API_URL || 'http://localhost:8000'
const http = axios.create({ baseURL: API_BASE, timeout: 30000 })

http.interceptors.request.use((config) => {
  config.headers = config.headers ?? {}
  attachAuthHeaders(config.headers as Record<string, string>)
  return config
})

export async function listTemplates(): Promise<string[]> {
  const { data } = await http.get<string[]>('/templates')
  return data
}
export async function getTemplateQuestions(name: string): Promise<TemplateQuestion[]> {
  const { data } = await http.get<TemplateQuestion[]>(`/templates/${encodeURIComponent(name)}/questions`)
  return data
}
export async function generateProject(payload: GenerateRequest): Promise<{ filename: string, blob: Blob }> {
  const response = await http.post('/generate', payload, { responseType: 'blob' })
  let filename = `${payload.project_dir_name || payload.template}.zip`
  const cd = response.headers['content-disposition']
  if (cd) {
    const match = /filename\*=UTF-8''([^;]+)|filename\s*=\s*"?([^;"]+)"?/i.exec(cd)
    const raw = decodeURIComponent(match?.[1] || match?.[2] || '')
    if (raw) filename = raw
  }
  return { filename, blob: new Blob([response.data], { type: 'application/zip' }) }
}
export function downloadBlob(filename: string, blob: Blob) {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url; a.download = filename
  document.body.appendChild(a); a.click(); a.remove()
  URL.revokeObjectURL(url)
}

export async function getGithubOrgs(): Promise<Array<{ login: string; avatar_url?: string }>> {
  // const { data } = await http.get('/github/orgs') //original
  const { data } = await http.get('/github/orgs', { headers: { 'X-GitHub-Token': getAuth().accessToken ?? '' } })
  return data
}

export async function publishZip(
  repoName: string,
  zip: Blob,
  opts: { private?: boolean; description?: string; owner?: string; defaultBranch?: string; addActions?: boolean } = {},
) {
  const fd = new FormData()
  fd.set('repo_name', repoName)
  fd.set('private', String(opts.private ?? true))
  if (opts.description) fd.set('description', opts.description)
  if (opts.owner) fd.set('owner', opts.owner)
  fd.set('default_branch', opts.defaultBranch ?? 'main')
  fd.set('add_actions', String(opts.addActions ?? true))
  fd.set('zip_file', zip, `${repoName}.zip`)
  const resp = await http.post('/publish', fd)
  // const resp = await http.post('/publish', fd, { headers: { 'X-GitHub-Token': getAuth().accessToken ?? '' } })
  return resp.data as { html_url: string; clone_url: string; pushed_ref: string }
}
