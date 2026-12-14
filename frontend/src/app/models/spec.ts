export type RuleType = 'direct' | 'trim' | 'type_conversion' | 'masking' | 'lookup' | 'constant'
  | 'audit' | 'generated' | 'derived' | 'business_rule_required';
export type Status = 'recommended' | 'review' | 'gap' | 'approved' | 'rejected';

export interface Alternative { source: string; score: number; why_not?: string; }
export interface Signals { name?: number; meaning?: number; data_fit?: number; history?: number; total?: number; }

export interface Mapping {
  target_column: string; target_type: string; source_columns: string[];
  rule_type: RuleType; expression: string | null; business_rule: string;
  confidence: number; status: Status; rationale: string;
  evidence: string[]; warnings: string[]; alternatives: Alternative[];
  signals: Signals; pii: boolean; joins: string[];
  reviewer_decision: string | null; reviewer_comment: string | null;
  reviewed_by?: string | null; reviewed_at?: string | null;
}

export interface SourceTable { name: string; alias: string; rows: number; why: string; }
/** Two columns that must be equal, named as in source_profile. */
export interface JoinKey { left: string; right: string; trim?: boolean; }
export interface TableJoin {
  table: string; alias: string; keys: JoinKey[]; kind: 'left' | 'inner'; latest_by: string | null; where: string | null;
  confidence: number; status: Status; declared: boolean; match_pct: number | null; max_rows: number | null;
  rationale: string; warnings: string[]; alternatives: { keys: JoinKey[]; score: number }[]; on: string;
  reviewer_decision: string | null; reviewed_by?: string | null; reviewed_at?: string | null;
}

export interface TargetColumn { name: string; data_type: string; nullable: boolean; description: string; identity: boolean; }

export interface ColumnProfile {
  data_type: string; rows_profiled: number; null_pct: number; distinct_pct: number;
  patterns: { pattern: string; pct: number }[]; max_length: number | null; pii_class: string | null;
  min?: string; max?: string; distinct_codes?: string[];
}

export interface Spec {
  spec_version: string; generated_at: string; source_table: string; target_table: string;
  dialect: string; threshold: number; model: string | null; rows_profiled: number;
  summary: { target_columns: number; recommended: number; review: number; gap: number; unused_source_columns: number };
  mappings: Mapping[]; target_columns: TargetColumn[]; unused_source_columns: string[];
  /** Columns of the main table by name, and of joined tables as alias.COLUMN. */
  source_profile: Record<string, ColumnProfile>;
  source_tables?: SourceTable[]; joins?: TableJoin[];
}
