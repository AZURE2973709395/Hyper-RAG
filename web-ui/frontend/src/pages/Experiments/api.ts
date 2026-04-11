import { SERVER_URL } from '@/utils'

export type ExperimentTemplate = {
  template_id: string
  name: string
  description: string
  stage_count: number
  stage_names: string[]
}

export type ExperimentDataset = {
  dataset_id: string
  name: string
  mode: string
  source_type: string
  description: string
  status: string
  tags: string[]
  file_count: number
  raw_size_bytes: number
  files?: Array<{
    file_id: string
    filename: string
    path: string
    size_bytes: number
    file_type: string
    uploaded_at: string
  }>
  created_at: string
  updated_at: string
  paths?: Record<string, string>
  runs?: Array<{
    run_id: string
    name: string
    status: string
    current_stage: string
    created_at: string
  }>
}

export type ExperimentModelConfig = {
  model_name: string
  base_url: string
  max_tokens: number
  temperature: number
}

export type ExperimentEmbeddingConfig = {
  model_name: string
  base_url: string
  embedding_dim: number
}

export type ExperimentStageQueryConfig = {
  top_k?: number
  max_token_for_text_unit?: number
  max_token_for_entity_context?: number
  max_token_for_relation_context?: number
  only_need_context?: boolean
  response_type?: string
}

export type ExperimentStageConfig = {
  params?: Record<string, unknown>
  model?: ExperimentModelConfig
  embedding?: ExperimentEmbeddingConfig
  query?: ExperimentStageQueryConfig
  prompt_template?: string
  prompt_bundle?: Record<string, string>
  source_binding?: Record<string, unknown>
}

export type ExperimentRuntimeSettings = {
  llm?: ExperimentModelConfig
  embedding?: ExperimentEmbeddingConfig
}

export type RuntimeResolvedSnapshot = {
  llm?: ExperimentModelConfig
  embedding?: ExperimentEmbeddingConfig
  prompt_template?: string
  prompt_bundle?: Record<string, string>
  source_assets?: Record<string, unknown>
}

export type ConfigCenterDefaults = {
  default_llm_profile_id?: string | null
  default_embedding_profile_id?: string | null
  default_prompt_bindings?: Record<string, string>
}

export type LLMProfile = {
  llm_profile_id: string
  name: string
  description: string
  provider: string
  model_name: string
  base_url: string
  api_key?: string
  api_key_mode?: string
  has_api_key?: boolean
  max_tokens: number
  temperature: number
  tags?: string[]
  is_builtin?: boolean
  readonly?: boolean
  version?: string
}

export type EmbeddingProfile = {
  embedding_profile_id: string
  name: string
  description: string
  provider: string
  model_name: string
  base_url: string
  api_key?: string
  api_key_mode?: string
  has_api_key?: boolean
  embedding_dim: number
  tags?: string[]
  is_builtin?: boolean
  readonly?: boolean
  version?: string
}

export type PromptProfileVariable = {
  name: string
  type?: string
  required?: boolean
  description?: string
  default?: unknown
}

export type PromptProfile = {
  prompt_profile_id: string
  name: string
  description: string
  profile_type: 'single_template' | 'bundle'
  target_family: string
  target_keys: string[]
  template?: string
  template_map?: Record<string, string>
  variables?: PromptProfileVariable[]
  tags?: string[]
  is_builtin?: boolean
  readonly?: boolean
  version?: string
}

export type DatabaseKnowledgeProfile = {
  success: boolean
  database: string
  status: 'ready' | 'detected_from_vector_store' | 'unknown' | 'error'
  exists?: boolean
  working_dir?: string
  profile?: {
    database?: string
    updated_at?: string
    llm?: ExperimentModelConfig
    embedding?: ExperimentEmbeddingConfig
    source_assets?: Record<string, unknown>
    prompt_template?: string | null
    prompt_bundle_keys?: string[]
    resolved_snapshot?: RuntimeResolvedSnapshot
    chunking?: {
      chunk_size?: number | null
      chunk_overlap?: number | null
    }
    last_file?: {
      file_id?: string
      filename?: string
      database_name?: string
      file_size?: number
      upload_time?: string
    } | null
  } | null
  detected_embedding?: ExperimentEmbeddingConfig | null
  message?: string
}

export type ExperimentStage = {
  stage_id: string
  stage_name: string
  mapped_step: string
  batchable: boolean
  mode: string
  status: string
  progress: number
  batch_total: number
  batch_done: number
  allow_resume: boolean
  allow_rerun: boolean
  artifact_ids: string[]
  metrics: Record<string, unknown>
  started_at: string | null
  ended_at: string | null
  duration_ms: number
  error_message: string | null
  failed_items: unknown[]
  checkpoint_path: string | null
  config?: ExperimentStageConfig
  config_editable?: boolean
  config_edit_scope?: string
  config_lock_reason?: string
}

