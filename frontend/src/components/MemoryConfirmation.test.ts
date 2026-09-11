import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import MemoryConfirmation from './MemoryConfirmation.vue'

const candidates = [
  { id: 'allergy-penicillin', field: '过敏史', value: '青霉素' },
  { id: 'medication-warfarin', field: '长期用药', value: '华法林' },
]

describe('MemoryConfirmation', () => {
  it('shows candidates with unchecked controls and does not confirm on selection alone', async () => {
    const wrapper = mount(MemoryConfirmation, {
      props: { candidates },
    })

    const checkboxes = wrapper.findAll('input[type="checkbox"]')
    expect(checkboxes).toHaveLength(2)
    expect(checkboxes.every((checkbox) => !(checkbox.element as HTMLInputElement).checked)).toBe(true)
    expect(wrapper.text()).toContain('过敏史')
    expect(wrapper.text()).toContain('青霉素')
    expect(wrapper.text()).toContain('长期用药')
    expect(wrapper.text()).toContain('华法林')
    expect(wrapper.get('fieldset').attributes('aria-describedby')).toBe('memory-confirmation-description')

    await checkboxes[0]!.setValue(true)

    expect(wrapper.emitted('confirm')).toBeUndefined()
  })

  it('emits the selected candidates only after an explicit confirm click', async () => {
    const wrapper = mount(MemoryConfirmation, {
      props: { candidates },
    })

    await wrapper.findAll('input[type="checkbox"]')[0]!.setValue(true)
    await wrapper.get('[data-testid="memory-confirm"]').trigger('click')

    expect(wrapper.emitted('confirm')).toEqual([[[candidates[0]]]])
  })

  it('supports dismiss without emitting confirm', async () => {
    const wrapper = mount(MemoryConfirmation, {
      props: { candidates },
    })

    await wrapper.get('[data-testid="memory-dismiss"]').trigger('click')

    expect(wrapper.emitted('dismiss')).toHaveLength(1)
    expect(wrapper.emitted('confirm')).toBeUndefined()
  })
})
