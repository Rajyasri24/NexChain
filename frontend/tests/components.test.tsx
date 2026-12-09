import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import { EmptyState, MetricCard, PageHeader, Panel, StatusPill } from '../src/components/UI'

describe('shared workspace components', () => {
  it('renders business metrics and their captions', () => {
    const html=renderToStaticMarkup(<MetricCard label="Ready shipments" value={12} meta="Awaiting dispatch" tone="green" />)
    expect(html).toContain('Ready shipments'); expect(html).toContain('12'); expect(html).toContain('Awaiting dispatch')
  })
  it('renders operational status with its text and tone', () => {
    const html=renderToStaticMarkup(<StatusPill tone="orange">Needs action</StatusPill>)
    expect(html).toContain('status-pill orange'); expect(html).toContain('Needs action')
  })
  it('renders panel heading, controls and child content', () => {
    const html=renderToStaticMarkup(<Panel title="Recovery" action={<button>Approve</button>}>Material allocation</Panel>)
    expect(html).toContain('<h3>Recovery</h3>');expect(html).toContain('Approve');expect(html).toContain('Material allocation')
  })
  it('provides a meaningful empty state and retry action', () => {
    const html=renderToStaticMarkup(<EmptyState title="No records" copy="Upload a CSV" action={<button>Retry</button>}/>)
    expect(html).toContain('No records');expect(html).toContain('Upload a CSV');expect(html).toContain('Retry')
  })
  it('renders a single page heading with business context', () => {
    const html=renderToStaticMarkup(<PageHeader eyebrow="Operations" title="Delivery watchlist" copy="Review exceptions" />)
    expect(html).toContain('<h1>Delivery watchlist</h1>');expect(html).toContain('Review exceptions')
  })
})
