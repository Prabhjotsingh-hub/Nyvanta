import type {
  LivenessResponse,
  ReadinessResponse,
  SystemInfoResponse,
} from "./types";

const DEFAULT_API_BASE_URL = "http://localhost:8000";

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
  return (configured && configured.trim().length > 0 ? configured : DEFAULT_API_BASE_URL).replace(
    /\/+$/,
    ""
  );
}

export class ApiClientError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
  }
}

async function fetchJson<T>(path: string, allowStatuses: number[] = []): Promise<T> {
  const url = `${getApiBaseUrl()}${path}`;
  const response = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });

  if (!response.ok && !allowStatuses.includes(response.status)) {
    throw new ApiClientError(`Request to ${path} failed with HTTP ${response.status}`, response.status);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getLiveness: () => fetchJson<LivenessResponse>("/health/live"),
  getReadiness: () => fetchJson<ReadinessResponse>("/health/ready", [503]),
  getSystemInfo: () => fetchJson<SystemInfoResponse>("/api/v1/system/info"),
};