export type ExperimentRunArtifact = {
  artifact_id: string
  name: string
  path: string
  size_bytes: number
}

export type ExperimentResultStageProfile = {
  stage_id: string
  stage_name?: string
  captured_at?: string
  profile_source?: string
  params?: Record<string, unknown>
  model?: ExperimentModelConfig
  embedding?: ExperimentEmbeddingConfig
  query?: ExperimentStageQueryConfig
  prompt_template?: string
  answer_modes?: string[]
}

export type ExperimentResultSnapshot = {
  snapshot_id: string
  created_at: string
  archived_from_stage: string
  reason?: string
  artifact_count?: number
  artifacts?: Array<{
    stage_id: string
    artifact_id: string
    snapshot_artifact_id: string
    size_bytes?: number
  }>
  stage_profiles?: Record<string, ExperimentResultStageProfile>
  answer_generation_profile?: ExperimentResultStageProfile | null
  scoring_evaluation_profile?: ExperimentResultStageProfile | null
  selection_evaluation_profile?: ExperimentResultStageProfile | null
  scoring_summary?: ExperimentScoringSummary | null
  selection_summary?: ExperimentSelectionSummary | null
  run_summary?: ExperimentRunSummary | null
}

export type ExperimentRun = {
  run_id: string
  dataset_id: string
  dataset_name: string
  dataset_status?: string
  dataset_file_count?: number
  dataset_source_type?: string
  template_id: string
  template_name: string
  name: string
  status: string
  current_stage: string | null
  current_stage_name?: string | null
  created_at: string
  started_at: string | null
  ended_at: string | null
  config_snapshot: Record<string, unknown>
  resolved_runtime_settings?: ExperimentRuntimeSettings
  resolved_stage_configs?: Record<string, ExperimentStageConfig>
  result_stage_profiles?: Record<string, ExperimentResultStageProfile>
  result_snapshots?: ExperimentResultSnapshot[]
  summary: {
    total_stages: number
    completed_stages: number
    failed_stages: number
  }
  paths?: Record<string, string>
  stages?: ExperimentStage[]
  artifacts?: ExperimentRunArtifact[]
  logs?: Array<{
    timestamp: string
    level: string
    stage_id?: string | null
    message: string
    extra?: Record<string, unknown>
  }>
}

export type ExperimentArtifactPreview = {
  artifact_id: string
  name: string
  path: string
  size_bytes: number
  content_type: 'json' | 'jsonl' | 'text'
  content: unknown
}

export type ExperimentScoringSummary = {
  generated_at?: string
  mode_count?: number
  ranked_modes?: Array<{
    mode: string
    average_score: number
  }>
  best_mode?: string | null
  low_score_case_count?: number
  low_score_cases?: Array<{
    rank?: number
    mode: string
    question_index: number
    question: string
    average_score: number
    weakest_criterion?: string | null
    weakest_score?: number
    criterion_scores?: Record<string, number>
    answer_preview?: string
    reference_preview?: string
  }>
  by_mode?: Record<
    string,
    {
      scored_item_count?: number
      criterion_averages?: Record<string, number>
      average_score?: number
      automatic_metrics?: Record<string, number>
      response_stats?: Record<string, number>
    }
  >
  automatic_metrics?: {
    available?: boolean
    best_mode?: string | null
    ranked_modes?: Array<Record<string, number | string>>
    by_mode?: Record<string, Record<string, number>>
  }
  response_stats?: Record<string, Record<string, number>>
}

export type ExperimentSelectionWinnerCell = {
  wins?: number
  losses?: number
  ties?: number
  comparison_count?: number
  win_rate?: number
  dominance?: number
}

export type ExperimentSelectionSummary = {
  generated_at?: string
  mode_count?: number
  comparison_pair_count?: number
  best_mode?: string | null
  note?: string
  winner_matrix?: Record<string, Record<string, ExperimentSelectionWinnerCell>>
  pairs?: Array<{
    mode_a: string
    mode_b: string
    comparison_count?: number
    winner_counts?: Record<string, number>
    mode_a_win_rate?: number
    mode_b_win_rate?: number
    tie_rate?: number
    dominance?: number
  }>
  mode_stats?: Record<
    string,
    {
      mode?: string
      wins?: number
      losses?: number
      ties?: number
      comparison_count?: number
      win_rate?: number
      non_tie_win_rate?: number
      tie_rate?: number
      net_win_rate?: number
      elo_score?: number
    }
  >
  ranked_modes?: Array<{
    mode: string
    wins?: number
    losses?: number
    ties?: number
    comparison_count?: number
    win_rate?: number
    non_tie_win_rate?: number
    tie_rate?: number
    net_win_rate?: number
    elo_score?: number
  }>
  criterion_summary?: Record<
    string,
    {
      criterion?: string
      winner_counts?: Record<string, number>
    }
  >
}

