import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import EvidenceReferences from './EvidenceReferences.vue'

describe('EvidenceReferences', () => {
  it('renders the document, section, source URL, and verification time', () => {
    const wrapper = mount(EvidenceReferences, {
      props: {
        references: [
          {
            document: '门诊科室接诊范围',
            section: '呼吸内科',
            source_url: 'https://hospital.example/respiratory',
            verified_at: '2026-09-10T08:30:00Z',
          },
        ],
      },
    })

    expect(wrapper.text()).toContain('门诊科室接诊范围')
    expect(wrapper.text()).toContain('呼吸内科')
    expect(wrapper.text()).toContain('https://hospital.example/respiratory')
    expect(wrapper.text()).toContain('2026-09-10T08:30:00Z')

    const sourceLink = wrapper.get('a')
    expect(sourceLink.attributes('href')).toBe('https://hospital.example/respiratory')
    expect(sourceLink.attributes('target')).toBe('_blank')
    expect(sourceLink.attributes('rel')).toBe('noopener noreferrer')
  })

  it('does not render a placeholder when there are no references', () => {
    const wrapper = mount(EvidenceReferences, {
      props: { references: [] },
    })

    expect(wrapper.find('[data-testid="evidence-references"]').exists()).toBe(false)
    expect(wrapper.text().trim()).toBe('')
  })
})
