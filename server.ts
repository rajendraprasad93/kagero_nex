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

// Shared server-side Gemini client (never exposed to browser)
const geminiApiKey = process.env.GEMINI_API_KEY || '';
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

function isSafeExternalUrl(raw: string): boolean {
  try {
    const u = new URL(raw);
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return false;
    const h = u.hostname.toLowerCase();
    if (
      h === 'localhost' ||
      h === '127.0.0.1' ||
      h === 'metadata.google.internal' ||
      h.startsWith('10.') ||
      h.startsWith('192.168.') ||
      h.startsWith('169.254.') ||
      /^172\.(1[6-9]|2\d|3[0-1])\./.test(h)
    ) {
      return false;
    }
    return true;
  } catch {
    return false;
  }
}

// Health check
app.get('/api/health', async (_req: Request, res: Response) => {
  try {
    res.json({
      status: 'ok',
      service: 'kagero-nex-python-runtime-gateway',
      python_engine: 'active',
      gemini_configured: isGeminiConfigured(),
      demo_mode: true,
      postgres_status: 'blueprint_ready_unconfigured_in_preview',
      redis_celery_status: 'blueprint_ready_unconfigured_in_preview',
      playwright_status: 'blueprint_ready_unconfigured_in_preview',
      storage_provider: 'local_preview',
    });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Dashboard
app.get('/api/dashboard', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('dashboard'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Profile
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

app.get('/api/profile/completion', async (_req: Request, res: Response) => {
  try {
    const data = await callPython('get_profile');
    res.json({ completion_percent: data.completion_percent });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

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
    const result = await callPython('upload_document', {
      file_name,
      title,
      category: category || 'resume',
      language: language || 'en',
      mime_type: mime_type || 'text/plain',
      content_base64: content_base64 || '',
      plain_text: plain_text || '',
      file_size_bytes: Number(file_size_bytes || 0),
    });
    res.json(result);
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

// AI Document Generation (Gemini server-side via Interactions API)
async function handleDocumentGeneration(req: Request, res: Response, docType: 'resume' | 'cover_letter' | 'answers') {
  try {
    if (!isGeminiConfigured()) {
      res.status(503).json({
        error: 'Gemini API key is not configured in this environment. Set GEMINI_API_KEY in Settings > Secrets to enable AI generation.',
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
        ? `a tailored, concise resume highlighting relevant verified skills and projects for "${job.title}" at "${job.company_name}".`
        : docType === 'cover_letter'
        ? `a targeted cover letter (志望動機) addressed to "${job.company_name}" for "${job.title}".`
        : `5 likely application form questions and tailored answers for "${job.title}" at "${job.company_name}". Mark any unknown/sensitive answers as "[CANDIDATE INPUT REQUIRED]".`;

    const interaction = await ai.interactions.create({
      model: 'gemini-helium',
      system_instruction:
        'You are a careful career document assistant for international candidates applying to companies in Japan. ' +
        'CRITICAL RULE: Use ONLY verified facts explicitly present in the candidate JSON. NEVER invent employers, degrees, GPAs, certifications, JLPT levels, dates, or achievements.',
      input:
        `Generate ${taskDesc} Output clean Markdown in ${langName}.\n\n` +
        `Verified Candidate Profile:\n${JSON.stringify(profile)}\n\n` +
        `Target Job:\n${JSON.stringify({
          title: job.title,
          company: job.company_name,
          location: job.location,
          required_skills: job.required_skills,
          preferred_skills: job.preferred_skills,
          responsibilities: job.responsibilities,
          jlpt_requirement: job.jlpt_requirement,
          description_en: job.description_en,
          description_ja: job.description_ja,
        })}`,
      store: false,
    });

    const content = interaction.output_text?.trim() || '';
    if (!content) {
      res.status(502).json({ error: 'Gemini returned an empty document response.' });
      return;
    }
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

// Jobs & Recommendations
app.get('/api/jobs/recommended', async (_req: Request, res: Response) => {
  try {
    const all = await callPython('list_jobs', { params: { sort: 'relevance', page_size: 20 } });
    const filtered = (all.items || []).filter((j: any) => j.match && j.match.eligibility_status !== 'does_not_meet');
    res.json({ items: filtered, total: filtered.length });
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.get('/api/jobs', async (req: Request, res: Response) => {
  try {
    res.json(await callPython('list_jobs', { params: req.query }));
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
    const result = await callPython('toggle_save_job', { job_id: req.params.id, save: true });
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.delete('/api/jobs/:id/save', async (req: Request, res: Response) => {
  try {
    const result = await callPython('toggle_save_job', { job_id: req.params.id, save: false });
    res.json(result);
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

// Live AI Job Analysis via Gemini Interactions API (structured JSON)
app.post('/api/jobs/:id/analyze', async (req: Request, res: Response) => {
  try {
    if (!isGeminiConfigured()) {
      res.status(503).json({
        error: 'Gemini API key is not configured. Set GEMINI_API_KEY in Settings > Secrets to run live AI job analysis.',
      });
      return;
    }
    const jobRes = await callPython('get_job', { job_id: req.params.id });
    if (jobRes.error || !jobRes.job) {
      res.status(404).json({ error: 'Job not found.' });
      return;
    }
    const job = jobRes.job;
    const interaction = await ai.interactions.create({
      model: 'gemini-helium',
      system_instruction:
        'You are a bilingual Japanese/English recruiting analyst. Extract structured job requirements with exact supporting evidence quotes from the original text. Never convert ambiguous phrases into definite requirements; mark them uncertain.',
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

    const jsonText = interaction.output_text?.trim();
    if (!jsonText) {
      res.status(502).json({ error: 'Gemini returned an empty analysis.' });
      return;
    }
    const analysis = JSON.parse(jsonText);
    const updated = await callPython('apply_analysis', { job_id: req.params.id, analysis });
    res.json(updated);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Discovery & Sources
app.get('/api/sources', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('list_sources'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/sources', async (req: Request, res: Response) => {
  try {
    const { company_name, careers_url, website, ats_type, source_category, access_method, monitoring_interval_minutes } = req.body || {};
    if (!company_name || !careers_url || !isSafeExternalUrl(careers_url)) {
      res.status(400).json({ error: 'Valid company_name and public http(s) careers_url are required.' });
      return;
    }
    if (website && !isSafeExternalUrl(website)) {
      res.status(400).json({ error: 'Website must be a public http(s) URL.' });
      return;
    }
    res.json(await callPython('add_source', {
      company_name,
      careers_url,
      website: website || '',
      ats_type: ats_type || 'custom',
      source_category: source_category || 'Career Page',
      access_method: access_method || 'Structured JSON-LD',
      monitoring_interval_minutes: Number(monitoring_interval_minutes || 360),
    }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

app.post('/api/discovery/run', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('run_discovery'));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Applications & One-Click Apply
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

app.patch('/api/applications/:id', async (req: Request, res: Response) => {
  try {
    const result = await callPython('update_application', {
      application_id: req.params.id,
      ...(req.body || {}),
    });
    if (result.status_code) {
      res.status(result.status_code).json(result);
      return;
    }
    res.json(result);
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Automation Control Centre
app.get('/api/automation/status', async (_req: Request, res: Response) => {
  try {
    res.json(await callPython('get_automation'));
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
    res.json(await callPython('control_automation', { command: cmd }));
  } catch (e) {
    res.status(500).json({ error: (e as Error).message });
  }
});

// Notifications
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

// Settings & Demo Reset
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
