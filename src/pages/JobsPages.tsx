import React, { useEffect, useState } from 'react';
import { RefreshCw, Scale, Search, X } from 'lucide-react';
import { api } from '../services/api';
import type { Job } from '../types';
import { JobCard } from '../components/JobCard';
import {
  EmptyState,
  ErrorNotice,
  LoadingBlock,
  ModalShell,
  automationLabel,
  eligibilityMeta,
  humanize,
} from '../components/ui';

interface JobsPagesProps {
  mode: 'discover' | 'recommended' | 'saved';
  globalQuery: string;
  onViewJob: (job: Job) => void;
  onApplyJob: (job: Job) => void;
  onToggleSave: (job: Job) => void;
  applyingJobId: string | null;
  refreshSignal: number;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
}

export const JobsPages: React.FC<JobsPagesProps> = ({
  mode,
  globalQuery,
  onViewJob,
  onApplyJob,
  onToggleSave,
  applyingJobId,
  refreshSignal,
  onNotify,
}) => {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);

  const [query, setQuery] = useState(globalQuery);
  const [location, setLocation] = useState('all');
  const [workStyle, setWorkStyle] = useState('all');
  const [jlpt, setJlpt] = useState('all');
  const [visa, setVisa] = useState('all');
  const [automation, setAutomation] = useState('all');
  const [newGradOnly, setNewGradOnly] = useState(false);
  const [sort, setSort] = useState(mode === 'recommended' ? 'fit' : 'relevance');
  const [page, setPage] = useState(1);

  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareOpen, setCompareOpen] = useState(false);

  useEffect(() => {
    setQuery(globalQuery);
  }, [globalQuery]);

  const loadJobs = async () => {
    setLoading(true);
    setError(null);
    try {
      if (mode === 'recommended') {
        const res = await api.recommendedJobs();
        setJobs(res.items || []);
        setTotal(res.total || 0);
      } else {
        const res = await api.listJobs({
          q: query,
          location,
          work_style: workStyle,
          jlpt,
          visa,
          automation,
          new_grad: newGradOnly ? 'true' : undefined,
          saved_only: mode === 'saved' ? 'true' : undefined,
          sort,
          page,
          page_size: 12,
        });
        setJobs(res.items || []);
        setTotal(res.total || 0);
      }
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadJobs();
  }, [mode, query, location, workStyle, jlpt, visa, automation, newGradOnly, sort, page, refreshSignal]);

  const handleToggleCompare = (job: Job) => {
    setCompareIds((prev) => {
      if (prev.includes(job.id)) return prev.filter((id) => id !== job.id);
      if (prev.length >= 3) {
        onNotify('info', 'You can compare up to 3 jobs side-by-side.');
        return prev;
      }
      return [...prev, job.id];
    });
  };

  const handleRunDiscovery = async () => {
    setSyncing(true);
    try {
      const res = await api.runDiscovery();
      onNotify(
        'success',
        `Demo discovery complete: ${res.jobs_new} new job added, ${res.duplicates_skipped} duplicates skipped.`
      );
      await loadJobs();
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setSyncing(false);
    }
  };

  const comparedJobs = jobs.filter((j) => compareIds.includes(j.id));

  const resetFilters = () => {
    setQuery('');
    setLocation('all');
    setWorkStyle('all');
    setJlpt('all');
    setVisa('all');
    setAutomation('all');
    setNewGradOnly(false);
    setSort('relevance');
    setPage(1);
  };

  return (
    <div className="space-y-5">
      {/* Toolbar */}
      <div className="rounded-xl border border-[#E4E2ED] bg-white p-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="relative min-w-[220px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#68677A]" />
            <input
              type="text"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setPage(1);
              }}
              placeholder="Search title, company, skill, or location..."
              className="w-full rounded-lg border border-[#E4E2ED] bg-[#FFF2E0]/30 py-2 pl-9 pr-3 text-sm text-[#25243A] placeholder-[#68677A] focus:border-[#898AC4] focus:outline-none"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {compareIds.length >= 2 && (
              <button
                onClick={() => setCompareOpen(true)}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#C0C9EE] px-3 py-2 text-xs font-semibold text-[#25243A] hover:bg-[#A2AADB]"
              >
                <Scale className="h-3.5 w-3.5" />
                Compare ({compareIds.length})
              </button>
            )}
            {mode === 'discover' && (
              <button
                onClick={handleRunDiscovery}
                disabled={syncing}
                className="inline-flex items-center gap-1.5 rounded-lg bg-[#898AC4] px-3.5 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${syncing ? 'animate-spin' : ''}`} />
                {syncing ? 'Syncing...' : 'Run Discovery'}
              </button>
            )}
          </div>
        </div>

        {mode !== 'recommended' && (
          <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-[#E4E2ED] pt-3">
            <select
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs text-[#25243A]"
            >
              <option value="all">All Locations</option>
              <option value="tokyo">Tokyo</option>
              <option value="yokohama">Yokohama</option>
              <option value="osaka">Osaka</option>
              <option value="fukuoka">Fukuoka</option>
              <option value="remote">Remote</option>
            </select>

            <select
              value={workStyle}
              onChange={(e) => setWorkStyle(e.target.value)}
              className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs text-[#25243A]"
            >
              <option value="all">Work Style</option>
              <option value="hybrid">Hybrid</option>
              <option value="remote">Remote</option>
              <option value="onsite">On-site</option>
            </select>

            <select
              value={jlpt}
              onChange={(e) => setJlpt(e.target.value)}
              className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs text-[#25243A]"
            >
              <option value="all">JLPT Requirement</option>
              <option value="None">No Japanese</option>
              <option value="N3">JLPT N3</option>
              <option value="N2">JLPT N2</option>
              <option value="N1">JLPT N1</option>
            </select>

            <select
              value={visa}
              onChange={(e) => setVisa(e.target.value)}
              className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs text-[#25243A]"
            >
              <option value="all">Visa Sponsorship</option>
              <option value="yes">Confirmed Yes</option>
              <option value="unknown">Unspecified</option>
              <option value="no">Not Offered</option>
            </select>

            <select
              value={automation}
              onChange={(e) => setAutomation(e.target.value)}
              className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs text-[#25243A]"
            >
              <option value="all">Automation</option>
              <option value="browser_assisted">Browser Assisted</option>
              <option value="manual">Manual Handoff</option>
            </select>

            <label className="inline-flex cursor-pointer items-center gap-1.5 px-2 text-xs text-[#25243A]">
              <input
                type="checkbox"
                checked={newGradOnly}
                onChange={(e) => setNewGradOnly(e.target.checked)}
                className="accent-[#898AC4]"
              />
              New grad eligible
            </label>

            <select
              value={sort}
              onChange={(e) => setSort(e.target.value)}
              className="ml-auto rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs text-[#25243A]"
            >
              <option value="relevance">Sort: Most Relevant</option>
              <option value="fit">Sort: Highest Fit</option>
              <option value="latest">Sort: Latest</option>
              <option value="deadline">Sort: Deadline Approaching</option>
            </select>
          </div>
        )}
      </div>

      {/* Results Header */}
      <div className="flex items-center justify-between text-xs text-[#68677A]">
        <span className="tabular-nums">
          Showing {jobs.length} of {total}{' '}
          {mode === 'recommended' ? 'eligible recommended jobs' : mode === 'saved' ? 'saved jobs' : 'discovered jobs'}
        </span>
        {(query || location !== 'all' || workStyle !== 'all' || jlpt !== 'all' || visa !== 'all' || newGradOnly) && (
          <button onClick={resetFilters} className="inline-flex items-center gap-1 text-[#898AC4] hover:underline">
            <X className="h-3 w-3" />
            Clear filters
          </button>
        )}
      </div>

      {error && <ErrorNotice message={error} onRetry={loadJobs} />}

      {loading ? (
        <LoadingBlock label="Fetching jobs from Python backend..." />
      ) : jobs.length === 0 ? (
        <EmptyState
          title={mode === 'saved' ? 'No saved jobs yet' : 'No jobs match your filters'}
          description={
            mode === 'saved'
              ? 'Save promising roles from Discover Jobs or Recommended Jobs to review and compare them here.'
              : 'Try broadening your JLPT, location, or visa sponsorship filters.'
          }
          actionLabel={mode !== 'saved' ? 'Clear filters' : undefined}
          onAction={mode !== 'saved' ? resetFilters : undefined}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {jobs.map((job) => (
            <JobCard
              key={job.id}
              job={job}
              onViewDetails={onViewJob}
              onApply={onApplyJob}
              onToggleSave={onToggleSave}
              onToggleCompare={handleToggleCompare}
              isCompared={compareIds.includes(job.id)}
              applying={applyingJobId === job.id}
            />
          ))}
        </div>
      )}

      {/* Compare Modal */}
      <ModalShell
        open={compareOpen}
        onClose={() => setCompareOpen(false)}
        title="Side-by-Side Job Comparison"
        subtitle="Compare eligibility, Japanese level, salary, visa sponsorship, and automation compatibility."
        wide
      >
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED]">
                <th className="py-2 pr-4 font-medium text-[#68677A]">Criterion</th>
                {comparedJobs.map((j) => (
                  <th key={j.id} className="min-w-[180px] py-2 pr-4 font-semibold text-[#25243A]">
                    <div>{j.company_name}</div>
                    <div className="font-normal text-[#68677A]">{j.title}</div>
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {[
                ['Fit Score', (j: Job) => `${j.match?.overall_score ?? 0}/100`],
                ['Eligibility', (j: Job) => eligibilityMeta(j.match?.eligibility_status || 'unknown').label],
                ['Location / Style', (j: Job) => `${j.location} (${humanize(j.work_style)})`],
                ['Salary', (j: Job) => j.salary_display],
                ['JLPT Requirement', (j: Job) => j.jlpt_requirement],
                ['English', (j: Job) => j.english_requirement],
                ['Visa Sponsorship', (j: Job) => humanize(j.visa_sponsorship)],
                ['New Grad', (j: Job) => (j.new_grad_eligible ? 'Yes' : 'No')],
                ['Automation', (j: Job) => automationLabel(j.automation_compatibility)],
                ['Required Skills', (j: Job) => j.required_skills.join(', ')],
              ].map(([label, getter]) => (
                <tr key={label as string} className="border-b border-[#E4E2ED] align-top">
                  <td className="py-2.5 pr-4 font-medium text-[#68677A]">{label as string}</td>
                  {comparedJobs.map((j) => (
                    <td key={j.id} className="py-2.5 pr-4 text-[#25243A]">
                      {(getter as (job: Job) => string)(j)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </ModalShell>
    </div>
  );
};
