/** Budget vs actual `/examples/budget-vs-actual` (plan 05, 3.37.4; seed: 648 rows, 27 department-category pairs). */
import { IExample } from './types';

export const BUDGET_VS_ACTUAL: IExample = {
  slug: 'budget-vs-actual',
  token: 'ex-budget-actual-c9v2h7',
  name: 'Budget vs actual',
  category: 'Finance',
  line: 'Spend against budget, by department and month',
  description:
    'The monthly spend of a made-up company of about 150 people, across six departments and their cost categories, set against the budget for two years. See where the money goes, which departments run over, and how much of the budget is used. Amounts are in US dollars.',
  meta: 'A live budget vs actual board built on sample data. Track spending against plan, see the gap for each department, and watch how much of the budget is used by category and quarter.',
  answers: [
    { charts: 'Actual spend, budget, budget used', question: 'How much have we spent against the plan so far?' },
    { charts: 'Over or under budget', question: 'Are we ahead of the budget or behind it?' },
    { charts: 'Actual and budget by month', question: 'In which months did spending jump?' },
    { charts: 'Top spend categories', question: 'Where does most of the money go?' },
    {
      charts: 'Actual and budget by department, over or under budget by department',
      question: 'Which departments run over their budget?'
    },
    {
      charts: 'Actual spend by department and quarter',
      question: "How does each department's spend change quarter by quarter?"
    }
  ],
  dataLine:
    'One table with a row per department, cost category and month: 27 department and category pairs over 24 months, 648 rows.',
  columns: [
    { names: 'month_start, month, quarter', holds: 'The month as a date and as a label, and its quarter' },
    { names: 'department', holds: 'Engineering, Sales, Marketing, Customer success, Operations or Finance & admin' },
    { names: 'category', holds: 'The cost category, such as Payroll, Software, Travel or Events' },
    { names: 'budget, actual', holds: 'The planned amount and the amount actually spent (US dollars)' },
    { names: 'variance', holds: 'Actual minus budget: above zero means over budget' }
  ],
  steps: [
    'Uploaded the monthly spend as a CSV file.',
    'Made a dataset of the monthly spend, and one of complete quarters for the pivot table.',
    'Built four KPI cards, a line chart, three bar charts and a pivot table.',
    'Arranged them on a board with Department, Category and Month filters.',
    'Shared the board with a public link.'
  ],
  questions: [
    'Last quarter, which department overspent by the most?',
    'What has software cost us so far this year?',
    'Which categories came in under budget every month?'
  ],
  published: true,
  updated: '2026-12-26'
};
