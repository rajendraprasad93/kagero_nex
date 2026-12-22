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
    return request<{ items: Job[]; total: number; page: number; page_size: number; total_pages?: number }>(`/jobs${suffix}`);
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

  // Profile Child CRUD
  profileChildCreate: (section: 'education' | 'experiences' | 'skills' | 'projects' | 'languages' | 'answers', item: Record<string, unknown>) =>
    request<{ profile: CandidateProfile; completion_percent: number }>(`/profile/${section}`, {
      method: 'POST',
      body: JSON.stringify(item),
    }),
  profileChildDelete: (section: 'education' | 'experiences' | 'skills' | 'projects' | 'languages' | 'answers', id: string) =>
    request<{ profile: CandidateProfile; completion_percent: number }>(`/profile/${section}/${encodeURIComponent(id)}`, {
      method: 'DELETE',
    }),

  // Intelligence, Glossary & Career Assistant
  intelligenceSummary: () => request<any>('/intelligence/summary'),
  glossary: () => request<{ items: Array<{ term: string; reading: string; meaning: string; context: string }> }>('/glossary'),
  careerAssistant: (question: string, job_id?: string) =>
    request<{ status: string; answer: string; tools_used?: string[]; tool_results?: Array<{ tool_name: string; summary: string; data: any }> }>('/ai/career-assistant', {
      method: 'POST',
      body: JSON.stringify({ question, job_id }),
    }),
  agentCentre: () => request<any>('/agents/centre'),
  runDiscoveryWorkflow: (source_id?: string) =>
    request<any>('/agents/workflows/discovery', {
      method: 'POST',
      body: JSON.stringify({ source_id: source_id || null }),
    }),

  // Sources & Discovery
  listSources: () => request<{ sources: JobSource[]; logs: any[] }>('/sources'),
  addSource: (payload: {
    company_name: string;
    careers_url: string;
    website?: string;
    ats_type: string;
    monitoring_interval_minutes?: number;
  }) => request<{ id: string; status: string }>('/sources', { method: 'POST', body: JSON.stringify(payload) }),
  updateSource: (id: string, payload: Record<string, unknown>) =>
    request<{ source: JobSource }>(`/discovery/sources/${encodeURIComponent(id)}`, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),
  testSource: (id: string) =>
    request<{ status: string; message: string }>(`/discovery/sources/${encodeURIComponent(id)}/test`, {
      method: 'POST',
    }),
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

  // Applications & Events & Handoff
  listApplications: () => request<{ items: ApplicationRecord[] }>('/applications'),
  startApplication: (job_id: string, mode?: string) =>
    request<{ application: ApplicationRecord; duplicate_prevented: boolean }>('/applications/start', {
      method: 'POST',
      body: JSON.stringify({ job_id, mode }),
    }),
  applicationEvents: (id: string) =>
    request<{ events: Array<{ id: string; event_type: string; severity: string; message: string; created_at: string }> }>(
      `/applications/${encodeURIComponent(id)}/events`
    ),
  applicationHandoff: (id: string) => request<any>(`/applications/${encodeURIComponent(id)}/handoff`),
  updateApplication: (
    id: string,
    payload: { status?: string; notes?: string; confirmation_reference?: string; interview_date?: string }
  ) =>
    request<{ application: ApplicationRecord }>(`/applications/${encodeURIComponent(id)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  // Automation & Tasks
  getAutomation: () => request<any>('/automation/status'),
  listTasks: () => request<{ tasks: any[]; agent_logs: any[] }>('/automation/tasks'),
  retryTask: (id: string) => request<{ retried: boolean }>(`/automation/tasks/${encodeURIComponent(id)}/retry`, { method: 'POST' }),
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
