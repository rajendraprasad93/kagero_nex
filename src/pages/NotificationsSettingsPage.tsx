import React, { useEffect, useState } from 'react';
import { Check, Plus, RefreshCw, Save } from 'lucide-react';
import { api } from '../services/api';
import type { JobSource, NavPage, NotificationItem, SystemSettings } from '../types';
import { EmptyState, ErrorNotice, LoadingBlock, formatDate, humanize } from '../components/ui';

interface NotificationsSettingsPageProps {
  section: 'notifications' | 'settings';
  onNavigate: (page: NavPage) => void;
  onDataReset: () => void;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
}

export const NotificationsSettingsPage: React.FC<NotificationsSettingsPageProps> = ({
  section,
  onNavigate,
  onDataReset,
  onNotify,
}) => {
  const [notifs, setNotifs] = useState<NotificationItem[]>([]);
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [sources, setSources] = useState<JobSource[]>([]);
  const [health, setHealth] = useState<any>(null);
  const [aiUsage, setAiUsage] = useState<{ total_calls: number; ok_calls: number; avg_latency_ms: number } | null>(null);
  const [testingSourceId, setTestingSourceId] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [newCompany, setNewCompany] = useState('');
  const [newUrl, setNewUrl] = useState('');
  const [newAts, setNewAts] = useState('greenhouse');

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [nRes, sRes, srcRes, hRes, intelRes] = await Promise.all([
        api.listNotifications(),
        api.getSettings(),
        api.listSources(),
        api.health(),
        api.intelligenceSummary().catch(() => null),
      ]);
      setNotifs(nRes.items || []);
      setSettings(sRes.settings);
      setSources(srcRes.sources || []);
      setHealth(hRes);
      if (intelRes?.ai_usage) setAiUsage(intelRes.ai_usage);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [section]);

  if (loading && !settings) return <LoadingBlock />;
  if (error && !settings) return <ErrorNotice message={error} onRetry={load} />;

  if (section === 'notifications') {
    return (
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <div className="text-xs text-[#68677A]">{notifs.filter((n) => !n.is_read).length} unread notifications</div>
          <button
            onClick={async () => {
              await api.markAllNotificationsRead();
              await load();
              onDataReset();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] bg-white px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
          >
            <Check className="h-3.5 w-3.5" />
            Mark all read
          </button>
        </div>

        {notifs.length === 0 ? (
          <EmptyState title="All caught up" description="Alerts for strong matches, deadlines, and manual actions appear here." />
        ) : (
          <div className="rounded-xl border border-[#E4E2ED] bg-white">
            {notifs.map((n) => (
              <div
                key={n.id}
                className={`flex flex-wrap items-start justify-between gap-3 border-b border-[#E4E2ED] px-5 py-4 last:border-b-0 ${
                  n.is_read ? '' : 'bg-[#C0C9EE]/20'
                }`}
              >
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold text-[#25243A]">{n.title}</div>
                  <p className="mt-0.5 text-xs text-[#68677A]">{n.message}</p>
                  <div className="mt-1 font-mono text-[11px] text-[#68677A]">{formatDate(n.created_at)}</div>
                </div>
                <div className="flex items-center gap-2">
                  {n.link_target && (
                    <button
                      onClick={() => onNavigate(n.link_target as NavPage)}
                      className="text-xs font-medium text-[#898AC4] hover:underline"
                    >
                      Open
                    </button>
                  )}
                  {!n.is_read && (
                    <button
                      onClick={async () => {
                        await api.markNotificationRead(n.id);
                        await load();
                        onDataReset();
                      }}
                      className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1 text-[11px] text-[#25243A]"
                    >
                      Mark read
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    );
  }

  if (!settings) return null;

  return (
    <div className="space-y-6">
      {/* Automation Permissions */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold text-[#25243A]">Automation & Workspace Settings</h2>
            <p className="text-xs text-[#68677A]">Control application submission mode, daily limits, and defaults.</p>
          </div>
          <button
            onClick={async () => {
              await api.updateSettings(settings);
              onNotify('success', 'Settings saved.');
            }}
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4]"
          >
            <Save className="h-3.5 w-3.5" />
            Save Settings
          </button>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs font-medium text-[#25243A]">Application Mode</label>
            <select
              value={settings.application_mode}
              onChange={(e) => setSettings({ ...settings, application_mode: e.target.value as SystemSettings['application_mode'] })}
              className="w-full rounded-lg border border-[#E4E2ED] bg-white px-3 py-2 text-xs"
            >
              <option value="review_before_submission">Review Before Submission (Recommended)</option>
              <option value="pre_authorized_submission">Pre-authorized Submission</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#25243A]">Max Applications per Day</label>
            <input
              type="number"
              min={1}
              max={50}
              value={settings.max_applications_per_day}
              onChange={(e) => setSettings({ ...settings, max_applications_per_day: Number(e.target.value || 1) })}
              className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 font-mono text-xs"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#25243A]">Minimum Fit Score for Automation</label>
            <input
              type="number"
              min={0}
              max={100}
              value={settings.min_fit_score}
              onChange={(e) => setSettings({ ...settings, min_fit_score: Number(e.target.value || 0) })}
              className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 font-mono text-xs"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-[#25243A]">Default Document Language</label>
            <select
              value={settings.preferred_language}
              onChange={(e) => setSettings({ ...settings, preferred_language: e.target.value as 'en' | 'ja' })}
              className="w-full rounded-lg border border-[#E4E2ED] bg-white px-3 py-2 text-xs"
            >
              <option value="en">English</option>
              <option value="ja">Japanese (日本語)</option>
            </select>
          </div>
        </div>
      </section>

      {/* Job Source Registry */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
        <h3 className="mb-1 text-base font-semibold text-[#25243A]">Permitted Job Source Directory</h3>
        <p className="mb-4 text-xs text-[#68677A]">Register Greenhouse, Lever, Workday, or permitted career pages.</p>

        <div className="mb-4 flex flex-wrap gap-2">
          <input
            type="text"
            value={newCompany}
            onChange={(e) => setNewCompany(e.target.value)}
            placeholder="Company name"
            className="rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs"
          />
          <input
            type="url"
            value={newUrl}
            onChange={(e) => setNewUrl(e.target.value)}
            placeholder="https://boards.greenhouse.io/company"
            className="min-w-[240px] flex-1 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs"
          />
          <select
            value={newAts}
            onChange={(e) => setNewAts(e.target.value)}
            className="rounded-lg border border-[#E4E2ED] bg-white px-3 py-1.5 text-xs"
          >
            <option value="greenhouse">Greenhouse</option>
            <option value="lever">Lever</option>
            <option value="workday">Workday</option>
            <option value="custom">Custom JSON-LD</option>
            <option value="japanese_recruitment">Japanese Portal</option>
          </select>
          <button
            onClick={async () => {
              if (!newCompany.trim() || !newUrl.trim()) return;
              try {
                await api.addSource({ company_name: newCompany, careers_url: newUrl, ats_type: newAts });
                setNewCompany('');
                setNewUrl('');
                onNotify('success', 'Source registered (unconfigured until live credentials are supplied).');
                await load();
              } catch (e) {
                onNotify('error', (e as Error).message);
              }
            }}
            className="inline-flex items-center gap-1 rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB]"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Source
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="py-2 pr-3 font-medium">Company</th>
                <th className="py-2 pr-3 font-medium">ATS / Access</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 pr-3 font-medium">Last Checked</th>
                <th className="py-2 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((s) => {
                const isDisabled = s.status === 'disabled';
                return (
                  <tr key={s.id} className="border-b border-[#E4E2ED] last:border-b-0">
                    <td className="py-2.5 pr-3 font-medium text-[#25243A]">{s.company_name}</td>
                    <td className="py-2.5 pr-3 text-[#68677A]">{humanize(s.ats_type)} · {s.access_method}</td>
                    <td className={`py-2.5 pr-3 font-medium ${isDisabled ? 'text-[#68677A]' : 'text-[#25243A]'}`}>{humanize(s.status)}</td>
                    <td className="whitespace-nowrap py-2.5 pr-3 font-mono text-[#68677A]">{formatDate(s.last_checked_at)}</td>
                    <td className="py-2.5 text-right">
                      <div className="inline-flex items-center gap-2">
                        <button
                          disabled={testingSourceId === s.id}
                          onClick={async () => {
                            setTestingSourceId(s.id);
                            try {
                              const res = await api.testSource(s.id);
                              onNotify(res.status === 'error' ? 'error' : res.status === 'ok' ? 'success' : 'info', res.message);
                            } catch (e) {
                              onNotify('error', (e as Error).message);
                            } finally {
                              setTestingSourceId(null);
                            }
                          }}
                          className="whitespace-nowrap rounded-lg border border-[#E4E2ED] px-2.5 py-1 text-[11px] font-medium text-[#25243A] hover:border-[#A2AADB] disabled:opacity-60"
                        >
                          {testingSourceId === s.id ? 'Testing...' : 'Test'}
                        </button>
                        <button
                          onClick={async () => {
                            try {
                              await api.updateSource(s.id, { status: isDisabled ? 'active' : 'disabled' });
                              onNotify('info', `${s.company_name} ${isDisabled ? 'enabled' : 'disabled'}.`);
                              await load();
                            } catch (e) {
                              onNotify('error', (e as Error).message);
                            }
                          }}
                          className="whitespace-nowrap rounded-lg border border-[#E4E2ED] px-2.5 py-1 text-[11px] font-medium text-[#68677A] hover:border-[#A2AADB] hover:text-[#25243A]"
                        >
                          {isDisabled ? 'Enable' : 'Disable'}
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Integration Status Honesty Matrix */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-base font-semibold text-[#25243A]">Integration Configuration Status</h3>
            <p className="text-xs text-[#68677A]">
              Honest runtime reporting. Unconfigured external services remain in interface/adapter mode.
            </p>
          </div>
          <button
            onClick={async () => {
              await api.resetDemoData();
              onDataReset();
              onNotify('info', 'Demonstration data reset cleanly.');
              await load();
            }}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Reset Demo Data
          </button>
        </div>

        <dl className="grid gap-3 text-xs sm:grid-cols-2">
          {[
            ['Python Business Logic Engine', 'Active (backend/runtime_engine.py + runtime_extensions.py)'],
            ['Google Gemini AI', health?.gemini_configured ? 'Configured (server-side)' : 'Not configured (set GEMINI_API_KEY in Secrets)'],
            ['MongoDB + Async PyMongo', 'Production ready (backend/app/core/mongodb.py) · SQLite preview active'],
            ['FastAPI + Persistent Asyncio Queue', 'Production ready (backend/app/workers/task_queue.py) · Preview active'],
            ['Playwright Browser Automation', 'Unconfigured in preview · Manual handoff active'],
            ['Azure Blob Document Storage', 'Unconfigured · Local preview storage active'],
          ].map(([k, v]) => (
            <div key={k} className="border-b border-[#E4E2ED] pb-2">
              <dt className="text-[#68677A]">{k}</dt>
              <dd className="mt-0.5 font-medium text-[#25243A]">{v}</dd>
            </div>
          ))}
        </dl>

        {aiUsage && (
          <div className="mt-4 flex flex-wrap items-center gap-6 border-t border-[#E4E2ED] pt-3 text-xs text-[#68677A]">
            <span>
              <strong className="font-medium text-[#25243A]">AI Usage (Session DB):</strong>{' '}
              <span className="font-mono tabular-nums">{aiUsage.total_calls}</span> calls
            </span>
            <span>
              Successful: <span className="font-mono tabular-nums text-[#27845B]">{aiUsage.ok_calls}</span>
            </span>
            <span>
              Avg latency: <span className="font-mono tabular-nums">{aiUsage.avg_latency_ms} ms</span>
            </span>
          </div>
        )}
      </section>
    </div>
  );
};
