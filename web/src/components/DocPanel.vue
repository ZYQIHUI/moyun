<template>
  <div :class="embedded ? 'doc-embedded' : ''">
    <Transition v-if="!embedded" name="modal">
      <div v-if="modelValue" class="modal-overlay" @click.self="$emit('update:modelValue', false)">
        <div class="modal-box doc-modal">
          <doc-inner />
        </div>
      </div>
    </Transition>
    <doc-inner v-if="embedded || modelValue" />
  </div>
</template>

<script setup>
import { ref, watch, defineComponent, h } from 'vue'

const props = defineProps({
  modelValue: Boolean,
  embedded: { type: Boolean, default: false },
})
const emit = defineEmits(['update:modelValue'])

const tab = ref('list')
const documents = ref([])
const selectedDoc = ref(null)
const uploading = ref(false)

const searchQuery = ref('')
const searchResults = ref([])
const searchDone = ref(false)

const qaQuery = ref('')
const qaAnswer = ref('')
const qaSources = ref([])
const qaLoading = ref(false)

watch(() => props.modelValue, (val) => {
  if (val) fetchDocs()
})

// Fetch docs on mount when embedded
if (props.embedded) fetchDocs()

async function fetchDocs() {
  try {
    const res = await fetch('/api/documents')
    const data = await res.json()
    documents.value = data.documents || []
  } catch {
    documents.value = []
  }
}

async function handleUpload(e) {
  const files = e.target.files
  if (!files || !files.length) return
  uploading.value = true
  try {
    for (const file of files) {
      const formData = new FormData()
      formData.append('file', file)
      await fetch('/api/documents/upload', { method: 'POST', body: formData })
    }
    await fetchDocs()
  } catch (err) {
    console.error('[DocPanel] Upload failed:', err)
  } finally {
    uploading.value = false
    e.target.value = ''
  }
}

async function selectDoc(doc) {
  try {
    const res = await fetch(`/api/documents/${doc.id}`)
    selectedDoc.value = await res.json()
  } catch {
    selectedDoc.value = doc
  }
}

async function deleteDoc(id) {
  try {
    await fetch(`/api/documents/${id}`, { method: 'DELETE' })
    if (selectedDoc.value?.id === id) selectedDoc.value = null
    await fetchDocs()
  } catch (err) {
    console.error('[DocPanel] Delete failed:', err)
  }
}

async function doSearch() {
  if (!searchQuery.value.trim()) return
  searchDone.value = false
  try {
    const res = await fetch('/api/documents/search', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: searchQuery.value.trim(), top_k: 10 }),
    })
    const data = await res.json()
    searchResults.value = data.results || []
    searchDone.value = true
  } catch {
    searchResults.value = []
    searchDone.value = true
  }
}

async function doQA() {
  if (!qaQuery.value.trim() || qaLoading.value) return
  qaLoading.value = true
  qaAnswer.value = ''
  qaSources.value = []
  try {
    const res = await fetch('/api/documents/qa', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ query: qaQuery.value.trim() }),
    })
    const data = await res.json()
    qaAnswer.value = data.answer || ''
    qaSources.value = data.sources || []
  } catch (err) {
    qaAnswer.value = '请求失败: ' + err.message
  } finally {
    qaLoading.value = false
  }
}

function formatSize(bytes) {
  if (!bytes) return '0 B'
  if (bytes < 1024) return bytes + ' B'
  if (bytes < 1024 * 1024) return (bytes / 1024).toFixed(1) + ' KB'
  return (bytes / (1024 * 1024)).toFixed(1) + ' MB'
}

