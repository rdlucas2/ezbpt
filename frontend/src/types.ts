export interface TemplateQuestion {
  key: string
  type: string
  help?: string
  default?: unknown
  choices?: Record<string, unknown> | null
}

export interface GenerateRequest {
  template: string
  answers: Record<string, unknown>
  project_dir_name?: string
  defaults?: boolean
  trust_template?: boolean
}