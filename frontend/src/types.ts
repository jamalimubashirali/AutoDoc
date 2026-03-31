export interface AuditEntry {
  timestamp: string;
  event_type: string;
  repo: string;
  branch: string;
  sha: string;
  change_type: string;
  rewrites_count: number;
  confidence_scores: number[];
  avg_confidence: number;
  pr_url?: string;
  pr_number?: number;
  auto_merged: boolean;
  error?: string;
  doc_impact?: boolean;
}

export interface StatsData {
  total_events: number;
  total_prs: number;
  auto_merge_rate: number;
  avg_confidence: number;
  health_score: number;
}
