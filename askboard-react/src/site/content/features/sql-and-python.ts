/** SQL and Python editors `/features/sql-and-python` (plan 12, 3.16). */
import { listText, PYTHON_PACKAGES } from '../facts';
import { IFeature } from './types';

export const SQL_AND_PYTHON: IFeature = {
  slug: 'sql-and-python',
  name: 'SQL and Python editors',
  icon: 'terminal',
  cardTitle: 'For the analysts on your team',
  cardText:
    'A SQL editor and a Python sandbox next to your data, whose results become datasets the whole team can chart.',
  title: 'SQL and Python, in the browser, right next to',
  titleAccent: 'your data',
  lead: 'The SQL editor works on every connection you may use. The Python editor picks up where SQL stops: load a query result as a DataFrame, work on it, and keep what you made as a dataset.',
  description: `SQL and Python editors in the browser: write SQL on your databases, analyze the results with ${listText(PYTHON_PACKAGES.slice(0, 4))}, and save the output as datasets.`,
  guide: '/docs/sql-lab',
  mock: 'sql',
  getTitle: 'Two editors, one set of permissions',
  whatYouGet: [
    { title: 'SQL editor', text: 'Tabs, autocomplete, saved queries, history and the query plan.' },
    { title: 'Python editor', text: `${listText(PYTHON_PACKAGES)} ready to import.` },
    { title: 'Results become datasets', text: 'Keep any SQL or Python result as a dataset for charts and boards.' },
    { title: 'Same permissions', text: 'Both editors read only what your role may read.' },
    {
      title: 'Sandboxed and limited',
      text: 'Python runs in an isolated sandbox with no network and limits on time and memory.'
    },
    { title: 'Then ask in plain English', text: 'Datasets you make are ready for Ask AI questions too.' }
  ],
  moment: {
    eyebrow: 'Fenced in on purpose',
    title: 'A Python sandbox that',
    accent: 'stays in its lane',
    text: 'The Python editor runs in an isolated sandbox with no network, under time and memory limits an admin sets. It reads only the SQL results you stage into it, so your role and your row rules still decide what it can see.',
    caption: 'Python editor limits (the defaults)',
    rows: [
      ['Network', 'None'],
      ['Time', 'Up to 10 seconds a run'],
      ['Memory', 'Up to 512 MB a run'],
      ['Result rows', '100,000'],
      ['Packages', `${PYTHON_PACKAGES.length} ready to import, nothing else`]
    ]
  },
  stepsTitle: 'From a query to a dataset the team can use',
  steps: [
    'Open the SQL editor, pick a connection and write a query.',
    'Stage the result in the Python editor when you need pandas or a model.',
    'Save the outcome as a dataset and chart it.'
  ],
  guides: [
    { label: 'SQL editor', href: '/docs/sql-lab' },
    { label: 'Python editor', href: '/docs/python-lab' },
    { label: 'Datasets', href: '/docs/datasets' }
  ],
  faq: [
    {
      question: 'Can I install other Python packages?',
      answer: [
        `Not in this version. The Python editor comes with a fixed set: ${listText(PYTHON_PACKAGES)}. Imports outside it are refused.`
      ]
    },
    {
      question: 'Can Python reach the internet or our database directly?',
      answer: [
        'No. The sandbox has no network. It reads the SQL results you stage into it, so your role and row rules still decide what it can see.'
      ]
    },
    {
      question: 'Who can use the SQL editor?',
      answer: [
        "Members whose role allows it. Someone covered by a row rule on a connection can't query that connection directly unless their role says so."
      ]
    }
  ],
  worksWith: ['insight-ai', 'alerts-and-reports'],
  updated: '2026-12-26'
};
