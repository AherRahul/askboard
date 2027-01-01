import { describe, expect, it } from 'vitest';
import {
  applyEvent,
  countdown,
  errorCard,
  fileProblem,
  knowsLabel,
  readyChip,
  SseParser,
  sourcesLine,
  startAnswer,
  usageLine
} from './insight-ai-logic';
import { inlineTokens, parseMarkdown, tableCells } from './markdown-logic';

describe('labels', () => {
  it('counts what the chat knows (3.5)', () => {
    expect(knowsLabel(0)).toBe('Knows nothing yet');
    expect(knowsLabel(1)).toBe('Knows 1 table');
    expect(knowsLabel(2)).toBe('Knows 2 tables');
    expect(knowsLabel(2, 21)).toBe('Knows 2 tables');
    expect(knowsLabel(0, 21)).toBe('Knows 21 datasets');
    expect(knowsLabel(0, 1)).toBe('Knows 1 dataset');
    expect(readyChip(1, 3, 1)).toBe('Ready with 1 table, 3 datasets, 1 verified answer');
    expect(readyChip(0, 2, 0)).toBe('Ready with 2 datasets');
    expect(readyChip(0, 0, 0)).toBe('Nothing described yet');
  });

  it('writes the Sources and steps summary and the usage line (3.8)', () => {
    expect(sourcesLine({ queries: 1, rows: 4, sources: 1 })).toBe('1 query, 4 rows from 1 source');
    expect(sourcesLine({ queries: 2, rows: 1, sources: 2 })).toBe('2 queries, 1 row from 2 sources');
    expect(usageLine({ tokens: 11625, cached_tokens: 0, model_calls: 2 })).toBe('11,625 tokens · 2 model calls');
    expect(usageLine({ tokens: 27771, cached_tokens: 21480, model_calls: 4 })).toBe(
      '27,771 tokens · 21,480 from cache · 4 model calls'
    );
  });

  it('counts down in minutes and seconds', () => {
    expect(countdown(29 * 60_000 + 56_000)).toBe('29:56');
    expect(countdown(-5)).toBe('00:00');
  });

  it('turns stream errors into the cards of 3.15', () => {
    expect(errorCard('provider_rate_limited', null, false).lines[0]).toBe(
      'The AI provider is limiting requests from this workspace.'
    );
    expect(errorCard('provider_auth', 'The provider rejected the API key.', true).lines).toEqual([
      'Something went wrong answering.',
      'The provider rejected the API key.'
    ]);
    expect(errorCard('provider_auth', 'The provider rejected the API key.', false).lines).toEqual([
      'Something went wrong answering.'
    ]);
    expect(errorCard('model_refused', null, true)).toMatchObject({ retry: false });
  });

  it('checks files before they upload (3.6)', () => {
    expect(fileProblem({ name: 'orders.csv', size: 10 }, 0)).toBeNull();
    expect(fileProblem({ name: 'orders.exe', size: 10 }, 0)).toBe('"orders.exe" isn\'t a file type Ask AI can read.');
    expect(fileProblem({ name: 'big.png', size: 11 * 1024 * 1024 }, 0)).toBe('"big.png" is larger than 10 MB.');
    // Images stop at 5 MB; a data file of the same size is fine.
    expect(fileProblem({ name: 'photo.jpg', size: 6 * 1024 * 1024 }, 0)).toBe(
      '"photo.jpg" is larger than 5 MB, the limit for images.'
    );
    expect(fileProblem({ name: 'rows.csv', size: 6 * 1024 * 1024 }, 0)).toBeNull();
    expect(fileProblem({ name: 'photo.webp', size: 5 * 1024 * 1024 }, 0)).toBeNull();
    expect(fileProblem({ name: 'a.csv', size: 1 }, 5)).toBe('You can attach up to 5 files.');
  });
});

