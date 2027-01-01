/** AI connectors (MCP) `/features/mcp` (plan 12, 3.16). */
import { PRODUCT_NAME } from '../../../shared/brand';
import { listText, MCP_CLIENTS } from '../facts';
import { IFeature } from './types';

export const MCP: IFeature = {
  slug: 'mcp',
  name: 'AI connectors (MCP)',
  icon: 'plug',
  cardTitle: 'Your workspace inside Claude and ChatGPT',
  cardText:
    'Connect the AI clients your team already uses. They answer from your data, build charts and set up digests, always as the signed-in member.',
  title: 'Your workspace, inside the AI client you',
  titleAccent: 'already use',
  lead: `${PRODUCT_NAME} has a built-in MCP server. Connect an AI client and it can answer from your datasets, build charts and boards in your workspace, and schedule digests, with exactly the rights of the person who connected it.`,
  description: `Connect ${listText(MCP_CLIENTS)} to ${PRODUCT_NAME} over MCP. Each client acts as the signed-in member, inside the toolsets and access level an admin allows.`,
  guide: '/docs/ai-connectors',
  mock: 'mcp',
  getTitle: "What a connected client can do, and what it can't",
  whatYouGet: [
    { title: 'Works with the clients you use', text: `Set-up steps for ${listText(MCP_CLIENTS)}.` },
    {
      title: "Each member's own rights",
      text: 'A connection acts as the person who made it, row and column rules included.'
    },
    {
      title: 'Toolsets and access levels',
      text: 'Admins choose which of 11 toolsets are allowed, and the highest access level: Read, Write or Admin.'
    },
    {
      title: 'Risky changes wait for a person',
      text: 'Deleting, or sending data to other people, waits on an approval page.'
    },
    { title: 'A kill switch', text: 'One switch stops every AI connection in the workspace at once.' },
    {
      title: 'Sign in or use a key',
      text: 'Browser apps sign in with OAuth; command-line tools use a personal API key.'
    }
  ],
  moment: {
    eyebrow: 'Same rights, new window',
    title: 'The client works as you, and',
    accent: 'never more',
    text: 'A connection carries the rights of the member who made it, row and column rules included. Admins set the ceiling for everyone: which of the 11 toolsets are allowed and the highest access level. Anything risky waits for a person, and one switch stops every connection at once.',
    caption: 'One connection, as the workspace sees it (example)',
    rows: [
      ['Client', 'Claude, signed in with OAuth'],
      ['Acting as', 'priya@acme.test'],
      ['Highest access', 'Read'],
      ['Waits for approval', 'Deleting, or sending data to other people'],
      ['To stop it', 'Revoke the connection, or use the kill switch']
    ]
  },
  stepsTitle: 'Connected in three steps',
  steps: [
    'An admin turns on AI connectors and sets the most any connection may do.',
    'Each member connects their AI client by signing in, or creates a personal API key.',
    'Ask the client about your data; it works in your workspace as you.'
  ],
  guides: [
    { label: 'AI connectors overview', href: '/docs/ai-connectors' },
    { label: 'Turn on and set the policy', href: '/docs/mcp-setup' },
    { label: 'Connect Claude, ChatGPT and Gemini', href: '/docs/mcp-connect-clients' }
  ],
  faq: [
    {
      question: 'Does the AI client see our database password?',
      answer: [
        "No. The client talks to the MCP server, which runs each query with the member's own rights. Database credentials stay encrypted in the workspace."
      ]
    },
    {
      question: 'Can we stop a connection?',
      answer: [
        "Yes. Members can revoke their own connections and keys, admins can revoke anyone's, and the kill switch stops all of them at once."
      ]
    },
    {
      question: 'Do charts show inside the chat?',
      answer: [
        'The client answers in its own words and can build charts and boards in your workspace, then give you the link to open them. Interactive charts drawn inside the chat window are not part of this version.'
      ]
    },
    {
      question: 'Which tools can a client use?',
      answer: [
        'The ones in the toolsets your admin allows, at the access level they set. The [tools reference](/docs/mcp-tools) lists every tool with its risk level.'
      ]
    }
  ],
  worksWith: ['insight-ai', 'row-level-security'],
  updated: '2026-12-26'
};
