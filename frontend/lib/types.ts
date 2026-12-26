export interface DependencyCheck {
  status: "ok" | "error";
  detail: string | null;
}

export interface LivenessResponse {
  status: "alive";
  service: string;
  version: string;
}

export interface ReadinessResponse {
  status: "ready" | "not_ready";
  checks: Record<string, DependencyCheck>;
}

export interface SystemInfoResponse {
  name: string;
  version: string;
  environment: string;
  api_prefix: string;
  educational_disclaimer: string;
}

export type RoleName = "student" | "faculty" | "researcher" | "admin";

export interface UserResponse {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  tenant_id: string;
  roles: RoleName[];
  permissions: string[];
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: "bearer";
  expires_in: number;
  user: UserResponse;
}

export interface MessageResponse {
  message: string;
}

export interface PaginatedUsersResponse {
  items: UserResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface AuditEventResponse {
  id: string;
  actor_user_id: string | null;
  tenant_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  ip_address: string | null;
  request_id: string;
  outcome: "success" | "denied" | "error";
  details: Record<string, unknown>;
  created_at: string;
}

export interface PaginatedAuditEventsResponse {
  items: AuditEventResponse[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorEnvelope {
  code?: string;
  message?: string;
  details?: Record<string, unknown>;
  request_id?: string;
  timestamp?: string;
}