// Inner component that renders the actual content
const DocInner = defineComponent({
  setup() {
    return () => h('div', { class: 'doc-inner-content' }, [
      // Tabs
      h('div', { class: 'doc-tabs' }, [
        h('button', {
          class: ['doc-tab', { active: tab.value === 'list' }],
          onClick: () => tab.value = 'list',
        }, '文档列表'),
        h('button', {
          class: ['doc-tab', { active: tab.value === 'search' }],
          onClick: () => tab.value = 'search',
        }, '搜索'),
        h('button', {
          class: ['doc-tab', { active: tab.value === 'qa' }],
          onClick: () => tab.value = 'qa',
        }, '问答'),
      ]),
      // Body
      h('div', { class: 'doc-body' }, [
        // List tab
        tab.value === 'list' ? h('div', [
          h('div', { class: 'doc-toolbar' }, [
            h('label', { class: 'upload-btn' }, [
              h('input', { type: 'file', multiple: true, hidden: true, onChange: handleUpload }),
              '上传文件',
            ]),
            h('span', { class: 'doc-count' }, `${documents.value.length} 个文档`),
          ]),
          uploading.value ? h('div', { class: 'doc-uploading' }, '上传中...') : null,
          documents.value.length === 0 && !uploading.value
            ? h('div', { class: 'doc-empty' }, '暂无文档。支持 PDF、Word、Excel、Markdown、TXT 等格式。')
            : h('div', { class: 'doc-list' }, documents.value.map(doc =>
              h('div', {
                key: doc.id,
                class: ['doc-item', { selected: selectedDoc.value?.id === doc.id }],
                onClick: () => selectDoc(doc),
              }, [
                h('span', { class: 'doc-ext' }, doc.ext.replace('.', '').toUpperCase()),
                h('div', { class: 'doc-info' }, [
                  h('span', { class: 'doc-name' }, doc.filename),
                  h('span', { class: 'doc-meta' }, [
                    `${formatSize(doc.size)} · ${doc.chunk_count} 块 · ${doc.status}`,
                    doc.has_embeddings ? h('span', { class: 'emb-badge' }, '向量') : null,
                  ]),
                ]),
                h('button', {
                  class: 'doc-del-btn',
                  onClick: (e) => { e.stopPropagation(); deleteDoc(doc.id); },
                  title: '删除',
                }, '×'),
              ])
            )),
          selectedDoc.value ? h('div', { class: 'doc-detail' }, [
            h('div', { class: 'detail-header' }, [
              h('span', { class: 'detail-name' }, selectedDoc.value.filename),
              h('button', { class: 'detail-close', onClick: () => selectedDoc.value = null }, '×'),
            ]),
            h('div', { class: 'detail-preview' }, [
              h('pre', { class: 'detail-text' }, selectedDoc.value.text_preview || '(无文本内容)'),
            ]),
            h('div', { class: 'detail-stats' }, [
              h('span', `字符数: ${selectedDoc.value.char_count}`),
              h('span', `分块数: ${selectedDoc.value.chunk_count}`),
              selectedDoc.value.parse_error ? h('span', { class: 'detail-error' }, selectedDoc.value.parse_error) : null,
            ]),
          ]) : null,
        ]) : null,
        // Search tab
        tab.value === 'search' ? h('div', [
          h('div', { class: 'search-input-wrap' }, [
            h('input', {
              class: 'doc-search-input',
              placeholder: '输入关键词搜索文档...',
              value: searchQuery.value,
              onInput: (e) => searchQuery.value = e.target.value,
              onKeydown: (e) => { if (e.key === 'Enter') doSearch(); },
            }),
            h('button', {
              class: 'doc-search-btn',
              disabled: !searchQuery.value.trim(),
              onClick: doSearch,
            }, '搜索'),
          ]),
          searchResults.value.length === 0 && searchDone.value
            ? h('div', { class: 'doc-empty' }, '未找到匹配内容')
            : h('div', { class: 'search-results' }, searchResults.value.map((r, i) =>
              h('div', { key: i, class: 'search-result-item' }, [
                h('div', { class: 'result-header' }, [
                  h('div', { class: 'result-header-left' }, [
                    h('span', { class: 'result-file' }, r.filename),
                    h('span', {
                      class: ['result-type-badge', r.search_type === 'vector' ? 'type-vector' : 'type-keyword'],
                    }, r.search_type === 'vector' ? '语义' : '关键词'),
                  ]),
                  h('span', { class: 'result-score' }, `匹配度 ${(r.score * 100).toFixed(0)}%`),
                ]),
                h('pre', { class: 'result-text' }, r.text),
              ])
            )),
        ]) : null,
        // Q&A tab
        tab.value === 'qa' ? h('div', [
          h('div', { class: 'qa-input-wrap' }, [
            h('textarea', {
              class: 'qa-input',
              placeholder: '基于上传文档提问...',
              rows: 2,
              value: qaQuery.value,
              onInput: (e) => qaQuery.value = e.target.value,
              onKeydown: (e) => { if (e.key === 'Enter' && e.ctrlKey) doQA(); },
            }),
            h('button', {
              class: 'doc-search-btn',
              disabled: !qaQuery.value.trim() || qaLoading.value,
              onClick: doQA,
            }, qaLoading.value ? '思考中...' : '提问'),
          ]),
          qaAnswer.value ? h('div', { class: 'qa-answer' }, [
            h('pre', { class: 'qa-answer-text' }, qaAnswer.value),
            qaSources.value.length ? h('div', { class: 'qa-sources' }, [
              h('span', { class: 'qa-sources-label' }, '来源:'),
              ...qaSources.value.map((s, i) =>
                h('span', { key: i, class: 'qa-source-tag' }, `${s.filename} (${(s.score * 100).toFixed(0)}%)`)
              ),
            ]) : null,
          ]) : null,
        ]) : null,
      ]),
    ])
  },
})
</script>

