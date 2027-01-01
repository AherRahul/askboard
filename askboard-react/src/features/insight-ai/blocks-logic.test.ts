import { describe, expect, it } from 'vitest';
import { approvalToken, chartBlock, entityUrl, liveAnswer, pendingQuestion, storedAnswer } from './blocks-logic';
import { startAnswer } from './insight-ai-logic';
import type { IAiMessage } from './insight-ai-types';

function message(overrides: Partial<IAiMessage>): IAiMessage {
  return {
    id: 1,
    role: 'assistant',
    content: '',
    blocks: [],
    sources: null,
    unfiltered: false,
    out_of_steps: false,
    usage: null,
    status: 'complete',
    created_at: '2026-12-24T00:00:00Z',
    ...overrides
  };
}

describe('chart blocks', () => {
  it('turns array rows and column objects into what ChartView reads', () => {
    const chart = chartBlock({
      type: 'chart',
      chart_type: 'bar',
      title: 'Revenue by region',
      x: 'region',
      y: ['revenue'],
      columns: [{ name: 'region' }, { name: 'revenue' }],
      rows: [
        ['North America', 764366.05],
        ['Europe', 500000]
      ]
    });
    expect(chart.chartType).toBe('bar');
    expect(chart.config).toEqual({ x: 'region', y: ['revenue'] });
    expect(chart.reply.columns).toEqual(['region', 'revenue']);
    expect(chart.reply.rows[0]).toEqual({ region: 'North America', revenue: 764366.05 });
    expect(chart.reply.labels).toEqual({});
  });

  it("passes the columns' friendly names on, so the legend does not show raw column names", () => {
    const chart = chartBlock({
      type: 'chart',
      chart_type: 'line',
      x: 'month',
      y: ['gmv_total', 'gmv_last_year'],
      columns: [
        { name: 'month', label: 'month' },
        { name: 'gmv_total', label: 'GMV' },
        { name: 'gmv_last_year', label: 'GMV same month last year' }
      ],
      rows: [['2026-01-01', 7.2, 3.7]]
    });
    expect(chart.reply.labels).toEqual({ gmv_total: 'GMV', gmv_last_year: 'GMV same month last year' });
  });

  it('keeps object rows, a single y and the series', () => {
    const chart = chartBlock({
      type: 'chart',
      x: 'month',
      y: 'orders',
      series: 'channel',
      rows: [{ month: 'Jan', orders: 3 }]
    });
    expect(chart.chartType).toBe('bar');
    expect(chart.config).toEqual({ x: 'month', y: ['orders'], series: 'channel' });
    expect(chart.reply.columns).toEqual(['month', 'orders']);
  });
});

describe('links', () => {
  it('opens charts and datasets, and prefers the block address', () => {
    expect(entityUrl('chart', 4)).toBe('/app/charts/4/edit');
    expect(entityUrl('dataset', 9)).toBe('/app/datasets/9');
    expect(entityUrl('dashboard', 2)).toBeNull();
    expect(entityUrl('dashboard', 2, '/app/dashboards/sales')).toBe('/app/dashboards/sales');
  });

  it('reads an approval token from the block or its link', () => {
    expect(approvalToken({ type: 'approval', token: 'abc' })).toBe('abc');
    expect(
      approvalToken({ type: 'approval', approval_url: 'https://x.localhost/app/ai-approvals/t%2B1?from=chat' })
    ).toBe('t+1');
    expect(approvalToken({ type: 'approval' })).toBe('');
  });
});

describe('answers', () => {
  it('reads a stored answer, its error and its flags', () => {
    const view = storedAnswer(
      message({
        status: 'error',
        error: {
          code: 'provider_auth',
          message: 'Something went wrong answering.',
          detail: 'The provider rejected the API key.'
        },
        unfiltered: true
      })
    );
    expect(view.error).toEqual({
      code: 'provider_auth',
      message: 'Something went wrong answering.',
      detail: 'The provider rejected the API key.'
    });
    expect(view.unfiltered).toBe(true);
    expect(view.streaming).toBe(false);
    expect(storedAnswer(message({ status: 'out_of_steps' })).outOfSteps).toBe(true);
  });

  it('flags a live answer whose steps ran raw SQL', () => {
    const state = {
      ...startAnswer('q'),
      sources: { summary: { queries: 1, rows: 4, sources: 1 }, steps: [{ tool: 'run_sql', unfiltered: true }] }
    };
    const view = liveAnswer(state);
    expect(view.unfiltered).toBe(true);
    expect(view.streaming).toBe(true);
  });

  it('finds the question an answer waits on', () => {
    const waiting = message({
      status: 'awaiting_user',
      blocks: [{ type: 'question', question: 'Gross or net?', choices: ['Gross', 'Net'], tool_use_id: 'toolu_1' }]
    });
    expect(pendingQuestion(waiting)).toEqual({ toolUseId: 'toolu_1', question: 'Gross or net?' });
    expect(pendingQuestion(message({ blocks: waiting.blocks }))).toBeNull();
    expect(pendingQuestion(undefined)).toBeNull();
  });
});
