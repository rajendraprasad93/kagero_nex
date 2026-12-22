import React, { useEffect, useState } from 'react';
import { Upload, Trash2, Download, CheckCircle2, Sparkles, Loader2 } from 'lucide-react';
import { api } from '../services/api';
import type { DocumentItem, Job } from '../types';
import { EmptyState, ErrorNotice, LoadingBlock, ModalShell, formatDate, humanize } from '../components/ui';

interface DocumentsPageProps {
  refreshSignal: number;
  onProfileUpdated: () => void;
  onNotify: (kind: 'success' | 'error' | 'info', msg: string) => void;
}

export const DocumentsPage: React.FC<DocumentsPageProps> = ({
  refreshSignal,
  onProfileUpdated,
  onNotify,
}) => {
  const [docs, setDocs] = useState<DocumentItem[]>([]);
  const [jobs, setJobs] = useState<Job[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [selectedJobId, setSelectedJobId] = useState('');
  const [genLang, setGenLang] = useState<'en' | 'ja'>('en');
  const [generating, setGenerating] = useState<string | null>(null);
  const [previewDoc, setPreviewDoc] = useState<DocumentItem | null>(null);
  const [uploadCat, setUploadCat] = useState('resume');

  const load = async () => {
    setLoading(true);
    setError(null);
    try {
      const [dRes, jRes] = await Promise.all([api.listDocuments(), api.listJobs({ page_size: 20 })]);
      setDocs(dRes.items || []);
      setJobs(jRes.items || []);
      if (!selectedJobId && jRes.items?.[0]) setSelectedJobId(jRes.items[0].id);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, [refreshSignal]);

  const handleFileUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      onNotify('error', 'Maximum upload size is 10 MB.');
      return;
    }
    const reader = new FileReader();
    reader.onload = async () => {
      try {
        const resultStr = String(reader.result || '');
        const base64 = resultStr.includes(',') ? resultStr.split(',')[1] : '';
        await api.uploadDocument({
          file_name: file.name,
          title: file.name,
          category: uploadCat,
          language: genLang,
          mime_type: file.type || 'application/octet-stream',
          file_size_bytes: file.size,
          content_base64: base64,
        });
        onNotify('success', `Uploaded and parsed "${file.name}". Review detected skills to verify.`);
        await load();
      } catch (err) {
        onNotify('error', (err as Error).message);
      }
    };
    reader.readAsDataURL(file);
    e.target.value = '';
  };

  const handleVerify = async (doc: DocumentItem) => {
    try {
      const res = await api.verifyDocument(doc.id);
      onProfileUpdated();
      onNotify('success', `Verified facts merged (${res.added_skills} new skills added to profile).`);
      await load();
    } catch (err) {
      onNotify('error', (err as Error).message);
    }
  };

  const handleDelete = async (id: string) => {
    try {
      await api.deleteDocument(id);
      onNotify('info', 'Document removed.');
      await load();
    } catch (err) {
      onNotify('error', (err as Error).message);
    }
  };

  const handleGenerate = async (kind: 'resume' | 'cover_letter' | 'answers') => {
    if (!selectedJobId) return;
    setGenerating(kind);
    try {
      const res =
        kind === 'resume'
          ? await api.generateResume(selectedJobId, genLang)
          : kind === 'cover_letter'
          ? await api.generateCoverLetter(selectedJobId, genLang)
          : await api.generateAnswers(selectedJobId, genLang);
      onNotify('success', `Generated "${res.title}" from verified profile facts.`);
      await load();
    } catch (err) {
      onNotify('error', (err as Error).message);
    } finally {
      setGenerating(null);
    }
  };

  const downloadDoc = (doc: DocumentItem) => {
    const blob = new Blob([doc.content_preview || doc.title], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${doc.file_name || doc.id}.txt`;
    a.click();
    URL.revokeObjectURL(url);
  };

  if (loading && docs.length === 0) return <LoadingBlock label="Loading documents..." />;

  return (
    <div className="space-y-6">
      {error && <ErrorNotice message={error} onRetry={load} />}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Upload & Parse */}
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h2 className="text-base font-semibold text-[#25243A]">Upload & Parse Resume / Certificate</h2>
          <p className="mt-1 text-xs text-[#68677A]">
            Supports PDF, DOCX, TXT, and MD (max 10 MB). Extracted skills require candidate confirmation before updating your profile.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-3">
            <select
              value={uploadCat}
              onChange={(e) => setUploadCat(e.target.value)}
              className="rounded-lg border border-[#E4E2ED] bg-white px-3 py-2 text-xs"
            >
              <option value="resume">Resume</option>
              <option value="cover_letter">Cover Letter</option>
              <option value="certificate">Certificate</option>
              <option value="portfolio">Portfolio</option>
            </select>
            <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg bg-[#898AC4] px-4 py-2 text-xs font-semibold text-white hover:bg-[#7576b4]">
              <Upload className="h-3.5 w-3.5" />
              Choose File
              <input type="file" accept=".pdf,.docx,.txt,.md" onChange={handleFileUpload} className="hidden" />
            </label>
          </div>
        </section>

        {/* Gemini AI Document Assistant */}
        <section className="rounded-xl border border-[#E4E2ED] bg-white p-5">
          <h2 className="text-base font-semibold text-[#25243A]">AI Document Assistant (Gemini)</h2>
          <p className="mt-1 text-xs text-[#68677A]">
            Strictly grounded in your verified profile facts — never invents qualifications or experience.
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-2">
            <select
              value={selectedJobId}
              onChange={(e) => setSelectedJobId(e.target.value)}
              className="min-w-[200px] flex-1 rounded-lg border border-[#E4E2ED] bg-white px-3 py-2 text-xs"
            >
              {jobs.map((j) => (
                <option key={j.id} value={j.id}>
                  {j.company_name} — {j.title}
                </option>
              ))}
            </select>
            <select
              value={genLang}
              onChange={(e) => setGenLang(e.target.value as 'en' | 'ja')}
              className="rounded-lg border border-[#E4E2ED] bg-white px-2.5 py-2 text-xs"
            >
              <option value="en">English</option>
              <option value="ja">Japanese</option>
            </select>
          </div>
          <div className="mt-3 flex flex-wrap gap-2">
            <button
              onClick={() => handleGenerate('resume')}
              disabled={generating !== null}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#C0C9EE] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:bg-[#A2AADB] disabled:opacity-60"
            >
              {generating === 'resume' ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
              Tailored Resume
            </button>
            <button
              onClick={() => handleGenerate('cover_letter')}
              disabled={generating !== null}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
            >
              {generating === 'cover_letter' && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Cover Letter
            </button>
            <button
              onClick={() => handleGenerate('answers')}
              disabled={generating !== null}
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#E4E2ED] px-3 py-1.5 text-xs font-medium text-[#25243A] hover:border-[#A2AADB]"
            >
              {generating === 'answers' && <Loader2 className="h-3.5 w-3.5 animate-spin" />}
              Application Answers
            </button>
          </div>
        </section>
      </div>

      {/* Document Library */}
      {docs.length === 0 ? (
        <EmptyState title="No documents uploaded" description="Upload a resume or generate a tailored document above." />
      ) : (
        <div className="overflow-x-auto rounded-xl border border-[#E4E2ED] bg-white">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-[#E4E2ED] text-[#68677A]">
                <th className="px-4 py-3 font-medium">Title</th>
                <th className="px-4 py-3 font-medium">Category</th>
                <th className="px-4 py-3 font-medium">Lang / Ver</th>
                <th className="px-4 py-3 font-medium">Parse Status</th>
                <th className="px-4 py-3 font-medium">Uploaded</th>
                <th className="px-4 py-3 text-right font-medium">Actions</th>
              </tr>
            </thead>
            <tbody>
              {docs.map((d) => (
                <tr key={d.id} className="border-b border-[#E4E2ED] last:border-b-0">
                  <td className="px-4 py-3">
                    <button onClick={() => setPreviewDoc(d)} className="font-semibold text-[#25243A] hover:text-[#898AC4]">
                      {d.title}
                    </button>
                    <div className="text-[#68677A]">{d.file_name}</div>
                  </td>
                  <td className="px-4 py-3 text-[#68677A]">{humanize(d.category)}</td>
                  <td className="px-4 py-3 font-mono text-[#68677A]">
                    {d.language.toUpperCase()} · v{d.version}
                  </td>
                  <td className={`px-4 py-3 font-medium ${d.parsed_status === 'verified' ? 'text-[#27845B]' : 'text-[#C58B37]'}`}>
                    {humanize(d.parsed_status)}
                  </td>
                  <td className="px-4 py-3 font-mono text-[#68677A]">{formatDate(d.created_at)}</td>
                  <td className="px-4 py-3">
                    <div className="flex items-center justify-end gap-2">
                      {d.parsed_status === 'needs_verification' && (
                        <button
                          onClick={() => handleVerify(d)}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#27845B] px-2.5 py-1 text-[11px] font-medium text-white"
                        >
                          <CheckCircle2 className="h-3 w-3" />
                          Verify
                        </button>
                      )}
                      <button onClick={() => downloadDoc(d)} title="Download" className="text-[#68677A] hover:text-[#25243A]">
                        <Download className="h-4 w-4" />
                      </button>
                      <button onClick={() => handleDelete(d.id)} title="Delete" className="text-[#68677A] hover:text-[#C65B62]">
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <ModalShell
        open={Boolean(previewDoc)}
        onClose={() => setPreviewDoc(null)}
        title={previewDoc?.title || ''}
        subtitle={previewDoc ? `${previewDoc.file_name} · ${humanize(previewDoc.category)} · v${previewDoc.version}` : ''}
      >
        {previewDoc && (
          <div className="space-y-4">
            {previewDoc.parsed_payload.detected_skills && previewDoc.parsed_payload.detected_skills.length > 0 && (
              <div className="text-xs text-[#25243A]">
                <span className="font-semibold">Detected Skills:</span> {previewDoc.parsed_payload.detected_skills.join(', ')}
              </div>
            )}
            <pre className="max-h-96 overflow-y-auto whitespace-pre-wrap rounded-xl bg-[#FFF2E0]/60 p-4 font-sans text-xs leading-relaxed text-[#25243A]">
              {previewDoc.content_preview}
            </pre>
          </div>
        )}
      </ModalShell>
    </div>
  );
};