<style scoped>
.doc-modal {
  width: 780px;
  max-width: 90vw;
  max-height: 80vh;
}

.doc-embedded {
  height: 100%;
  display: flex;
  flex-direction: column;
}

.doc-inner-content {
  display: flex;
  flex-direction: column;
  height: 100%;
}

.doc-tabs {
  display: flex;
  gap: 2px;
  margin: 0 16px;
  flex-shrink: 0;
}

.doc-tab {
  font-size: 12px;
  padding: 4px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 2px;
  background: transparent;
  color: var(--ink-light);
  cursor: pointer;
  transition: all 0.15s;
}

.doc-tab:hover {
  color: var(--ink-medium);
  border-color: var(--ink-wash);
}

.doc-tab.active {
  background: var(--mountain-blue);
  border-color: var(--mountain-blue);
  color: #fff;
}

.doc-body {
  flex: 1;
  overflow-y: auto;
  padding: 14px 18px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.doc-toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
}

.upload-btn {
  padding: 5px 14px;
  border: 1px dashed var(--ink-wash);
  border-radius: 3px;
  background: transparent;
  color: var(--mountain-blue);
  font-size: 12px;
  cursor: pointer;
  transition: all 0.15s;
}

.upload-btn:hover {
  background: rgba(90, 122, 138, 0.06);
  border-color: var(--mountain-blue);
}

.doc-count {
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
}

.doc-uploading {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 12px;
  color: var(--ink-light);
  padding: 8px 0;
}

.doc-empty {
  text-align: center;
  color: var(--ink-light);
  font-size: 13px;
  padding: 40px 20px;
}

.doc-list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.doc-item {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  cursor: pointer;
  transition: all 0.15s;
}

.doc-item:hover {
  background: var(--paper-aged);
}

.doc-item.selected {
  border-color: var(--mountain-blue);
  background: rgba(90, 122, 138, 0.04);
}

.doc-ext {
  font-size: 10px;
  font-weight: 700;
  font-family: var(--font-mono);
  color: var(--mountain-blue);
  background: rgba(90, 122, 138, 0.08);
  padding: 2px 6px;
  border-radius: 2px;
  min-width: 36px;
  text-align: center;
  flex-shrink: 0;
}

.doc-info {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}

.doc-name {
  font-size: 13px;
  color: var(--ink-dark);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.doc-meta {
  font-size: 10px;
  color: var(--ink-light);
  font-family: var(--font-mono);
  display: flex;
  align-items: center;
  gap: 4px;
}

.emb-badge {
  font-size: 9px;
  padding: 0 4px;
  border-radius: 6px;
  background: rgba(74, 158, 110, 0.12);
  color: var(--jade-green, #4a9e6e);
  font-weight: 600;
  border: 1px solid rgba(74, 158, 110, 0.25);
}

.doc-del-btn {
  width: 24px;
  height: 24px;
  border: none;
  border-radius: 3px;
  background: transparent;
  color: var(--ink-light);
  font-size: 16px;
  cursor: pointer;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
  transition: all 0.15s;
}

.doc-del-btn:hover {
  background: var(--seal-red);
  color: #fff;
}

.doc-detail {
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  overflow: hidden;
}

.detail-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 8px 12px;
  background: var(--paper-aged);
  border-bottom: 1px solid var(--ink-faint);
}

.detail-name {
  font-size: 13px;
  font-weight: 600;
  color: var(--ink-dark);
}

.detail-close {
  background: none;
  border: none;
  font-size: 16px;
  color: var(--ink-light);
  cursor: pointer;
}

.detail-preview {
  max-height: 200px;
  overflow-y: auto;
  padding: 10px 12px;
  background: var(--paper-white);
}

.detail-text {
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-medium);
  font-family: var(--font-mono);
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
}

