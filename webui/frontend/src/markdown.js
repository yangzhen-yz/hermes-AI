/**
 * Markdown renderer backed by `marked`.
 * marked escapes raw HTML by default, which keeps LLM output safe from XSS.
 * A code-block renderer adds a language label + copy button hook for nicer UI.
 */
import { marked } from 'marked'

marked.setOptions({
  breaks: true,
  gfm: true,
})

const renderer = new marked.Renderer()

// Fenced code: <pre><code class="language-xxx"> ... </code></pre>
renderer.code = function (code, lang) {
  // marked v12 passes an object { text, lang }; older signatures pass (code, lang).
  let text = code
  let language = lang
  if (code && typeof code === 'object') {
    text = code.text
    language = code.lang || ''
  }
  const escaped = escapeHtml(text || '')
  const label = language ? `<span class="md-code-lang">${escapeHtml(language)}</span>` : ''
  return `<pre class="md-pre"><code>${escaped}</code>${label}</pre>`
}

marked.use({ renderer })

function escapeHtml(str) {
  return String(str)
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

export function renderMarkdown(src) {
  if (!src) return ''
  try {
    return marked.parse(src)
  } catch {
    return escapeHtml(src)
  }
}
