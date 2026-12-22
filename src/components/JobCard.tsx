import React from 'react';
import { Bookmark, Check, Scale, ArrowUpRight } from 'lucide-react';
import type { Job } from '../types';
import { automationLabel, eligibilityMeta, formatShortDate } from './ui';

interface JobCardProps {
  job: Job;
  onViewDetails: (job: Job) => void;
  onApply: (job: Job) => void;
  onToggleSave: (job: Job) => void;
  onToggleCompare?: (job: Job) => void;
  isCompared?: boolean;
  applying?: boolean;
  compact?: boolean;
}

export const JobCard: React.FC<JobCardProps> = ({
  job,
  onViewDetails,
  onApply,
  onToggleSave,
  onToggleCompare,
  isCompared,
  applying,
  compact,
}) => {
  const elig = job.match ? eligibilityMeta(job.match.eligibility_status) : eligibilityMeta('unknown');
  const EligIcon = elig.Icon;
  const score = job.match?.overall_score ?? 0;

  return (
    <article className="flex flex-col justify-between rounded-xl border border-[#E4E2ED] bg-white p-5 transition-colors hover:border-[#A2AADB]">
      <div>
        {/* Top Row: Company monogram + quiet metadata + fit score */}
        <div className="flex items-start justify-between gap-4">
          <div className="flex min-w-0 items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-[#C0C9EE]/60 font-mono text-xs font-semibold text-[#25243A]">
              {job.company_initials || job.company_name.slice(0, 2).toUpperCase()}
            </div>
            <div className="min-w-0">
              <button
                onClick={() => onViewDetails(job)}
                className="block truncate text-left text-base font-semibold text-[#25243A] transition-colors hover:text-[#898AC4]"
              >
                {job.title}
              </button>
              <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-[#68677A]">
                <span className="font-medium text-[#25243A]">{job.company_name}</span>
                <span aria-hidden="true">·</span>
                <span>{job.location}</span>
                <span aria-hidden="true">·</span>
                <span>{job.employment_type}</span>
                {job.salary_display && (
                  <>
                    <span aria-hidden="true">·</span>
                    <span className="font-mono tabular-nums">{job.salary_display}</span>
                  </>
                )}
              </div>
            </div>
          </div>

          <div className="shrink-0 text-right">
            <div className="font-mono text-xl font-semibold leading-none tabular-nums text-[#25243A]">
              {score}
              <span className="text-xs font-normal text-[#68677A]">/100</span>
            </div>
            <div className="mt-1 text-[11px] text-[#68677A]">Fit score</div>
          </div>
        </div>

        {/* Unboxed semantic metadata row (Zero-pill discipline) */}
        <div className="mt-4 flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-[#E4E2ED] pt-3 text-xs text-[#68677A]">
          <span className={`inline-flex items-center gap-1 font-medium ${elig.color}`}>
            <EligIcon className="h-3.5 w-3.5 shrink-0" />
            {elig.label}
          </span>
          <span aria-hidden="true">·</span>
          <span>JLPT {job.jlpt_requirement}</span>
          <span aria-hidden="true">·</span>
          <span>Visa: {job.visa_sponsorship}</span>
          <span aria-hidden="true">·</span>
          <span>{automationLabel(job.automation_compatibility)}</span>
          <span aria-hidden="true">·</span>
          <span className="tabular-nums">Posted {formatShortDate(job.posting_date)}</span>
          {job.deadline_date && (
            <>
              <span aria-hidden="true">·</span>
              <span className="tabular-nums">Closes {formatShortDate(job.deadline_date)}</span>
            </>
          )}
        </div>

        {!compact && job.required_skills.length > 0 && (
          <p className="mt-2.5 text-xs text-[#68677A]">
            <span className="font-medium text-[#25243A]">Skills:</span> {job.required_skills.join(', ')}
          </p>
        )}
      </div>

      {/* Action Footer */}
      <div className="mt-4 flex flex-wrap items-center justify-between gap-2 pt-2">
        <div className="flex items-center gap-2">
          <button
            onClick={() => onToggleSave(job)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
              job.is_saved
                ? 'border-[#898AC4] bg-[#C0C9EE]/40 text-[#25243A]'
                : 'border-[#E4E2ED] bg-white text-[#68677A] hover:border-[#A2AADB] hover:text-[#25243A]'
            }`}
          >
            <Bookmark className={`h-3.5 w-3.5 ${job.is_saved ? 'fill-[#898AC4] text-[#898AC4]' : ''}`} />
            {job.is_saved ? 'Saved' : 'Save'}
          </button>

          {onToggleCompare && (
            <button
              onClick={() => onToggleCompare(job)}
              className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium whitespace-nowrap transition-colors ${
                isCompared
                  ? 'border-[#898AC4] bg-[#C0C9EE]/40 text-[#25243A]'
                  : 'border-[#E4E2ED] bg-white text-[#68677A] hover:border-[#A2AADB] hover:text-[#25243A]'
              }`}
            >
              {isCompared ? <Check className="h-3.5 w-3.5" /> : <Scale className="h-3.5 w-3.5" />}
              Compare
            </button>
          )}

          <button
            onClick={() => onViewDetails(job)}
            className="inline-flex items-center gap-1 px-2.5 py-1.5 text-xs font-medium whitespace-nowrap text-[#68677A] transition-colors hover:text-[#25243A]"
          >
            View Details
            <ArrowUpRight className="h-3.5 w-3.5" />
          </button>
        </div>

        <button
          onClick={() => onApply(job)}
          disabled={applying}
          className="inline-flex items-center justify-center rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold tracking-wide text-white whitespace-nowrap transition-colors hover:bg-[#7576b4] disabled:opacity-60"
        >
          {applying ? 'Starting...' : job.application_id ? 'View Application' : 'Apply Now'}
        </button>
      </div>
    </article>
  );
};
