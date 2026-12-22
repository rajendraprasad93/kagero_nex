import 'dotenv/config';
import express, { Request, Response } from 'express';
import { execFile } from 'child_process';
import path from 'path';
import { fileURLToPath } from 'url';
import { GoogleGenAI } from '@google/genai';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PYTHON_ENGINE = path.resolve(__dirname, 'backend', 'runtime_engine.py');

const app = express();
app.use(express.json({ limit: '12mb' }));

// Consolidated server-side Gemini client (Emergent / AI Studio env key, never exposed to browser)
const geminiApiKey = process.env.EMERGENT_LLM_KEY || process.env.GEMINI_API_KEY || '';
const GEMINI_MODEL = process.env.GEMINI_MODEL || 'gemini-helium';
const ai = new GoogleGenAI({
  apiKey: geminiApiKey,
  httpOptions: { headers: { 'User-Agent': 'aistudio-build' } },
});

function isGeminiConfigured(): boolean {
  return Boolean(geminiApiKey && geminiApiKey !== 'MY_GEMINI_API_KEY');
}

function callPython(action: string, payload: Record<string, unknown> = {}): Promise<any> {
  return new Promise((resolve, reject) => {
    const child = execFile(
      'python3',
      [PYTHON_ENGINE],
      { maxBuffer: 10 * 1024 * 1024, timeout: 15000 },
      (err, stdout, stderr) => {
        if (err) {
          reject(new Error(stderr?.trim() || err.message));
          return;
        }
        try {
          resolve(JSON.parse(stdout || '{}'));
        } catch (parseErr) {
          reject(new Error(`Invalid JSON from Python engine: ${(parseErr as Error).message}`));
        }
      }
    );
    child.stdin?.write(JSON.stringify({ action, payload }));
    child.stdin?.end();
  });
}

// Single retry-wrapped Gemini call recording latency + usage in Python
async function runGeminiWithTelemetry<T>(operation: string, fn: () => Promise<T>): Promise<T> {
  const start = Date.now();
  let lastErr: Error | null = null;
  for (let attempt = 0; attempt < 2; attempt++) {
    try {
      const result = await fn();
      await callPython('record_ai_usage', {
        operation,
        model: GEMINI_MODEL,
        latency_ms: Date.now() - start,
        status: 'ok',
      }).catch(() => undefined);
      await callPython('log_agent_event', {
        agent_name: operation === 'career_assistant' ? 'CareerAssistantAgent' : operation === 'analyze_job' ? 'JobDescriptionAgent' : 'ApplicationPreparationAgent',
        task_name: operation,
        status: 'ok',
        summary: `Gemini completed ${operation} (${Date.now() - start} ms).`,
        confidence: 0.9,
      }).catch(() => undefined);
      return result;
    } catch (e) {
      lastErr = e as Error;
      if (attempt === 0) await new Promise((r) => setTimeout(r, 700));
    }
  }
  await callPython('record_ai_usage', {
    operation,
    model: GEMINI_MODEL,
    latency_ms: Date.now() - start,
    status: 'error',
    error: lastErr?.message || 'Unknown error',
  }).catch(() => undefined);
  throw lastErr || new Error('Gemini request failed');
}

// Health check
app.get('/api/health', async (_req: Request, res: Response) => {
  res.json({
    status: 'ok',
    service: 'kagero-nex-python-runtime-gateway',
    architecture: 'FastAPI + MongoDB (async PyMongo) blueprint; Python SQLite runtime active in sandbox',
    python_engine: 'active',
    mongodb_status: 'blueprint_ready_unconfigured_in_preview',
    asyncio_task_queue: 'persistent_preview_active',
    gemini_configured: isGeminiConfigured(),
    gemini_model: GEMINI_MODEL,
    playwright_status: 'blueprint_ready_unconfigured_in_preview',
    storage_provider: 'local_preview',
    demo_mode: true,
  });
});

