import React, { useEffect, useState } from 'react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  CartesianGrid,
} from 'recharts';
import { ArrowRight, RefreshCw } from 'lucide-react';
import { api } from '../services/api';
import type { Job, NavPage } from '../types';
import { JobCard } from '../components/JobCard';
import { ErrorNotice, LoadingBlock, formatDate, formatShortDate, humanize } from '../components/ui';

interface DashboardPageProps {
  onNavigate: (page: NavPage) => void;
  onViewJob: (job: Job) => void;
  onApplyJob: (job: Job) => void;
  onToggleSave: (job: Job) => void;
  applyingJobId: string | null;
  refreshSignal: number;
}

export const DashboardPage: React.FC<DashboardPageProps> = ({
  onNavigate,
  onViewJob,
  onApplyJob,
  onToggleSave,
  applyingJobId,
  refreshSignal,
}) => {
  const [data, setData] = useState<any>(null);
  const [centre, setCentre] = useState<any>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dRes, cRes] = await Promise.all([
        api.dashboard(),
        api.agentCentre().catch(() => null),
      ]);
      setData(dRes);
      if (cRes) setCentre(cRes);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshSignal]);

  const handleRunDiscovery = async () => {
    setSyncing(true);
    try {
      await api.runDiscoveryWorkflow();
      await load();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSyncing(false);
    }
  };

  if (loading && !data) return <LoadingBlock label="Loading KAGERO NEX dashboard..." />;
  if (error && !data) return <ErrorNotice message={error} onRetry={load} />;
  if (!data) return null;

  const s = data.stats;
  const kpis = [
    { label: 'Jobs Discovered', value: s.total_jobs, sub: `${data.discovery.this_week} this week` },
    { label: 'Matching Roles', value: s.matching_jobs, sub: `${s.strong_matches} strong matches` },
    { label: 'Saved Jobs', value: s.saved_jobs, sub: `${s.profile_completion}% profile complete` },
    { label: 'Submitted', value: s.submitted, sub: `${s.confirmed_submissions} verified` },
    { label: 'Awaiting Action', value: s.awaiting_action, sub: `${s.manual_applications} manual handoffs` },
    { label: 'Interviews', value: s.interviews, sub: `${s.offers} offers received` },
  ];

  return (
    <div className="space-y-6">
      {error && <ErrorNotice message={error} onRetry={load} />}

      {/* KPI Strip */}
      <section className="grid grid-cols-2 gap-4 md:grid-cols-3 xl:grid-cols-6">
        {kpis.map((item) => (
          <div key={item.label} className="rounded-xl border border-[#E4E2ED] bg-white p-4">
            <div className="text-xs text-[#68677A]">{item.label}</div>
            <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-[#25243A]">{item.value}</div>
            <div className="mt-1 text-[11px] text-[#68677A]">{item.sub}</div>
          </div>
        ))}
      </section>

      {/* Analytics Row */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-[#E4E2ED] bg-white p-5 lg:col-span-2">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-semibold text-[#25243A]">Discovery & Pipeline Funnel</h2>
              <p className="text-xs text-[#68677A]">
                Live counts from the Python backend · {data.discovery.sources_healthy}/{data.discovery.sources_total} sources ready
              </p>
            </div>
            <button
              onClick={handleRunDiscovery}
              disabled={syncing}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] transition-colors hover:border-[#A2AADB] disabled:opacity-60"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
              {syncing ? 'Running Pipeline...' : 'Run Discovery Pipeline'}
            </button>
          </div>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.chart_data} margin={{ top: 8, right: 12, left: -12, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E4E2ED" vertical={false} />
                <XAxis dataKey="name" tick={{ fontSize: 12, fill: '#68677A' }} axisLine={{ stroke: '#E4E2ED' }} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12, fill: '#68677A' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E4E2ED', borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="count" fill="#898AC4" radius={[6, 6, 0, 0]} maxBarSize={56} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h2 className="text-base font-semibold text-[#25243A]">Fit Score Distribution</h2>
          <p className="mb-4 text-xs text-[#68677A]">Calculated deterministically across open roles</p>
          <div className="h-56 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={data.score_distribution} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E4E2ED" vertical={false} />
                <XAxis dataKey="range" tick={{ fontSize: 11, fill: '#68677A' }} axisLine={{ stroke: '#E4E2ED' }} tickLine={false} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11, fill: '#68677A' }} axisLine={false} tickLine={false} />
                <Tooltip contentStyle={{ background: '#FFFFFF', border: '1px solid #E4E2ED', borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="jobs" fill="#A2AADB" radius={[6, 6, 0, 0]} maxBarSize={44} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </section>

      {/* Recommended Roles */}
      <section>
        <div className="mb-3 flex items-center justify-between gap-4">
          <div>
            <h2 className="text-base font-semibold text-[#25243A]">Recommended Opportunities</h2>
            <p className="text-xs text-[#68677A]">Eligible Japan roles ranked by weighted fit score</p>
          </div>
          <button
            onClick={() => onNavigate('recommended')}
            className="inline-flex items-center gap-1 text-xs font-medium text-[#898AC4] hover:underline"
          >
            View all recommended
            <ArrowRight className="h-3.5 w-3.5" />
          </button>
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          {(data.recommended_jobs as Job[]).map((job) => (
            <JobCard
              key={job.id}
              job={job}
              compact
              onViewDetails={onViewJob}
              onApply={onApplyJob}
              onToggleSave={onToggleSave}
              applying={applyingJobId === job.id}
            />
          ))}
        </div>
      </section>

      {/* Bottom Operational Row: Deadlines, Activity, Automation Health */}
      <section className="grid gap-6 lg:grid-cols-3">
        <div className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#25243A]">Upcoming Deadlines & Interviews</h3>
            <button onClick={() => onNavigate('applications')} className="text-xs font-medium text-[#898AC4] hover:underline">
              Tracker
            </button>
          </div>
          <div className="space-y-3">
            {data.interviews.map((a: any) => (
              <div key={a.id} className="border-b border-[#E4E2ED] pb-2.5 text-xs">
                <div className="font-semibold text-[#27845B]">Interview · {a.company_name}</div>
                <div className="mt-0.5 text-[#25243A]">{a.job_title}</div>
                <div className="mt-0.5 font-mono text-[#68677A]">{formatDate(a.interview_date)}</div>
              </div>
            ))}
            {data.upcoming_deadlines.slice(0, 3).map((j: any) => (
              <div key={j.id} className="flex items-start justify-between gap-2 border-b border-[#E4E2ED] pb-2.5 text-xs last:border-b-0">
                <div className="min-w-0">
                  <div className="truncate font-medium text-[#25243A]">{j.company_name}</div>
                  <div className="truncate text-[#68677A]">{j.title}</div>
                </div>
                <span className="shrink-0 font-mono tabular-nums text-[#C58B37]">{formatShortDate(j.deadline_date)}</span>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Recent Activity</h3>
          <div className="space-y-3">
            {data.recent_activity.slice(0, 6).map((ev: any) => (
              <div key={ev.id} className="border-b border-[#E4E2ED] pb-2.5 text-xs last:border-b-0">
                <div className="font-medium text-[#25243A]">{humanize(ev.event_type)}</div>
                <p className="mt-0.5 leading-relaxed text-[#68677A]">{ev.message}</p>
              </div>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-[#25243A]">Agentic Workflow Activity</h3>
            <button onClick={() => onNavigate('automation')} className="text-xs font-medium text-[#898AC4] hover:underline">
              AI Agent Centre
            </button>
          </div>
          {centre?.latest_workflow?.steps ? (
            <ol className="space-y-2.5 text-xs">
              {centre.latest_workflow.steps.map((st: any) => (
                <li key={st.step_index} className="border-b border-[#E4E2ED] pb-2 last:border-b-0">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-medium text-[#25243A]">{st.agent_name}</span>
                    <span className={`font-mono text-[11px] ${st.status === 'ok' ? 'text-[#27845B]' : 'text-[#C58B37]'}`}>{humanize(st.status)}</span>
                  </div>
                  <p className="mt-0.5 text-[11px] text-[#68677A]">{st.summary}</p>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-xs text-[#68677A]">Run Discovery Pipeline to execute Agents 1–5.</p>
          )}
        </div>
      </section>
    </div>
  );
};
