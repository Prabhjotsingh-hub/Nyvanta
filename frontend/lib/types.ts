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
