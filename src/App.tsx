/**
 * @license
 * SPDX-License-Identifier: Apache-2.0
 */

import React, { useEffect, useState } from 'react';
import {
  LayoutDashboard,
  Compass,
  Sparkles,
  Bookmark,
  Briefcase,
  Bot,
  User,
  FileText,
  SlidersHorizontal,
  Bell,
  Settings,
  Search,
  PanelLeftClose,
  PanelLeftOpen,
  Menu,
  X,
  MessageSquareText,
} from 'lucide-react';
import { api } from './services/api';
import type { Job, NavPage } from './types';
import { DashboardPage } from './pages/DashboardPage';
import { JobsPages } from './pages/JobsPages';
import { ApplicationsPage } from './pages/ApplicationsPage';
import { AutomationPage } from './pages/AutomationPage';
import { ProfilePreferencesPage } from './pages/ProfilePreferencesPage';
import { DocumentsPage } from './pages/DocumentsPage';
import { NotificationsSettingsPage } from './pages/NotificationsSettingsPage';
import { JobDetailModal } from './components/JobDetailModal';
import { ModalShell, formatDate, humanize } from './components/ui';

const NAV_ITEMS: Array<{ id: NavPage; label: string; Icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'dashboard', label: 'Dashboard', Icon: LayoutDashboard },
  { id: 'discover', label: 'Discover Jobs', Icon: Compass },
  { id: 'recommended', label: 'Recommended Jobs', Icon: Sparkles },
  { id: 'saved', label: 'Saved Jobs', Icon: Bookmark },
  { id: 'applications', label: 'My Applications', Icon: Briefcase },
  { id: 'automation', label: 'AI Agent Centre', Icon: Bot },
  { id: 'profile', label: 'My Profile', Icon: User },
  { id: 'documents', label: 'My Documents', Icon: FileText },
  { id: 'preferences', label: 'Job Preferences', Icon: SlidersHorizontal },
  { id: 'notifications', label: 'Notifications', Icon: Bell },
  { id: 'settings', label: 'Settings', Icon: Settings },
];

const EMBLEM_SRC = '/src/assets/images/kagero_emblem_1797935787758.jpg';
const AVATAR_SRC = '/src/assets/images/candidate_avatar_1797935784502.jpg';

