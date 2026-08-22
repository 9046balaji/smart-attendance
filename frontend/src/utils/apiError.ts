// FastAPI's `detail` field is a string for most errors but an array of
// pydantic validation-error objects ({type, loc, msg, input}) for 422s.
// Rendering that array/object directly as a toast/JSX child throws React error #31.
export function extractErrorDetail(detail: unknown, fallback: string): string {
  if (typeof detail === 'string' && detail.trim()) return detail
  if (Array.isArray(detail) && detail.length > 0) {
    return detail
      .map((item) => (item && typeof item === 'object' && 'msg' in item ? String((item as { msg: unknown }).msg) : String(item)))
      .join('; ')
  }
  return fallback
}
