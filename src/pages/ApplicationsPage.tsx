import React, { useEffect, useState } from 'react';
import { ExternalLink, Copy, Check } from 'lucide-react';
import { api } from '../services/api';
import type { ApplicationRecord } from '../types';
import {
  EmptyState,
  ErrorNotice,
  LoadingBlock,
  ModalShell,
  formatDate,
  formatShortDate,
  humanize,
  safeExternalHref,
  statusColor,
} from '../components/ui';

const STATUS_OPTIONS = [
  'ready_to_submit',
  'preparing',
  'waiting_for_candidate',
  'manual_action_required',
  'applied',
  'confirmation_verified',
  'submission_unverified',
  'under_review',
  'assessment_test',
  'interview',
  'offer',
  'rejected',
  'withdrawn',
];

const KANBAN_GROUPS: Array<{ title: string; statuses: string[] }> = [
  { title: 'Preparation & Ready', statuses: ['preparing', 'ready_to_submit', 'waiting_for_candidate'] },
  { title: 'Manual Action Required', statuses: ['manual_action_required', 'submission_unverified'] },
  { title: 'Applied & Review', statuses: ['applied', 'confirmation_verified', 'under_review', 'assessment_test'] },
  { title: 'Interview & Offer', statuses: ['interview', 'offer'] },
];

interface ApplicationsPageProps {
  refreshSignal: number;
  selectedAppId?: string | null;
  onClearSelected?: () => void;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
}

