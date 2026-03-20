import { format, formatDistanceToNow, parseISO } from 'date-fns'

export const formatDate = (d: string | Date, fmt = 'MMM dd, yyyy HH:mm'): string => {
  if (!d) return '-'
  try {
    const date = typeof d === 'string' ? parseISO(d) : d
    return format(date, fmt)
  } catch {
    return String(d)
  }
}

export const formatTime = (d: string | Date): string => {
  if (!d) return '-'
  try {
    const date = typeof d === 'string' ? parseISO(d) : d
    return format(date, 'hh:mm a')
  } catch {
    return String(d)
  }
}

export const formatRelativeTime = (d: string | Date): string => {
  if (!d) return '-'
  try {
    const date = typeof d === 'string' ? parseISO(d) : d
    return formatDistanceToNow(date, { addSuffix: true })
  } catch {
    return String(d)
  }
}

export const formatPercent = (n: number, decimals = 1): string => {
  if (n == null || Number.isNaN(n)) return '-'
  return `${n.toFixed(decimals)}%`
}

export const formatConfidence = (n: number): string => {
  return formatPercent(n)
}

export const getConfidenceColor = (n: number): string => {
  if (n >= 95) return 'text-success'
  if (n >= 85) return 'text-warning'
  if (n >= 75) return 'text-danger'
  return 'text-danger'
}

export const truncateText = (s: string, len = 50): string => {
  if (!s) return ''
  return s.length > len ? `${s.substring(0, len)}...` : s
}