export type ExperimentRunSummary = {
  generated_at?: string
  run_id?: string
  run_name?: string
  dataset_id?: string
  dataset_name?: string
  template_id?: string
  template_name?: string
  question_count?: number
  answer_mode_count?: number
  best_mode_by_scoring?: string | null
  stage_overview?: Array<{
    stage_id: string
    stage_name: string
    status: string
    duration_ms?: number
    batch_done?: number
    batch_total?: number
  }>
  totals?: {
    duration_ms?: number
    stage_count?: number
    completed_stage_count?: number
    failed_stage_count?: number
  }
  result_stage_profiles?: Record<string, ExperimentResultStageProfile>
  scoring_summary?: ExperimentScoringSummary
  selection_summary?: ExperimentSelectionSummary
}

export type ExperimentResponseRecord = {
  query?: string
  question_index: number
  mode: string
  result: unknown
}

export type ExperimentOverview = {
  dataset_count: number
  run_count: number
  success_run_count: number
  failed_run_count: number
  waiting_run_count: number
  evaluated_run_count?: number
  dominant_best_mode?: string | null
  best_mode_distribution?: Record<string, number>
  recent_runs: Array<{
    run_id: string
    name: string
    dataset_name: string
    status: string
    current_stage_name: string
    created_at: string
  }>
  recent_failures: Array<{
    run_id: string
    name: string
    current_stage_name: string
    status: string
  }>
  recent_results?: Array<{
    run_id: string
    name: string
    dataset_name: string
    best_mode_by_scoring?: string | null
    question_count?: number
    answer_mode_count?: number
    total_duration_ms?: number
    generated_at?: string
  }>
}

