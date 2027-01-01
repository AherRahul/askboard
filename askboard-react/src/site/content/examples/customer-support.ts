/** Customer support `/examples/customer-support` (plan 05, 3.37.6; seed: about 14,000 tickets, 8 agents). */
import { IExample } from './types';

export const CUSTOMER_SUPPORT: IExample = {
  slug: 'customer-support',
  token: 'ex-support-f8b4n2',
  name: 'Customer support',
  category: 'Support',
  line: 'Tickets, reply times and satisfaction, by agent',
  description:
    'The support desk of a made-up software company: about 14,000 tickets over two years, handled by eight agents in two teams across WhatsApp, chat, phone and email. See how busy the desk is, how fast people get a first reply against its target, and how satisfied they are.',
  meta: 'A live customer support board on sample data: tickets, first reply times, replies within target, satisfaction, and results by channel and agent.',
  answers: [
    { charts: 'Tickets, average first reply', question: 'How busy are we, and how fast do we answer?' },
    { charts: 'Replied within target, satisfaction', question: 'Do we keep our promises, and are customers happy?' },
    { charts: 'Tickets by month and channel', question: 'Which channels are growing?' },
    { charts: 'Tickets by category', question: 'What do customers write to us about?' },
    { charts: 'Replied within target, by channel', question: 'Where do we miss the reply target most often?' },
    { charts: 'Satisfaction by agent, agent results', question: 'How is each agent doing?' }
  ],
  dataLine: 'One table with a row per ticket.',
  columns: [
    { names: 'ticket_id', holds: 'The ticket' },
    { names: 'created_date, created_month', holds: 'When it came in, and its month' },
    { names: 'channel', holds: 'WhatsApp, Chat, Phone or Email' },
    { names: 'priority', holds: 'Urgent, High, Normal or Low; each has its own reply target' },
    { names: 'category', holds: 'What it is about, such as Billing, Bug report or How-to' },
    { names: 'agent, team', holds: 'Who handled it, in the Frontline or Specialists team' },
    { names: 'first_response_minutes, resolution_hours', holds: 'Time to the first reply, and to the fix' },
    { names: 'met_sla', holds: 'Whether the first reply came within its target' },
    { names: 'csat', holds: "The customer's rating, from 1 to 5" }
  ],
  steps: [
    'Uploaded the tickets as a CSV file.',
    'Made a dataset of the tickets with reply-time and satisfaction metrics.',
    'Built four KPI cards, two bar charts, a pie chart, another bar chart and a table.',
    'Arranged them on a board with Channel, Priority and Created filters.',
    'Shared the board with a public link.'
  ],
  questions: [
    'Which agent has the highest satisfaction this quarter?',
    'How many urgent tickets missed their reply target last month?',
    'Which category takes longest to resolve?'
  ],
  published: true,
  updated: '2026-12-26'
};
