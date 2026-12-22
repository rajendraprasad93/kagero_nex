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
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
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
            className="inline-flex items-center gap-1.5 rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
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
          <label className="mb-1 block text-xs font-medium text-[#25243A]">Professional Headline</label>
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
            onClick={() => {
              if (!newSkill.trim()) return;
              setProfile({
                ...profile,
                skills: [
                  ...profile.skills,
                  { id: `sk-${Date.now()}`, category: newSkillCat, name: newSkill.trim(), proficiency: 'intermediate', years: 1, verified: true },
                ],
              });
              setNewSkill('');
            }}
            className="inline-flex items-center gap-1 rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB]"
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
                      onClick={() => setProfile({ ...profile, skills: profile.skills.filter((x) => x.id !== s.id) })}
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

      {/* Languages & Education & Projects */}
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Language Proficiency & JLPT</h3>
          {profile.languages.map((l, idx) => (
            <div key={l.id} className="mb-3 grid grid-cols-3 gap-2 border-b border-[#E4E2ED] pb-3 last:border-b-0">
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
            </div>
          ))}
        </section>

        <section className="rounded-xl border border-[#E4E2ED] bg-white p-6">
          <h3 className="mb-3 text-sm font-semibold text-[#25243A]">Education & Projects</h3>
          {profile.educations.map((ed) => (
            <div key={ed.id} className="mb-3 border-b border-[#E4E2ED] pb-2.5 text-xs">
              <div className="font-semibold text-[#25243A]">{ed.degree} — {ed.major}</div>
              <div className="text-[#68677A]">{ed.institution} · {ed.start_date} – {ed.graduation_date} · GPA {ed.gpa_or_percentage}</div>
            </div>
          ))}
          {profile.projects.map((p) => (
            <div key={p.id} className="mb-2 border-b border-[#E4E2ED] pb-2.5 text-xs last:border-b-0">
              <div className="font-semibold text-[#25243A]">{p.title}</div>
              <p className="mt-0.5 text-[#68677A]">{p.description}</p>
            </div>
          ))}
        </section>
      </div>
    </div>
  );
};