export const ApplicationsPage: React.FC<ApplicationsPageProps> = ({
  refreshSignal,
  selectedAppId,
  onClearSelected,
  onNotify,
}) => {
  const [apps, setApps] = useState<ApplicationRecord[]>([]);
  const [analytics, setAnalytics] = useState<any>(null);
  const [statusFilter, setStatusFilter] = useState<string>('all');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [view, setView] = useState<'table' | 'kanban' | 'calendar'>('table');
  const [activeApp, setActiveApp] = useState<ApplicationRecord | null>(null);
  const [events, setEvents] = useState<Array<{ id: string; event_type: string; severity: string; message: string; created_at: string }>>([]);
  const [handoff, setHandoff] = useState<any>(null);
  const [eventsLoading, setEventsLoading] = useState(false);
  const [editStatus, setEditStatus] = useState('');
  const [editRef, setEditRef] = useState('');
  const [editNotes, setEditNotes] = useState('');
  const [editInterview, setEditInterview] = useState('');
  const [copiedIdx, setCopiedIdx] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [res, intel] = await Promise.all([
        api.listApplications(),
        api.intelligenceSummary().catch(() => null),
      ]);
      setApps(res.items || []);
      if (intel?.application_analytics) setAnalytics(intel.application_analytics);
      if (selectedAppId) {
        const hit = (res.items || []).find((a) => a.id === selectedAppId);
        if (hit) openDrawer(hit);
        onClearSelected?.();
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshSignal, selectedAppId]);

  const openDrawer = async (a: ApplicationRecord) => {
    setActiveApp(a);
    setEditStatus(a.status);
    setEditRef(a.confirmation_reference || '');
    setEditNotes(a.notes || '');
    setEditInterview(a.interview_date ? a.interview_date.slice(0, 10) : '');
    setEvents([]);
    setHandoff(null);
    setEventsLoading(true);
    try {
      const [evRes, hoRes] = await Promise.all([
        api.applicationEvents(a.id).catch(() => ({ events: [] })),
        api.applicationHandoff(a.id).catch(() => null),
      ]);
      setEvents(evRes.events || []);
      setHandoff(hoRes);
    } finally {
      setEventsLoading(false);
    }
  };

  const handleSave = async () => {
    if (!activeApp) return;
    setSaving(true);
    try {
      const res = await api.updateApplication(activeApp.id, {
        status: editStatus,
        confirmation_reference: editRef,
        notes: editNotes,
        interview_date: editInterview ? `${editInterview}T10:00:00+09:00` : '',
      });
      setActiveApp(res.application);
      if (editStatus === 'confirmation_verified' && !editRef.trim()) {
        onNotify('info', 'Saved as Submission Unverified because no confirmation reference was provided.');
      } else {
        onNotify('success', `Updated ${activeApp.company_name} application.`);
      }
      const evRes = await api.applicationEvents(activeApp.id).catch(() => ({ events: [] }));
      setEvents(evRes.events || []);
      await load();
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const copyAnswer = async (text: string, idx: number) => {
    await navigator.clipboard.writeText(text).catch(() => undefined);
    setCopiedIdx(idx);
    setTimeout(() => setCopiedIdx(null), 1500);
  };

  if (loading && apps.length === 0) return <LoadingBlock label="Loading application tracker..." />;

  const filteredApps = statusFilter === 'all' ? apps : apps.filter((a) => a.status === statusFilter);

  const datedEvents = filteredApps
    .flatMap((a) => [
      a.interview_date ? { id: `${a.id}-int`, date: a.interview_date, type: 'Interview', app: a } : null,
      a.deadline_date ? { id: `${a.id}-dl`, date: a.deadline_date, type: 'Deadline', app: a } : null,
    ])
    .filter(Boolean)
    .sort((x: any, y: any) => x.date.localeCompare(y.date)) as Array<{ id: string; date: string; type: string; app: ApplicationRecord }>;

  return (
    <div className="space-y-5">
      {error && <ErrorNotice message={error} onRetry={load} />}

      {/* Application Success Analytics Strip */}
      {analytics && (
        <section className="grid grid-cols-2 gap-3 rounded-xl border border-[#E4E2ED] bg-white p-4 sm:grid-cols-5">
          {[
            ['Submitted', analytics.submitted, 'text-[#25243A]'],
            ['Interviews', analytics.interviews, 'text-[#27845B]'],
            ['Offers', analytics.offers, 'text-[#898AC4]'],
            ['Interview Rate', `${analytics.interview_rate_pct}%`, 'text-[#25243A]'],
            ['Offer Rate', `${analytics.offer_rate_pct}%`, 'text-[#25243A]'],
          ].map(([label, val, color]) => (
            <div key={String(label)} className="border-r border-[#E4E2ED] pr-3 last:border-r-0">
              <div className="text-[11px] text-[#68677A]">{label}</div>
              <div className={`mt-0.5 font-mono text-lg font-semibold tabular-nums ${color}`}>{val}</div>
            </div>
          ))}
        </section>
      )}

      {/* Filter & View Switcher */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3">
          <div className="text-xs text-[#68677A] tabular-nums">
            {filteredApps.length} of {apps.length} tracked applications
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            aria-label="Filter by application status"
            className="rounded-lg border border-[#E4E2ED] bg-white px-3 py-1.5 text-xs text-[#25243A]"
          >
            <option value="all">All Statuses</option>
            {STATUS_OPTIONS.map((st) => (
              <option key={st} value={st}>
                {humanize(st)}
              </option>
            ))}
          </select>
        </div>
        <div className="flex items-center gap-1 rounded-lg bg-[#C0C9EE]/50 p-1">
          {(['table', 'kanban', 'calendar'] as const).map((tab) => (
            <button
              key={tab}
              onClick={() => setView(tab)}
              className={`whitespace-nowrap rounded-md px-3.5 py-1.5 text-xs font-medium capitalize transition-colors ${
                view === tab ? 'bg-white text-[#25243A] shadow-sm' : 'text-[#68677A] hover:text-[#25243A]'
              }`}
            >
              {tab}
            </button>
          ))}
        </div>
      </div>

      {filteredApps.length === 0 ? (
        <EmptyState
          title={apps.length === 0 ? 'No applications started yet' : 'No applications match this status'}
          description={
            apps.length === 0
              ? "Click Apply Now on any job in Discover Jobs or Recommended Jobs to launch KAGERO NEX's workflow."
              : 'Choose another status filter to view tracked applications.'
          }
        />
      ) : view === 'table' ? (
        <div className="overflow-x-auto rounded-xl border border-[#E4E2ED] bg-white">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="px-4 py-3 font-medium">Company & Role</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Adapter / Method</th>
                <th className="px-4 py-3 font-medium">Confirmation Ref</th>
                <th className="px-4 py-3 font-medium">Deadline</th>
                <th className="px-4 py-3 text-right font-medium">Action</th>
              </tr>
            </thead>
            <tbody>
              {filteredApps.map((a) => (
                <tr key={a.id} className="border-b border-[#E4E2ED] last:border-b-0 hover:bg-[#FFF2E0]/40">
                  <td className="px-4 py-3">
                    <div className="font-semibold text-[#25243A]">{a.company_name}</div>
                    <div className="text-[#68677A]">{a.job_title}</div>
                  </td>
                  <td className={`px-4 py-3 font-medium ${statusColor(a.status)}`}>{humanize(a.status)}</td>
                  <td className="px-4 py-3 text-[#68677A]">
                    {a.adapter_name} · {humanize(a.application_method)}
                  </td>
                  <td className="px-4 py-3 font-mono text-[#25243A]">{a.confirmation_reference || '—'}</td>
                  <td className="px-4 py-3 font-mono tabular-nums text-[#68677A]">{formatShortDate(a.deadline_date)}</td>
                  <td className="px-4 py-3 text-right">
                    <button
                      onClick={() => openDrawer(a)}
                      className="whitespace-nowrap rounded-lg bg-[#898AC4] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#7576b4]"
                    >
                      {a.status === 'manual_action_required' ? 'Assist' : 'Manage'}
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : view === 'kanban' ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          {KANBAN_GROUPS.map((col) => {
            const colApps = filteredApps.filter((a) => col.statuses.includes(a.status));
            return (
              <div key={col.title} className="rounded-xl border border-[#E4E2ED] bg-[#FFF2E0]/50 p-3">
                <div className="mb-3 flex items-center justify-between px-1">
                  <h3 className="text-xs font-semibold text-[#25243A]">{col.title}</h3>
                  <span className="font-mono text-xs text-[#68677A]">{colApps.length}</span>
                </div>
                <div className="space-y-2.5">
                  {colApps.map((a) => (
                    <button
                      key={a.id}
                      onClick={() => openDrawer(a)}
                      className="w-full rounded-lg border border-[#E4E2ED] bg-white p-3 text-left transition-colors hover:border-[#A2AADB]"
                    >
                      <div className="text-xs font-semibold text-[#25243A]">{a.company_name}</div>
                      <div className="mt-0.5 line-clamp-2 text-[11px] text-[#68677A]">{a.job_title}</div>
                      <div className={`mt-2 text-[11px] font-medium ${statusColor(a.status)}`}>{humanize(a.status)}</div>
                    </button>
                  ))}
                  {colApps.length === 0 && <div className="py-4 text-center text-[11px] text-[#68677A]">No items</div>}
                </div>
              </div>
            );
          })}
        </div>
      ) : (
        <div className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Upcoming Deadlines & Interview Schedule</h3>
          {datedEvents.length === 0 ? (
            <p className="text-xs text-[#68677A]">No interview dates or deadlines scheduled.</p>
          ) : (
            <div className="space-y-3">
              {datedEvents.map((ev) => (
                <div key={ev.id} className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E2ED] pb-3 last:border-b-0">
                  <div>
                    <div className="text-xs font-semibold text-[#25243A]">
                      <span className={ev.type === 'Interview' ? 'text-[#27845B]' : 'text-[#C58B37]'}>{ev.type}</span>
                      {' · '}
                      {ev.app.company_name}
                    </div>
                    <div className="text-xs text-[#68677A]">{ev.app.job_title}</div>
                  </div>
                  <div className="flex items-center gap-3">
                    <span className="font-mono text-xs tabular-nums text-[#25243A]">{formatDate(ev.date)}</span>
                    <button onClick={() => openDrawer(ev.app)} className="text-xs font-medium text-[#898AC4] hover:underline">
                      Open
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Application & Manual Assistance Modal */}
      <ModalShell
        open={Boolean(activeApp)}
        onClose={() => setActiveApp(null)}
        title={activeApp ? `${activeApp.company_name} — ${activeApp.job_title}` : ''}
        subtitle={activeApp ? `${activeApp.adapter_name} · ${humanize(activeApp.mode)} · Demonstration record` : ''}
        wide
      >
        {activeApp && (
          <div className="space-y-5">
            {(activeApp.manual_instructions.length > 0 || (handoff?.steps?.length ?? 0) > 0) && (
              <div className="rounded-xl border border-[#C58B37]/40 bg-[#FFF2E0]/70 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="text-sm font-semibold text-[#25243A]">Manual Application Assistance</h4>
                  <a
                    href={safeExternalHref(handoff?.employer_url || activeApp.original_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-[#898AC4] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#7576b4]"
                  >
                    Open Employer Page
                    <ExternalLink className="h-3.5 w-3.5" />
                  </a>
                </div>
                <ol className="mt-3 list-decimal space-y-1.5 pl-5 text-xs text-[#25243A]">
                  {(activeApp.manual_instructions.length > 0 ? activeApp.manual_instructions : handoff?.steps || []).map((step: string, i: number) => (
                    <li key={i}>{step}</li>
                  ))}
                </ol>
              </div>
            )}

            {(activeApp.missing_fields.length > 0 || (handoff?.missing_fields?.length ?? 0) > 0) && (
              <div className="text-xs text-[#C58B37]">
                <span className="font-semibold">Missing / Action Needed:</span>{' '}
                {(activeApp.missing_fields.length > 0 ? activeApp.missing_fields : handoff?.missing_fields || []).join(', ')}
              </div>
            )}

            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <h4 className="mb-2 text-xs font-semibold text-[#25243A]">Prepared Documents</h4>
                <div className="space-y-2">
                  {activeApp.documents.map((d, i) => (
                    <div key={i} className="border-b border-[#E4E2ED] pb-2 text-xs">
                      <div className="font-medium text-[#25243A]">{d.title}</div>
                      <div className="text-[#68677A]">{humanize(d.role)} · v{d.version}</div>
                    </div>
                  ))}
                </div>
              </div>
              <div>
                <h4 className="mb-2 text-xs font-semibold text-[#25243A]">Verified Application Answers</h4>
                <div className="space-y-2.5">
                  {activeApp.answers.map((ans, i) => (
                    <div key={i} className="border-b border-[#E4E2ED] pb-2 text-xs">
                      <div className="flex items-start justify-between gap-2">
                        <span className="font-medium text-[#25243A]">{ans.question}</span>
                        <button
                          onClick={() => copyAnswer(ans.answer, i)}
                          className="inline-flex shrink-0 items-center gap-1 text-[#898AC4] hover:underline"
                        >
                          {copiedIdx === i ? <Check className="h-3 w-3" /> : <Copy className="h-3 w-3" />}
                          {copiedIdx === i ? 'Copied' : 'Copy'}
                        </button>
                      </div>
                      <p className="mt-1 text-[#68677A]">{ans.answer}</p>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Application Event Timeline */}
            <div className="border-t border-[#E4E2ED] pt-4">
              <h4 className="mb-2 text-xs font-semibold text-[#25243A]">Application Event Timeline</h4>
              {eventsLoading ? (
                <p className="text-xs text-[#68677A]">Loading timeline...</p>
              ) : events.length === 0 ? (
                <p className="text-xs text-[#68677A]">No events recorded for this application yet.</p>
              ) : (
                <ol className="space-y-2">
                  {events.map((ev) => (
                    <li key={ev.id} className="flex flex-wrap items-baseline justify-between gap-2 border-b border-[#E4E2ED] pb-2 text-xs last:border-b-0">
                      <div className="min-w-0 flex-1">
                        <span className="font-medium text-[#25243A]">{humanize(ev.event_type)}</span>
                        <span className="text-[#68677A]"> — {ev.message}</span>
                      </div>
                      <span className="whitespace-nowrap font-mono text-[11px] tabular-nums text-[#68677A]">
                        {formatDate(ev.created_at)}
                      </span>
                    </li>
                  ))}
                </ol>
              )}
            </div>

            <div className="grid gap-3 border-t border-[#E4E2ED] pt-4 sm:grid-cols-2">
              <div>
                <label className="mb-1 block text-xs font-medium text-[#25243A]">Application Status</label>
                <select
                  value={editStatus}
                  onChange={(e) => setEditStatus(e.target.value)}
                  className="w-full rounded-lg border border-[#E4E2ED] bg-white px-3 py-2 text-xs text-[#25243A]"
                >
                  {STATUS_OPTIONS.map((st) => (
                    <option key={st} value={st}>
                      {humanize(st)}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#25243A]">
                  Confirmation Reference (required for Verified)
                </label>
                <input
                  type="text"
                  value={editRef}
                  onChange={(e) => setEditRef(e.target.value)}
                  placeholder="e.g. GH-2026-9914"
                  className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 font-mono text-xs text-[#25243A]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#25243A]">Interview Date</label>
                <input
                  type="date"
                  value={editInterview}
                  onChange={(e) => setEditInterview(e.target.value)}
                  className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 text-xs text-[#25243A]"
                />
              </div>
              <div>
                <label className="mb-1 block text-xs font-medium text-[#25243A]">Notes</label>
                <input
                  type="text"
                  value={editNotes}
                  onChange={(e) => setEditNotes(e.target.value)}
                  className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 text-xs text-[#25243A]"
                />
              </div>
            </div>

            <div className="flex justify-end gap-2">
              <button
                onClick={() => setActiveApp(null)}
                className="rounded-lg border border-[#E4E2ED] px-4 py-2 text-xs font-medium text-[#68677A] hover:text-[#25243A]"
              >
                Close
              </button>
              <button
                onClick={handleSave}
                disabled={saving}
                className="rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
              >
                {saving ? 'Saving...' : 'Save Application Update'}
              </button>
            </div>
          </div>
        )}
      </ModalShell>
    </div>
  );
};