.detail-stats {
  display: flex;
  gap: 12px;
  padding: 6px 12px;
  font-size: 11px;
  color: var(--ink-light);
  font-family: var(--font-mono);
  border-top: 1px solid var(--ink-faint);
}

.detail-error {
  color: var(--seal-red);
}

.search-input-wrap {
  display: flex;
  gap: 8px;
}

.doc-search-input {
  flex: 1;
  padding: 7px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 3px;
  font-size: 13px;
  color: var(--ink-black);
  background: var(--paper-white);
  outline: none;
  font-family: var(--font-sans);
}

.doc-search-input:focus {
  border-color: var(--ink-wash);
}

.doc-search-btn {
  padding: 7px 16px;
  border: none;
  border-radius: 3px;
  background: var(--mountain-blue);
  color: #fff;
  font-size: 12px;
  cursor: pointer;
  flex-shrink: 0;
  transition: opacity 0.15s;
}

.doc-search-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}

.search-results {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.search-result-item {
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  overflow: hidden;
}

.result-header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  padding: 6px 10px;
  background: var(--paper-aged);
  border-bottom: 1px solid var(--ink-faint);
}

.result-header-left {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
}

.result-type-badge {
  font-size: 9px;
  padding: 1px 5px;
  border-radius: 6px;
  font-weight: 600;
  flex-shrink: 0;
}

.type-vector {
  background: rgba(90, 122, 138, 0.12);
  color: var(--mountain-blue);
  border: 1px solid rgba(90, 122, 138, 0.25);
}

.type-keyword {
  background: rgba(184, 134, 11, 0.1);
  color: var(--accent-orange, #b8860b);
  border: 1px solid rgba(184, 134, 11, 0.2);
}

.result-file {
  font-size: 12px;
  font-weight: 600;
  color: var(--ink-dark);
}

.result-score {
  font-size: 11px;
  color: var(--jade-green, #4a9e6e);
  font-family: var(--font-mono);
}

.result-text {
  padding: 8px 10px;
  font-size: 11px;
  line-height: 1.5;
  color: var(--ink-medium);
  font-family: var(--font-mono);
  white-space: pre-wrap;
  word-break: break-all;
  margin: 0;
  max-height: 120px;
  overflow-y: auto;
}

.qa-input-wrap {
  display: flex;
  gap: 8px;
  align-items: flex-start;
}

.qa-input {
  flex: 1;
  padding: 8px 12px;
  border: 1px solid var(--ink-faint);
  border-radius: 3px;
  font-size: 13px;
  color: var(--ink-black);
  background: var(--paper-white);
  outline: none;
  font-family: var(--font-sans);
  resize: vertical;
  min-height: 48px;
}

.qa-input:focus {
  border-color: var(--ink-wash);
}

.qa-answer {
  border: 1px solid var(--ink-faint);
  border-radius: 4px;
  overflow: hidden;
}

.qa-answer-text {
  padding: 12px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--ink-dark);
  font-family: var(--font-sans);
  white-space: pre-wrap;
  word-break: break-word;
  margin: 0;
  background: var(--paper-white);
  max-height: 300px;
  overflow-y: auto;
}

.qa-sources {
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 6px 12px;
  border-top: 1px solid var(--ink-faint);
  flex-wrap: wrap;
}

.qa-sources-label {
  font-size: 11px;
  color: var(--ink-light);
}

.qa-source-tag {
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 8px;
  background: rgba(90, 122, 138, 0.08);
  color: var(--ink-medium);
  font-family: var(--font-mono);
}
</style>
