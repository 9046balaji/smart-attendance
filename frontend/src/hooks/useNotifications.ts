import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import { api } from '@/api/client'
import { ENDPOINTS } from '@/api/endpoints'
import type { NotificationLog, Guardian, PaginatedResponse } from '@/types/api'

interface NotificationFilters {
  start_date?: string
  end_date?: string
  student_id?: string
  search?: string
  channel?: 'sms' | 'email'
  message_type?: 'warning_85' | 'critical_75' | 'review_cycle' | 'custom'
  status?: 'sent' | 'failed' | 'bounced' | 'delivered'
  page?: number
  page_size?: number
}

interface SendNotificationParams {
  student_ids?: string[]
  department?: string
  year?: number
  section?: string
  channel: 'sms' | 'email' | 'both'
  message_type: 'warning_85' | 'critical_75' | 'review_cycle' | 'custom'
  subject?: string
  message: string
  week?: number
}

export const useNotifications = (filters: NotificationFilters) => {
  return useQuery({
    queryKey: ['notifications', filters],
    queryFn: async () => {
      const params = new URLSearchParams()
      Object.entries(filters).forEach(([key, value]) => {
        if (value !== undefined) params.append(key, String(value))
      })
      
      const response = await api.get<PaginatedResponse<NotificationLog>>(
        `${ENDPOINTS.NOTIFICATIONS.LIST}?${params}`
      )
      return response.data
    },
    refetchInterval: 30000, // 30 seconds
  })
}

export const useGuardians = (studentId: string) => {
  return useQuery({
    queryKey: ['guardians', studentId],
    queryFn: async () => {
      if (!studentId) return []
      const response = await api.get<Guardian[]>(ENDPOINTS.NOTIFICATIONS.GUARDIANS(studentId))
      return response.data
    },
    enabled: !!studentId,
  })
}

export const useSendNotification = () => {
  const queryClient = useQueryClient()
  
  return useMutation({
    mutationFn: async (params: SendNotificationParams) => {
      const response = await api.post(ENDPOINTS.NOTIFICATIONS.SEND, params)
      return response.data
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['notifications'] })
    },
  })
}

export const useAddGuardian = () => {
  const queryClient = useQueryClient()
  
  return useMutation({
    mutationFn: async ({ studentId, guardian }: { studentId: string; guardian: Partial<Guardian> }) => {
      const response = await api.post(ENDPOINTS.NOTIFICATIONS.GUARDIAN_CREATE(studentId), guardian)
      return response.data
    },
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ['guardians', variables.studentId] })
    },
  })
}

export const useUpdateGuardian = () => {
  const queryClient = useQueryClient()
  
  return useMutation({
    mutationFn: async ({ studentId, guardianId, updates }: { 
      studentId: string; 
      guardianId: string; 
      updates: Partial<Guardian> 
    }) => {
      const response = await api.patch(`${ENDPOINTS.NOTIFICATIONS.GUARDIANS(studentId)}/${guardianId}`, updates)
      return response.data
    },
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ['guardians', variables.studentId] })
    },
  })
}

export const useDeleteGuardian = () => {
  const queryClient = useQueryClient()
  
  return useMutation({
    mutationFn: async ({ studentId, guardianId }: { studentId: string; guardianId: string }) => {
      const response = await api.delete(`${ENDPOINTS.NOTIFICATIONS.GUARDIANS(studentId)}/${guardianId}`)
      return response.data
    },
    onSuccess: (_, variables) => {
      queryClient.invalidateQueries({ queryKey: ['guardians', variables.studentId] })
    },
  })
}

export const useSmsCredits = () => {
  return useQuery({
    queryKey: ['sms-credits'],
    queryFn: async () => {
      const response = await api.get(ENDPOINTS.NOTIFICATIONS.SMS_CREDITS)
      return response.data
    },
  })
}