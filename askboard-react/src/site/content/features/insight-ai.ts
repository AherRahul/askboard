/** Ask AI `/features/insight-ai` (plan 12, 3.16). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { INSIGHT_AI_PROVIDER } from '../facts';
import { IFeature } from './types';

export const INSIGHT_AI: IFeature = {
  slug: 'insight-ai',
  name: 'Ask AI',
  icon: 'sparkles',
  cardTitle: 'Ask your data in plain English',
  cardText:
    'Type a question and get the numbers, a chart if you want one, and the SQL that produced them, all within your own permissions.',
  title: 'Plain-English questions, answers you can',
  titleAccent: 'check',
  lead: "Ask AI picks a dataset you're allowed to read, writes the SQL, runs it and answers with the result and the query behind it. When an answer matters, you can see exactly how it was worked out.",
  description:
    "Ask AI takes questions in plain English: it writes and runs SQL on your own datasets, shows the query behind every figure, and never reaches past the asker's permissions.",
  guide: '/docs/insight-ai',
  mock: 'ask',
  getTitle: 'An assistant that shows its working',
  whatYouGet: [
    { title: 'Answers you can check', text: 'Every answer shows the datasets it read and the SQL it ran.' },
    {
      title: 'Charts and boards from a sentence',
      text: 'Ask for a chart and it proposes one; boards it proposes wait for your approval.'
    },
    {
      title: 'Grounded in your descriptions',
      text: 'Column descriptions and verified answers your team keeps guide what it writes.'
    },
    {
      title: 'Inside your permissions',
      text: 'It reads only what the asker may read, row and column rules included.'
    },
    {
      title: 'Your own AI key',
      text: `It runs on your organization's own ${INSIGHT_AI_PROVIDER} key, under your provider's terms.`
    },
    {
      title: 'A record of what it did',
      text: 'Changes it makes are listed in the AI log, with an undo where one applies.'
    }
  ],
  moment: {
    eyebrow: 'Behind every answer',
    title: 'Every number arrives with',
    accent: 'its receipt',
    text: 'Open any answer to see the dataset it read and the exact SQL it ran. If something looks off, correct the column description or save the right query as a verified answer, and the next person who asks gets it right.',
    caption: 'One answer, opened up (example)',
    rows: [
      ['Question', 'Which region grew fastest this quarter?'],
      ['Dataset', 'revenue_by_quarter'],
      ['SQL', 'SELECT region, growth FROM revenue_by_quarter ORDER BY growth DESC'],
      ['Answer', 'West, up 18% on last quarter'],
      ['Ran as', 'The person who asked, under their rules']
    ]
  },
  stepsTitle: 'From switched off to your first answer',
  steps: [
    "An admin adds the organization's AI key and turns on the assistant.",
    'Describe your main tables and columns, and save verified answers for common questions.',
    'Open Ask AI and ask your first question in plain English.'
  ],
  guides: [
    { label: 'Ask questions with Ask AI', href: '/docs/insight-ai' },
    { label: 'Set up Ask AI', href: '/docs/insight-ai-setup' },
    { label: 'Teach Ask AI your data', href: '/docs/data-context' }
  ],
  faq: [
    {
      question: 'Which AI model does Ask AI use?',
      answer: [
        `In this version the assistant talks to ${INSIGHT_AI_PROVIDER}, using your organization's own key and, if you choose one, your own model id. Keys for other providers can be stored in settings, but the assistant answers through Anthropic today.`
      ]
    },
    {
      question: 'Is our data used to train a model?',
      answer: [
        `${PRODUCT_NAME} trains no model on your data. Requests go to your AI provider with your key, under the terms you have with that provider.`
      ]
    },
    {
      question: 'What if an answer is wrong?',
      answer: [
        'Open the query behind it, correct the description of the column it misread, or save the right SQL as a verified answer so the same question gets the right result next time.'
      ]
    },
    {
      question: 'Can it change things in the workspace?',
      answer: [
        'It can create charts and datasets for you. Anything that reaches other people, such as adding a board or sending a digest, waits for your approval, and changes can be undone from the chat.'
      ]
    }
  ],
  worksWith: ['mcp', 'row-level-security'],
  updated: '2026-12-26'
};
