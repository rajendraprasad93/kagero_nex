import type {
  ApplicationRecord,
  CandidateProfile,
  DocumentItem,
  Job,
  JobSource,
  NotificationItem,
  SystemSettings,
} from '../types';

const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined) || '/api';

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    headers: { 'Content-Type': 'application/json', ...(init?.headers || {}) },
    ...init,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.error || data.detail || `Request failed (${res.status})`);
  }
  return data as T;
}

export const api = {
  health: () => request<{ status: string; gemini_configured: boolean; demo_mode: boolean }>('/health'),
  dashboard: () => request<any>('/dashboard'),

  // Profile
  getProfile: () => request<{ profile: CandidateProfile; completion_percent: number }>('/profile'),
  updateProfile: (profile: Partial<CandidateProfile>) =>
    request<{ profile: CandidateProfile; completion_percent: number }>('/profile', {
      method: 'PUT',
      body: JSON.stringify({ profile }),
    }),

  // Jobs
  listJobs: (params: Record<string, string | number | boolean | undefined> = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '' && v !== null) qs.set(k, String(v));
    });
    const suffix = qs.toString() ? `?${qs.toString()}` : '';
    return request<{ items: Job[]; total: number; page: number; page_size: number }>(`/jobs${suffix}`);
  },
  getJob: (id: string) => request<{ job: Job }>(`/jobs/${encodeURIComponent(id)}`),
  recommendedJobs: () => request<{ items: Job[]; total: number }>('/jobs/recommended'),
  saveJob: (id: string, save: boolean) =>
    request<{ job_id: string; is_saved: boolean }>(`/jobs/${encodeURIComponent(id)}/save`, {
      method: save ? 'POST' : 'DELETE',
    }),
  analyzeJob: (id: string) =>
    request<{ job: Job }>(`/jobs/${encodeURIComponent(id)}/analyze`, { method: 'POST' }),
  recalculateMatch: (id: string) =>
    request<{ job: Job }>(`/jobs/${encodeURIComponent(id)}/match`, { method: 'POST' }),

  // Sources & Discovery
  listSources: () => request<{ sources: JobSource[]; logs: any[] }>('/sources'),
  addSource: (payload: {
    company_name: string;
    careers_url: string;
    website?: string;
    ats_type: string;
    monitoring_interval_minutes?: number;
  }) => request<{ id: string; status: string }>('/sources', { method: 'POST', body: JSON.stringify(payload) }),
  runDiscovery: () =>
    request<{ status: string; jobs_new: number; duplicates_skipped: number; demo_mode: boolean }>('/discovery/run', {
      method: 'POST',
    }),

  // Documents
  listDocuments: () => request<{ items: DocumentItem[] }>('/documents'),
  uploadDocument: (payload: {
    file_name: string;
    title: string;
    category: string;
    language: string;
    mime_type: string;
    file_size_bytes: number;
    content_base64?: string;
    plain_text?: string;
  }) => request<any>('/documents', { method: 'POST', body: JSON.stringify(payload) }),
  verifyDocument: (id: string) =>
    request<{ added_skills: number; profile: CandidateProfile }>(`/documents/${encodeURIComponent(id)}/verify`, {
      method: 'POST',
    }),
  deleteDocument: (id: string) => request<{ deleted: boolean }>(`/documents/${encodeURIComponent(id)}`, { method: 'DELETE' }),
  generateResume: (job_id: string, language: 'en' | 'ja') =>
    request<{ id: string; title: string; content: string }>('/documents/generate-resume', {
      method: 'POST',
      body: JSON.stringify({ job_id, language }),
    }),
  generateCoverLetter: (job_id: string, language: 'en' | 'ja') =>
    request<{ id: string; title: string; content: string }>('/documents/generate-cover-letter', {
      method: 'POST',
      body: JSON.stringify({ job_id, language }),
    }),
  generateAnswers: (job_id: string, language: 'en' | 'ja') =>
    request<{ id: string; title: string; content: string }>('/documents/generate-answers', {
      method: 'POST',
      body: JSON.stringify({ job_id, language }),
    }),

  // Applications & One-Click Apply
  listApplications: () => request<{ items: ApplicationRecord[] }>('/applications'),
  startApplication: (job_id: string, mode?: string) =>
    request<{ application: ApplicationRecord; duplicate_prevented: boolean }>('/applications/start', {
      method: 'POST',
      body: JSON.stringify({ job_id, mode }),
    }),
  updateApplication: (
    id: string,
    payload: { status?: string; notes?: string; confirmation_reference?: string; interview_date?: string }
  ) =>
    request<{ application: ApplicationRecord }>(`/applications/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Automation
  getAutomation: () => request<any>('/automation/status'),
  controlAutomation: (command: 'start' | 'pause' | 'resume' | 'stop') =>
    request<any>(`/automation/${command}`, { method: 'POST' }),

  // Notifications
  listNotifications: () => request<{ items: NotificationItem[] }>('/notifications'),
  markNotificationRead: (id: string) =>
    request<{ ok: boolean }>(`/notifications/${encodeURIComponent(id)}/read`, { method: 'PATCH' }),
  markAllNotificationsRead: () => request<{ ok: boolean }>('/notifications/read-all', { method: 'POST' }),

  // Settings
  getSettings: () => request<{ settings: SystemSettings }>('/settings'),
  updateSettings: (settings: Partial<SystemSettings>) =>
    request<{ settings: SystemSettings }>('/settings', { method: 'PUT', body: JSON.stringify({ settings }) }),
  resetDemoData: () => request<{ reset: boolean }>('/demo/reset', { method: 'POST' }),
};
