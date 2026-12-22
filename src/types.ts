export type NavPage =
  | 'dashboard'
  | 'discover'
  | 'recommended'
  | 'saved'
  | 'applications'
  | 'automation'
  | 'profile'
  | 'documents'
  | 'preferences'
  | 'notifications'
  | 'settings';

export type EligibilityStatus = 'meets' | 'does_not_meet' | 'needs_verification' | 'unknown';

export interface EligibilityCheck {
  criterion: string;
  status: EligibilityStatus;
  detail: string;
}

export interface JobMatch {
  overall_score: number;
  eligibility_status: EligibilityStatus;
  category_scores: Record<string, number>;
  eligibility_checks: EligibilityCheck[];
  strengths: string[];
  skill_gaps: string[];
  explanation: string;
  calculated_at: string;
}

export interface JobRequirement {
  requirement_type: string;
  classification: 'mandatory' | 'preferred' | 'uncertain';
  extracted_requirement: string;
  original_text: string;
  supporting_evidence: string;
  confidence: number;
}

export interface Job {
  id: string;
  fingerprint: string;
  title: string;
  company_name: string;
  company_initials: string;
  location: string;
  country: string;
  work_style: string;
  employment_type: string;
  experience_level: string;
  salary_min_jpy: number | null;
  salary_max_jpy: number | null;
  salary_display: string;
  language_primary: string;
  jlpt_requirement: string;
  english_requirement: string;
  new_grad_eligible: boolean;
  international_friendly: boolean;
  visa_sponsorship: 'yes' | 'no' | 'unknown';
  description_en: string;
  description_ja: string;
  responsibilities: string[];
  required_skills: string[];
  preferred_skills: string[];
  education_requirement: string;
  experience_requirement: string;
  application_stages: string[];
  requirements: JobRequirement[];
  ats_type: string;
  automation_compatibility: 'api_supported' | 'browser_assisted' | 'manual';
  source_name: string;
  original_url: string;
  posting_date: string;
  deadline_date: string | null;
  last_verified_at: string;
  status: string;
  ai_analyzed: boolean;
  is_demo_data: boolean;
  is_saved: boolean;
  application_id?: string | null;
  match: JobMatch | null;
}

export interface CandidateProfile {
  id: string;
  full_name: string;
  email: string;
  phone: string;
  country: string;
  current_location: string;
  headline: string;
  portfolio_url: string;
  linkedin_url: string;
  github_url: string;
  nationality: string;
  work_authorization: string;
  visa_status: string;
  requires_sponsorship: boolean;
  willing_to_relocate: boolean;
  preferred_jp_locations: string[];
  career_stage: string;
  is_demo_data: boolean;
  verified_fields: string[];
  educations: Array<{
    id: string;
    institution: string;
    degree: string;
    major: string;
    start_date: string;
    graduation_date: string;
    gpa_or_percentage: string;
    verified: boolean;
  }>;
  experiences: Array<{
    id: string;
    company: string;
    position: string;
    start_date: string;
    end_date: string;
    responsibilities: string;
    achievements: string;
    technologies: string[];
    verified: boolean;
  }>;
  skills: Array<{
    id: string;
    category: string;
    name: string;
    proficiency: string;
    years: number;
    verified: boolean;
  }>;
  projects: Array<{
    id: string;
    title: string;
    description: string;
    role: string;
    technologies: string[];
    achievements: string;
    project_url: string;
    verified: boolean;
  }>;
  languages: Array<{
    id: string;
    language: string;
    proficiency: string;
    certification: string;
    jlpt_level: string;
    verified: boolean;
  }>;
  answers: Array<{
    id: string;
    question_key: string;
    question_text: string;
    answer_text: string;
    language: string;
    verified: boolean;
    is_sensitive: boolean;
  }>;
  preferences: {
    desired_titles: string[];
    industries: string[];
    preferred_companies: string[];
    excluded_companies: string[];
    locations: string[];
    min_salary_jpy: number;
    employment_types: string[];
    work_styles: string[];
    max_jlpt_required: string;
    scoring_weights: Record<string, number>;
  };
}

export interface DocumentItem {
  id: string;
  title: string;
  category: string;
  language: string;
  file_name: string;
  mime_type: string;
  file_size_bytes: number;
  version: number;
  parsed_status: string;
  parsed_payload: {
    email?: string;
    phone?: string;
    jlpt_level?: string;
    github_url?: string;
    linkedin_url?: string;
    detected_skills?: string[];
    verification_required?: boolean;
    generated_from_verified_profile?: boolean;
  };
  content_preview: string;
  target_job_id?: string | null;
  created_at: string;
}

export interface ApplicationRecord {
  id: string;
  job_id: string;
  company_name: string;
  job_title: string;
  original_url: string;
  status: string;
  application_method: string;
  adapter_name: string;
  mode: string;
  confirmation_reference: string;
  manual_instructions: string[];
  missing_fields: string[];
  documents: Array<{ title: string; role: string; version: number }>;
  answers: Array<{ question: string; answer: string }>;
  notes: string;
  applied_at: string | null;
  interview_date: string | null;
  deadline_date: string | null;
  is_demo_data: boolean;
  created_at: string;
  updated_at: string;
}

export interface JobSource {
  id: string;
  company_name: string;
  website: string;
  careers_url: string;
  ats_type: string;
  source_category: string;
  access_method: string;
  monitoring_interval_minutes: number;
  status: string;
  last_checked_at: string | null;
  last_success_at: string | null;
  error_count: number;
  last_error: string;
}

export interface NotificationItem {
  id: string;
  category: string;
  title: string;
  message: string;
  link_target: string;
  is_read: boolean;
  created_at: string;
}

export interface ActivityEvent {
  id: string;
  application_id: string | null;
  event_type: string;
  severity: string;
  message: string;
  created_at: string;
}

export interface SystemSettings {
  application_mode: 'review_before_submission' | 'pre_authorized_submission';
  max_applications_per_day: number;
  min_fit_score: number;
  preferred_language: 'en' | 'ja';
  auto_analyze_discovered: boolean;
  notify_new_matches: boolean;
  notify_deadlines: boolean;
  demo_mode_banner?: boolean;
  scoring_weights: Record<string, number>;
  integrations?: Record<string, string>;
}
