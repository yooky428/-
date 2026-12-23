import { apiClient } from '@/api/client'
import type { PageData } from '@/types/api'
import type { AccountListQuery, AccountDetail, AccountItem } from '@/types/accounts'
import type { AccountStatus, RoleCode } from '@/types/auth'

export const accountsApi = {
  accounts(query: AccountListQuery = {}): Promise<PageData<AccountItem>> {
    return apiClient.get<PageData<AccountItem>>('/accounts', { query: { ...query } })
  },
  account(userId: number): Promise<AccountDetail> {
    return apiClient.get<AccountDetail>(`/accounts/${userId}`)
  },
  createAccount(payload: {
    name: string
    email: string
    password: string
    role_codes: RoleCode[]
  }): Promise<AccountDetail> {
    return apiClient.post<AccountDetail>('/accounts', payload)
  },
  replaceRoles(userId: number, roleCodes: RoleCode[]): Promise<AccountDetail> {
    return apiClient.put<AccountDetail>(`/accounts/${userId}/roles`, {
      role_codes: roleCodes,
    })
  },
  updateStatus(userId: number, status: AccountStatus): Promise<AccountDetail> {
    return apiClient.patch<AccountDetail>(`/accounts/${userId}/status`, { status })
  },
  resetPassword(userId: number, newPassword: string): Promise<{ reset: boolean }> {
    return apiClient.post<{ reset: boolean }>(`/accounts/${userId}/reset-password`, {
      new_password: newPassword,
    })
  },
}
