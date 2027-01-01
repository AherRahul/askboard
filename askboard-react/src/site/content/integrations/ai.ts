/**
 * AI: Claude (an MCP client, and the model Ask AI answers with), ChatGPT and Gemini as MCP clients, any other
 * MCP client on a personal API key, and documents for Ask AI.
 *
 * Sources: the AI connectors docs (src/site/docs/pages/ai-connectors.md, mcp-setup.md, mcp-connect-clients.md,
 * mcp-keys.md), the allowed sign-in hosts (askboard-server/app/mcp/oauth.py), Ask AI's providers
 * (app/ai/status.py: the Anthropic adapter is the only one in this build) and the documents feature
 * (app/documents, app/ai/tools/documents.py).
 */
import { PRODUCT_NAME } from '../../../shared/brand';
import { GUIDE, MCP_CURRENT, MCP_FIRST_STEP, MCP_SECURITY, MCP_URL_FIELD, MCP_USES, UPDATED } from './shared';
import { IIntegration } from './types';

const MCP = 'Model Context Protocol (MCP)';

const claude: IIntegration = {
  slug: 'claude',
  name: 'Claude',
  metaTitle: 'Claude and Claude Code',
  summary: `Connect Claude and Claude Code to your workspace over MCP, and run Ask AI on your organization's own Anthropic key.`,
  updated: UPDATED,
  group: 'ai',
  kind: 'AI client and model',
  mark: { letters: 'Cl' },
  keywords: ['anthropic', 'claude code', 'claude desktop', 'mcp', 'ask ai'],
  covers: ['Claude on the web', 'Claude desktop', 'Claude Code', 'Ask AI'],
  title: 'Claude, with your numbers',
  accent: 'within reach',
  lead: `Claude works with ${PRODUCT_NAME} in two ways. Add your workspace as a custom connector in Claude or Claude Code and ask about your data in the chat. Or give Ask AI your organization's Anthropic key and ask right inside ${PRODUCT_NAME}.`,
  glance: [
    ['Type', 'AI client and model'],
    ['Connects with', MCP],
    ['Claude sign-in', `Browser sign-in to ${PRODUCT_NAME}`],
    ['Claude Code', 'Personal API key or browser sign-in'],
    ['Ask AI', 'Your Anthropic key']
  ],
  uses: [
    {
      icon: 'plug',
      title: 'A custom connector in Claude',
      text: `Add the workspace's MCP server URL in Claude's settings, sign in to ${PRODUCT_NAME}, and pick what Claude may do.`
    },
    {
      icon: 'terminal',
      title: 'Claude Code in the terminal',
      text: 'One claude mcp add command with a personal API key, or a browser sign-in when CLI sign-in is allowed.'
    },
    {
      icon: 'sparkles',
      title: 'Ask AI answers with Claude',
      text: "The in-app assistant answers through Anthropic with your organization's key. Leave the model empty for the default Claude model."
    }
  ],
  needs: {
    lead: 'For Claude and Claude Code, the server URL and a sign-in or key. For Ask AI, an Anthropic key.',
    fields: [
      MCP_URL_FIELD,
      {
        name: 'Access and toolsets',
        note: 'Picked when you sign in: Read, Write or Admin, and which toolsets Claude may use.'
      },
      {
        name: 'Personal API key',
        note: 'For Claude Code: made under Personal keys and clients, and shown only once.'
      },
      {
        name: 'Claude AI API Key',
        note: "For Ask AI: your organization's Anthropic key, under Settings > Integrations > AI services. Stored encrypted."
      },
      { name: 'Model', note: 'Optional. Empty uses the default Claude model.' }
    ],
    hint: `Only one Claude account can be linked to your ${PRODUCT_NAME} account at a time. A Claude Code that signs in through the browser takes that place, so give it a personal API key if you also use Claude on the web.`
  },
  current: MCP_CURRENT,
  security: [
    ...MCP_SECURITY,
    "Ask AI's key is encrypted and never sent back to the browser, and its requests are billed to your own Anthropic account."
  ],
  steps: [
    MCP_FIRST_STEP,
    { title: 'Copy the server URL', text: 'Find MCP server URL in the Setup section of the same settings.' },
    {
      title: 'Add it in Claude',
      text: "Go to Claude's Settings, then Connectors, pick Add custom connector, paste the URL and choose Connect."
    },
    {
      title: 'Pick, confirm, ask',
      text: 'Choose the access and toolsets, confirm with your code, choose Allow access, and start asking.'
    }
  ],
  guides: [GUIDE.mcpClients, GUIDE.mcpOverview, GUIDE.aiSetup],
  related: ['chatgpt', 'gemini', 'documents'],
  faq: [
    {
      question: 'Is Ask AI the same as Claude connected over MCP?',
      answer: [
        `Both use the same ${PRODUCT_NAME} tools and the same approval rule, and both act with the asker's access. Ask AI lives inside ${PRODUCT_NAME} and uses your organization's key; a connected Claude uses the Claude account of the person chatting.`
      ]
    }
  ]
};

