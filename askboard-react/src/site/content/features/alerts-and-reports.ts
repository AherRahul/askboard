/** Alerts and digests `/features/alerts-and-reports` (plan 12, 3.16). */
import { IFeature } from './types';

export const ALERTS_AND_REPORTS: IFeature = {
  slug: 'alerts-and-reports',
  name: 'Alerts & digests',
  icon: 'bell',
  cardTitle: 'Know when a number moves',
  cardText:
    'Alerts speak up when a condition is met; digests send a chart or board on a timetable, by email, Slack or WhatsApp.',
  title: 'Numbers that speak up when they',
  titleAccent: 'move',
  lead: 'An alert watches a chart and tells you when its numbers cross a line. A digest sends the numbers on a timetable whether or not anything changed. Both go by email, Slack or WhatsApp, as a link, a CSV, a PDF or an image.',
  description:
    "Condition alerts and timed digests over email, Slack and WhatsApp. You can test them on today's data before saving, and they never show anyone more than their rights allow.",
  guide: '/docs/alerts-and-reports',
  mock: 'alert',
  getTitle: 'Watch a number, or send it on a timetable',
  whatYouGet: [
    { title: 'Alerts on a condition', text: 'Watch any chart and fire when its numbers meet the condition you set.' },
    {
      title: 'Check it before you save',
      text: '"Check against the data" shows whether the condition is met right now; "Send a test" tries the delivery.'
    },
    {
      title: 'Scheduled digests',
      text: 'Hourly, daily, weekly, monthly or on a cron schedule, in the time zone you choose.'
    },
    {
      title: 'Email, Slack and WhatsApp',
      text: 'Deliver to addresses, Slack channels or WhatsApp numbers set up by your admin.'
    },
    {
      title: 'Inside the rules',
      text: "Each delivery runs with its owner's rights, row and column rules included."
    },
    {
      title: 'Automations when you need more',
      text: 'Chain steps (read, clean, transform with Python, send) and run them on a schedule.'
    }
  ],
  moment: {
    eyebrow: 'Try it before you trust it',
    title: 'Test the alert on',
    accent: "today's data",
    text: '"Check against the data" tells you whether the condition is met right now, and "Send a test" shows exactly what people will receive. You save it once you have seen it work, not after the first false alarm.',
    caption: 'An alert, just before saving (example)',
    rows: [
      ['Watching', 'Revenue by month'],
      ['Condition', 'Revenue below 2,50,000'],
      ['Checks', 'Every day at 09:00, India time'],
      ['Right now', 'Not met, so nothing is sent'],
      ['Goes to', 'Email and a Slack channel']
    ]
  },
  stepsTitle: 'Your first alert in three steps',
  steps: [
    'An admin connects email, Slack or WhatsApp in workspace settings.',
    'Open a chart or board and create an alert or a digest.',
    'Check it against the data, send a test, and save.'
  ],
  guides: [
    { label: 'Alerts & digests', href: '/docs/alerts-and-reports' },
    { label: 'Automations', href: '/docs/workflows' },
    { label: 'Connect email, Slack and WhatsApp', href: '/docs/settings-integrations' }
  ],
  faq: [
    {
      question: 'What is the difference between an alert and a digest?',
      answer: [
        'An alert sends something only when its condition is met. A digest sends on its timetable every time, whether or not anything changed.'
      ]
    },
    {
      question: 'Can people outside the workspace receive digests?',
      answer: [
        'Yes, by email, Slack or WhatsApp. When Ask AI or an AI client sets up a digest for someone other than you, it waits for your approval first.'
      ]
    },
    {
      question: 'What formats can a digest attach?',
      answer: ['A CSV of the data, a PDF of the board, or an image of the chart, with a link back to it.']
    }
  ],
  worksWith: ['insight-ai', 'sql-and-python'],
  updated: '2026-12-26'
};
