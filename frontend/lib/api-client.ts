import type {
  ApiErrorEnvelope,
  AuthTokenResponse,
  LivenessResponse,
  MessageResponse,
  PaginatedAuditEventsResponse,
  PaginatedUsersResponse,
  ReadinessResponse,
  RoleName,
  SystemInfoResponse,
  UserResponse,
} from "./types";

const DEFAULT_API_BASE_URL = "http://localhost:8000";
const CSRF_COOKIE_NAME = "nyvanta_csrf_token";

export function getApiBaseUrl(): string {
  const configured = process.env.NEXT_PUBLIC_API_BASE_URL;
  return (configured && configured.trim().length > 0 ? configured : DEFAULT_API_BASE_URL).replace(
    /\/+$/,
    ""
  );
}

export class ApiClientError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: Record<string, unknown>;

  constructor(
    message: string,
    status: number,
    code = "API_ERROR",
    details: Record<string, unknown> = {}
  ) {
    super(message);
    this.name = "ApiClientError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

function readCsrfCookie(): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const cookies = document.cookie.split(";");
  for (const raw of cookies) {
    const [key, ...rest] = raw.trim().split("=");
    if (key === CSRF_COOKIE_NAME) {
      const encoded = rest.join("=");
      try {
        return decodeURIComponent(encoded);
      } catch {
        return null;
      }
    }
  }
  return null;
}

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  accessToken?: string | null;
  includeCsrf?: boolean;
  allowStatuses?: number[];
}

async function requestJson<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const {
    method = "GET",
    body,
    accessToken = null,
    includeCsrf = false,
    allowStatuses = [],
  } = options;

  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (body !== undefined) {
    headers["Content-Type"] = "application/json";
  }
  if (accessToken) {
    headers.Authorization = `Bearer ${accessToken}`;
  }
  if (includeCsrf) {
    const csrf = readCsrfCookie();
    if (csrf) {
      headers["X-CSRF-Token"] = csrf;
    }
  }

  const response = await fetch(`${getApiBaseUrl()}${path}`, {
    method,
    headers,
    credentials: "include",
    cache: "no-store",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });

  if (response.status === 204 && response.ok) {
    return undefined as T;
  }

  if (!response.ok && !allowStatuses.includes(response.status)) {
    let errorMessage = `Request to ${path} failed with HTTP ${response.status}`;
    let errorCode = "API_ERROR";
    let errorDetails: Record<string, unknown> = {};
    try {
      const payload = (await response.json()) as ApiErrorEnvelope;
      if (payload.message) {
        errorMessage = payload.message;
      }
      if (payload.code) {
        errorCode = payload.code;
      }
      if (payload.details) {
        errorDetails = payload.details;
      }
    } catch {
      // Keep generic fallback message if body is not JSON
    }
    throw new ApiClientError(errorMessage, response.status, errorCode, errorDetails);
  }

  return (await response.json()) as T;
}

export const apiClient = {
  getLiveness: () => requestJson<LivenessResponse>("/health/live"),
  getReadiness: () => requestJson<ReadinessResponse>("/health/ready", { allowStatuses: [503] }),
  getSystemInfo: () => requestJson<SystemInfoResponse>("/api/v1/system/info"),

  register: (payload: { email: string; password: string; full_name: string }) =>
    requestJson<AuthTokenResponse>("/api/v1/auth/register", {
      method: "POST",
      body: payload,
    }),

  login: (payload: { email: string; password: string }) =>
    requestJson<AuthTokenResponse>("/api/v1/auth/login", {
      method: "POST",
      body: payload,
    }),

  refresh: () =>
    requestJson<AuthTokenResponse>("/api/v1/auth/refresh", {
      method: "POST",
      includeCsrf: true,
    }),

  logout: (accessToken: string | null) =>
    requestJson<void>("/api/v1/auth/logout", {
      method: "POST",
      accessToken,
      includeCsrf: true,
    }),

  changePassword: (
    accessToken: string,
    payload: { current_password: string; new_password: string }
  ) =>
    requestJson<MessageResponse>("/api/v1/auth/change-password", {
      method: "POST",
      accessToken,
      body: payload,
    }),

  getMe: (accessToken: string) =>
    requestJson<UserResponse>("/api/v1/users/me", {
      accessToken,
    }),

  adminListUsers: (accessToken: string, limit = 50, offset = 0) =>
    requestJson<PaginatedUsersResponse>(`/api/v1/admin/users?limit=${limit}&offset=${offset}`, {
      accessToken,
    }),

  adminUpdateRoles: (accessToken: string, userId: string, roles: RoleName[]) =>
    requestJson<UserResponse>(`/api/v1/admin/users/${userId}/roles`, {
      method: "PATCH",
      accessToken,
      body: { roles },
    }),

  adminListAuditEvents: (accessToken: string, limit = 50, offset = 0) =>
    requestJson<PaginatedAuditEventsResponse>(
      `/api/v1/admin/audit-events?limit=${limit}&offset=${offset}`,
      { accessToken }
    ),
};
