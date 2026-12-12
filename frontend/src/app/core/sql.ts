import { Mapping, Spec } from '../models/spec';

export interface Token { text: string; cls: string; }

const TOKENS = /(--[^\n]*)|('[^']*'|"[^"]*")|\b(INSERT|INTO|SELECT|FROM|LEFT|JOIN|ON|AS|CASE|WHEN|THEN|ELSE|END|AND|OR|IS|NULL|NOT|import|from|as)\b|\b([A-Za-z_]\w*)(?=\()/g;

/** Split code into tokens for highlighting. */
export function tokenize(code: string): Token[] {
  const out: Token[] = [];
  let last = 0;
  for (const m of code.matchAll(TOKENS)) {
    if (m.index > last) out.push({ text: code.slice(last, m.index), cls: '' });
    out.push({ text: m[0], cls: m[1] ? 'cm' : m[2] ? 'str' : m[3] ? 'k' : 'fn' });
    last = m.index + m[0].length;
  }
  if (last < code.length) out.push({ text: code.slice(last), cls: '' });
  return out;
}

/** Quick check while typing; the server parses the full SQL when it is generated. */
export function sqlError(sql: string): string | null {
  let depth = 0, quoted = false;
  for (const ch of sql) {
    if (ch === "'") quoted = !quoted;
    else if (!quoted && ch === '(') depth++;
    else if (!quoted && ch === ')' && --depth < 0) break;
  }
  if (quoted) return 'Quote not closed';
  if (depth) return 'Brackets not balanced';
  if (/\bCASE\b/i.test(sql) && !/\bEND\b/i.test(sql)) return 'CASE needs END';
  return null;
}

/** Rows the load includes: approved and recommended ones with an expression. */
const loaded = (m: Mapping) =>
  !!m.expression && m.rule_type !== 'generated' && (m.status === 'approved' || m.status === 'recommended');

export function toPySpark(spec: Spec): string {
  const rows = spec.mappings.filter(loaded);
  const py = (s: string) => JSON.stringify(s.replace(/\s+/g, ' ').trim());
  const joins = [...new Set(rows.flatMap(m => m.joins))]
    .map(j => j.match(/JOIN\s+(\S+)\s+(\w+)\s+ON\s+(.+?);?$/i)).filter(j => !!j);
  return [
    'from pyspark.sql import functions as F', '',
    `src = spark.table("${spec.source_table}").alias("src")`,
    ...joins.map(j => `${j[2]} = spark.table("${j[1]}").alias("${j[2]}")`), '',
    'df = (', '    src',
    ...joins.map(j => `    .join(${j[2]}, F.expr(${py(j[3])}), "left")`),
    '    .select(',
    ...rows.map(m => `        F.expr(${py(m.expression!)}).alias("${m.target_column}"),`),
    '    )', ')', '',
    `df.write.mode("append").saveAsTable("${spec.target_table}")`, '',
  ].join('\n');
}

export function toCsv(spec: Spec): string {
  const cell = (v: unknown) => {
    const t = String(v ?? '');
    return /[",\n]/.test(t) ? `"${t.replace(/"/g, '""')}"` : t;
  };
  const head = ['Target column', 'Target type', 'Source column', 'Rule type', 'Transformation (SQL)', 'Business rule',
    'Confidence %', 'Status', 'Rationale', 'Warnings', 'Reviewer decision', 'Reviewer comment'];
  const rows = spec.mappings.map(m => [m.target_column, m.target_type, m.source_columns.join(' '), m.rule_type, m.expression,
    m.business_rule, m.confidence, m.status, m.rationale, m.warnings.join(' | '), m.reviewer_decision, m.reviewer_comment]);
  return [head, ...rows].map(r => r.map(cell).join(',')).join('\n');
}
