import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ToolExecutionStatus from './ToolExecutionStatus.vue'

const statusLabels = {
  queued: '排队中',
  running: '执行中',
  success: '已完成',
  error: '执行失败',
  cancelled: '已取消',
} as const

describe('ToolExecutionStatus', () => {
  it.each(Object.entries(statusLabels))('renders %s with visible status text', (status, label) => {
    const wrapper = mount(ToolExecutionStatus, {
      props: {
        status: status as keyof typeof statusLabels,
        toolName: '医院知识检索',
      },
    })

    expect(wrapper.text()).toContain(label)
    expect(wrapper.text()).toContain(status)
    expect(wrapper.get('[role="status"]').attributes('aria-live')).toBe('polite')
    expect(wrapper.get('[role="status"]').attributes('aria-label')).toContain(label)
  })

  it('renders the tool name and optional detail, and marks running as busy', () => {
    const wrapper = mount(ToolExecutionStatus, {
      props: {
        status: 'running',
        toolName: '医院知识检索',
        detail: '正在筛选当前医院的有效资料',
      },
    })

    expect(wrapper.text()).toContain('医院知识检索')
    expect(wrapper.text()).toContain('正在筛选当前医院的有效资料')
    expect(wrapper.get('[role="status"]').attributes('aria-busy')).toBe('true')
  })
})
