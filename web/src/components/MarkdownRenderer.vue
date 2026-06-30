<template>
  <div class="markdown-body" v-html="html"></div>
</template>

<script setup>
import { computed } from 'vue'
import { marked } from 'marked'
import hljs from 'highlight.js'

marked.setOptions({
  breaks: true,
  gfm: true,
})

const renderer = new marked.Renderer()
// Wrap code blocks with highlight.js
renderer.code = function ({ text, lang, escaped }) {
  const code = escaped ? text : escape(text)
  if (lang && hljs.getLanguage(lang)) {
    try {
      const highlighted = hljs.highlight(code, { language: lang }).value
      return `<pre><code class="hljs language-${lang}">${highlighted}</code></pre>`
    } catch {}
  }
  return `<pre><code>${code}</code></pre>`
}

marked.setOptions({ renderer })

const props = defineProps({
  content: { type: String, required: true },
})

const html = computed(() => {
  try {
    return marked.parse(props.content)
  } catch {
    return `<pre>${escape(props.content)}</pre>`
  }
})

function escape(html) {
  return html.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')
}
</script>

<style>
@import 'highlight.js/styles/github.css';

.markdown-body {
  font-size: 14px;
  line-height: 1.65;
  color: var(--ink-dark, #2c2c2c);
  word-break: break-word;
}

.markdown-body h1, .markdown-body h2, .markdown-body h3 {
  margin: 16px 0 8px;
  font-weight: 600;
  color: var(--ink-darker, #1a1a1a);
}
.markdown-body h1 { font-size: 20px; border-bottom: 1px solid var(--ink-weak, #e0d5c1); padding-bottom: 6px; }
.markdown-body h2 { font-size: 17px; }
.markdown-body h3 { font-size: 15px; }

.markdown-body p {
  margin: 4px 0 8px;
}
.markdown-body p:first-child { margin-top: 0; }
.markdown-body p:last-child { margin-bottom: 0; }

.markdown-body ul, .markdown-body ol {
  margin: 4px 0 8px;
  padding-left: 24px;
}
.markdown-body li { margin: 2px 0; }

.markdown-body code {
  font-family: var(--font-mono, 'Consolas', monospace);
  font-size: 12.5px;
  background: var(--ink-code-bg, #f5f2ec);
  padding: 1px 5px;
  border-radius: 3px;
  color: var(--ink-code, #5a3e2b);
}

.markdown-body pre {
  background: var(--ink-code-bg, #f5f2ec);
  border: 1px solid var(--ink-weak, #e0d5c1);
  border-radius: 6px;
  padding: 10px 14px;
  overflow-x: auto;
  margin: 8px 0;
}
.markdown-body pre code {
  background: none;
  padding: 0;
  font-size: 12.5px;
  line-height: 1.55;
  border-radius: 0;
}

.markdown-body blockquote {
  border-left: 3px solid var(--ink-wash, #b8a896);
  padding: 4px 12px;
  margin: 8px 0;
  color: var(--ink-medium, #6b5e4f);
  background: rgba(90, 122, 138, 0.04);
  border-radius: 0 4px 4px 0;
}

.markdown-body table {
  border-collapse: collapse;
  margin: 8px 0;
  font-size: 13px;
}
.markdown-body th, .markdown-body td {
  border: 1px solid var(--ink-weak, #e0d5c1);
  padding: 4px 10px;
  text-align: left;
}
.markdown-body th {
  background: var(--ink-code-bg, #f5f2ec);
  font-weight: 600;
}

.markdown-body a {
  color: var(--mountain-blue);
  text-decoration: underline;
}

.markdown-body strong { font-weight: 600; }
.markdown-body em { font-style: italic; }

.markdown-body hr {
  border: none;
  border-top: 1px solid var(--ink-weak, #e0d5c1);
  margin: 12px 0;
}
</style>