// Dashboard & Intelligence
app.get('/api/dashboard', async (_req: Request, res: Response) => {
  try {
    const [dash, intel] = await Promise.all([
      callPython('dashboard'),
      callPython('intelligence_summary'),
    ]);
    res.json({ ...dash, intelligence: intel });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/intelligence/summary', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('intelligence_summary'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/glossary', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('glossary'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Profile & Full Child CRUD
app.get('/api/profile', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('get_profile'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.put('/api/profile', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('update_profile', { profile: req.body?.profile || req.body || {} }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

for (const [routeSeg, pySection] of [
  ['education', 'educations'],
  ['experiences', 'experiences'],
  ['skills', 'skills'],
  ['projects', 'projects'],
  ['languages', 'languages'],
  ['answers', 'answers'],
] as const) {
  app.post(`/api/profile/${routeSeg}`, async (req: Request, res: Response) => {
    try {
      res.json(await callPython('profile_child_crud', { section: pySection, op: 'create', item: req.body }));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.put(`/api/profile/${routeSeg}/:id`, async (req: Request, res: Response) => {
    try {
      res.json(await callPython('profile_child_crud', { section: pySection, op: 'update', item_id: req.params.id, item: req.body }));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
  app.delete(`/api/profile/${routeSeg}/:id`, async (req: Request, res: Response) => {
    try {
      res.json(await callPython('profile_child_crud', { section: pySection, op: 'delete', item_id: req.params.id }));
    } catch (e) {
      res.status(500).json({ error: (e as Error).message });
    }
  });
}

// Documents
app.get('/api/documents', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_documents'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/documents', async (req: Request, res: Response) => {
  try {
    const { file_name, title, category, language, mime_type, content_base64, plain_text, file_size_bytes } = req.body || {};
    if (!file_name || typeof file_name !== 'string') {
      res.status(400).json({ error: 'file_name is required.' });
      return;
    }
    const ext = path.extname(file_name).toLowerCase();
    if (!['.pdf', '.docx', '.txt', '.md'].includes(ext)) {
      res.status(400).json({ error: 'Supported document formats: PDF, DOCX, TXT, MD.' });
      return;
    }
    res.json(
      await callPython('upload_document', {
        file_name,
        title,
        category: category || 'resume',
        language: language || 'en',
        mime_type: mime_type || 'text/plain',
        content_base64: content_base64 || '',
        plain_text: plain_text || '',
        file_size_bytes: Number(file_size_bytes || 0),
      })
    );
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/documents/:id/verify', async (req: Request, res: Response) => {
  try {
    const result = await callPython('verify_document_to_profile', { document_id: req.params.id });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.delete('/api/documents/:id', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('delete_document', { document_id: req.params.id }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// AI Document Generation + Career Assistant + Interview Prep
async function handleDocumentGeneration(req: Request, res: Response, docType: 'resume' | 'cover_letter' | 'answers') {
  try {
    if (!isGeminiConfigured()) {
      res.status(503).json({
        error: 'Gemini credentials are not configured in this environment. AI drafting is running in degraded mode.',
      });
      return;
    }
    const { job_id, language = 'en' } = req.body || {};
    if (!job_id) {
      res.status(400).json({ error: 'job_id is required.' });
      return;
    }
    const [{ profile }, jobRes] = await Promise.all([
      callPython('get_profile'),
      callPython('get_job', { job_id }),
    ]);
    if (jobRes.error || !jobRes.job) {
      res.status(404).json({ error: 'Target job not found.' });
      return;
    }
    const job = jobRes.job;
    const langName = language === 'ja' ? 'Japanese (natural polite business Japanese / 敬語)' : 'English';
    const taskDesc =
      docType === 'resume'
        ? `a tailored, concise resume highlighting verified skills and projects for "${job.title}" at "${job.company_name}".`
        : docType === 'cover_letter'
        ? `a targeted cover letter (志望動機) addressed to "${job.company_name}" for "${job.title}".`
        : `5 likely application questions and tailored answers for "${job.title}" at "${job.company_name}". Mark unknown/sensitive items as "[CANDIDATE INPUT REQUIRED]".`;

    const content = await runGeminiWithTelemetry(`generate_${docType}`, async () => {
      const interaction = await ai.interactions.create({
        model: GEMINI_MODEL,
        system_instruction:
          "Use ONLY the candidate's verified information. Do not invent degrees, employers, work experience, internships, skills, JLPT levels, certifications, projects, awards, or achievements. If a required field is unknown, leave it unresolved and request candidate input.",
        input: `Generate ${taskDesc} Output clean Markdown in ${langName}.\n\nVerified Candidate Profile:\n${JSON.stringify(profile)}\n\nTarget Job:\n${JSON.stringify(job)}`,
        store: false,
      });
      const out = interaction.output_text?.trim() || '';
      if (!out) throw new Error('Gemini returned an empty response.');
      return out;
    });

    const labelMap = {
      resume: `Tailored Resume — ${job.company_name} (${language.toUpperCase()})`,
      cover_letter: `Cover Letter — ${job.company_name} (${language.toUpperCase()})`,
      answers: `Application Answers — ${job.company_name} (${language.toUpperCase()})`,
    };
    const saved = await callPython('save_generated_document', {
      title: labelMap[docType],
      category: docType === 'answers' ? 'application_answers' : docType,
      language,
      content,
      target_job_id: job.id,
    });
    res.json({ ...saved, content });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
}

app.post('/api/documents/generate-resume', (req, res) => handleDocumentGeneration(req, res, 'resume'));
app.post('/api/documents/generate-cover-letter', (req, res) => handleDocumentGeneration(req, res, 'cover_letter'));
app.post('/api/documents/generate-answers', (req, res) => handleDocumentGeneration(req, res, 'answers'));
app.post('/api/ai/generate-resume', (req, res) => handleDocumentGeneration(req, res, 'resume'));
app.post('/api/ai/generate-cover-letter', (req, res) => handleDocumentGeneration(req, res, 'cover_letter'));
app.post('/api/ai/generate-answers', (req, res) => handleDocumentGeneration(req, res, 'answers'));

app.post('/api/ai/career-assistant', async (req: Request, res: Response) => {
  try {
    const question = String(req.body?.question || '').trim();
    const jobId = req.body?.job_id;
    if (!question) {
      res.status(400).json({ error: 'question is required.' });
      return;
    }
    // Always execute real registered tools first so answers are strictly grounded in DB truth
    const toolExec = await callPython('assistant_tools', { question, job_id: jobId });
    const toolsUsed: string[] = toolExec.tools_used || [];
    const toolResults: any[] = toolExec.tool_results || [];

    if (!isGeminiConfigured()) {
      const summaries = toolResults.map((t) => `- ${t.tool_name}: ${t.summary}`).join('\n');
      res.json({
        status: 'degraded',
        tools_used: toolsUsed,
        tool_results: toolResults,
        answer: `Gemini is unconfigured in this environment. Real database tool findings:\n${summaries}`,
      });
      return;
    }
    const answer = await runGeminiWithTelemetry('career_assistant', async () => {
      const interaction = await ai.interactions.create({
        model: GEMINI_MODEL,
        system_instruction:
          "You are Agent 8 (CareerAssistantAgent) for KAGERO NEX. Answer using ONLY the registered tool_results JSON supplied below (real candidate profile, real discovered jobs, real eligibility checks, real application statuses). NEVER invent job listings, scores, salaries, visa policies, or submission statuses. Clearly note when records are marked is_demo_data=true. Clearly label interview questions as practice questions.",
        input: `Registered Tool Results (real database output):\n${JSON.stringify(toolResults)}\n\nCandidate Question:\n${question}`,
        store: false,
      });
      return interaction.output_text?.trim() || 'No guidance returned.';
    });
    res.json({ status: 'ok', tools_used: toolsUsed, tool_results: toolResults, answer });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Jobs & Recommendations (with v2 pagination & rich filters)
app.get('/api/jobs/recommended', async (_req: Request, res: Response) => {
  try {
    const all = await callPython('list_jobs_v2', { params: { sort: 'relevance', page_size: 20 } });
    const filtered = (all.items || []).filter((j: any) => j.match && j.match.eligibility_status !== 'does_not_meet');
    res.json({ items: filtered, total: filtered.length });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/jobs', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('list_jobs_v2', { params: req.query }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/jobs/:id', async (req: Request, res: Response) => {
  try {
    const result = await callPython('get_job', { job_id: req.params.id });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/jobs/:id/save', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('toggle_save_job', { job_id: req.params.id, save: true }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.delete('/api/jobs/:id/save', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('toggle_save_job', { job_id: req.params.id, save: false }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/jobs/:id/match', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('recalculate_match', { job_id: req.params.id }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/jobs/:id/analyze', async (req: Request, res: Response) => {
  try {
    if (!isGeminiConfigured()) {
      res.status(503).json({ error: 'Gemini credentials are not configured.' });
      return;
    }
    const jobRes = await callPython('get_job', { job_id: req.params.id });
    if (jobRes.error || !jobRes.job) {
      res.status(404).json({ error: 'Job not found.' });
      return;
    }
    const job = jobRes.job;
    const analysis = await runGeminiWithTelemetry('analyze_job', async () => {
      const interaction = await ai.interactions.create({
        model: GEMINI_MODEL,
        system_instruction:
          'You are a bilingual Japanese/English recruiting analyst. Extract structured requirements with exact supporting evidence quotes. Never convert ambiguous phrases into definite requirements; mark them uncertain. If visa sponsorship is unstated, output "unknown".',
        input: `Analyze this vacancy:\nTitle: ${job.title}\nCompany: ${job.company_name}\nJapanese Text:\n${job.description_ja}\nEnglish Text:\n${job.description_en}`,
        store: false,
        response_format: {
          type: 'text',
          mime_type: 'application/json',
          schema: {
            type: 'object',
            properties: {
              english_summary: { type: 'string' },
              responsibilities: { type: 'array', items: { type: 'string' } },
              required_skills: { type: 'array', items: { type: 'string' } },
              preferred_skills: { type: 'array', items: { type: 'string' } },
              education_requirement: { type: 'string' },
              experience_requirement: { type: 'string' },
              jlpt_requirement: { type: 'string' },
              english_requirement: { type: 'string' },
              new_grad_eligible: { type: 'boolean' },
              international_friendly: { type: 'boolean' },
              visa_sponsorship: { type: 'string', enum: ['yes', 'no', 'unknown'] },
              salary_display: { type: 'string' },
              application_stages: { type: 'array', items: { type: 'string' } },
              requirements: {
                type: 'array',
                items: {
                  type: 'object',
                  properties: {
                    requirement_type: { type: 'string' },
                    classification: { type: 'string', enum: ['mandatory', 'preferred', 'uncertain'] },
                    extracted_requirement: { type: 'string' },
                    original_text: { type: 'string' },
                    supporting_evidence: { type: 'string' },
                    confidence: { type: 'number' },
                  },
                  required: ['requirement_type', 'classification', 'extracted_requirement', 'original_text', 'supporting_evidence', 'confidence'],
                },
              },
            },
            required: ['english_summary', 'required_skills', 'jlpt_requirement', 'visa_sponsorship', 'requirements'],
          },
        },
      });
      const raw = interaction.output_text?.trim();
      if (!raw) throw new Error('Gemini returned empty JSON.');
      return JSON.parse(raw);
    });

    res.json(await callPython('apply_analysis', { job_id: req.params.id, analysis }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Discovery & Sources (consolidated SSRF validation delegated to Python)
app.get('/api/sources', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_sources'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});
app.get('/api/discovery/sources', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_sources'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/sources', async (req: Request, res: Response) => {
  try {
    const check = await callPython('validate_url', { url: req.body?.careers_url || '' });
    if (!check.valid) {
      res.status(400).json({ error: check.error || 'Invalid careers_url.' });
      return;
    }
    res.json(await callPython('add_source', { ...req.body, careers_url: check.url }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.put('/api/discovery/sources/:id', async (req: Request, res: Response) => {
  try {
    const result = await callPython('update_source', { source_id: req.params.id, ...(req.body || {}) });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/discovery/sources/:id/test', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('test_source', { source_id: req.params.id }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/agents/centre', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('agent_centre'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/agents/workflows/discovery', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('run_discovery_pipeline', { source_id: req.body?.source_id || null }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/discovery/run', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('run_discovery_pipeline', { source_id: req.body?.source_id || null }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Applications & Events & Handoff
app.get('/api/applications', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_applications'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/applications/start', async (req: Request, res: Response) => {
  try {
    const { job_id, mode } = req.body || {};
    if (!job_id) {
      res.status(400).json({ error: 'job_id is required.' });
      return;
    }
    const result = await callPython('start_application', { job_id, mode });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/applications/:id/events', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('application_events', { application_id: req.params.id }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/applications/:id/handoff', async (req: Request, res: Response) => {
  try {
    const result = await callPython('application_handoff', { application_id: req.params.id });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.patch('/api/applications/:id', async (req: Request, res: Response) => {
  try {
    const result = await callPython('update_application', { application_id: req.params.id, ...(req.body || {}) });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Automation Control Centre & Persistent Tasks
app.get('/api/automation/status', async (_req: Request, res: Response) => {
  try {
    const [auto, queue] = await Promise.all([callPython('get_automation'), callPython('list_tasks')]);
    res.json({ ...auto, tasks: queue.tasks, agent_logs: queue.agent_logs });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/automation/tasks', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_tasks'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/automation/tasks/:id/retry', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('retry_task', { task_id: req.params.id }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/automation/:command', async (req: Request, res: Response) => {
  try {
    const cmd = String(req.params.command);
    if (!['start', 'pause', 'resume', 'stop'].includes(cmd)) {
      res.status(400).json({ error: 'Invalid automation command.' });
      return;
    }
    const [auto, queue] = await Promise.all([
      callPython('control_automation', { command: cmd }),
      callPython('list_tasks'),
    ]);
    res.json({ ...auto, tasks: queue.tasks, agent_logs: queue.agent_logs });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Notifications, Settings, Demo Reset
app.get('/api/notifications', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_notifications'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.patch('/api/notifications/:id/read', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('mark_notification_read', { notification_id: req.params.id }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/notifications/read-all', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('mark_notification_read', { all: true }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/settings', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('get_settings'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.put('/api/settings', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('update_settings', { settings: req.body?.settings || req.body || {} }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/demo/reset', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('reset_demo_data'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

async function startServer() {
  const isProd = process.env.NODE_ENV === 'production';
  if (!isProd) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distPath = path.resolve(__dirname, 'dist');
    app.use(express.static(distPath));
    app.get('*', (_req, res) => {
      res.sendFile(path.join(distPath, 'index.html'));
    });
  }

  const port = Number(process.env.PORT || 3000);
  app.listen(port, '0.0.0.0', () => {
    console.log(`KAGERO NEX listening on http://localhost:${port}`);
  });
}

startServer().catch((err) => {
  console.error('Failed to start server:', err);
  process.exit(1);
});