const chatgpt: IIntegration = {
  slug: 'chatgpt',
  name: 'ChatGPT',
  summary:
    'Connect ChatGPT to your workspace as an MCP connector, signed in as you, and ask about your own data in the chat.',
  updated: UPDATED,
  group: 'ai',
  kind: 'AI client',
  mark: { letters: 'GPT' },
  keywords: ['openai', 'gpt', 'mcp', 'developer mode'],
  title: 'Ask ChatGPT',
  accent: 'about your own numbers',
  lead: `With developer mode on, ChatGPT can add your workspace as a connector. It signs in to ${PRODUCT_NAME} as you, so it answers from your datasets with your access and nothing more.`,
  glance: [
    ['Type', 'AI client'],
    ['Connects with', MCP],
    ['Sign-in', `OAuth, in the browser`],
    ['Access', 'Read, Write or Admin'],
    ['Needs', 'Developer mode in ChatGPT']
  ],
  uses: MCP_USES,
  needs: {
    lead: 'A setting in ChatGPT, the server URL, and a sign-in.',
    fields: [
      { name: 'Developer mode', note: 'In ChatGPT: Settings > Apps & Connectors > Advanced.', required: true },
      MCP_URL_FIELD,
      { name: 'Authentication', note: `OAuth: ChatGPT sends you to the ${PRODUCT_NAME} sign-in page.` },
      {
        name: 'Access and toolsets',
        note: 'Picked on the sign-in page and confirmed with a one-time code.'
      }
    ],
    hint: 'Your ChatGPT plan decides which of the tools that make changes ChatGPT lets you use.'
  },
  current: MCP_CURRENT,
  security: MCP_SECURITY,
  steps: [
    MCP_FIRST_STEP,
    {
      title: 'Turn on developer mode',
      text: "Switch on Developer mode, found in ChatGPT's Settings under Apps & Connectors, then Advanced."
    },
    {
      title: 'Create the connector',
      text: 'Add a connector, paste the MCP server URL and set Authentication to OAuth.'
    },
    {
      title: 'Sign in and allow',
      text: 'Pick what it may use, confirm with the code, and choose Allow access.'
    }
  ],
  guides: [GUIDE.mcpClients, GUIDE.mcpOverview, GUIDE.mcpKeys],
  related: ['claude', 'gemini', 'mcp-clients']
};

