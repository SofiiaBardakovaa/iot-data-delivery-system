// Mirrors the Pydantic response models in app/schemas/*.py.
export type Role = 'admin' | 'operator' | 'viewer' | 'device'
export type UserStatus = 'active' | 'blocked' | 'deactivated'
export type DeviceStatus = 'active' | 'inactive' | 'offline' | 'maintenance' | 'deactivated'
export type DeliveryStatus = 'pending' | 'received' | 'acknowledged' | 'failed'
export type Priority = 'low' | 'normal' | 'high' | 'critical'
export type Source = 'esp32_direct' | 'android_sync'
export type AttemptResult = 'accepted' | 'duplicate' | 'acknowledged' | 'failed' | 'rejected'
export type EventType =
  | 'connected' | 'disconnected' | 'retry_started'
  | 'synchronization_started' | 'synchronization_completed' | 'synchronization_failed'
export type SyncStatus = 'in_progress' | 'completed' | 'failed' | 'partial'

export interface Page<T> { items: T[]; total: number; limit: number; offset: number }

export interface User {
  id: string; username: string; email: string; full_name: string | null
  role: Role; status: UserStatus; device_id: string | null
  created_at: string; last_login_at: string | null
}
export interface Device {
  id: string; device_uid: string; name: string; description: string | null; device_type: string
  status: DeviceStatus; is_deleted: boolean; created_at: string; last_seen_at: string | null
}
export interface Telemetry {
  id: string; message_uid: string; device_id: string; sync_session_id: string | null
  temperature: number; light_level: number; priority: Priority
  delivery_status: DeliveryStatus; source: Source
  collected_at: string; received_at: string; acknowledged_at: string | null
}
export interface Attempt {
  id: string; message_id: string; attempt_number: number; attempted_at: string
  result: AttemptResult; error_description: string | null; retry_delay_seconds: number | null
}
export interface AttemptRow extends Attempt {
  message_uid: string; device_id: string; device_uid: string
  delivery_status: DeliveryStatus; priority: Priority; source: Source
}
export interface ConnectionEvent {
  id: string; device_id: string; device_uid?: string; event_type: EventType
  occurred_at: string; description: string | null; metadata: Record<string, unknown> | null
}
export interface SyncSession {
  id: string; device_id: string; device_uid?: string; client_identifier: string | null
  started_at: string; completed_at: string | null; status: SyncStatus
  messages_received: number; messages_synchronized: number; messages_duplicated: number
  error_description: string | null
}
export interface Overview {
  total_devices: number; active_devices: number; offline_devices: number; total_messages: number
  messages_by_status: Record<DeliveryStatus, number>; total_delivery_attempts: number
  total_connection_events: number; total_sync_sessions: number; latest_message_received_at: string | null
}
export interface Queues {
  total_unacknowledged: number
  by_priority: { priority: Priority; pending: number; received: number; acknowledged: number; failed: number; total: number }[]
  by_device: { device_id: string; device_uid: string; unacknowledged_count: number; highest_pending_priority: Priority | null }[]
}
export type ChannelState = 'online' | 'silent' | 'offline' | 'never_connected'
export interface Connectivity {
  offline_warning_threshold_minutes: number
  devices: {
    device_id: string; device_uid: string; device_name: string; device_status: DeviceStatus
    state: ChannelState; last_seen_at: string | null; seconds_since_last_seen: number | null
    last_event_type: EventType | null; last_event_at: string | null
  }[]
}
export interface SeriesPoint {
  bucket_start: string; collected: number; received: number
  accepted_attempts: number; duplicate_attempts: number; acknowledged_attempts: number; failed_attempts: number
  average_temperature: number | null; min_temperature: number | null; max_temperature: number | null
  average_light_level: number | null; max_light_level: number | null
  average_delay_seconds: number | null; max_delay_seconds: number | null
}
export interface TimeSeries {
  period_from: string; period_to: string; bucket_seconds: number
  summary: {
    messages: number; acknowledged: number
    average_temperature: number | null; min_temperature: number | null; max_temperature: number | null
    average_light_level: number | null; min_light_level: number | null; max_light_level: number | null
    average_delay_seconds: number | null; max_delay_seconds: number | null
  }
  points: SeriesPoint[]
}
export interface DeliverySummary {
  total_messages: number; received_count: number; acknowledged_count: number; failed_count: number
  pending_count: number; total_attempts: number; average_delivery_delay_seconds: number | null
}
export interface DeviceDetail {
  device: Device; delivery_summary: DeliverySummary
  recent_events: ConnectionEvent[]; recent_sync_sessions: SyncSession[]
}
export interface Setting {
  id: string; key: string; value: string; value_type: 'int' | 'float' | 'bool' | 'string'
  description: string | null; updated_at: string
}
export interface AuditLog {
  id: string; actor_username: string; actor_role: string; action: string; entity_type: string
  entity_id: string | null; previous_value: unknown; new_value: unknown
  result: 'success' | 'failure' | 'denied'; details: string | null; created_at: string
}
export interface LlmAnalysis {
  id: string; device_id: string; period_start: string; period_end: string
  status: 'pending' | 'processing' | 'completed' | 'failed'; model_name: string | null
  input_summary: Record<string, number>; error_message: string | null; created_at: string
  result: {
    summary: string
    possible_causes: { cause: string; explanation: string; supporting_evidence: string[]; confidence: 'low' | 'medium' | 'high' }[]
    recommendations: string[]; limitations: string[]
  } | null
}
export interface Readiness {
  ready: boolean; database: string; schema_revision: string | null; expected_revision: string | null
  version: string; environment: string
}