export default function App() {
  const [page, setPage] = useState<NavPage>('dashboard');
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [globalQuery, setGlobalQuery] = useState('');
  const [unreadCount, setUnreadCount] = useState(0);
  const [activeJob, setActiveJob] = useState<Job | null>(null);
  const [selectedAppId, setSelectedAppId] = useState<string | null>(null);
  const [applyingJobId, setApplyingJobId] = useState<string | null>(null);
  const [refreshSignal, setRefreshSignal] = useState(0);
  const [toast, setToast] = useState<{ kind: 'success' | 'error' | 'info'; message: string } | null>(null);
  const [avatarFailed, setAvatarFailed] = useState(false);
  const [emblemFailed, setEmblemFailed] = useState(false);
  const [assistantOpen, setAssistantOpen] = useState(false);
  const [assistantTab, setAssistantTab] = useState<'ask' | 'glossary'>('ask');
  const [assistantQ, setAssistantQ] = useState('');
  const [assistantBusy, setAssistantBusy] = useState(false);
  const [assistantReply, setAssistantReply] = useState<{ status: string; answer: string; question: string; at: string; tools_used?: string[]; tool_results?: Array<{ tool_name: string; summary: string }> } | null>(null);
  const [glossaryItems, setGlossaryItems] = useState<Array<{ term: string; reading: string; meaning: string; context: string }>>([]);

  const openAssistant = async () => {
    setAssistantOpen(true);
    if (glossaryItems.length === 0) {
      api.glossary().then((r) => setGlossaryItems(r.items || [])).catch(() => undefined);
    }
  };

  const askAssistant = async (questionText?: string) => {
    const q = (questionText ?? assistantQ).trim();
    if (!q) return;
    setAssistantBusy(true);
    try {
      const res = await api.careerAssistant(q, activeJob?.id);
      setAssistantReply({
        status: res.status,
        answer: res.answer,
        question: q,
        at: new Date().toISOString(),
        tools_used: res.tools_used,
        tool_results: res.tool_results,
      });
      if (!questionText) setAssistantQ('');
    } catch (e) {
      notify('error', (e as Error).message);
    } finally {
      setAssistantBusy(false);
    }
  };

  const notify = (kind: 'success' | 'error' | 'info', message: string) => {
    setToast({ kind, message });
  };

  useEffect(() => {
    if (!toast) return;
    const t = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(t);
  }, [toast]);

  const refreshUnread = async () => {
    try {
      const res = await api.listNotifications();
      setUnreadCount((res.items || []).filter((n) => !n.is_read).length);
    } catch {
      // Quietly ignore initial unread check errors
    }
  };

  useEffect(() => {
    refreshUnread();
  }, [refreshSignal]);

  const bumpRefresh = () => setRefreshSignal((n) => n + 1);

  const handleNavigate = (next: NavPage) => {
    setPage(next);
    setMobileOpen(false);
  };

  const handleToggleSave = async (job: Job) => {
    try {
      const res = await api.saveJob(job.id, !job.is_saved);
      if (activeJob && activeJob.id === job.id) {
        setActiveJob({ ...activeJob, is_saved: res.is_saved });
      }
      bumpRefresh();
      notify('info', res.is_saved ? `Saved ${job.company_name}.` : `Removed ${job.company_name} from saved jobs.`);
    } catch (e) {
      notify('error', (e as Error).message);
    }
  };

  const handleApplyJob = async (job: Job) => {
    if (job.application_id) {
      setSelectedAppId(job.application_id);
      setActiveJob(null);
      handleNavigate('applications');
      return;
    }
    setApplyingJobId(job.id);
    try {
      const res = await api.startApplication(job.id);
      setActiveJob(null);
      setSelectedAppId(res.application.id);
      bumpRefresh();
      if (res.duplicate_prevented) {
        notify('info', `Existing application opened for ${job.company_name} (duplicate prevented).`);
      } else if (res.application.status === 'manual_action_required') {
        notify('info', `Manual Application Assistance prepared for ${job.company_name}.`);
      } else {
        notify('success', `Application workflow started for ${job.company_name}.`);
      }
      handleNavigate('applications');
    } catch (e) {
      notify('error', (e as Error).message);
    } finally {
      setApplyingJobId(null);
    }
  };

  const currentLabel = NAV_ITEMS.find((i) => i.id === page)?.label || 'Dashboard';

  const renderSidebarContent = () => (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between gap-2 px-4 py-5">
        <button onClick={() => handleNavigate('dashboard')} className="flex min-w-0 items-center gap-2.5 text-left">
          {!emblemFailed ? (
            <img
              src={EMBLEM_SRC}
              alt="KAGERO NEX"
              referrerPolicy="no-referrer"
              onError={() => setEmblemFailed(true)}
              className="h-8 w-8 shrink-0 rounded-lg object-cover"
            />
          ) : (
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-[#898AC4] font-mono text-xs font-bold text-white">
              KN
            </div>
          )}
          {!collapsed && (
            <span className="truncate font-display text-sm font-bold tracking-tight text-[#25243A] whitespace-nowrap">
              KAGERO NEX
            </span>
          )}
        </button>
        <button
          onClick={() => setCollapsed((c) => !c)}
          aria-label="Toggle sidebar"
          className="hidden rounded-lg p-1 text-[#68677A] hover:bg-[#C0C9EE]/50 hover:text-[#25243A] lg:block"
        >
          {collapsed ? <PanelLeftOpen className="h-4 w-4" /> : <PanelLeftClose className="h-4 w-4" />}
        </button>
      </div>

      <nav className="flex-1 space-y-0.5 overflow-y-auto px-3 pb-4">
        {NAV_ITEMS.map(({ id, label, Icon }) => {
          const active = page === id;
          return (
            <button
              key={id}
              onClick={() => handleNavigate(id)}
              title={collapsed ? label : undefined}
              className={`flex w-full items-center gap-3 rounded-lg px-3 py-2 text-xs font-medium whitespace-nowrap transition-colors ${
                active
                  ? 'bg-[#898AC4] text-white'
                  : 'text-[#25243A] hover:bg-[#C0C9EE]/60'
              }`}
            >
              <Icon className="h-4 w-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
              {!collapsed && id === 'notifications' && unreadCount > 0 && (
                <span
                  className={`ml-auto font-mono text-[11px] tabular-nums ${
                    active ? 'text-white' : 'text-[#898AC4]'
                  }`}
                >
                  {unreadCount}
                </span>
              )}
            </button>
          );
        })}
      </nav>

      {!collapsed && (
        <div className="border-t border-[#E4E2ED] px-4 py-3 text-[11px] text-[#68677A]">
          Find Beyond. Move Forward.
        </div>
      )}
    </div>
  );

  return (
    <div className="flex min-h-screen bg-[#FFF2E0] text-[#25243A]">
      {/* Desktop Sidebar */}
      <aside
        className={`hidden shrink-0 border-r border-[#E4E2ED] bg-[#FFFFFF] transition-all lg:block ${
          collapsed ? 'w-[72px]' : 'w-[248px]'
        }`}
      >
        <div className="sticky top-0 h-screen">{renderSidebarContent()}</div>
      </aside>

      {/* Mobile Drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-50 flex lg:hidden">
          <div className="fixed inset-0 bg-[#25243A]/40" onClick={() => setMobileOpen(false)} />
          <aside className="relative z-10 w-[260px] bg-white shadow-xl">
            <button
              onClick={() => setMobileOpen(false)}
              aria-label="Close navigation"
              className="absolute right-3 top-4 rounded-lg p-1.5 text-[#68677A]"
            >
              <X className="h-5 w-5" />
            </button>
            {renderSidebarContent()}
          </aside>
        </div>
      )}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        {/* Top Header */}
        <header className="sticky top-0 z-30 flex items-center justify-between gap-4 border-b border-[#E4E2ED] bg-white/95 px-5 py-3.5 backdrop-blur-sm">
          <div className="flex min-w-0 items-center gap-3">
            <button
              onClick={() => setMobileOpen(true)}
              aria-label="Open navigation"
              className="rounded-lg p-1.5 text-[#25243A] hover:bg-[#FFF2E0] lg:hidden"
            >
              <Menu className="h-5 w-5" />
            </button>
            <h1 className="truncate font-display text-lg font-semibold text-[#25243A] whitespace-nowrap">
              {currentLabel}
            </h1>
          </div>

          <div className="flex items-center gap-3">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleNavigate('discover');
              }}
              className="relative hidden sm:block"
            >
              <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#68677A]" />
              <input
                type="text"
                value={globalQuery}
                onChange={(e) => setGlobalQuery(e.target.value)}
                placeholder="Search jobs in Japan..."
                className="w-56 rounded-lg border border-[#E4E2ED] bg-[#FFF2E0]/40 py-1.5 pl-9 pr-3 text-xs text-[#25243A] placeholder-[#68677A] focus:border-[#898AC4] focus:outline-none md:w-72"
              />
            </form>

            <button
              onClick={openAssistant}
              className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-[#E4E2ED] bg-white px-3 py-1.5 text-xs font-medium text-[#25243A] transition-colors hover:border-[#A2AADB]"
            >
              <MessageSquareText className="h-4 w-4 text-[#898AC4]" />
              <span className="hidden md:inline">Career Assistant</span>
            </button>

            <button
              onClick={() => handleNavigate('notifications')}
              aria-label="Notifications"
              className="relative rounded-lg border border-[#E4E2ED] p-2 text-[#25243A] transition-colors hover:border-[#A2AADB]"
            >
              <Bell className="h-4 w-4" />
              {unreadCount > 0 && (
                <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#898AC4] px-1 font-mono text-[10px] font-semibold text-white">
                  {unreadCount}
                </span>
              )}
            </button>

            <button
              onClick={() => handleNavigate('profile')}
              title="Candidate Profile"
              className="flex shrink-0 items-center gap-2 rounded-lg p-1 hover:bg-[#FFF2E0]"
            >
              {!avatarFailed ? (
                <img
                  src={AVATAR_SRC}
                  alt="Arjun Nair"
                  referrerPolicy="no-referrer"
                  onError={() => setAvatarFailed(true)}
                  className="h-8 w-8 rounded-full object-cover"
                />
              ) : (
                <div className="flex h-8 w-8 items-center justify-center rounded-full bg-[#C0C9EE] text-xs font-semibold text-[#25243A]">
                  AN
                </div>
              )}
            </button>
          </div>
        </header>

        {/* Content Viewport */}
        <main className="mx-auto w-full max-w-[1360px] flex-1 px-5 py-6">
          {/* Honest Demonstration Mode Notice */}
          <div className="mb-5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#A2AADB]/60 bg-[#C0C9EE]/35 px-4 py-2.5 text-xs text-[#25243A]">
            <span>
              <strong className="font-semibold">Demonstration Mode:</strong> Sample Japan job listings, candidate facts, and application records run locally on the Python engine. No demo record is a real submission.
            </span>
            <button
              onClick={() => handleNavigate('settings')}
              className="shrink-0 font-medium text-[#25243A] underline underline-offset-2"
            >
              Integration status
            </button>
          </div>

          {page === 'dashboard' && (
            <DashboardPage
              onNavigate={handleNavigate}
              onViewJob={setActiveJob}
              onApplyJob={handleApplyJob}
              onToggleSave={handleToggleSave}
              applyingJobId={applyingJobId}
              refreshSignal={refreshSignal}
            />
          )}

          {(page === 'discover' || page === 'recommended' || page === 'saved') && (
            <JobsPages
              mode={page}
              globalQuery={globalQuery}
              onViewJob={setActiveJob}
              onApplyJob={handleApplyJob}
              onToggleSave={handleToggleSave}
              applyingJobId={applyingJobId}
              refreshSignal={refreshSignal}
              onNotify={notify}
            />
          )}

          {page === 'applications' && (
            <ApplicationsPage
              refreshSignal={refreshSignal}
              selectedAppId={selectedAppId}
              onClearSelected={() => setSelectedAppId(null)}
              onNotify={notify}
            />
          )}

          {page === 'automation' && (
            <AutomationPage
              refreshSignal={refreshSignal}
              onOpenApplication={(id) => {
                setSelectedAppId(id);
                handleNavigate('applications');
              }}
              onNotify={notify}
            />
          )}

          {(page === 'profile' || page === 'preferences') && (
            <ProfilePreferencesPage section={page} onSaved={bumpRefresh} onNotify={notify} />
          )}

          {page === 'documents' && (
            <DocumentsPage refreshSignal={refreshSignal} onProfileUpdated={bumpRefresh} onNotify={notify} />
          )}

          {(page === 'notifications' || page === 'settings') && (
            <NotificationsSettingsPage
              section={page}
              onNavigate={handleNavigate}
              onDataReset={bumpRefresh}
              onNotify={notify}
            />
          )}
        </main>
      </div>

      {/* Job Detail Modal */}
      <JobDetailModal
        job={activeJob}
        onClose={() => setActiveJob(null)}
        onApply={handleApplyJob}
        onToggleSave={handleToggleSave}
        onJobUpdated={(updated) => {
          setActiveJob(updated);
          bumpRefresh();
        }}
        onNotify={notify}
        applying={Boolean(activeJob && applyingJobId === activeJob.id)}
      />

      {/* Career Assistant & Japanese Glossary Modal */}
      <ModalShell
        open={assistantOpen}
        onClose={() => setAssistantOpen(false)}
        title="Japan Career Assistant"
        subtitle="Grounded in your verified candidate profile and Japanese hiring terminology."
        wide
      >
        <div className="space-y-4">
          <div className="flex items-center gap-1 rounded-lg bg-[#C0C9EE]/50 p-1 w-fit">
            <button
              onClick={() => setAssistantTab('ask')}
              className={`whitespace-nowrap rounded-md px-3.5 py-1.5 text-xs font-medium ${
                assistantTab === 'ask' ? 'bg-white text-[#25243A] shadow-sm' : 'text-[#68677A] hover:text-[#25243A]'
              }`}
            >
              Ask Assistant
            </button>
            <button
              onClick={() => setAssistantTab('glossary')}
              className={`whitespace-nowrap rounded-md px-3.5 py-1.5 text-xs font-medium ${
                assistantTab === 'glossary' ? 'bg-white text-[#25243A] shadow-sm' : 'text-[#68677A] hover:text-[#25243A]'
              }`}
            >
              Japanese Glossary ({glossaryItems.length})
            </button>
          </div>

          {assistantTab === 'ask' ? (
            <div className="space-y-4">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  askAssistant();
                }}
                className="space-y-2.5"
              >
                <textarea
                  rows={3}
                  value={assistantQ}
                  onChange={(e) => setAssistantQ(e.target.value)}
                  placeholder="Ask about JLPT preparation, visa sponsorship, interview etiquette (新卒/中途), or how your verified skills align with Japan roles..."
                  className="w-full rounded-lg border border-[#E4E2ED] p-3 text-xs text-[#25243A] focus:border-[#898AC4] focus:outline-none"
                />
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap gap-2 text-[11px]">
                    {['What should I improve for N2 roles?', 'Give me 3 Japanese interview tips'].map((prompt) => (
                      <button
                        type="button"
                        key={prompt}
                        onClick={() => {
                          setAssistantQ(prompt);
                          askAssistant(prompt);
                        }}
                        className="rounded-lg border border-[#E4E2ED] px-2.5 py-1 text-[#68677A] hover:border-[#A2AADB] hover:text-[#25243A]"
                      >
                        {prompt}
                      </button>
                    ))}
                  </div>
                  <button
                    type="submit"
                    disabled={assistantBusy || !assistantQ.trim()}
                    className="whitespace-nowrap rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4] disabled:opacity-60"
                  >
                    {assistantBusy ? 'Thinking...' : 'Ask Assistant'}
                  </button>
                </div>
              </form>

              {assistantReply && (
                <div className="rounded-xl border border-[#E4E2ED] bg-[#FFF2E0]/45 p-4 text-xs">
                  <div className="mb-1 flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-[#25243A]">{assistantReply.question}</span>
                    <span className="font-mono text-[11px] text-[#68677A]">
                      {humanize(assistantReply.status)} · {formatDate(assistantReply.at)}
                    </span>
                  </div>
                  {assistantReply.tool_results && assistantReply.tool_results.length > 0 && (
                    <div className="mb-3 rounded-lg border border-[#E4E2ED] bg-white p-2.5">
                      <div className="mb-1 text-[11px] font-semibold text-[#898AC4]">
                        Registered Tools Invoked ({assistantReply.tool_results.length})
                      </div>
                      <ul className="space-y-1 text-[11px] text-[#68677A]">
                        {assistantReply.tool_results.map((t, i) => (
                          <li key={i}>
                            <span className="font-mono font-medium text-[#25243A]">{t.tool_name}</span>: {t.summary}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {assistantReply.status === 'degraded' && (
                    <div className="mb-2 text-[11px] font-medium text-[#C58B37]">
                      Degraded mode: live Gemini response unavailable; showing grounded database tool findings.
                    </div>
                  )}
                  <div className="whitespace-pre-wrap leading-relaxed text-[#25243A]">{assistantReply.answer}</div>
                </div>
              )}
            </div>
          ) : (
            <div className="grid max-h-[55vh] gap-3 overflow-y-auto pr-1 sm:grid-cols-2">
              {glossaryItems.map((g) => (
                <button
                  type="button"
                  key={g.term}
                  onClick={() => {
                    setAssistantTab('ask');
                    setAssistantQ(`Explain how ${g.term} (${g.reading}) affects international candidates applying in Japan.`);
                  }}
                  className="rounded-xl border border-[#E4E2ED] bg-white p-3 text-left transition-colors hover:border-[#A2AADB]"
                >
                  <div className="flex items-baseline justify-between gap-2">
                    <span className="font-display text-sm font-semibold text-[#25243A]">{g.term}</span>
                    <span className="font-mono text-[11px] text-[#898AC4]">{g.reading}</span>
                  </div>
                  <div className="mt-0.5 text-xs font-medium text-[#25243A]">{g.meaning}</div>
                  <p className="mt-1 text-[11px] leading-relaxed text-[#68677A]">{g.context}</p>
                </button>
              ))}
              {glossaryItems.length === 0 && (
                <p className="text-xs text-[#68677A]">Glossary terms will load when the backend responds.</p>
              )}
            </div>
          )}
        </div>
      </ModalShell>

      {/* Toast Feedback */}
      {toast && (
        <div
          role="status"
          className={`fixed bottom-5 right-5 z-50 flex max-w-md items-center gap-3 rounded-xl border bg-white px-4 py-3 text-xs font-medium shadow-lg ${
            toast.kind === 'success'
              ? 'border-[#27845B] text-[#27845B]'
              : toast.kind === 'error'
              ? 'border-[#C65B62] text-[#C65B62]'
              : 'border-[#898AC4] text-[#25243A]'
          }`}
        >
          <span className="flex-1">{toast.message}</span>
          <button onClick={() => setToast(null)} aria-label="Dismiss notification" className="text-[#68677A] hover:text-[#25243A]">
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}
    </div>
  );
}
