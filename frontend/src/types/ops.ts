export type OperationsAdmin = {
  id: string;
  username: string;
  name: string;
  role: "OPS_ADMIN" | "TECH_SUPPORT";
};

export type Organization = {
  id: string;
  name: string;
  slug: string;
  is_active: boolean;
};

export type OperationsHRUser = {
  id: string;
  username: string;
  name: string;
  is_active: boolean;
  organization_id: string;
};

export type OrganizationCreate = {
  name: string;
  slug: string;
};

export type OperationsHRUserCreate = {
  username: string;
  password: string;
  name: string;
};

export type OperationsSupportUser = {
  id: string;
  username: string;
  name: string;
  role: "TECH_SUPPORT";
  is_active: boolean;
};

export type OperationsSupportUserCreate = {
  username: string;
  password: string;
  name: string;
};

export type SupportHealth = {
  checked_at: string;
  application: "healthy" | "degraded";
  database: "healthy" | "unavailable";
  storage_backend: string;
  storage_configuration: "configured" | "incomplete" | "unsupported";
  storage_access: "available" | "unavailable" | "not_verified";
  ai_engine: "rules" | "provider";
  ai_provider_configured: boolean;
  ai_model: string | null;
};

export type SupportActivityAttemptStatus = "IN_PROGRESS" | "SUBMITTED" | "TIMED_OUT" | "INTERRUPTED" | "CANCELLED";
export type SupportActivityRecordingStatus = "INCOMPLETE" | "INTERRUPTED";
export type SupportOperationalEventType =
  | "CAMERA_INTERRUPTED"
  | "SCREEN_INTERRUPTED"
  | "RECORDING_RESUMED"
  | "NETWORK_OFFLINE"
  | "NETWORK_ONLINE"
  | "REENTERED"
  | "CONCURRENT_SESSION_BLOCKED";

export type SupportActivityEvent = {
  occurred_at: string;
  type: SupportOperationalEventType;
  attempt_ref: string;
};

export type SupportActivity = {
  window_hours: number;
  checked_at: string;
  attempts_by_status: Record<SupportActivityAttemptStatus, number>;
  recordings_by_status: Record<SupportActivityRecordingStatus, number>;
  operational_event_counts: Record<SupportOperationalEventType, number>;
  recent: SupportActivityEvent[];
};

export type SupportEvent = {
  error_id: string;
  occurred_at: string;
  method: string;
  route: string;
  exception_type: string;
};
