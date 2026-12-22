import React, { useEffect, useState } from 'react';
import { CheckCircle2, Plus, Save, Trash2 } from 'lucide-react';
import { api } from '../services/api';
import type { CandidateProfile, SystemSettings } from '../types';
import { ErrorNotice, LoadingBlock, humanize } from '../components/ui';

interface ProfilePreferencesPageProps {
  section: 'profile' | 'preferences';
  onSaved: () => void;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
}

export const ProfilePreferencesPage: React.FC<ProfilePreferencesPageProps> = ({
  section,
  onSaved,
  onNotify,
}) => {
  const [profile, setProfile] = useState<CandidateProfile | null>(null);
  const [completion, setCompletion] = useState(0);
  const [settings, setSettings] = useState<SystemSettings | null>(null);
  const [newSkill, setNewSkill] = useState('');
  const [newSkillCat, setNewSkillCat] = useState('Programming Languages');
  const [newEdu, setNewEdu] = useState({ institution: '', degree: '', major: '', start_date: '', graduation_date: '', gpa_or_percentage: '' });
  const [newExp, setNewExp] = useState({ company: '', position: '', start_date: '', end_date: '', responsibilities: '', achievements: '' });
  const [newProj, setNewProj] = useState({ title: '', role: '', description: '', technologies: '', project_url: '' });
  const [newLang, setNewLang] = useState({ language: '', proficiency: 'conversational', jlpt_level: '', certification: '' });
  const [newAns, setNewAns] = useState({ question_text: '', answer_text: '', language: 'en' });
  const [childBusy, setChildBusy] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [pRes, sRes] = await Promise.all([api.getProfile(), api.getSettings()]);
      setProfile(pRes.profile);
      setCompletion(pRes.completion_percent);
      setSettings(sRes.settings);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSaveProfile = async () => {
    if (!profile) return;
    setSaving(true);
    try {
      const res = await api.updateProfile(profile);
      setProfile(res.profile);
      setCompletion(res.completion_percent);
      onSaved();
      onNotify('success', 'Candidate profile saved and all job matches recalculated.');
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleChildAdd = async (
    section: 'education' | 'experiences' | 'skills' | 'projects' | 'languages' | 'answers',
    item: Record<string, unknown>,
    label: string,
    reset: () => void
  ) => {
    setChildBusy(true);
    try {
      const res = await api.profileChildCreate(section, item);
      setProfile(res.profile);
      setCompletion(res.completion_percent);
      reset();
      onSaved();
      onNotify('success', `Added ${label} and recalculated job matches.`);
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setChildBusy(false);
    }
  };

  const handleChildDelete = async (
    section: 'education' | 'experiences' | 'skills' | 'projects' | 'languages' | 'answers',
    id: string,
    label: string
  ) => {
    setChildBusy(true);
    try {
      const res = await api.profileChildDelete(section, id);
      setProfile(res.profile);
      setCompletion(res.completion_percent);
      onSaved();
      onNotify('info', `Removed ${label} and recalculated job matches.`);
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setChildBusy(false);
    }
  };

  const handleSavePreferences = async () => {
    if (!profile || !settings) return;
    setSaving(true);
    try {
      await api.updateProfile({ preferences: profile.preferences, preferred_jp_locations: profile.preferred_jp_locations });
      await api.updateSettings({ scoring_weights: settings.scoring_weights });
      onSaved();
      onNotify('success', 'Job preferences & scoring weights updated. Matches recalculated.');
    } catch (e) {
      onNotify('error', (e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  if (loading && !profile) return <LoadingBlock label="Loading candidate profile..." />;
  if (error && !profile) return <ErrorNotice message={error} onRetry={load} />;
  if (!profile || !settings) return null;

  if (section === 'preferences') {
    const weights = settings.scoring_weights || {};
    return (
      <div className="space-y-6">
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold text-[#25243A]">Japan Career & Search Preferences</h2>
              <p className="text-xs text-[#68677A]">Controls match alignment and recommendation ranking.</p>
            </div>
            <button
              onClick={handleSavePreferences}
              disabled={saving}
              className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
            >
              <Save className="h-3.5 w-3.5" />
              {saving ? 'Saving...' : 'Save Preferences'}
            </button>
          </div>
          <div className="grid gap-4 md:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs font-medium text-[#25243A]">Desired Job Titles (comma separated)</label>
              <input
                type="text"
                value={profile.preferences.desired_titles.join(', ')}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    preferences: { ...profile.preferences, desired_titles: e.target.value.split(',').map((s) => s.trim()).filter(Boolean) },
                  })
                }
                className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#25243A]">Preferred Locations (comma separated)</label>
              <input
                type="text"
                value={profile.preferred_jp_locations.join(', ')}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    preferred_jp_locations: e.target.value.split(',').map((s) => s.trim()).filter(Boolean),
                  })
                }
                className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#25243A]">Minimum Annual Salary (JPY)</label>
              <input
                type="number"
                value={profile.preferences.min_salary_jpy}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    preferences: { ...profile.preferences, min_salary_jpy: Number(e.target.value || 0) },
                  })
                }
                className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 font-mono text-sm"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs font-medium text-[#25243A]">Preferred Max JLPT Requirement</label>
              <select
                value={profile.preferences.max_jlpt_required}
                onChange={(e) =>
                  setProfile({
                    ...profile,
                    preferences: { ...profile.preferences, max_jlpt_required: e.target.value },
                  })
                }
                className="w-full rounded-lg border border-[#E4E2ED] bg-white px-3 py-2 text-sm"
              >
                <option value="None">No Japanese Only</option>
                <option value="N3">Up to JLPT N3</option>
                <option value="N2">Up to JLPT N2</option>
                <option value="N1">Up to JLPT N1</option>
              </select>
            </div>
          </div>
        </section>

        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="text-base font-semibold text-[#25243A]">Configurable Fit-Scoring Weights</h3>
          <p className="mb-5 text-xs text-[#68677A]">
            Adjust how KAGERO NEX weighs each factor (normalized automatically). Failed mandatory eligibility checks still override numeric fit scores.
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            {Object.entries(weights).map(([key, val]) => (
              <div key={key} className="space-y-1.5">
                <div className="flex justify-between text-xs">
                  <span className="font-medium text-[#25243A]">{humanize(key)}</span>
                  <span className="font-mono tabular-nums text-[#68677A]">{Math.round(Number(val) * 100)}%</span>
                </div>
                <input
                  type="range"
                  min={0}
                  max={0.6}
                  step={0.05}
                  value={Number(val)}
                  onChange={(e) =>
                    setSettings({
                      ...settings,
                      scoring_weights: { ...weights, [key]: Number(e.target.value) },
                    })
                  }
                  className="w-full accent-[#898AC4]"
                />
              </div>
            ))}
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Completion Header */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-2 text-xs text-[#27845B]">
              <CheckCircle2 className="h-4 w-4" />
              <span className="font-medium">Verified Candidate Facts · Profile {completion}% complete</span>
            </div>
            <div className="mt-2 h-2 w-full max-w-md overflow-hidden rounded-full bg-[#C0C9EE]/50">
              <div className="h-full bg-[#898AC4] transition-all" style={{ width: `${completion}%` }} />
            </div>
          </div>
          <button
            onClick={handleSaveProfile}
            disabled={saving}
            className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
          >
            <Save className="h-3.5 w-3.5" />
            {saving ? 'Saving...' : 'Save & Recalculate Matches'}
          </button>
        </div>
      </section>

      {/* Personal & Japan Employment */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
        <h2 className="mb-4 text-base font-semibold text-[#25243A]">Personal & Japan Work Authorization</h2>
        <div className="grid gap-4 md:grid-cols-3">
          {(
            [
              ['Full Name', 'full_name'],
              ['Email', 'email'],
              ['Phone', 'phone'],
              ['Country', 'country'],
              ['Current Location', 'current_location'],
              ['Nationality', 'nationality'],
              ['Work Authorization', 'work_authorization'],
              ['Visa Status', 'visa_status'],
              ['Portfolio URL', 'portfolio_url'],
              ['LinkedIn URL', 'linkedin_url'],
              ['GitHub URL', 'github_url'],
            ] as const
          ).map(([label, field]) => (
            <div key={field}>
              <label className="mb-1 block text-xs font-medium text-[#25243A]">{label}</label>
              <input
                type="text"
                value={(profile[field] as string) || ''}
                onChange={(e) => setProfile({ ...profile, [field]: e.target.value })}
                className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 text-xs text-[#25243A]"
              />
            </div>
          ))}
        </div>
        <div className="mt-4">
          <label className="mb-1 block text-xs font-medium text-[#25243A]">Professional Headline / Career Objective</label>
          <input
            type="text"
            value={profile.headline}
            onChange={(e) => setProfile({ ...profile, headline: e.target.value })}
            className="w-full rounded-lg border border-[#E4E2ED] px-3 py-2 text-xs text-[#25243A]"
          />
        </div>
        <div className="mt-4 flex flex-wrap gap-6 text-xs">
          <label className="inline-flex items-center gap-2 text-[#25243A]">
            <input
              type="checkbox"
              checked={profile.requires_sponsorship}
              onChange={(e) => setProfile({ ...profile, requires_sponsorship: e.target.checked })}
              className="accent-[#898AC4]"
            />
            Requires Japan visa sponsorship
          </label>
          <label className="inline-flex items-center gap-2 text-[#25243A]">
            <input
              type="checkbox"
              checked={profile.willing_to_relocate}
              onChange={(e) => setProfile({ ...profile, willing_to_relocate: e.target.checked })}
              className="accent-[#898AC4]"
            />
            Willing to relocate to Japan
          </label>
          <select
            value={profile.career_stage}
            onChange={(e) => setProfile({ ...profile, career_stage: e.target.value })}
            className="rounded-lg border border-[#E4E2ED] bg-white px-3 py-1.5 text-xs"
          >
            <option value="new_graduate">New Graduate (新卒)</option>
            <option value="early_career">Early Career (1–3 yrs)</option>
            <option value="experienced">Experienced</option>
          </select>
        </div>
      </section>

      {/* Skills */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
        <h2 className="mb-3 text-base font-semibold text-[#25243A]">Verified Technical Skills ({profile.skills.length})</h2>
        <div className="mb-4 flex flex-wrap gap-2">
          <input
            type="text"
            value={newSkill}
            onChange={(e) => setNewSkill(e.target.value)}
            placeholder="Add skill (e.g. Kubernetes, ROS2)..."
            className="rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs"
          />
          <select
            value={newSkillCat}
            onChange={(e) => setNewSkillCat(e.target.value)}
            className="rounded-lg border border-[#E4E2ED] bg-white px-3 py-1.5 text-xs"
          >
            <option>Programming Languages</option>
            <option>Frameworks</option>
            <option>AI / ML</option>
            <option>Cloud</option>
            <option>Databases</option>
            <option>DevOps</option>
            <option>IoT & Embedded</option>
          </select>
          <button
            disabled={childBusy}
            onClick={() => {
              if (!newSkill.trim()) return;
              handleChildAdd(
                'skills',
                { category: newSkillCat, name: newSkill.trim(), proficiency: 'intermediate', years: 1, verified: true },
                newSkill.trim(),
                () => setNewSkill('')
              );
            }}
            className="inline-flex items-center gap-1 whitespace-nowrap rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Skill
          </button>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="py-2 pr-3 font-medium">Skill</th>
                <th className="py-2 pr-3 font-medium">Category</th>
                <th className="py-2 pr-3 font-medium">Proficiency</th>
                <th className="py-2 text-right font-medium">Remove</th>
              </tr>
            </thead>
            <tbody>
              {profile.skills.map((s) => (
                <tr key={s.id} className="border-b border-[#E4E2ED] last:border-b-0">
                  <td className="py-2 pr-3 font-medium text-[#25243A]">{s.name}</td>
                  <td className="py-2 pr-3 text-[#68677A]">{s.category}</td>
                  <td className="py-2 pr-3 text-[#68677A]">{humanize(s.proficiency)}</td>
                  <td className="py-2 text-right">
                    <button
                      disabled={childBusy}
                      onClick={() => handleChildDelete('skills', s.id, s.name)}
                      className="text-[#68677A] hover:text-[#C65B62]"
                      aria-label={`Remove ${s.name}`}
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* Languages & Education */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Language Proficiency & JLPT ({profile.languages.length})</h3>
          {profile.languages.map((l, idx) => (
            <div key={l.id} className="mb-3 grid grid-cols-[1fr_1fr_1fr_auto] items-center gap-2 border-b border-[#E4E2ED] pb-3 last:border-b-0">
              <input
                value={l.language}
                onChange={(e) => {
                  const next = [...profile.languages];
                  next[idx] = { ...l, language: e.target.value };
                  setProfile({ ...profile, languages: next });
                }}
                className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
              />
              <input
                value={l.jlpt_level || l.certification}
                placeholder="JLPT N2 / IELTS"
                onChange={(e) => {
                  const next = [...profile.languages];
                  if (l.language.toLowerCase().includes('japanese')) {
                    next[idx] = { ...l, jlpt_level: e.target.value, certification: `JLPT ${e.target.value}` };
                  } else {
                    next[idx] = { ...l, certification: e.target.value };
                  }
                  setProfile({ ...profile, languages: next });
                }}
                className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
              />
              <input
                value={l.proficiency}
                onChange={(e) => {
                  const next = [...profile.languages];
                  next[idx] = { ...l, proficiency: e.target.value };
                  setProfile({ ...profile, languages: next });
                }}
                className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
              />
              <button
                disabled={childBusy}
                onClick={() => handleChildDelete('languages', l.id, l.language)}
                className="p-1 text-[#68677A] hover:text-[#C65B62]"
                aria-label={`Remove ${l.language}`}
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
          <div className="mt-4 grid gap-2 border-t border-[#E4E2ED] pt-3 sm:grid-cols-2">
            <input
              placeholder="Language (e.g. Japanese)"
              value={newLang.language}
              onChange={(e) => setNewLang({ ...newLang, language: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="JLPT level (e.g. N3)"
              value={newLang.jlpt_level}
              onChange={(e) => setNewLang({ ...newLang, jlpt_level: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Proficiency (e.g. business)"
              value={newLang.proficiency}
              onChange={(e) => setNewLang({ ...newLang, proficiency: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <button
              disabled={childBusy || !newLang.language.trim()}
              onClick={() =>
                handleChildAdd(
                  'languages',
                  {
                    language: newLang.language.trim(),
                    proficiency: newLang.proficiency.trim() || 'conversational',
                    jlpt_level: newLang.jlpt_level.trim(),
                    certification: newLang.jlpt_level.trim() ? `JLPT ${newLang.jlpt_level.trim()}` : newLang.certification.trim(),
                    verified: true,
                  },
                  newLang.language.trim(),
                  () => setNewLang({ language: '', proficiency: 'conversational', jlpt_level: '', certification: '' })
                )
              }
              className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Language
            </button>
          </div>
        </section>

        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Education ({profile.educations.length})</h3>
          <div className="space-y-2.5">
            {profile.educations.map((ed) => (
              <div key={ed.id} className="flex items-start justify-between gap-2 border-b border-[#E4E2ED] pb-2.5 text-xs last:border-b-0">
                <div>
                  <div className="font-semibold text-[#25243A]">{ed.degree} — {ed.major}</div>
                  <div className="text-[#68677A]">{ed.institution} · {ed.start_date} – {ed.graduation_date} · GPA {ed.gpa_or_percentage}</div>
                </div>
                <button
                  disabled={childBusy}
                  onClick={() => handleChildDelete('education', ed.id, ed.degree)}
                  className="shrink-0 p-1 text-[#68677A] hover:text-[#C65B62]"
                  aria-label={`Remove ${ed.degree}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
          <div className="mt-4 grid gap-2 border-t border-[#E4E2ED] pt-3 sm:grid-cols-2">
            <input
              placeholder="Institution"
              value={newEdu.institution}
              onChange={(e) => setNewEdu({ ...newEdu, institution: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Degree (e.g. B.Tech)"
              value={newEdu.degree}
              onChange={(e) => setNewEdu({ ...newEdu, degree: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Major"
              value={newEdu.major}
              onChange={(e) => setNewEdu({ ...newEdu, major: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="GPA / %"
              value={newEdu.gpa_or_percentage}
              onChange={(e) => setNewEdu({ ...newEdu, gpa_or_percentage: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Start (e.g. 2022)"
              value={newEdu.start_date}
              onChange={(e) => setNewEdu({ ...newEdu, start_date: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Graduation (e.g. 2026)"
              value={newEdu.graduation_date}
              onChange={(e) => setNewEdu({ ...newEdu, graduation_date: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <button
              disabled={childBusy || !newEdu.institution.trim() || !newEdu.degree.trim()}
              onClick={() =>
                handleChildAdd(
                  'education',
                  { ...newEdu, verified: true },
                  newEdu.degree.trim(),
                  () => setNewEdu({ institution: '', degree: '', major: '', start_date: '', graduation_date: '', gpa_or_percentage: '' })
                )
              }
              className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60 sm:col-span-2"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Education
            </button>
          </div>
        </section>
      </div>

      {/* Experience & Projects */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Work & Internship Experience ({profile.experiences.length})</h3>
          <div className="space-y-3">
            {profile.experiences.map((ex) => (
              <div key={ex.id} className="flex items-start justify-between gap-2 border-b border-[#E4E2ED] pb-2.5 text-xs last:border-b-0">
                <div>
                  <div className="font-semibold text-[#25243A]">{ex.position} · {ex.company}</div>
                  <div className="font-mono text-[11px] text-[#68677A]">{ex.start_date} – {ex.end_date || 'Present'}</div>
                  <p className="mt-1 text-[#68677A]">{ex.responsibilities}</p>
                </div>
                <button
                  disabled={childBusy}
                  onClick={() => handleChildDelete('experiences', ex.id, ex.company)}
                  className="shrink-0 p-1 text-[#68677A] hover:text-[#C65B62]"
                  aria-label={`Remove ${ex.company}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
            {profile.experiences.length === 0 && <p className="text-xs text-[#68677A]">No experience entries recorded yet.</p>}
          </div>
          <div className="mt-4 grid gap-2 border-t border-[#E4E2ED] pt-3 sm:grid-cols-2">
            <input
              placeholder="Company"
              value={newExp.company}
              onChange={(e) => setNewExp({ ...newExp, company: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Position"
              value={newExp.position}
              onChange={(e) => setNewExp({ ...newExp, position: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Start (e.g. 2025-05)"
              value={newExp.start_date}
              onChange={(e) => setNewExp({ ...newExp, start_date: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="End (or Present)"
              value={newExp.end_date}
              onChange={(e) => setNewExp({ ...newExp, end_date: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Key responsibilities"
              value={newExp.responsibilities}
              onChange={(e) => setNewExp({ ...newExp, responsibilities: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs sm:col-span-2"
            />
            <input
              placeholder="Measurable achievements (optional)"
              value={newExp.achievements}
              onChange={(e) => setNewExp({ ...newExp, achievements: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs sm:col-span-2"
            />
            <button
              disabled={childBusy || !newExp.company.trim() || !newExp.position.trim()}
              onClick={() =>
                handleChildAdd(
                  'experiences',
                  { ...newExp, technologies: [], verified: true },
                  newExp.position.trim(),
                  () => setNewExp({ company: '', position: '', start_date: '', end_date: '', responsibilities: '', achievements: '' })
                )
              }
              className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60 sm:col-span-2"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Experience
            </button>
          </div>
        </section>

        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Projects ({profile.projects.length})</h3>
          <div className="space-y-3">
            {profile.projects.map((p) => (
              <div key={p.id} className="flex items-start justify-between gap-2 border-b border-[#E4E2ED] pb-2.5 text-xs last:border-b-0">
                <div>
                  <div className="font-semibold text-[#25243A]">{p.title}{p.role ? ` · ${p.role}` : ''}</div>
                  <p className="mt-0.5 text-[#68677A]">{p.description}</p>
                  {p.technologies?.length > 0 && (
                    <div className="mt-1 font-mono text-[11px] text-[#898AC4]">{p.technologies.join(', ')}</div>
                  )}
                </div>
                <button
                  disabled={childBusy}
                  onClick={() => handleChildDelete('projects', p.id, p.title)}
                  className="shrink-0 p-1 text-[#68677A] hover:text-[#C65B62]"
                  aria-label={`Remove ${p.title}`}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </div>
            ))}
          </div>
          <div className="mt-4 grid gap-2 border-t border-[#E4E2ED] pt-3 sm:grid-cols-2">
            <input
              placeholder="Project title"
              value={newProj.title}
              onChange={(e) => setNewProj({ ...newProj, title: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Role (e.g. Lead Engineer)"
              value={newProj.role}
              onChange={(e) => setNewProj({ ...newProj, role: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Description"
              value={newProj.description}
              onChange={(e) => setNewProj({ ...newProj, description: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs sm:col-span-2"
            />
            <input
              placeholder="Technologies (comma separated)"
              value={newProj.technologies}
              onChange={(e) => setNewProj({ ...newProj, technologies: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <input
              placeholder="Project URL (optional)"
              value={newProj.project_url}
              onChange={(e) => setNewProj({ ...newProj, project_url: e.target.value })}
              className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
            />
            <button
              disabled={childBusy || !newProj.title.trim()}
              onClick={() =>
                handleChildAdd(
                  'projects',
                  {
                    title: newProj.title.trim(),
                    role: newProj.role.trim(),
                    description: newProj.description.trim(),
                    technologies: newProj.technologies.split(',').map((t) => t.trim()).filter(Boolean),
                    achievements: '',
                    project_url: newProj.project_url.trim(),
                    verified: true,
                  },
                  newProj.title.trim(),
                  () => setNewProj({ title: '', role: '', description: '', technologies: '', project_url: '' })
                )
              }
              className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60 sm:col-span-2"
            >
              <Plus className="h-3.5 w-3.5" />
              Add Project
            </button>
          </div>
        </section>
      </div>

      {/* Saved Application Answers */}
      <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
        <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Saved Application Answers ({profile.answers.length})</h3>
        <div className="space-y-3">
          {profile.answers.map((ans) => (
            <div key={ans.id} className="flex items-start justify-between gap-3 border-b border-[#E4E2ED] pb-3 text-xs last:border-b-0">
              <div className="min-w-0 flex-1">
                <div className="font-semibold text-[#25243A]">
                  {ans.question_text}
                  <span className="ml-2 font-mono text-[11px] font-normal text-[#68677A] uppercase">{ans.language}</span>
                </div>
                <p className="mt-1 text-[#68677A]">{ans.answer_text}</p>
              </div>
              <button
                disabled={childBusy}
                onClick={() => handleChildDelete('answers', ans.id, 'saved answer')}
                className="shrink-0 p-1 text-[#68677A] hover:text-[#C65B62]"
                aria-label="Remove saved answer"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
        <div className="mt-4 grid gap-2 border-t border-[#E4E2ED] pt-3 sm:grid-cols-[1fr_auto]">
          <input
            placeholder="Application question (e.g. Why do you want to work in Japan?)"
            value={newAns.question_text}
            onChange={(e) => setNewAns({ ...newAns, question_text: e.target.value })}
            className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs"
          />
          <select
            value={newAns.language}
            onChange={(e) => setNewAns({ ...newAns, language: e.target.value })}
            className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-1.5 text-xs"
          >
            <option value="en">EN</option>
            <option value="ja">JA</option>
          </select>
          <textarea
            rows={2}
            placeholder="Verified answer grounded in your real background"
            value={newAns.answer_text}
            onChange={(e) => setNewAns({ ...newAns, answer_text: e.target.value })}
            className="rounded-lg border border-[#E4E2ED] px-2.5 py-1.5 text-xs sm:col-span-2"
          />
          <button
            disabled={childBusy || !newAns.question_text.trim() || !newAns.answer_text.trim()}
            onClick={() =>
              handleChildAdd(
                'answers',
                {
                  question_key: newAns.question_text.trim().toLowerCase().slice(0, 40).replace(/\W+/g, '_'),
                  question_text: newAns.question_text.trim(),
                  answer_text: newAns.answer_text.trim(),
                  language: newAns.language,
                  verified: true,
                  is_sensitive: false,
                },
                'saved answer',
                () => setNewAns({ question_text: '', answer_text: '', language: 'en' })
              )
            }
            className="inline-flex items-center justify-center gap-1 whitespace-nowrap rounded-lg bg-[#C0C9EE] px-4 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60 sm:col-span-2 sm:w-fit"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Saved Answer
          </button>
        </div>
      </section>
    </div>
  );
};