describe('the answer stream (4.11)', () => {
  it('parses events across chunks and skips keep-alive comments', () => {
    const parser = new SseParser();
    expect(parser.push('event: text\ndata: {"delta":"Hel')).toEqual([]);
    const events = parser.push('lo"}\nid: 1-0\n\n: keep-alive\n\nevent: done\r\ndata: {"status":"complete"}\r\n\r\n');
    expect(events).toEqual([
      { event: 'text', data: '{"delta":"Hello"}', id: '1-0' },
      { event: 'done', data: '{"status":"complete"}', id: null }
    ]);
  });

  it('builds the live answer from events', () => {
    const events = [
      { event: 'message', data: '{"user_message_id":7,"assistant_message_id":8}', id: '1' },
      {
        event: 'step',
        data: '{"id":"s1","tool":"query_dataset","label":"Querying your data","status":"running"}',
        id: '2'
      },
      {
        event: 'step',
        data: '{"id":"s1","tool":"query_dataset","label":"Querying your data","status":"done"}',
        id: '3'
      },
      { event: 'text', data: '{"delta":"North "}', id: '4' },
      { event: 'text', data: '{"delta":"America"}', id: '5' },
      { event: 'block', data: '{"type":"chart","title":"Revenue"}', id: '6' },
      { event: 'usage', data: '{"tokens":100,"cached_tokens":40,"model_calls":2}', id: '7' },
      { event: 'title', data: '{"title":"Which region"}', id: '8' },
      { event: 'done', data: '{"status":"complete"}', id: '9' }
    ];
    const answer = events.reduce(applyEvent, startAnswer('Which region?'));
    expect(answer).toMatchObject({
      userMessageId: 7,
      assistantMessageId: 8,
      text: 'North America',
      status: 'complete',
      title: 'Which region',
      lastEventId: '9',
      usage: { tokens: 100, cached_tokens: 40, model_calls: 2 }
    });
    expect(answer.steps).toEqual([{ id: 's1', tool: 'query_dataset', label: 'Querying your data', status: 'done' }]);
    expect(answer.blocks).toEqual([{ type: 'chart', title: 'Revenue' }]);
  });

  it('records an error event', () => {
    const answer = applyEvent(startAnswer('q'), {
      event: 'error',
      data: '{"code":"answer_timeout","message":"This answer took too long and was stopped."}',
      id: null
    });
    expect(answer.status).toBe('error');
    expect(answer.error?.code).toBe('answer_timeout');
  });
});

describe('Markdown', () => {
  it('reads headings, paragraphs, lists, code and tables', () => {
    const text = [
      '**North America** led with $764,366.05.',
      '',
      '### Regional Breakdown',
      '| Region | Revenue |',
      '|---|---:|',
      '| **North America** | $764,366.05 |',
      '| Europe | $563,695.45 |',
      '',
      '- one',
      '- two',
      '1. first',
      '2. second',
      '```sql',
      'SELECT 1',
      '```'
    ].join('\n');
    expect(parseMarkdown(text)).toEqual([
      { kind: 'paragraph', text: '**North America** led with $764,366.05.' },
      { kind: 'heading', level: 3, text: 'Regional Breakdown' },
      {
        kind: 'table',
        header: ['Region', 'Revenue'],
        rows: [
          ['**North America**', '$764,366.05'],
          ['Europe', '$563,695.45']
        ]
      },
      { kind: 'list', ordered: false, start: 1, items: ['one', 'two'] },
      { kind: 'list', ordered: true, start: 1, items: ['first', 'second'] },
      { kind: 'code', text: 'SELECT 1' }
    ]);
  });

  it('shows a table only once its separator arrived (streaming)', () => {
    expect(parseMarkdown('| Region | Revenue |')).toEqual([{ kind: 'paragraph', text: '| Region | Revenue |' }]);
    expect(parseMarkdown('| Region | Revenue |\n|---|---|')[0]).toMatchObject({ kind: 'table', rows: [] });
  });

  it('splits table cells, keeping escaped pipes', () => {
    expect(tableCells('| a \\| b | c |')).toEqual(['a | b', 'c']);
  });

  it('tokenises inline marks and never keeps a link', () => {
    expect(inlineTokens('**Total** is `42`, see [the docs](https://x.test)')).toEqual([
      { kind: 'bold', text: 'Total' },
      { kind: 'text', text: ' is ' },
      { kind: 'code', text: '42' },
      { kind: 'text', text: ', see ' },
      { kind: 'text', text: 'the docs' }
    ]);
    // Underscores inside names are not emphasis.
    expect(inlineTokens('order_id and customer_id')).toEqual([{ kind: 'text', text: 'order_id and customer_id' }]);
    expect(inlineTokens('an _important_ point')[1]).toEqual({ kind: 'italic', text: 'important' });
  });
});
