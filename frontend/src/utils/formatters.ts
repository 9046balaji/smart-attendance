import { format, parseISO } from 'date-fns'

export const formatDate = (dateString: string) => {
  if (!dateString) return '-'
  try {
    return format(parseISO(dateString), 'MMM dd, yyyy HH:mm')
  } catch {
    return dateString
  }
}

export const formatTime = (dateString: string) => {
  if (!dateString) return '-'
  try {
    return format(parseISO(dateString), 'HH:mm:ss')
  } catch {
    return dateString
  }
}