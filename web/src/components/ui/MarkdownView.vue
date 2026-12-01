<!-- Markdown 渲染：html:false，天然防 XSS -->
<template>
  <div class="md" v-html="html"></div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import MarkdownIt from 'markdown-it'

const props = defineProps<{ text: string }>()

const md = new MarkdownIt({
  html: false, // 关键：不解析原始 HTML
  linkify: true,
  breaks: true,
})

// 外链一律新窗口 + noopener
const defaultLinkOpen =
  md.renderer.rules.link_open ||
  ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options))
md.renderer.rules.link_open = (tokens, idx, options, env, self) => {
  const t = tokens[idx]
  t.attrSet('target', '_blank')
  t.attrSet('rel', 'noopener noreferrer')
  return defaultLinkOpen(tokens, idx, options, env, self)
}

const html = computed(() => md.render(props.text || ''))
</script>

<style scoped>
.md {
  font-size: var(--text-base);
  line-height: 1.85;
  color: var(--text);
  word-break: break-word;
}

.md :deep(p) {
  margin: 0 0 0.7em;
}

.md :deep(p:last-child) {
  margin-bottom: 0;
}

.md :deep(h1),
.md :deep(h2),
.md :deep(h3) {
  margin: 1em 0 0.5em;
  font-size: var(--text-md);
  font-weight: 650;
}

.md :deep(ul),
.md :deep(ol) {
  margin: 0.4em 0 0.7em;
  padding-left: 1.4em;
}

.md :deep(li) {
  margin: 0.2em 0;
}

.md :deep(code) {
  padding: 1px 5px;
  border-radius: var(--radius-sm);
  background: var(--surface-sunken);
  font-size: 0.92em;
}

.md :deep(pre) {
  margin: 0.6em 0;
  padding: var(--space-3);
  overflow-x: auto;
  border-radius: var(--radius-sm);
  background: var(--surface-sunken);
  border: 1px solid var(--border);
}

.md :deep(pre code) {
  padding: 0;
  background: none;
}

.md :deep(blockquote) {
  margin: 0.6em 0;
  padding: 0.2em 0 0.2em var(--space-3);
  border-left: 3px solid var(--brand-300);
  color: var(--text-muted);
}

.md :deep(table) {
  width: 100%;
  margin: 0.6em 0;
  border-collapse: collapse;
  font-size: var(--text-sm);
}

.md :deep(th),
.md :deep(td) {
  padding: 6px 10px;
  border: 1px solid var(--border);
  text-align: left;
}

.md :deep(th) {
  background: var(--surface-raised);
  font-weight: 600;
}

.md :deep(a) {
  color: var(--brand-600);
  text-decoration: none;
}

.md :deep(a:hover) {
  text-decoration: underline;
}

.md :deep(hr) {
  margin: 1em 0;
  border: none;
  border-top: 1px solid var(--border);
}
</style>
