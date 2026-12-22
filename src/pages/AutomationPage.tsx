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

  if (loading && !data) return <LoadingBlock label="Loading automation control centre..." />;
  if (error && !data) return <ErrorNotice message={error} onRetry={load} />;
  if (!data) return null;

  const apps: any[] = data.applications || [];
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
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#898AC4] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
            >
              <Play className="h-3.5 w-3.5" />
              Start
            </button>
            <button
              onClick={() => sendCommand('pause')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3.5 py-2 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
            >
              <Pause className="h-3.5 w-3.5" />
              Pause
            </button>
            <button
              onClick={() => sendCommand('resume')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3.5 py-2 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Resume
            </button>
            <button
              onClick={() => sendCommand('stop')}
              disabled={busy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3.5 py-2 text-xs font-medium text-[#C65B62] hover:border-[#C65B62]"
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
            <div className="mt-0.5 font-mono font-medium text-[#25243A]">{data.settings.max_applications_per_day} / day</div>
          </div>
          <div>
            <span className="text-[#68677A]">Minimum Fit Score</span>
            <div className="mt-0.5 font-mono font-medium text-[#25243A]">{data.settings.min_fit_score}/100</div>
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
                    className="inline-flex items-center gap-1 rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs text-[#25243A]"
                  >
                    Open
                    <ExternalLink className="h-3 w-3" />
                  </a>
                  <button
                    onClick={() => onOpenApplication(a.id)}
                    className="rounded-lg bg-[#898AC4] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#7576b4]"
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