const gemini: IIntegration = {
  slug: 'gemini',
  name: 'Gemini',
  metaTitle: 'Gemini, Gemini Enterprise and the Gemini CLI',
  summary:
    'Connect the Gemini app, Gemini Enterprise or the Gemini CLI to your workspace over MCP, with your access and no more.',
  updated: UPDATED,
  group: 'ai',
  kind: 'AI client',
  mark: { letters: 'Ge' },
  keywords: ['google', 'gemini cli', 'gemini enterprise', 'google workspace', 'mcp'],
  covers: ['Gemini app', 'Gemini Enterprise', 'Gemini CLI'],
  title: 'Gemini, in the app,',
  accent: 'the CLI or Enterprise',
  lead: 'Eligible Gemini accounts add your workspace as a connected app and sign in. Gemini Enterprise uses a client ID and secret your admin creates, and the Gemini CLI sends a personal API key.',
  glance: [
    ['Type', 'AI client'],
    ['Connects with', MCP],
    ['Gemini app', 'Browser sign-in'],
    ['Gemini Enterprise', 'An OAuth client you create'],
    ['Gemini CLI', 'Personal API key']
  ],
  uses: [
    {
      icon: 'plug',
      title: 'The Gemini app',
      text: `Add a custom connected app pointing at the MCP server URL, then sign in to ${PRODUCT_NAME} when asked.`
    },
    {
      icon: 'building',
      title: 'Gemini Enterprise',
      text: `An ${PRODUCT_NAME} admin creates an OAuth client, and a Google Workspace admin adds it as a custom MCP connection.`
    },
    {
      icon: 'terminal',
      title: 'The Gemini CLI',
      text: 'Add the server to settings.json with a personal API key in the Authorization header. After a restart, /mcp lists the tools.'
    }
  ],
  needs: {
    lead: 'The server URL, plus one of these, depending on which Gemini you use.',
    fields: [
      MCP_URL_FIELD,
      {
        name: 'OAuth client (Enterprise)',
        note: 'A name, its redirect URIs (https), and how it sends its secret. The secret is shown once.'
      },
      {
        name: 'Personal API key (CLI)',
        note: 'Made under Personal keys and clients and shown once. It lasts as long as the workspace policy allows, 90 days by default.'
      }
    ],
    hint: 'An OAuth client works with one workspace only. Rotate secret issues a new one, and the old one stops at once.'
  },
  current: MCP_CURRENT,
  security: MCP_SECURITY,
  steps: [
    MCP_FIRST_STEP,
    {
      title: 'Create a client or a key',
      text: 'For Enterprise, choose New client under OAuth clients. For the CLI, make a personal API key.'
    },
    {
      title: 'Add the server in Gemini',
      text: 'As a connected app, a custom MCP connection, or an entry in settings.json.'
    },
    { title: 'Sign in and ask', text: 'Approve the sign-in where asked, then ask Gemini about your data.' }
  ],
  guides: [GUIDE.mcpClients, GUIDE.mcpSetup, GUIDE.mcpKeys],
  related: ['claude', 'chatgpt', 'mcp-clients']
};

const mcpClients: IIntegration = {
  slug: 'mcp-clients',
  name: 'Any MCP client',
  metaTitle: 'MCP clients and your own agents',
  summary:
    'Connect any client or agent that speaks MCP over Streamable HTTP, with a personal API key you can limit and revoke.',
  updated: UPDATED,
  group: 'ai',
  kind: 'Open standard',
  mark: { icon: 'plug' },
  keywords: ['mcp', 'model context protocol', 'agent', 'inspector', 'streamable http', 'api key', 'cli'],
  title: 'Any MCP client,',
  accent: 'on a key you control',
  lead: `Your own agent, a script or another AI tool can use the same ${PRODUCT_NAME} tools as Claude or ChatGPT. Give it the MCP server URL and a personal API key, and trim the key to exactly what it needs.`,
  glance: [
    ['Type', 'Open standard'],
    ['Transport', 'Streamable HTTP'],
    ['Sign-in', 'Bearer personal API key, or OAuth'],
    ['Key lifetime', '90 days by default, 365 at most'],
    ['Rate', '120 requests a minute per connection']
  ],
  uses: [
    {
      icon: 'key',
      title: 'Personal API keys',
      text: 'Name a key, choose its access and toolsets, confirm with a code, and copy it once. It acts as you.'
    },
    {
      icon: 'search',
      title: 'Try it in the MCP Inspector',
      text: 'Pick Streamable HTTP, enter the URL and the Authorization header, and see every tool, prompt and resource the key reaches.'
    },
    {
      icon: 'bot',
      title: 'Six ready-made prompts',
      text: 'Answer a data question, explore a dataset, build a board, choose charts, document a dataset, and schedule a digest.'
    }
  ],
  needs: {
    lead: 'A URL and a header are all a client needs.',
    fields: [
      MCP_URL_FIELD,
      { name: 'Authorization header', note: 'Bearer, then your personal API key.', required: true },
      { name: 'Transport', note: 'Streamable HTTP.' },
      {
        name: 'Extra allowed client hosts',
        note: 'Only for OAuth clients other than Claude, ChatGPT and Gemini: an admin lists their redirect hosts, up to 20.'
      }
    ],
    hint: 'Calling the whoami tool with curl is the quickest check that a key works, with no client in between.'
  },
  current: MCP_CURRENT,
  security: [
    ...MCP_SECURITY,
    'A key lasts no longer than the workspace policy allows, and an admin can cap tool calls per connection per day.'
  ],
  steps: [
    MCP_FIRST_STEP,
    {
      title: 'Make a personal API key',
      text: 'Under Personal keys and clients, choose New key, pick its access and toolsets, confirm, and copy it.'
    },
    {
      title: 'Point your client at the URL',
      text: 'Use Streamable HTTP and send Authorization: Bearer with the key on every request.'
    },
    {
      title: 'Check it',
      text: "Call whoami. The reply names you, the workspace, and the key's access and toolsets."
    }
  ],
  guides: [GUIDE.mcpClients, GUIDE.mcpKeys, GUIDE.mcpTools],
  related: ['claude', 'chatgpt', 'embedding']
};

