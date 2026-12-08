export type AdvisoryStatus =
  | "advisory"
  | "no_source"
  | "emergency"
  | "refused"
  | "off_topic"
  | "fallback_text";

export interface LikelyIssue {
  name: string;
  confidence: "high" | "medium" | "low";
  why: string;
}

export interface AdviceSection {
  cultural: string[];
  biological: string[];
  chemical: string[];
}

export interface SourceCitation {
  title: string;
  publisher: string;
  date: string;
  page?: number | string | null;
  url: string;
}

export interface EscalationContacts {
  kisan_call_centre: string;
  kvk_note: string;
  emergency_number?: string | null;
  poison_helpline?: string | null;
}

export interface SprayWindowInfo {
  available?: boolean;
  spray_recommended?: boolean | null;
  best_slots?: string[];
  reason?: string;
}

export interface DiseaseRiskInfo {
  label?: string;
  crop?: string;
  risk_level?: string;
  explanation?: string;
}

export interface ChatResponsePayload {
  status: AdvisoryStatus;
  likely_issues: LikelyIssue[];
  advice: AdviceSection;
  follow_up_question?: string | null;
  weather_note: string;
  spray_window?: SprayWindowInfo | null;
  disease_risk?: DiseaseRiskInfo | null;
  sources: SourceCitation[];
  safety_notice: string;
  escalation: EscalationContacts;
  plain_text?: string | null;
}

export interface ChatTurn {
  id: string;
  role: "user" | "assistant";
  content: string;
  timestamp: string;
  payload?: ChatResponsePayload;
  isError?: boolean;
}

export interface CropOption {
  id: string;
  label: string;
}
