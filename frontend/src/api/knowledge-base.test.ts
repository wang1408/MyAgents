import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiClient } from './client'
import { deleteKnowledgeDocument, listKnowledgeDocuments, uploadKnowledgeDocuments } from './knowledge-base'

describe('knowledge-base admin API contract', () => {
  beforeEach(() => vi.restoreAllMocks())

  it('lists the current administrator hospital by default and permits platform filtering', async () => {
    const get = vi.spyOn(apiClient, 'get').mockResolvedValue({ data: { items: [], total: 0 } })

    await expect(listKnowledgeDocuments()).resolves.toEqual([])
    await listKnowledgeDocuments(7)

    expect(get).toHaveBeenNthCalledWith(1, '/knowledge-base/documents', { params: undefined })
    expect(get).toHaveBeenNthCalledWith(2, '/knowledge-base/documents', { params: { hospital_id: 7 } })
  })

  it('uploads all selected files using multipart keys expected by the admin endpoint', async () => {
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { items: [], total: 0 } })
    const pdf = new File(['pdf'], 'guide.pdf', { type: 'application/pdf' })
    const word = new File(['word'], 'notice.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' })

    await expect(uploadKnowledgeDocuments({ files: [pdf, word], hospitalId: 7, departmentId: 11 })).resolves.toEqual([])

    expect(post).toHaveBeenCalledWith('/knowledge-base/documents/upload', expect.any(FormData))
    const form = post.mock.calls[0][1] as FormData
    expect(post.mock.calls[0]).toHaveLength(2)
    expect(form.getAll('files')).toEqual([pdf, word])
    expect(form.get('hospital_id')).toBe('7')
    expect(form.get('department_id')).toBe('11')
  })

  it('removes a document through its document-scoped endpoint', async () => {
    const remove = vi.spyOn(apiClient, 'delete').mockResolvedValue({})

    await deleteKnowledgeDocument(23, 7)

    expect(remove).toHaveBeenCalledWith('/knowledge-base/documents/23', { params: { hospital_id: 7 } })
  })
})
