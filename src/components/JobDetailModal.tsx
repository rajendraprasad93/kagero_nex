import React, { useState } from 'react';
import {
  ExternalLink,
  Bookmark,
  FileText,
  Sparkles,
  RefreshCw,
  Loader2,
} from 'lucide-react';
import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Tooltip,
  Cell,
} from 'recharts';
import type { Job } from '../types';
import {
  ModalShell,
  automationLabel,
  eligibilityMeta,
  formatDate,
  humanize,
  safeExternalHref,
} from './ui';
import { api } from '../services/api';

interface JobDetailModalProps {
  job: Job | null;
  onClose: () => void;
  onApply: (job: Job) => void;
  onToggleSave: (job: Job) => void;
  onJobUpdated: (job: Job) => void;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
  applying?: boolean;
}

export const JobDetailModal: React.FC<JobDetailModalProps> = ({
  job,
  onClose,
  onApply,
  onToggleSave,
  onJobUpdated,
  onNotify,
  applying,
}) => {
  const [langTab, setLangTab] = useState<'en' | 'ja'>('en');
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [generatedPreview, setGeneratedPreview] = useState<{ title: string; content: string } | null>(null);

  if (!job) return null;

  const elig = job.match ? eligibilityMeta(job.match.eligibility_status) : eligibilityMeta('unknown');
  const EligIcon = elig.Icon;

  const chartData = job.match
    ? Object.entries(job.match.category_scores).map(([k, v]) => ({
        name: humanize(k).replace('Preferences', 'Prefs').replace('Proficiency', 'Lang').replace('Relevance', 'Projects'),
        score: v,
      }))
    : [];

  const handleAnalyze = async () => {
    setBusyAction('analyze');
    try {
      const res = await api.analyzeJob(job.id);
      if (res.job) {
        onJobUpdated(res.job);
        onNotify('success', 'AI analysis updated and deterministic match recalculated.');
      }
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setBusyAction(null);
    }
  };

  const handleRecalc = async () => {
    setBusyAction('recalc');
    try {
      const res = await api.recalculateMatch(job.id);
      if (res.job) {
        onJobUpdated(res.job);
        onNotify('info', 'Eligibility and weighted fit score recalculated.');
      }
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setBusyAction(null);
    }
  };

  const handleGenerate = async (kind: 'resume' | 'cover_letter') => {
    setBusyAction(kind);
    try {
      const res =
        kind === 'resume'
          ? await api.generateResume(job.id, langTab)
          : await api.generateCoverLetter(job.id, langTab);
      setGeneratedPreview({ title: res.title, content: res.content });
      onNotify('success', `Saved "${res.title}" to My Documents.`);
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <ModalShell
      open={Boolean(job)}
      onClose={() => {
        setGeneratedPreview(null);
        onClose();
      }}
      title={job.title}
      subtitle={`${job.company_name} · ${job.location} · ${job.employment_type} · ${job.salary_display}`}
      wide
    >
      <div className="space-y-6">
        {/* Top Action Strip */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E4E2ED] pb-4">
          <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-[#68677A]">
            <span className={`inline-flex items-center gap-1 font-semibold ${elig.color}`}>
              <EligIcon className="h-4 w-4" />
              {elig.label}
            </span>
            <span aria-hidden="true">·</span>
            <span className="font-mono font-semibold text-[#25243A] tabular-nums">
              Fit {job.match?.overall_score ?? 0}/100
            </span>
            <span aria-hidden="true">·</span>
            <span>{automationLabel(job.automation_compatibility)}</span>
            <span aria-hidden="true">·</span>
            <span>{job.is_demo_data ? 'Demonstration Record' : 'Live Source'}</span>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <a
              href={safeExternalHref(job.original_url)}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] transition-colors hover:border-[#A2AADB]"
            >
              Original Listing
              <ExternalLink className="h-3.5 w-3.5" />
            </a>
            <button
              onClick={() => onToggleSave(job)}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] transition-colors hover:border-[#A2AADB]"
            >
              <Bookmark className={`h-3.5 w-3.5 ${job.is_saved ? 'fill-[#898AC4] text-[#898AC4]' : ''}`} />
              {job.is_saved ? 'Saved' : 'Save'}
            </button>
            <button
              onClick={() => onApply(job)}
              disabled={applying}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#898AC4] px-4 py-1.5 text-xs font-semibold text-white transition-colors hover:bg-[#7576b4]"
            >
              {applying ? 'Starting...' : job.application_id ? 'Open Application' : 'Apply Now'}
            </button>
          </div>
        </div>

        {/* Summary Grid */}
        <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          {[
            ['Japanese (JLPT)', job.jlpt_requirement],
            ['English', job.english_requirement],
            ['Visa Sponsorship', humanize(job.visa_sponsorship)],
            ['New Grad Eligible', job.new_grad_eligible ? 'Yes (新卒採用)' : 'No / Unspecified'],
            ['Education', job.education_requirement || 'Unspecified'],
            ['Experience', job.experience_requirement || 'Unspecified'],
            ['Deadline', formatDate(job.deadline_date)],
            ['Source ATS', humanize(job.ats_type)],
          ].map(([label, val]) => (
            <div key={label} className="border-b border-[#E4E2ED] pb-2">
              <div className="text-[11px] text-[#68677A]">{label}</div>
              <div className="mt-0.5 text-xs font-medium text-[#25243A]">{val}</div>
            </div>
          ))}
        </div>

        {/* Bilingual Overview */}
        <section>
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#25243A]">Overview & Description</h3>
            <div className="flex items-center gap-1 rounded-lg bg-[#FFF2E0] p-1">
              <button
                onClick={() => setLangTab('en')}
                className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                  langTab === 'en' ? 'bg-white text-[#25243A] shadow-sm' : 'text-[#68677A]'
                }`}
              >
                English Translation
              </button>
              <button
                onClick={() => setLangTab('ja')}
                className={`rounded-md px-3 py-1 text-xs font-medium transition-colors ${
                  langTab === 'ja' ? 'bg-white text-[#25243A] shadow-sm' : 'text-[#68677A]'
                }`}
              >
                Original Japanese (原文)
              </button>
            </div>
          </div>
          <p className="rounded-xl bg-[#FFF2E0]/60 p-4 text-sm leading-relaxed text-[#25243A]">
            {langTab === 'en' ? job.description_en : job.description_ja || job.description_en}
          </p>
        </section>

        {/* Responsibilities & Skills */}
        <div className="grid gap-6 md:grid-cols-2">
          <section>
            <h3 className="text-sm font-semibold text-[#25243A]">Key Responsibilities</h3>
            <ul className="mt-2 space-y-1.5 text-sm text-[#68677A]">
              {job.responsibilities.map((r, i) => (
                <li key={i} className="leading-relaxed">
                  — {r}
                </li>
              ))}
            </ul>
          </section>
          <section>
            <h3 className="text-sm font-semibold text-[#25243A]">Skills & Application Stages</h3>
            <p className="mt-2 text-xs text-[#68677A]">
              <span className="font-semibold text-[#25243A]">Required:</span>{' '}
              {job.required_skills.join(', ') || 'None specified'}
            </p>
            <p className="mt-2 text-xs text-[#68677A]">
              <span className="font-semibold text-[#25243A]">Preferred:</span>{' '}
              {job.preferred_skills.join(', ') || 'None specified'}
            </p>
            <p className="mt-3 text-xs text-[#68677A]">
              <span className="font-semibold text-[#25243A]">Hiring Stages:</span>{' '}
              {job.application_stages.join(' → ') || 'Check original listing'}
            </p>
          </section>
        </div>

        {/* Deterministic Eligibility & Fit Breakdown */}
        {job.match && (
          <section className="grid gap-6 border-t border-[#E4E2ED] pt-5 md:grid-cols-2">
            <div>
              <div className="mb-2 flex items-center justify-between">
                <h3 className="text-sm font-semibold text-[#25243A]">Deterministic Eligibility Checks</h3>
                <button
                  onClick={handleRecalc}
                  disabled={busyAction !== null}
                  className="inline-flex items-center gap-1 text-xs font-medium text-[#898AC4] hover:underline"
                >
                  <RefreshCw className={`h-3 w-3 ${busyAction === 'recalc' ? 'animate-spin' : ''}`} />
                  Recalculate
                </button>
              </div>
              <div className="space-y-2.5">
                {job.match.eligibility_checks.map((c) => {
                  const meta = eligibilityMeta(c.status);
                  const Icon = meta.Icon;
                  return (
                    <div key={c.criterion} className="border-b border-[#E4E2ED] pb-2 text-xs">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-medium text-[#25243A]">{c.criterion}</span>
                        <span className={`inline-flex items-center gap-1 font-medium ${meta.color}`}>
                          <Icon className="h-3.5 w-3.5" />
                          {meta.label}
                        </span>
                      </div>
                      <p className="mt-0.5 text-[#68677A]">{c.detail}</p>
                    </div>
                  );
                })}
              </div>
              <p className="mt-3 text-xs text-[#68677A]">{job.match.explanation}</p>
            </div>

            <div>
              <h3 className="mb-2 text-sm font-semibold text-[#25243A]">Fit Score Breakdown</h3>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={chartData} layout="vertical" margin={{ left: 16, right: 16, top: 4, bottom: 4 }}>
                    <XAxis type="number" domain={[0, 100]} tick={{ fontSize: 11, fill: '#68677A' }} />
                    <YAxis type="category" dataKey="name" width={92} tick={{ fontSize: 11, fill: '#25243A' }} />
                    <Tooltip
                      contentStyle={{ background: '#FFFFFF', border: '1px solid #E4E2ED', borderRadius: 8, fontSize: 12 }}
                    />
                    <Bar dataKey="score" radius={[0, 4, 4, 0]}>
                      {chartData.map((entry, idx) => (
                        <Cell key={idx} fill={entry.score >= 75 ? '#898AC4' : '#A2AADB'} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
              {job.match.strengths.length > 0 && (
                <p className="mt-2 text-xs text-[#27845B]">
                  <span className="font-semibold">Strengths:</span> {job.match.strengths.join(' · ')}
                </p>
              )}
              {job.match.skill_gaps.length > 0 && (
                <p className="mt-1.5 text-xs text-[#C58B37]">
                  <span className="font-semibold">Gaps / Verify:</span> {job.match.skill_gaps.join(' · ')}
                </p>
              )}
            </div>
          </section>
        )}

        {/* Evidence-Backed AI Analysis */}
        <section className="border-t border-[#E4E2ED] pt-5">
          <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
            <h3 className="text-sm font-semibold text-[#25243A]">Evidence-Backed Requirement Extraction</h3>
            <div className="flex flex-wrap items-center gap-2">
              <button
                onClick={handleAnalyze}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#A2AADB] px-3 py-1.5 text-xs font-medium text-[#25243A] transition-colors hover:bg-[#C0C9EE]/30 disabled:opacity-60"
              >
                {busyAction === 'analyze' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5 text-[#898AC4]" />}
                Re-analyze with Gemini
              </button>
              <button
                onClick={() => handleGenerate('resume')}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB] disabled:opacity-60"
              >
                {busyAction === 'resume' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileText className="h-3.5 w-3.5" />}
                Tailored Resume ({langTab.toUpperCase()})
              </button>
              <button
                onClick={() => handleGenerate('cover_letter')}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB] disabled:opacity-60"
              >
                {busyAction === 'cover_letter' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileText className="h-3.5 w-3.5" />}
                Cover Letter ({langTab.toUpperCase()})
              </button>
              <button
                onClick={async () => {
                  setBusyAction('interview');
                  try {
                    const res = await api.careerAssistant(
                      `Generate 4 practice technical & behavioral interview questions (plus brief 志望動機/自己紹介 structure tips) for ${job.title} at ${job.company_name}. Clearly mark them as practice questions.`,
                      job.id
                    );
                    setGeneratedPreview({ title: `Practice Interview Prep — ${job.company_name}`, content: res.answer });
                  } catch (e) {
                    onNotify('error', (e as Error).message);
                  } finally {
                    setBusyAction(null);
                  }
                }}
                disabled={busyAction !== null}
                className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB] disabled:opacity-60"
              >
                {busyAction === 'interview' && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
                Practice Interview Prep
              </button>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead>
                <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                  <th className="py-2 pr-3 font-medium">Class</th>
                  <th className="py-2 pr-3 font-medium">Requirement</th>
                  <th className="py-2 pr-3 font-medium">Original Evidence</th>
                  <th className="py-2 text-right font-medium">Confidence</th>
                </tr>
              </thead>
              <tbody>
                {job.requirements.map((req, i) => (
                  <tr key={i} className="border-b border-[#E4E2ED] align-top">
                    <td className="py-2.5 pr-3 font-medium text-[#25243A]">{humanize(req.classification)}</td>
                    <td className="py-2.5 pr-3 text-[#25243A]">{req.extracted_requirement}</td>
                    <td className="py-2.5 pr-3 text-[#68677A]">
                      {req.original_text}
                      {req.supporting_evidence ? ` — ${req.supporting_evidence}` : ''}
                    </td>
                    <td className="py-2.5 text-right font-mono tabular-nums text-[#68677A]">
                      {Math.round(req.confidence * 100)}%
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>

        {/* Company Intelligence & Japanese Glossary */}
        <section className="grid gap-4 border-t border-[#E4E2ED] pt-5 md:grid-cols-2">
          <div className="rounded-xl bg-[#FFF2E0]/50 p-4 text-xs">
            <h4 className="font-semibold text-[#25243A]">Company Intelligence (Sourced Metadata)</h4>
            <dl className="mt-2 space-y-1.5 text-[#68677A]">
              <div className="flex justify-between gap-2"><dt>Employer</dt><dd className="font-medium text-[#25243A]">{job.company_name}</dd></div>
              <div className="flex justify-between gap-2"><dt>Location</dt><dd className="text-[#25243A]">{job.location} ({humanize(job.work_style)})</dd></div>
              <div className="flex justify-between gap-2"><dt>Source</dt><dd className="text-[#25243A]">{job.source_name}</dd></div>
              <div className="flex justify-between gap-2"><dt>Visa Policy</dt><dd className="text-[#25243A]">{humanize(job.visa_sponsorship)} (never inferred)</dd></div>
            </dl>
          </div>
          <div className="rounded-xl bg-[#C0C9EE]/25 p-4 text-xs">
            <h4 className="font-semibold text-[#25243A]">Japanese Terms Reference</h4>
            <div className="mt-2 grid grid-cols-2 gap-x-3 gap-y-1.5 text-[#25243A]">
              <span><strong>必須要件:</strong> Mandatory reqs</span>
              <span><strong>尚可:</strong> Preferred / bonus</span>
              <span><strong>新卒採用:</strong> New graduate track</span>
              <span><strong>未経験歓迎:</strong> Training provided</span>
              <span><strong>正社員:</strong> Permanent full-time</span>
              <span><strong>試用期間:</strong> Probation period</span>
            </div>
          </div>
        </section>

        {generatedPreview && (
          <section className="rounded-xl border border-[#A2AADB] bg-[#FFF2E0]/50 p-4">
            <h4 className="text-sm font-semibold text-[#25243A]">{generatedPreview.title}</h4>
            <pre className="mt-2 max-h-64 overflow-y-auto whitespace-pre-wrap font-sans text-xs leading-relaxed text-[#25243A]">
              {generatedPreview.content}
            </pre>
          </section>
        )}
      </div>
    </ModalShell>
  );
};
