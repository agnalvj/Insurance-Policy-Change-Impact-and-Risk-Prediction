import type {
  AmendmentDetailRead,
  AmendmentPayload,
  AmendmentSummaryRead,
  AmendmentVersionRead,
  AnalyticsDashboardResponse,
  AuditLogRead,
  DocumentOcrRead,
  DocumentRead,
  MessageResponse,
  ModelRegistryRead,
  OutcomeRead,
  OutcomeUpdateRequest,
  PolicyCreate,
  PolicyRead,
  PolicyRiskSummary,
  PreliminaryAssessResponse,
  RetrainReadinessResponse,
  ThresholdConfigRead,
  TokenResponse,
  UnderwriterReviewRead,
  UserRead,
  VersionCompareResponse,
} from '../types/api';

const BASE_URL = (
  import.meta.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000/api/v1'
).replace(/\/$/, '');

const ACCESS_KEY = 'motor_risk_access_token';
const REFRESH_KEY = 'motor_risk_refresh_token';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export const tokenStorage = {
  getAccess: () => localStorage.getItem(ACCESS_KEY),
  getRefresh: () => localStorage.getItem(REFRESH_KEY),
  set: (access: string, refresh: string) => {
    localStorage.setItem(ACCESS_KEY, access);
    localStorage.setItem(REFRESH_KEY, refresh);
  },
  clear: () => {
    localStorage.removeItem(ACCESS_KEY);
    localStorage.removeItem(REFRESH_KEY);
  },
};

let refreshPromise: Promise<boolean> | null = null;

