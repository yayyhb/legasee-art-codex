import { createHash, createHmac, timingSafeEqual } from 'node:crypto';

const problems = {
  VALIDATION_ERROR: [422, 'Invalid input', 'Ungültige Eingabe'],
  UNAUTHENTICATED: [401, 'Please sign in', 'Bitte anmelden'],
  NOT_FOUND: [404, 'Not found', 'Nicht gefunden'],
  FORBIDDEN: [403, 'Action unavailable', 'Aktion nicht verfügbar'],
  IDEMPOTENCY_CONFLICT: [409, 'Request key already used', 'Anfrageschlüssel bereits verwendet'],
  PROVIDER_UNAVAILABLE: [503, 'Service unavailable', 'Dienst nicht verfügbar'],
  EXPORT_LIMIT: [413, 'The local export supports up to 256 text memories', 'Der lokale Export unterstützt bis zu 256 Texterinnerungen'],
  INTERNAL_ERROR: [500, 'Request failed', 'Anfrage fehlgeschlagen'],
  QUOTA_EXCEEDED: [409, 'Local upload budget reached', 'Lokales Uploadkontingent ausgeschöpft'],
  UPLOAD_TOO_LARGE: [413, 'File exceeds the local size limit', 'Datei überschreitet das lokale Größenlimit'],
  INVALID_TRANSITION: [409, 'Upload unavailable in this state', 'Upload in diesem Zustand nicht möglich'],
  CHECKSUM_MISMATCH: [422, 'File size or checksum differs', 'Dateigröße oder Prüfsumme weicht ab'],
} as const;
export class Problem extends Error {
  constructor(readonly code: keyof typeof problems) { super(code); }
  response(language: string, requestId: string) {
    const [status, en, de] = problems[this.code];
    return { status, code: this.code, title: language.startsWith('de') ? de : en,
      type: 'urn:legasee:problem:' + this.code.toLowerCase(), requestId };
  }
}
export const invalid = (): never => { throw new Problem('VALIDATION_ERROR'); };
export const hidden = (): never => { throw new Problem('NOT_FOUND'); };
export function config(name: string) {
  const value = process.env[name];
  if (!value) throw new Error('Missing local setting: ' + name);
  return value;
}
export function uuid(value: unknown): value is string {
  return typeof value === 'string' && /^[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}$/i.test(value);
}
export function obj(value: unknown, keys: string[]): Record<string, unknown> {
  if (!value || typeof value !== 'object' || Array.isArray(value) ||
      Object.keys(value).some(k => !keys.includes(k))) return invalid();
  return value as Record<string, unknown>;
}
export function label(value: unknown) {
  if (typeof value !== 'string' || !value.trim() || [...value.trim()].length > 200 ||
      /[\u0000-\u001f]/u.test(value)) return invalid();
  return value.trim();
}
function date(value: unknown) {
  if (value == null) return null;
  if (typeof value !== 'string' || !/^\d{4}-\d{2}-\d{2}$/.test(value) || value.startsWith('0000')) return invalid();
  const parsed = new Date(value + 'T00:00:00Z');
  if (!Number.isFinite(parsed.valueOf()) || parsed.toISOString().slice(0,10) !== value) return invalid();
  return value;
}
export function archiveInput(body: unknown) {
  const input = obj(body, ['title','person']);
  const title = label(input.title);
  if (input.person === undefined) return {title, person: null};
  const p = obj(input.person, ['displayName','lifeStatus','birthStart','birthEnd']);
  const lifeStatus = p.lifeStatus === undefined ? 'unknown' : p.lifeStatus;
  if (lifeStatus !== 'living' && lifeStatus !== 'unknown') return invalid();
  const birthStart = date(p.birthStart), birthEnd = date(p.birthEnd);
  if (birthStart && birthEnd && birthStart > birthEnd) return invalid();
  return {title, person: {displayName: label(p.displayName), lifeStatus, birthStart, birthEnd}};
}
export function hash(value: string) { return createHash('sha256').update(value).digest('hex'); }
export function cursor(actor: string, workspace: string, stamp: string, id: string) {
  const data = Buffer.from(JSON.stringify([stamp,id])).toString('base64url');
  const tag = createHmac('sha256', config('LEGASEE_CURSOR_KEY')).update([actor,workspace,data].join('/')).digest('base64url');
  return data + '.' + tag;
}
export function readCursor(actor: string, workspace: string, token: unknown, order:'timestamp'|'date'='timestamp') {
  if (token === undefined) return null;
  if (typeof token !== 'string' || token.length > 300) return invalid();
  try {
    const [stamp,id] = JSON.parse(Buffer.from(token.split('.')[0], 'base64url').toString());
    if (!uuid(id) || typeof stamp !== 'string' ||
        (order==='date' ? date(stamp)!==stamp : new Date(stamp).toISOString()!==stamp)) return invalid();
    const expected = Buffer.from(cursor(actor,workspace,stamp,id));
    const actual = Buffer.from(token);
    if (expected.length !== actual.length || !timingSafeEqual(expected,actual)) return invalid();
    return {stamp,id};
  } catch { return invalid(); }
}