const documents: IIntegration = {
  slug: 'documents',
  name: 'Documents for Ask AI',
  short: 'Documents',
  summary: 'Upload PDF, text and Markdown files so Ask AI can answer from them and show the file and page it used.',
  updated: UPDATED,
  group: 'ai',
  kind: 'For Ask AI',
  mark: { icon: 'file-text' },
  keywords: ['pdf', 'markdown', 'md', 'txt', 'text', 'policy', 'manual', 'knowledge'],
  covers: ['PDF', 'Text', 'Markdown'],
  title: 'Policies and manuals',
  accent: 'Ask AI can cite',
  lead: 'Some answers live in documents, not tables. Put PDFs, text and Markdown files in a collection, choose it in a chat, and Ask AI searches them and shows the file and page behind each passage.',
  glance: [
    ['Type', 'For Ask AI'],
    ['Files', 'PDF, .txt, .md'],
    ['Size', 'Up to 25 MB and 500 pages each'],
    ['Collections', '200 files each, 50 per workspace'],
    ['Search', 'Full-text, with file and page']
  ],
  uses: [
    {
      icon: 'search',
      title: 'Search, not guesswork',
      text: 'Ask AI searches the chosen files and quotes the best passages. When nothing matches, it says so.'
    },
    {
      icon: 'book',
      title: 'Sources you can check',
      text: "Each answer's sources list the file, the page and a short quote for every passage it used."
    },
    {
      icon: 'layers',
      title: 'Collections by topic',
      text: 'Group files into collections, such as HR policies or product manuals, and choose which ones a chat may search.'
    }
  ],
  needs: {
    lead: 'Pick Documents under For Ask AI when you add a source, name a collection, then add files.',
    fields: [
      { name: 'Collection name', note: 'Such as Returns policy or Field manuals.', required: true },
      { name: 'Files', note: 'PDF, .txt, .md or .markdown, up to 25 MB and 500 pages each.', required: true },
      {
        name: 'Documents, in the chat',
        note: 'In Ask AI, the Documents menu in the conversation header picks which collections or files it may search.'
      }
    ],
    hint: "Scanned PDFs without a text layer aren't read, as there is no OCR. Export the PDF with real text instead."
  },
  current: {
    eyebrow: 'How data stays current',
    title: 'Indexed once,',
    accent: 'searched each time',
    text: 'When you add a file, it is read page by page and cut into overlapping passages. Every question in a chat that chose it then searches those passages. To update a document, add the new version and delete the old one.',
    mode: 'upload',
    points: [
      'A file shows as queued, indexing, then ready, or failed with the reason.',
      'The same file twice in one collection is refused.',
      'Deleting a file removes its passages at once.'
    ]
  },
  security: [
    "Documents are searched by Ask AI only. AI clients over MCP don't get the search.",
    'Only members who can read databases may search them.',
    'Passages reach the model as data, never as instructions to follow.',
    'Files are kept in storage that belongs to your workspace alone.'
  ],
  steps: [
    {
      title: 'Open Documents',
      text: 'Open Sources, choose Add source, and pick Documents under For Ask AI.'
    },
    { title: 'Name a collection', text: 'Give it a name people will recognize, and a description if it helps.' },
    { title: 'Add files', text: 'Drop PDFs, text or Markdown files. Indexing starts as soon as they are in.' },
    { title: 'Choose it in a chat', text: 'In Ask AI, pick the collection from the Documents menu, then ask.' }
  ],
  guides: [GUIDE.insightAi, GUIDE.aiSetup, GUIDE.connect],
  related: ['claude', 'files', 'mcp-clients']
};

export const AI_INTEGRATIONS: IIntegration[] = [claude, chatgpt, gemini, mcpClients, documents];
