// Exact TypeScript mirrors of SafeSite AI backend enums & Pydantic schemas.

export type UserRole = 'ADMIN' | 'SUPERVISOR';
export type CameraType = 'RTSP' | 'HTTP' | 'WEBCAM' | 'VIDEO_FILE';
export type CameraStatus = 'UNKNOWN' | 'ONLINE' | 'OFFLINE' | 'MAINTENANCE' | 'INACTIVE';
export type ZoneType = 'RESTRICTED' | 'DANGER' | 'SAFE' | 'MACHINERY';
export type RuleType =
  | 'HELMET_COMPLIANCE'
  | 'REFLECTIVE_JACKET_COMPLIANCE'
  | 'RESTRICTED_AREA_ENTRY'
  | 'DANGER_ZONE_ENTRY'
  | 'MISSING_PPE'
  | 'CUSTOM';
export type RuleSeverity = 'LOW' | 'MEDIUM' | 'HIGH' | 'CRITICAL';
export type VideoStatus = 'UPLOADED' | 'PROCESSING' | 'COMPLETED' | 'FAILED';
export type IncidentStatus = 'OPEN' | 'ACKNOWLEDGED' | 'RESOLVED' | 'DISMISSED';
export type IncidentEventType =
  | 'MISSING_HELMET'
  | 'MISSING_REFLECTIVE_JACKET'
  | 'RESTRICTED_ZONE_ENTRY'
  | 'DANGER_ZONE_ENTRY'
  | 'MACHINERY_ZONE_ENTRY';
export type DocumentStatus =
  | 'UPLOADED'
  | 'PROCESSING'
  | 'INDEXED'
  | 'EXTRACTED_ONLY'
  | 'OCR_REQUIRED'
  | 'FAILED';
export type DocumentAccessScope = 'ALL_AUTHENTICATED' | 'ADMIN_ONLY';
export type ReportPeriod = 'DAILY' | 'WEEKLY';

export interface MessageResponse {
  message: string;
}

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
  pages: number;
}

export interface HealthResponse {
  status: 'healthy';
  service: string;
  version: string;
  environment: string;
  timestamp: string;
  database_status: 'connected' | 'disconnected' | 'unconfigured';
  storage: Record<string, boolean>;
}

export interface DatabaseHealthResponse {
  status: 'connected' | 'disconnected' | 'unconfigured';
  database: string;
  timestamp: string;
  latency_ms: number | null;
  error: string | null;
}

export interface UserResponse {
  id: string;
  email: string;
  full_name: string;
  role: UserRole;
  is_active: boolean;
  department: string | null;
  phone: string | null;
  created_at: string;
  updated_at: string;
  last_login_at: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  expires_at: string;
  user: UserResponse;
}

export interface RegisterRequest {
  email: string;
  full_name: string;
  password: string;
  department?: string | null;
  phone?: string | null;
}

export interface SupervisorCreateRequest {
  email: string;
  full_name: string;
  password: string;
  department?: string | null;
  phone?: string | null;
}

