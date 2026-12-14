import { Mapping, Spec, TableJoin } from '../models/spec';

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

/** customers.CITY is in the joined table customers; CUST_ID is in the main table, src. */
export const aliasOf = (key: string) => key.includes('.') ? key.split('.')[0] : 'src';
export const columnOf = (key: string) => key.slice(key.indexOf('.') + 1);
/** The column as written in SQL. */
export const ref = (key: string) => key.includes('.') ? key : `src.${key}`;
export const mentions = (sql: string, alias: string) => new RegExp(`(?<![\\w.])[\`"]?${alias}[\`"]?\\s*\\.`, 'i').test(sql);

/** Joins that the mappings read from, and those on the way to them, each after the ones it depends on. Same rules as the server. */
export function neededJoins(joins: TableJoin[], mappings: Mapping[]): TableJoin[] {
  const sql = mappings.filter(m => m.status !== 'rejected').map(m => [m.expression, ...m.joins].join(' ')).join(' ');
  const todo = joins.filter(j => mentions(sql, j.alias) || (j.kind === 'inner' && j.status !== 'rejected')).map(j => j.alias);
  const want = new Set<string>();
  while (todo.length) {
    const alias = todo.pop()!;
    if (want.has(alias)) continue;
    want.add(alias);
    todo.push(...joins.find(j => j.alias === alias)!.keys.map(k => aliasOf(k.left)).filter(a => a !== 'src'));
  }
  const out: TableJoin[] = [], placed = new Set(['src']);
  while (out.length < want.size) {
    const ready = joins.filter(j => want.has(j.alias) && !placed.has(j.alias) && j.keys.every(k => placed.has(aliasOf(k.left))));
    if (!ready.length) return [...out, ...joins.filter(j => want.has(j.alias) && !placed.has(j.alias))];
    for (const j of ready) { out.push(j); placed.add(j.alias); }
  }
  return out;
}

/** Source columns an expression reads: alias.NAME, or a bare NAME outside quotes. */
export function columnsIn(sql: string, names: string[]): string[] {
  const words = new Set([...sql.replace(/'[^']*'/g, "''").matchAll(/(?:\b(\w+)\s*\.\s*)?\b([A-Za-z_]\w*)\b/g)]
    .map(m => (!m[1] || m[1].toLowerCase() === 'src' ? m[2] : `${m[1]}.${m[2]}`).toUpperCase()));
  return names.filter(n => words.has(n.toUpperCase()));
}
export const isBareColumn = (sql: string) => /^\s*(\w+\s*\.\s*)?[A-Za-z_]\w*\s*$/i.test(sql) && !/^\s*null\s*$/i.test(sql);
export const masks = (sql: string) => /\b(sha\d?|sha2_\w+|md5|hash|mask|right|substr|substring|regexp_replace)\s*\(/i.test(sql);

/** First draft of the SQL when a reviewer picks another source column. */
export function suggestSql(m: Mapping, source: string, sourceType: string): string {
  const old = m.source_columns[0];
  if (old && m.expression && (m.rule_type === 'trim' || m.rule_type === 'masking')) {
    return m.expression.replace(new RegExp(`\\b${ref(old).replace('.', '\\.')}\\b`, 'gi'), ref(source));
  }
  const base = (t: string) => t.replace(/\(.*/, '').trim().toUpperCase().replace(/^(VARCHAR2?|NVARCHAR|STRING|TEXT|CHAR)$/, 'CHAR');
  return !sourceType || base(sourceType) === base(m.target_type) ? ref(source) : `CAST(${ref(source)} AS ${m.target_type})`;
}

/** Rows the load includes: approved and recommended ones with an expression. */
const loaded = (m: Mapping) =>
  !!m.expression && m.rule_type !== 'generated' && (m.status === 'approved' || m.status === 'recommended');

export function toPySpark(spec: Spec): string {
  const rows = spec.mappings.filter(loaded);
  const py = (s: string) => JSON.stringify(s.replace(/\s+/g, ' ').trim());
  const tables = neededJoins(spec.joins ?? [], rows).map(j => {
    const keys = j.keys.map(k => ref(k.right)).join(', ');
    const steps = [`spark.table("${j.table}").alias("${j.alias}")`,
      ...(j.where ? [`.where(F.expr(${py(j.where)}))`] : []),
      ...(j.latest_by ? [`.withColumn("_n", F.expr(${py(`ROW_NUMBER() OVER (PARTITION BY ${keys} ORDER BY ${ref(j.latest_by)} DESC NULLS LAST)`)}))`,
        '.where("_n = 1").drop("_n")', `.alias("${j.alias}")`] : [])];
    return { alias: j.alias, load: steps.length > 1 ? `(${steps.join('\n    ')})` : steps[0], on: j.on, how: j.kind };
  });
  const lookups = [...new Set(rows.flatMap(m => m.joins))]
    .map(j => j.match(/JOIN\s+(\S+)\s+(\w+)\s+ON\s+(.+?);?$/i)).filter(j => !!j)
    .map(j => ({ alias: j[2], load: `spark.table("${j[1]}").alias("${j[2]}")`, on: j[3], how: 'left' }));
  const joins = [...tables, ...lookups];
  return [
    'from pyspark.sql import functions as F', '',
    `src = spark.table("${spec.source_table}").alias("src")`,
    ...joins.map(j => `${j.alias} = ${j.load}`), '',
    'df = (', '    src',
    ...joins.map(j => `    .join(${j.alias}, F.expr(${py(j.on)}), "${j.how}")`),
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
  const tables = new Map((spec.source_tables ?? []).map(t => [t.alias, t.name])), joins = new Map((spec.joins ?? []).map(j => [j.alias, j]));
  const from = (m: Mapping) => [...new Set(m.source_columns.map(aliasOf))];
  const head = ['Target column', 'Target type', 'Source table', 'Source column', 'Join', 'Rule type', 'Transformation (SQL)', 'Business rule',
    'Confidence %', 'Status', 'Rationale', 'Warnings', 'Reviewer decision', 'Reviewer comment'];
  const rows = spec.mappings.map(m => [m.target_column, m.target_type,
    from(m).map(a => tables.get(a) ?? spec.source_table).join(' '), m.source_columns.map(columnOf).join(' '),
    from(m).map(a => joins.get(a)).filter(j => !!j).map(j => `${j.on}${j.where ? ` AND ${j.where}` : ''}${j.latest_by ? `, latest ${columnOf(j.latest_by)}` : ''}`).join(' | '), m.rule_type, m.expression,
    m.business_rule, m.confidence, m.status, m.rationale, m.warnings.join(' | '), m.reviewer_decision, m.reviewer_comment]);
  return [head, ...rows].map(r => r.map(cell).join(',')).join('\n');
}