async function tryRefreshToken(): Promise<boolean> {
  const refresh = tokenStorage.getRefresh();
  if (!refresh) return false;
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const res = await fetch(`${BASE_URL}/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refresh }),
        });
        if (!res.ok) {
          tokenStorage.clear();
          return false;
        }
        const data = (await res.json()) as TokenResponse;
        tokenStorage.set(data.access_token, data.refresh_token);
        return true;
      } catch {
        return false;
      } finally {
        refreshPromise = null;
      }
    })();
  }
  return refreshPromise;
}

async function request<T>(
  path: string,
  options: RequestInit = {},
  retryOn401 = true
): Promise<T> {
  const headers = new Headers(options.headers);
  const access = tokenStorage.getAccess();
  if (access) {
    headers.set('Authorization', `Bearer ${access}`);
  }
  if (!(options.body instanceof FormData) && options.body && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }

  const res = await fetch(`${BASE_URL}${path}`, { ...options, headers });

  if (res.status === 401 && retryOn401 && !path.startsWith('/auth/login')) {
    const ok = await tryRefreshToken();
    if (ok) {
      return request<T>(path, options, false);
    }
  }

  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const errBody = await res.json();
      if (typeof errBody.detail === 'string') {
        detail = errBody.detail;
      } else if (Array.isArray(errBody.detail) && errBody.detail[0]?.msg) {
        detail = errBody.detail.map((d: { msg: string }) => d.msg).join('; ');
      }
    } catch {
      // ignore json parse error
    }
    throw new ApiError(detail, res.status);
  }

  return (await res.json()) as T;
}

export const authApi = {
  login: (email: string, password: string) =>
    request<TokenResponse>(
      '/auth/login',
      { method: 'POST', body: JSON.stringify({ email, password }) },
      false
    ),
  logout: () => request<MessageResponse>('/auth/logout', { method: 'POST' }),
  me: () => request<UserRead>('/auth/me'),
  requestReset: (email: string) =>
    request<MessageResponse>(
      '/auth/password-reset/request',
      { method: 'POST', body: JSON.stringify({ email }) },
      false
    ),
  confirmReset: (token: string, new_password: string) =>
    request<MessageResponse>(
      '/auth/password-reset/confirm',
      { method: 'POST', body: JSON.stringify({ token, new_password }) },
      false
    ),
};

export const policiesApi = {
  list: (vehicleCategory?: string) =>
    request<PolicyRead[]>(
      `/policies${vehicleCategory ? `?vehicle_category=${encodeURIComponent(vehicleCategory)}` : ''}`
    ),
  get: (id: number) => request<PolicyRead>(`/policies/${id}`),
  create: (body: PolicyCreate) =>
    request<PolicyRead>('/policies', { method: 'POST', body: JSON.stringify(body) }),
  riskSummary: (id: number) => request<PolicyRiskSummary>(`/policies/${id}/risk-summary`),
};

export const amendmentsApi = {
  list: (params?: {
    policy_id?: number;
    workflow_status?: string;
    risk_tier?: string;
    amendment_category?: string;
  }) => {
    const qs = new URLSearchParams();
    if (params?.policy_id) qs.set('policy_id', String(params.policy_id));
    if (params?.workflow_status) qs.set('workflow_status', params.workflow_status);
    if (params?.risk_tier) qs.set('risk_tier', params.risk_tier);
    if (params?.amendment_category) qs.set('amendment_category', params.amendment_category);
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<AmendmentSummaryRead[]>(`/amendments${suffix}`);
  },
  get: (id: number) => request<AmendmentDetailRead>(`/amendments/${id}`),
  preliminaryAssess: (policy_id: number, payload: AmendmentPayload) =>
    request<PreliminaryAssessResponse>('/amendments/preliminary-assess', {
      method: 'POST',
      body: JSON.stringify({ policy_id, payload }),
    }),
  create: (policy_id: number, payload: AmendmentPayload, change_summary?: string) =>
    request<AmendmentDetailRead>('/amendments', {
      method: 'POST',
      body: JSON.stringify({ policy_id, payload, change_summary }),
    }),
  resubmit: (amendmentId: number, payload: AmendmentPayload, change_summary: string) =>
    request<AmendmentVersionRead>(`/amendments/${amendmentId}/versions`, {
      method: 'POST',
      body: JSON.stringify({ payload, change_summary }),
    }),
  compare: (amendmentId: number, vFrom: number, vTo: number) =>
    request<VersionCompareResponse>(`/amendments/${amendmentId}/versions/${vFrom}/compare/${vTo}`),
};

export const documentsApi = {
  list: (amendmentId: number, versionNumber: number) =>
    request<DocumentRead[]>(`/amendments/${amendmentId}/versions/${versionNumber}/documents`),
  upload: (amendmentId: number, versionNumber: number, file: File, documentType = 'SUPPORTING_PDF') => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('document_type', documentType);
    return request<DocumentRead>(`/amendments/${amendmentId}/versions/${versionNumber}/documents`, {
      method: 'POST',
      body: fd,
    });
  },
  downloadBlob: async (docId: number): Promise<Blob> => {
    const access = tokenStorage.getAccess();
    const res = await fetch(`${BASE_URL}/documents/${docId}/download`, {
      headers: access ? { Authorization: `Bearer ${access}` } : {},
    });
    if (!res.ok) {
      throw new ApiError(`Failed to download PDF (${res.status})`, res.status);
    }
    return res.blob();
  },
  getOcr: (docId: number) => request<DocumentOcrRead>(`/documents/${docId}/ocr`),
  ocrHistory: (docId: number) => request<DocumentOcrRead[]>(`/documents/${docId}/ocr/history`),
  runOcr: (docId: number) => request<DocumentOcrRead>(`/documents/${docId}/ocr/run`, { method: 'POST' }),
  verifyOcr: (
    docId: number,
    verification_status: 'VERIFIED' | 'FLAGGED_MISMATCH',
    verification_notes: string
  ) =>
    request<DocumentOcrRead>(`/documents/${docId}/ocr/verify`, {
      method: 'POST',
      body: JSON.stringify({ verification_status, verification_notes }),
    }),
};

export const reviewsApi = {
  queue: () => request<AmendmentSummaryRead[]>('/underwriter/queue'),
  list: (amendmentId: number) => request<UnderwriterReviewRead[]>(`/amendments/${amendmentId}/reviews`),
  submit: (amendmentId: number, decision: 'APPROVED' | 'REJECTED' | 'INFO_REQUESTED', comments: string) =>
    request<UnderwriterReviewRead>(`/amendments/${amendmentId}/reviews`, {
      method: 'POST',
      body: JSON.stringify({ decision, comments }),
    }),
};

export const outcomesApi = {
  get: (amendmentId: number) => request<OutcomeRead>(`/amendments/${amendmentId}/outcomes`),
  update: (outcomeId: number, body: OutcomeUpdateRequest) =>
    request<OutcomeRead>(`/outcomes/${outcomeId}`, {
      method: 'PATCH',
      body: JSON.stringify(body),
    }),
};

export const governanceApi = {
  dashboard: () => request<AnalyticsDashboardResponse>('/analytics/dashboard'),
  thresholds: () => request<ThresholdConfigRead[]>('/thresholds'),
  updateThresholds: (low_max: number, medium_max: number, reason: string) =>
    request<ThresholdConfigRead>('/thresholds', {
      method: 'POST',
      body: JSON.stringify({ low_max, medium_max, reason }),
    }),
  auditLogs: (entityType?: string, limit = 150) => {
    const qs = new URLSearchParams({ limit: String(limit) });
    if (entityType) qs.set('entity_type', entityType);
    return request<AuditLogRead[]>(`/audit-logs?${qs.toString()}`);
  },
  models: () => request<ModelRegistryRead[]>('/models'),
  retrainCheck: (reason: string) =>
    request<RetrainReadinessResponse>('/models/retrain', {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  approveDeploy: (version: string, reason: string) =>
    request<ModelRegistryRead>(`/models/${encodeURIComponent(version)}/approve-deploy`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
  rollback: (version: string, reason: string) =>
    request<ModelRegistryRead>(`/models/${encodeURIComponent(version)}/rollback`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    }),
};