export interface CameraResponse {
  id: string;
  camera_id: string;
  camera_name: string;
  location: string;
  description: string | null;
  camera_type: CameraType;
  stream_url: string | null;
  has_stream_credentials: boolean;
  status: CameraStatus;
  assigned_supervisor_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface CameraCreateRequest {
  camera_id: string;
  camera_name: string;
  location: string;
  description?: string | null;
  camera_type?: CameraType;
  stream_url?: string | null;
  status?: CameraStatus;
  assigned_supervisor_ids?: string[];
}

export interface CameraUpdateRequest {
  camera_name?: string;
  location?: string;
  description?: string | null;
  camera_type?: CameraType;
  stream_url?: string | null;
}

export interface ZonePoint {
  x: number;
  y: number;
}

export interface ZoneResponse {
  id: string;
  zone_id: string;
  zone_name: string;
  camera_id: string;
  zone_type: ZoneType;
  description: string | null;
  coordinates: ZonePoint[];
  enabled: boolean;
  created_at: string;
  updated_at: string;
}

export interface ZoneCreateRequest {
  zone_id: string;
  zone_name: string;
  camera_id: string;
  zone_type: ZoneType;
  description?: string | null;
  coordinates: ZonePoint[];
  enabled?: boolean;
}

export interface ZoneUpdateRequest {
  zone_name?: string;
  camera_id?: string;
  zone_type?: ZoneType;
  description?: string | null;
  coordinates?: ZonePoint[];
  enabled?: boolean;
}

export interface SafetyRuleResponse {
  id: string;
  rule_id: string;
  rule_name: string;
  rule_type: RuleType;
  description: string | null;
  severity: RuleSeverity;
  enabled: boolean;
  camera_ids: string[];
  zone_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface SafetyRuleCreateRequest {
  rule_id: string;
  rule_name: string;
  rule_type: RuleType;
  description?: string | null;
  severity?: RuleSeverity;
  enabled?: boolean;
  camera_ids?: string[];
  zone_ids?: string[];
}

export interface SafetyRuleUpdateRequest {
  rule_name?: string;
  rule_type?: RuleType;
  description?: string | null;
  severity?: RuleSeverity;
  enabled?: boolean;
  camera_ids?: string[];
  zone_ids?: string[];
}

export interface VideoMetadataSchema {
  width: number;
  height: number;
  fps: number;
  frame_count: number;
  duration_seconds: number | null;
}

export interface ModelCapabilitiesSchema {
  class_names?: string[];
  supports_person?: boolean;
  supports_helmet?: boolean;
  supports_no_helmet?: boolean;
  supports_vest?: boolean;
  supports_no_vest?: boolean;
  can_validate_helmet?: boolean;
  can_validate_vest?: boolean;
}

export interface ProcessingSummarySchema {
  model_name: string;
  tracker: string;
  frame_interval: number;
  sampled_frames: number;
  detections_recorded: number;
  incidents_created: number;
  evidence_saved: number;
  capabilities: ModelCapabilitiesSchema;
  warnings: string[];
}

export interface VideoResponse {
  id: string;
  video_id: string;
  camera_id: string;
  original_filename: string;
  content_type: string;
  file_extension: string;
  size_bytes: number;
  sha256: string;
  description: string | null;
  status: VideoStatus;
  uploaded_by: string;
  metadata: VideoMetadataSchema | null;
  processing_summary: ProcessingSummarySchema | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  processed_at: string | null;
}

export interface VideoProcessRequest {
  frame_interval?: number;
  confidence_threshold?: number;
  enable_tracking?: boolean;
  max_frames?: number;
}

export interface VideoProcessResponse {
  video: VideoResponse;
  processing_summary: ProcessingSummarySchema;
}

export interface ModelStatusResponse {
  status: string;
  configured: boolean;
  model_file: string | null;
  weights_exist: boolean;
  ultralytics_installed: boolean;
  tracker: string;
  confidence_threshold: number;
  iou_threshold: number;
  message: string;
  worker_running?: boolean;
  model_loaded?: boolean;
  inference_available?: boolean;
  model_architecture?: string | null;
  device?: string | null;
  class_names?: string[] | null;
  supports_person?: boolean | null;
  supports_helmet?: boolean | null;
  supports_no_helmet?: boolean | null;
  supports_vest?: boolean | null;
  supports_no_vest?: boolean | null;
  can_validate_helmet?: boolean | null;
  can_validate_vest?: boolean | null;
  last_error?: string | null;
}

export interface WorkersStatusResponse {
  vision: {
    status: string;
    worker_running: boolean;
    pid: number | null;
    model_loaded: boolean;
    model_architecture: string | null;
    device: string | null;
    class_names: string[] | null;
    capabilities: ModelCapabilitiesSchema | null;
    last_error: string | null;
  };
  embedding: {
    status: string;
    worker_running: boolean;
    pid: number | null;
    model_name: string;
    model_loaded: boolean;
    embedding_dim: number | null;
    device: string | null;
    last_error: string | null;
  };
  api_process_isolation: {
    faiss_in_api_process: boolean;
    forbidden_torch_modules_loaded: string[];
    isolated: boolean;
  };
}

export interface EvidenceResponse {
  id: string;
  evidence_id: string;
  incident_id: string;
  video_id: string;
  camera_id: string;
  media_type: 'image/jpeg' | 'image/png';
  size_bytes: number;
  sha256: string;
  width: number;
  height: number;
  frame_index: number;
  timestamp_seconds: number;
  captured_at: string;
  created_at: string;
}

export interface IncidentResponse {
  id: string;
  incident_id: string;
  event_type: IncidentEventType;
  status: IncidentStatus;
  severity: RuleSeverity;
  camera_id: string;
  video_id: string;
  zone_id: string | null;
  rule_id: string;
  rule_name: string;
  track_id: number | null;
  confidence: number;
  frame_index: number;
  timestamp_seconds: number;
  timestamp: string;
  bbox: Record<string, number>;
  details: string;
  evidence_id: string | null;
  processing_metadata: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface GroqStatusResponse {
  status: string;
  configured: boolean;
  api_key_set: boolean;
  model: string | null;
  sdk_installed: boolean;
  timeout_seconds: number;
  max_retries: number;
  message: string;
}

export interface SourceReference {
  document_id: string;
  document_title: string;
  chunk_id: string;
  chunk_index: number;
  page_number: number | null;
  score: number;
  snippet: string;
}

export interface ChatMessageInput {
  role: 'user' | 'assistant';
  content: string;
}

export interface ChatRequest {
  question: string;
  history?: ChatMessageInput[];
  top_k?: number;
  min_score?: number;
}

export interface ChatResponse {
  answer: string;
  model: string;
  grounded_in_documents: boolean;
  retrieval_status: string;
  retrieval_warning: string | null;
  sources: SourceReference[];
  latency_ms: number;
  usage: Record<string, number> | null;
}

export interface IncidentExplanationResponse {
  id: string;
  incident_id: string;
  camera_id: string;
  event_type: string;
  severity: string;
  incident_summary: Record<string, unknown>;
  rule_details: Record<string, unknown> | null;
  explanation: string;
  sources: SourceReference[];
  grounded_in_documents: boolean;
  retrieval_status: string;
  retrieval_warning: string | null;
  model: string;
  cached: boolean;
  generated_at: string;
  generated_by: string;
}

export interface DocumentResponse {
  id: string;
  document_id: string;
  title: string;
  description: string | null;
  original_filename: string;
  content_type: string;
  file_extension: string;
  size_bytes: number;
  sha256: string;
  access_scope: DocumentAccessScope;
  status: DocumentStatus;
  page_count: number | null;
  char_count: number;
  chunk_count: number;
  indexed_chunk_count: number;
  truncated: boolean;
  warnings: string[];
  error_message: string | null;
  uploaded_by: string;
  created_at: string;
  updated_at: string;
  indexed_at: string | null;
}

export interface KnowledgeBaseStatusResponse {
  faiss: {
    faiss_installed: boolean;
    index_exists: boolean;
    meta_exists: boolean;
    consistent: boolean;
    vector_count: number;
    dimension: number | null;
    vector_backend?: string;
    error: string | null;
  };
  embeddings: {
    embedding_model: string;
    embedding_backend?: string;
    sentence_transformers_installed: boolean;
    fastembed_installed?: boolean;
    ready: boolean;
    message: string;
  };
  documents_total: number;
  documents_indexed: number;
  documents_extracted_only: number;
  documents_ocr_required: number;
  chunks_in_db: number;
  chunks_indexed_in_db: number;
  consistent_with_db: boolean;
}

export interface KnowledgeBaseRebuildResponse {
  documents_processed: number;
  chunks_reindexed: number;
  vector_count: number;
  embedding_model: string;
  status: string;
}

export interface ReportGenerateRequest {
  target_date?: string | null;
  camera_id?: string | null;
  include_ai_narrative?: boolean;
}

export interface ReportStatisticsSchema {
  total_incidents: number;
  by_event_type: Record<string, number>;
  by_severity: Record<string, number>;
  by_camera: Record<string, number>;
  by_status: Record<string, number>;
  repeated_patterns: Array<{ camera_id: string; event_type: string; count: number }>;
  data_notes: string[];
}

export interface ReportResponse {
  id: string;
  report_id: string;
  period: ReportPeriod;
  period_start: string;
  period_end: string;
  camera_scope: string | null;
  statistics: ReportStatisticsSchema;
  narrative: string | null;
  narrative_status: string;
  narrative_warning: string | null;
  model: string | null;
  generated_by: string;
  created_at: string;
}
