type AnyRecord = Record<string, unknown>

export function toObject(raw: unknown, context: string): AnyRecord {
  if (!raw || typeof raw !== 'object' || Array.isArray(raw)) {
    throw new Error(`${context}: expected an object response`)
  }
  return raw as AnyRecord
}

export function requiredString(raw: AnyRecord, key: string, context: string): string {
  const value = raw[key]
  if (value === undefined || value === null) {
    throw new Error(`${context}: missing required field '${key}'`)
  }
  const text = String(value).trim()
  if (!text) {
    throw new Error(`${context}: required field '${key}' is empty`)
  }
  return text
}

export function optionalString(raw: AnyRecord, key: string): string | undefined {
  const value = raw[key]
  if (value === undefined || value === null) return undefined
  const text = String(value).trim()
  return text || undefined
}

export function requiredNumber(raw: AnyRecord, key: string, context: string): number {
  const value = raw[key]
  if (value === undefined || value === null) {
    throw new Error(`${context}: missing required field '${key}'`)
  }
  const numeric = Number(value)
  if (!Number.isFinite(numeric)) {
    throw new Error(`${context}: field '${key}' is not a valid number`)
  }
  return numeric
}

export function optionalNumber(raw: AnyRecord, key: string): number | undefined {
  const value = raw[key]
  if (value === undefined || value === null) return undefined
  const numeric = Number(value)
  return Number.isFinite(numeric) ? numeric : undefined
}

export function requiredBoolean(raw: AnyRecord, key: string, context: string): boolean {
  const value = raw[key]
  if (value === undefined || value === null) {
    throw new Error(`${context}: missing required field '${key}'`)
  }
  return Boolean(value)
}

export function optionalBoolean(raw: AnyRecord, key: string): boolean | undefined {
  const value = raw[key]
  if (value === undefined || value === null) return undefined
  return Boolean(value)
}

export function requiredArray(raw: AnyRecord, key: string, context: string): unknown[] {
  const value = raw[key]
  if (!Array.isArray(value)) {
    throw new Error(`${context}: field '${key}' must be an array`)
  }
  return value
}

export function optionalStringArray(raw: AnyRecord, key: string): string[] | undefined {
  const value = raw[key]
  if (!Array.isArray(value)) return undefined
  return value.map((entry) => String(entry))
}

export function requiredEnum<T extends string>(
  raw: AnyRecord,
  key: string,
  allowed: readonly T[],
  context: string
): T {
  const value = requiredString(raw, key, context)
  if (!allowed.includes(value as T)) {
    throw new Error(`${context}: field '${key}' has unsupported value '${value}'`)
  }
  return value as T
}
