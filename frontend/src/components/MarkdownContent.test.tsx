import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { MarkdownContent } from './MarkdownContent'

function render(md: string) {
  return renderToStaticMarkup(createElement(MarkdownContent, { children: md }))
}

describe('MarkdownContent', () => {
  it('renders **a** as <strong>a</strong>', () => {
    expect(render('**a**')).toContain('<strong>a</strong>')
  })

  it('renders bullet list as <ul><li>', () => {
    const html = render('* x')
    expect(html).toContain('<ul>')
    expect(html).toContain('<li>')
  })

  it('renders <script> tag as escaped text, not an element', () => {
    const html = render('<script>alert(1)</script>')
    expect(html).not.toMatch(/<script\b/)
  })

  it('links have rel="noopener noreferrer"', () => {
    const html = render('[test](https://example.com)')
    expect(html).toContain('rel="noopener noreferrer"')
  })
})
