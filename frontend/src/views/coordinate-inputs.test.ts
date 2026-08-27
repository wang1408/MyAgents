import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { describe, expect, it } from 'vitest'

describe('coordinate number input contract', () => {
  it.each(['HospitalSearchView.vue', 'HospitalDetailView.vue'])(
    '%s accepts six-decimal coordinate steps',
    (view) => {
      const source = readFileSync(resolve(process.cwd(), 'src/views', view), 'utf8')
      const coordinateInputs = source.match(/<el-input-number[^>]+(?:纬度|经度)[^>]*\/>/g) ?? []

      expect(coordinateInputs).toHaveLength(2)
      for (const input of coordinateInputs) {
        expect(input).toContain(':step="0.000001"')
        expect(input).toContain(':precision="6"')
      }
    },
  )
})
