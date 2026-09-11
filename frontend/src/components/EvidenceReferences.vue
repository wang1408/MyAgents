<template>
  <section
    v-if="props.references.length > 0"
    class="evidence-references"
    data-testid="evidence-references"
    aria-labelledby="evidence-references-title"
  >
    <div class="evidence-references__heading">
      <p class="evidence-references__eyebrow">Evidence</p>
      <h2 id="evidence-references-title">证据引用</h2>
    </div>

    <ul class="evidence-references__list" aria-label="证据引用列表">
      <li
        v-for="(reference, index) in props.references"
        :key="`${reference.document}-${reference.section}-${index}`"
        class="evidence-reference"
      >
        <dl class="evidence-reference__details">
          <div class="evidence-reference__item">
            <dt>文档</dt>
            <dd>{{ reference.document }}</dd>
          </div>

          <div class="evidence-reference__item">
            <dt>章节</dt>
            <dd>{{ reference.section }}</dd>
          </div>

          <div class="evidence-reference__item evidence-reference__item--source">
            <dt>来源</dt>
            <dd>
              <a
                v-if="reference.source_url"
                :href="reference.source_url"
                target="_blank"
                rel="noopener noreferrer"
              >
                {{ reference.source_url }}
              </a>
              <span v-else>未提供</span>
            </dd>
          </div>

          <div class="evidence-reference__item">
            <dt>核验时间</dt>
            <dd>{{ reference.verified_at || '未提供' }}</dd>
          </div>
        </dl>
      </li>
    </ul>
  </section>
</template>

<script setup lang="ts">
interface EvidenceReference {
  document: string
  section: string
  source_url: string
  verified_at: string | null
}

const props = defineProps<{
  references: EvidenceReference[]
}>()

</script>

<style scoped>
.evidence-references {
  width: 100%;
  padding: 20px;
  border: 1px solid #dce7e3;
  border-radius: 16px;
  background: #fff;
}

.evidence-references__heading {
  margin-bottom: 14px;
}

.evidence-references__eyebrow {
  margin: 0 0 4px;
  color: #3d8f7f;
  font-size: 11px;
  font-weight: 800;
  letter-spacing: .14em;
  text-transform: uppercase;
}

.evidence-references h2 {
  margin: 0;
  color: #17342f;
  font-size: 20px;
}

.evidence-references__list {
  display: grid;
  gap: 12px;
  margin: 0;
  padding: 0;
  list-style: none;
}

.evidence-reference {
  padding: 15px;
  border: 1px solid #e5eeeb;
  border-radius: 12px;
  background: #f8fbfa;
}

.evidence-reference__details {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px 18px;
  margin: 0;
}

.evidence-reference__item {
  min-width: 0;
}

.evidence-reference__item dt {
  margin-bottom: 4px;
  color: #71847f;
  font-size: 12px;
}

.evidence-reference__item dd {
  min-width: 0;
  margin: 0;
  color: #294c44;
  overflow-wrap: anywhere;
  line-height: 1.5;
}

.evidence-reference__item--source {
  grid-column: 1 / -1;
}

.evidence-reference a {
  color: #176f61;
  text-decoration: underline;
  text-underline-offset: 2px;
}

.evidence-reference a:focus-visible {
  outline: 3px solid rgba(23, 111, 97, .28);
  outline-offset: 3px;
  border-radius: 3px;
}

@media (max-width: 600px) {
  .evidence-references {
    padding: 16px;
  }

  .evidence-reference__details {
    grid-template-columns: 1fr;
  }

  .evidence-reference__item--source {
    grid-column: auto;
  }
}
</style>