async function fetchJson<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${SERVER_URL}${path}`, {
    headers: {
      'Content-Type': 'application/json'
    },
    ...options
  })

  if (!response.ok) {
    const text = await response.text()
    throw new Error(text || `Request failed: ${response.status}`)
  }

  const data = await response.json()
  if (data && data.success === false) {
    throw new Error(data.message || 'Request failed')
  }
  return data as T
}

export const experimentApi = {
  getOverview: () => fetchJson<ExperimentOverview>('/experiments/overview'),
  getTemplates: () => fetchJson<ExperimentTemplate[]>('/experiments/templates'),
  getDatasets: () => fetchJson<ExperimentDataset[]>('/experiments/datasets'),
  getDataset: (datasetId: string) =>
    fetchJson<ExperimentDataset>(`/experiments/datasets/${datasetId}`),
  createDataset: (payload: {
    name: string
    mode: string
    source_type: string
    description: string
    tags: string[]
  }) =>
    fetchJson<{ success: boolean; data: ExperimentDataset }>('/experiments/datasets', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  uploadDatasetFiles: async (datasetId: string, files: File[]) => {
    const formData = new FormData()
    files.forEach(file => formData.append('files', file))
    const response = await fetch(`${SERVER_URL}/experiments/datasets/${datasetId}/upload`, {
      method: 'POST',
      body: formData
    })
    if (!response.ok) {
      throw new Error(await response.text())
    }
    const data = await response.json()
    if (data && data.success === false) {
      throw new Error(data.message || 'Upload failed')
    }
    return data
  },
  getRuns: () => fetchJson<ExperimentRun[]>('/experiments/runs'),
  getRun: (runId: string) => fetchJson<ExperimentRun>(`/experiments/runs/${runId}`),
  getRunArtifactPreview: (runId: string, artifactId: string) =>
    fetchJson<ExperimentArtifactPreview>(
      `/experiments/runs/${runId}/artifacts/${encodeURIComponent(artifactId)}`
    ),
  createRun: (payload: {
    dataset_id: string
    template_id: string
    name: string
    base_profile_selection?: {
      llm_profile_id?: string
      embedding_profile_id?: string
      prompt_bindings?: Record<string, string>
    }
    config_snapshot: Record<string, unknown>
  }) =>
    fetchJson<{ success: boolean; data: ExperimentRun }>('/experiments/runs', {
      method: 'POST',
      body: JSON.stringify(payload)
    }),
  startRun: (runId: string) =>
    fetchJson<{ success: boolean; data: ExperimentRun }>(`/experiments/runs/${runId}/start`, {
      method: 'POST'
    }),
  pauseRun: (runId: string) =>
    fetchJson<{ success: boolean; data: ExperimentRun }>(`/experiments/runs/${runId}/pause`, {
      method: 'POST'
    }),
  continueRunBatch: (runId: string) =>
    fetchJson<{ success: boolean; data: ExperimentRun }>(`/experiments/runs/${runId}/continue-batch`, {
      method: 'POST'
    }),
  continueRunAll: (runId: string) =>
    fetchJson<{ success: boolean; data: ExperimentRun }>(`/experiments/runs/${runId}/continue-all`, {
      method: 'POST'
    }),
  rerunFromStage: (runId: string, stageId: string, mode: 'auto' | 'single_batch' | 'continue_all' = 'continue_all') =>
    fetchJson<{ success: boolean; data: ExperimentRun }>(`/experiments/runs/${runId}/rerun-from-stage`, {
      method: 'POST',
      body: JSON.stringify({
        stage_id: stageId,
        mode
      })
    }),
  updateRunStageConfig: (
    runId: string,
    stageId: string,
    config: Record<string, unknown>
  ) =>
    fetchJson<{ success: boolean; data: ExperimentRun }>(
      `/experiments/runs/${runId}/stages/${stageId}/config`,
      {
        method: 'PATCH',
        body: JSON.stringify({ config })
      }
    ),
  getLLMProfiles: () => fetchJson<LLMProfile[]>('/config-center/llm-profiles'),
  createLLMProfile: (profileId: string | undefined, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: LLMProfile }>('/config-center/llm-profiles', {
      method: 'POST',
      body: JSON.stringify({ profile_id: profileId, payload })
    }),
  updateLLMProfile: (profileId: string, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: LLMProfile }>(`/config-center/llm-profiles/${profileId}`, {
      method: 'PUT',
      body: JSON.stringify({ payload })
    }),
  deleteLLMProfile: (profileId: string) =>
    fetchJson<{ success: boolean }>(`/config-center/llm-profiles/${profileId}`, {
      method: 'DELETE'
    }),
  getEmbeddingProfiles: () => fetchJson<EmbeddingProfile[]>('/config-center/embedding-profiles'),
  createEmbeddingProfile: (profileId: string | undefined, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: EmbeddingProfile }>('/config-center/embedding-profiles', {
      method: 'POST',
      body: JSON.stringify({ profile_id: profileId, payload })
    }),
  updateEmbeddingProfile: (profileId: string, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: EmbeddingProfile }>(
      `/config-center/embedding-profiles/${profileId}`,
      {
        method: 'PUT',
        body: JSON.stringify({ payload })
      }
    ),
  deleteEmbeddingProfile: (profileId: string) =>
    fetchJson<{ success: boolean }>(`/config-center/embedding-profiles/${profileId}`, {
      method: 'DELETE'
    }),
  getPromptProfiles: () => fetchJson<PromptProfile[]>('/config-center/prompt-profiles'),
  createPromptProfile: (profileId: string | undefined, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: PromptProfile }>('/config-center/prompt-profiles', {
      method: 'POST',
      body: JSON.stringify({ profile_id: profileId, payload })
    }),
  updatePromptProfile: (profileId: string, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: PromptProfile }>(`/config-center/prompt-profiles/${profileId}`, {
      method: 'PUT',
      body: JSON.stringify({ payload })
    }),
  deletePromptProfile: (profileId: string) =>
    fetchJson<{ success: boolean }>(`/config-center/prompt-profiles/${profileId}`, {
      method: 'DELETE'
    }),
  testPromptProfile: (profileId: string, payload: { variables?: Record<string, unknown>; prompt_key?: string }) =>
    fetchJson<{ success: boolean; data: Record<string, unknown> }>(
      `/config-center/prompt-profiles/${profileId}/test`,
      {
        method: 'POST',
        body: JSON.stringify(payload)
      }
    ),
  getConfigDefaults: () => fetchJson<ConfigCenterDefaults>('/config-center/defaults'),
  updateConfigDefaults: (payload: ConfigCenterDefaults) =>
    fetchJson<{ success: boolean; data: ConfigCenterDefaults }>('/config-center/defaults', {
      method: 'PUT',
      body: JSON.stringify(payload)
    }),
  resolveConfigSelection: (scope: string, payload: Record<string, unknown>) =>
    fetchJson<{ success: boolean; data: Record<string, unknown> }>('/config-center/resolve', {
      method: 'POST',
      body: JSON.stringify({ scope, payload })
    }),
  getDatabaseKnowledgeProfile: (databaseName: string) =>
    fetchJson<DatabaseKnowledgeProfile>(
      `/hyperrag/databases/${encodeURIComponent(databaseName)}/knowledge-profile`
    )
}
