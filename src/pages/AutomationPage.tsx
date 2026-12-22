import React, { useEffect, useState } from 'react';
import { Play, Pause, Square, RotateCcw, ExternalLink } from 'lucide-react';
import { api } from '../services/api';
import { ErrorNotice, LoadingBlock, formatDate, humanize, safeExternalHref, statusColor } from '../components/ui';

interface AutomationPageProps {
  refreshSignal: number;
  onOpenApplication: (appId: string) => void;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
}

export const AutomationPage: React.FC<AutomationPageProps> = ({
  refreshSignal,
  onOpenApplication,
  onNotify,
}) => {
  const [data, setData] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await api.getAutomation());
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshSignal]);

  const sendCommand = async (cmd: 'start' | 'pause' | 'resume' | 'stop') => {
    setBusy(true);
    try {
      setData(await api.controlAutomation(cmd));
      onNotify('info', `Automation control set to ${humanize(cmd)}.`);
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  const handleRetryTask = async (taskId: string) => {
    setBusy(true);
    try {
      await api.retryTask(taskId);
      await load();
      onNotify('info', `Background task ${taskId} retried via asyncio queue monitor.`);
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  if (loading && !data) return <LoadingBlock label="Loading automation control centre..." />;
  if (error && !data) return <ErrorNotice message={error} onRetry={load} />;
  if (!data) return null;

  const apps: any[] = data.applications || [];
  const tasks: any[] = data.tasks || [];
  const agentLogs: any[] = data.agent_logs || [];
  const manualHandoffs = apps.filter((a) => a.status === 'manual_action_required');
  const readyQueue = apps.filter((a) => ['ready_to_submit', 'waiting_for_candidate', 'preparing'].includes(a.status));

  return (
    <div className="space-y-6">
      {/* Control Banner */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <div className="text-xs text-[#68677A]">Engine State</div>
            <h2 className="mt-1 text-xl font-semibold text-[#25243A]">{humanize(data.state.state)}</h2>
            <p className="mt-1 text-xs text-[#68677A]">{data.state.current_task}</p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={() => sendCommand('start')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-[#898AC4] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              Start
            </button>
            <button
              onClick={() => sendCommand('pause')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#E4E2ED] px-3.5 py-2 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
            >
              <Pause className="h-3.5 w-3.5" />
              Pause
            </button>
            <button
              onClick={() => sendCommand('resume')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#E4E2ED] px-3.5 py-2 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Resume
            </button>
            <button
              onClick={() => sendCommand('stop')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#E4E2ED] px-3.5 py-2 text-xs font-medium text-[#C65B62] hover:border-[#C65B62]"
            >
              <Square className="h-3.5 w-3.5" />
              Stop
            </button>
          </div>
        </div>
        <div className="mt-4 grid grid-cols-2 gap-4 border-t border-[#E4E2ED] pt-4 text-xs sm:grid-cols-4">
          <div>
            <span className="text-[#68677A]">Application Mode</span>
            <div className="mt-0.5 font-medium text-[#25243A]">{humanize(data.settings.application_mode)}</div>
          </div>
          <div>
            <span className="text-[#68677A]">Daily Limit</span>
            <div className="mt-0.5 font-mono tabular-nums font-medium text-[#25243A]">{data.settings.max_applications_per_day} / day</div>
          </div>
          <div>
            <span className="text-[#68677A]">Minimum Fit Score</span>
            <div className="mt-0.5 font-mono tabular-nums font-medium text-[#25243A]">{data.settings.min_fit_score}/100</div>
          </div>
          <div>
            <span className="text-[#68677A]">Playwright Runtime</span>
            <div className="mt-0.5 font-medium text-[#C58B37]">Unconfigured in preview</div>
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Manual Handoffs & Ready Queue */}
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h3 className="text-sm font-semibold text-[#25243A]">
            Manual Handoffs & Ready Queue ({manualHandoffs.length + readyQueue.length})
          </h3>
          <p className="mb-3 text-xs text-[#68677A]">
            Applications requiring candidate review, MFA/login, or manual submission.
          </p>
          <div className="space-y-3">
            {[...manualHandoffs, ...readyQueue].map((a) => (
              <div key={a.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-[#E4E2ED] pb-3 last:border-b-0">
                <div className="min-w-0">
                  <div className="truncate text-xs font-semibold text-[#25243A]">{a.company_name}</div>
                  <div className="truncate text-xs text-[#68677A]">{a.job_title}</div>
                  <div className={`mt-0.5 text-[11px] font-medium ${statusColor(a.status)}`}>
                    {humanize(a.status)} · {a.adapter_name}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <a
                    href={safeExternalHref(a.original_url)}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs text-[#25243A]"
                  >
                    Open
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <button
                    onClick={() => onOpenApplication(a.id)}
                    className="whitespace-nowrap rounded-lg bg-[#898AC4] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#7576b4]"
                  >
                    Manage
                  </button>
                </div>
              </div>
            ))}
            {manualHandoffs.length + readyQueue.length === 0 && (
              <p className="py-4 text-xs text-[#68677A]">Queue is currently clear.</p>
            )}
          </div>
        </section>

        {/* Connector Health */}
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">ATS & Source Connector Health</h3>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                  <th className="py-2 pr-2 font-medium">Company</th>
                  <th className="py-2 pr-2 font-medium">ATS</th>
                  <th className="py-2 pr-2 font-medium">Status</th>
                  <th className="py-2 text-right font-medium">Last Check</th>
                </tr>
              </thead>
              <tbody>
                {data.connectors.map((c: any) => (
                  <tr key={c.id} className="border-b border-[#E4E2ED] last:border-b-0">
                    <td className="py-2.5 pr-2 font-medium text-[#25243A]">{c.company_name}</td>
                    <td className="py-2.5 pr-2 text-[#68677A]">{humanize(c.ats_type)}</td>
                    <td className="py-2.5 pr-2 text-[#25243A]">{humanize(c.status)}</td>
                    <td className="py-2.5 text-right font-mono text-[#68677A]">{formatDate(c.last_checked_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      {/* Persistent Asyncio Task Queue */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="text-sm font-semibold text-[#25243A]">Persistent Asyncio Task Queue ({tasks.length})</h3>
            <p className="text-xs text-[#68677A]">
              Backed by MongoDB atomic claims in production (backend/app/workers/task_queue.py) and local preview queue table here.
            </p>
          </div>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="py-2 pr-3 font-medium">Task</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 pr-3 font-medium">Attempts</th>
                <th className="py-2 pr-3 font-medium">Worker</th>
                <th className="py-2 pr-3 font-medium">Updated</th>
                <th className="py-2 text-right font-medium">Action</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((t: any) => (
                <tr key={t.id} className="border-b border-[#E4E2ED] last:border-b-0">
                  <td className="py-2.5 pr-3">
                    <div className="font-medium text-[#25243A]">{humanize(t.task_type)}</div>
                    <div className="font-mono text-[11px] text-[#68677A]">{t.id}</div>
                  </td>
                  <td className={`py-2.5 pr-3 font-medium ${t.status === 'completed' ? 'text-[#27845B]' : t.status === 'failed' || t.status === 'dead_letter' ? 'text-[#C65B62]' : 'text-[#C58B37]'}`}>
                    {humanize(t.status)}
                  </td>
                  <td className="py-2.5 pr-3 font-mono tabular-nums text-[#68677A]">{t.attempts}/{t.max_retries}</td>
                  <td className="py-2.5 pr-3 font-mono text-[11px] text-[#68677A]">{t.worker_id || '—'}</td>
                  <td className="whitespace-nowrap py-2.5 pr-3 font-mono text-[#68677A]">{formatDate(t.updated_at)}</td>
                  <td className="py-2.5 text-right">
                    <button
                      disabled={busy}
                      onClick={() => handleRetryTask(t.id)}
                      className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg border border-[#E4E2ED] px-2.5 py-1 text-[11px] font-medium text-[#25243A] hover:border-[#A2AADB] disabled:opacity-60"
                    >
                      <RotateCcw className="h-3 w-3" />
                      Retry
                    </button>
                  </td>
                </tr>
              ))}
              {tasks.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-4 text-center text-[#68677A]">No background tasks queued yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Agentic AI Execution Logs */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
        <h3 className="mb-1 text-sm font-semibold text-[#25243A]">Agentic AI Execution Logs ({agentLogs.length})</h3>
        <p className="mb-3 text-xs text-[#68677A]">Traceable records from modular discovery, analysis, eligibility, matching, and preparation agents.</p>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="py-2 pr-3 font-medium">Timestamp</th>
                <th className="py-2 pr-3 font-medium">Workflow</th>
                <th className="py-2 pr-3 font-medium">Agent</th>
                <th className="py-2 pr-3 font-medium">Status</th>
                <th className="py-2 pr-3 font-medium">Conf.</th>
                <th className="py-2 font-medium">Summary</th>
              </tr>
            </thead>
            <tbody>
              {agentLogs.map((log: any) => (
                <tr key={log.id} className="border-b border-[#E4E2ED] last:border-b-0">
                  <td className="whitespace-nowrap py-2 pr-3 font-mono text-[#68677A]">{formatDate(log.created_at)}</td>
                  <td className="whitespace-nowrap py-2 pr-3 font-mono text-[11px] text-[#68677A]">{log.workflow_id}</td>
                  <td className="whitespace-nowrap py-2 pr-3 font-medium text-[#25243A]">{log.agent_name}</td>
                  <td className={`whitespace-nowrap py-2 pr-3 font-medium ${log.status === 'ok' ? 'text-[#27845B]' : 'text-[#C58B37]'}`}>{humanize(log.status)}</td>
                  <td className="whitespace-nowrap py-2 pr-3 font-mono tabular-nums text-[#68677A]">{Math.round((log.confidence ?? 1) * 100)}%</td>
                  <td className="py-2 text-[#68677A]">{log.summary}</td>
                </tr>
              ))}
              {agentLogs.length === 0 && (
                <tr>
                  <td colSpan={6} className="py-4 text-center text-[#68677A]">No agent executions logged yet.</td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Event Logs */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
        <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Automation Event Logs</h3>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="py-2 pr-3 font-medium">Timestamp</th>
                <th className="py-2 pr-3 font-medium">Event</th>
                <th className="py-2 font-medium">Message</th>
              </tr>
            </thead>
            <tbody>
              {data.logs.map((ev: any) => (
                <tr key={ev.id} className="border-b border-[#E4E2ED] last:border-b-0">
                  <td className="whitespace-nowrap py-2 pr-3 font-mono text-[#68677A]">{formatDate(ev.created_at)}</td>
                  <td className="whitespace-nowrap py-2 pr-3 font-medium text-[#25243A]">{humanize(ev.event_type)}</td>
                  <td className="py-2 text-[#68677A]">{ev.message}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
};
