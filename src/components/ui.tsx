import React from 'react';
import { AlertCircle, CheckCircle2, HelpCircle, XCircle, Loader2, X } from 'lucide-react';
import type { EligibilityStatus } from '../types';

export function formatDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric', year: 'numeric' });
}

export function formatShortDate(iso?: string | null): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleDateString('en-US', { month: 'short', day: 'numeric' });
}

export function humanize(value: string): string {
  return value.replace(/_/g, ' ').replace(/\b\w/g, (c) => c.toUpperCase());
}

export function eligibilityMeta(status: EligibilityStatus) {
  switch (status) {
    case 'meets':
      return { label: 'Meets requirements', color: 'text-[#27845B]', Icon: CheckCircle2 };
    case 'does_not_meet':
      return { label: 'Does not meet', color: 'text-[#C65B62]', Icon: XCircle };
    case 'needs_verification':
      return { label: 'Needs verification', color: 'text-[#C58B37]', Icon: AlertCircle };
    default:
      return { label: 'Unknown', color: 'text-[#68677A]', Icon: HelpCircle };
  }
}

export function automationLabel(compat: string): string {
  if (compat === 'api_supported') return 'API supported';
  if (compat === 'browser_assisted') return 'Browser assisted';
  return 'Manual handoff';
}

export function statusColor(status: string): string {
  if (['confirmation_verified', 'offer', 'applied', 'interview'].includes(status)) return 'text-[#27845B]';
  if (['manual_action_required', 'waiting_for_candidate', 'submission_unverified', 'ready_to_submit'].includes(status)) return 'text-[#C58B37]';
  if (['application_failed', 'rejected', 'job_closed'].includes(status)) return 'text-[#C65B62]';
  return 'text-[#68677A]';
}

export function safeExternalHref(url: string): string {
  try {
    const parsed = new URL(url);
    return parsed.protocol === 'http:' || parsed.protocol === 'https:' ? parsed.href : '#';
  } catch {
    return '#';
  }
}

export const LoadingBlock: React.FC<{ label?: string }> = ({ label = 'Loading workspace data...' }) => (
  <div className="flex items-center justify-center gap-3 py-16 text-sm text-[#68677A]">
    <Loader2 className="h-4 w-4 animate-spin text-[#898AC4]" />
    <span>{label}</span>
  </div>
);

export const EmptyState: React.FC<{
  title: string;
  description: string;
  actionLabel?: string;
  onAction?: () => void;
}> = ({ title, description, actionLabel, onAction }) => (
  <div className="rounded-xl border border-[#E4E2ED] bg-white px-6 py-12 text-center">
    <h3 className="text-base font-semibold text-[#25243A]">{title}</h3>
    <p className="mx-auto mt-2 max-w-md text-sm text-[#68677A]">{description}</p>
    {actionLabel && onAction && (
      <button
        onClick={onAction}
        className="mt-5 inline-flex items-center justify-center rounded-lg bg-[#898AC4] px-4 py-2 text-sm font-medium text-white transition-colors hover:bg-[#7576b4]"
      >
        {actionLabel}
      </button>
    )}
  </div>
);

export const ErrorNotice: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div className="flex items-center justify-between gap-4 rounded-xl border border-[#E4E2ED] bg-white px-4 py-3 text-sm text-[#C65B62]">
    <div className="flex items-center gap-2">
      <AlertCircle className="h-4 w-4 shrink-0" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button onClick={onRetry} className="shrink-0 font-medium text-[#25243A] underline underline-offset-2">
        Retry
      </button>
    )}
  </div>
);

export const ModalShell: React.FC<{
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  wide?: boolean;
  children: React.ReactNode;
}> = ({ open, onClose, title, subtitle, wide, children }) => {
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#25243A]/40 p-4" onClick={onClose}>
      <div
        className={`flex max-h-[90vh] w-full flex-col overflow-hidden rounded-2xl border border-[#E4E2ED] bg-white shadow-xl ${
          wide ? 'max-w-4xl' : 'max-w-2xl'
        }`}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-4 border-b border-[#E4E2ED] px-6 py-4">
          <div className="min-w-0">
            <h2 className="truncate text-lg font-semibold text-[#25243A]">{title}</h2>
            {subtitle && <p className="mt-0.5 truncate text-xs text-[#68677A]">{subtitle}</p>}
          </div>
          <button
            onClick={onClose}
            aria-label="Close modal"
            className="rounded-lg p-1.5 text-[#68677A] transition-colors hover:bg-[#FFF2E0] hover:text-[#25243A]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>
        <div className="overflow-y-auto px-6 py-5">{children}</div>
      </div>
    </div>
  );
};
