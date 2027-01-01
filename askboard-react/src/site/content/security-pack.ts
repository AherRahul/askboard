/**
 * Security pack `/security/pack`: the answers a customer's security review usually asks for, on one page that
 * prints cleanly.
 *
 * Every technical statement here was checked against the server code before it was written, and the source is
 * noted beside each section (paths from askboard-server/app). A statement we could not check in the code (where
 * we host, backups, encryption of the main database's disks, transport security in front of the app, staff
 * access) is left out on purpose: say nothing rather than guess. The policy statements (no training on your
 * data, no selling, breach notice, service providers, retention) repeat the Privacy Policy and Terms
 * (content/legal.ts) in their own words.
 *
 * Operator details come from LEGAL in site-config.ts and show "[... to be added]" while empty.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { INSIGHT_AI_PROVIDER } from './facts';
import { detail } from './legal';
import { EMAILS, LEGAL } from './site-config';

export interface IPackRow {
  /** The question a reviewer asks, short. */
  label: string;
  /** The answer; inline links allowed. */
  text: string;
}

export interface IPackSection {
  id: string;
  title: string;
  rows: IPackRow[];
}

const mail = (address: string): string => `[${address}](mailto:${address})`;

export const HERO = {
  kicker: 'Security pack',
  title: 'The answers your security review',
  accent: 'will ask for',
  lead: `How ${PRODUCT_NAME} stores, protects and limits access to data, written for the person filling in a vendor questionnaire. Print it or save it as a PDF and attach it to your review.`,
  print: 'Print or save as PDF',
  contentsTitle: 'Contents',
  /** The line under the page in print, so a printed copy says where it came from. */
  printedFrom: 'The current version of this page is always online at'
};

export const SECTIONS: IPackSection[] = [
  {
    // the product and operator: shared/brand.ts, LEGAL in site-config.ts
    id: 'company-and-product',
    title: 'Company and product',
    rows: [
      {
        label: 'Product',
        text: `${PRODUCT_NAME} is business intelligence software offered as a hosted service: boards, the SQL and Python editors, the Ask AI assistant, AI connectors over MCP, alerts and digests, and team chat.`
      },
      {
        label: 'Operator',
        text: `${LEGAL.operator}, ${detail(LEGAL.address, 'registered address')}, India.`
      },
      {
        label: 'Contacts',
        text: `Security: ${mail(EMAILS.security)}. Privacy and the Grievance Officer: ${mail(EMAILS.privacy)}. Support: ${mail(EMAILS.support)}.`
      }
    ]
  },
  {
    // app/db.py (organization scoping), app/connections/files.py and duck.py, app/sqllab/checker.py
    id: 'hosting-and-data',
    title: 'Hosting and data location',
    rows: [
      {
        label: 'Where data is stored',
        text: `Our servers and database run in ${detail(LEGAL.dataLocation, 'data location')}. Some providers, including AI providers, may process data outside India; personal data goes abroad only to countries the Government of India has not restricted under the DPDP Act.`
      },
      {
        label: 'Separation',
        text: 'Each organization has its own workspace at its own address. Every query for workspace records is limited to the organization of the request, and a query with no organization set is refused rather than allowed.'
      },
      {
        label: 'Your databases',
        text: 'Charts and boards query a connected database live, and answers may be cached for a short time. Imported datasets, uploaded files and data synced from apps are stored copies.'
      },
      {
        label: 'Uploaded files',
        text: 'Stored for each organization separately and queried through an embedded engine whose access to other files and to the network is switched off.'
      }
    ]
  },
  {
    // app/core/crypto.py, app/governance/keys.py, app/connections/secrets.py, app/ai/provider_keys.py,
    // app/core/security.py, app/mcp/secrets.py, app/connections/engines.py
    id: 'encryption',
    title: 'Encryption and keys',
    rows: [
      {
        label: 'Stored credentials',
        text: 'Database passwords and keys, AI provider keys, integration secrets and automation step secrets are encrypted with AES-256-GCM.'
      },
      {
        label: 'Key hierarchy',
        text: "Each workspace has its own data key, which is itself encrypted by the platform's key ring. Admins can rotate the workspace key on demand or on a schedule, and every secret is then re-encrypted with the new key. Keys held in an outside key management service are not offered."
      },
      {
        label: 'Tamper binding',
        text: 'Each encrypted value is bound to the record it belongs to, so a value copied into another record will not decrypt.'
      },
      {
        label: 'Never shown again',
        text: 'No screen or API reply returns a stored secret. A saved password shows only that it is set, and an AI provider key only its last 4 characters.'
      },
      {
        label: 'Tokens and codes',
        text: 'Sign-in and reset tokens are stored only as SHA-256 hashes, emailed codes as keyed hashes, and AI connector keys and tokens as HMAC-SHA-256, so a copy of the database cannot be used to sign in.'
      },
      {
        label: 'Database connections',
        text: 'A connection can be set to require TLS, and on PostgreSQL, MySQL, MariaDB and Redshift to verify the server certificate as well.'
      }
    ]
  },
  {
    // app/core/passwords.py, app/core/ratelimit.py, app/governance/two_step.py, app/services/sessions.py,
    // app/config.py, app/governance/security_settings.py, app/api/my_sessions.py
    id: 'sign-in',
    title: 'Sign-in and sessions',
    rows: [
      {
        label: 'Passwords',
        text: 'Hashed with Argon2id. At least 12 characters using three of lowercase, uppercase, digits and symbols; admins can raise the minimum length up to 128.'
      },
      {
        label: 'Email verification',
        text: 'Sign-up checks the email address with a one-time code, and admins can insist on verified addresses in their workspace.'
      },
      {
        label: 'Repeated attempts',
        text: 'Five wrong passwords within 15 minutes pause sign-in from that device for 15 minutes, and sign-in requests are rate limited for each IP address.'
      },
      {
        label: 'Two-step sign-in',
        text: 'Codes from any authenticator app (TOTP); a code cannot be used twice. Ten recovery codes are shown once and stored only as keyed hashes. Admins can make two-step sign-in mandatory for the workspace, and reset it for a member. Five wrong codes within 15 minutes pause code entry for 15 minutes.'
      },
      {
        label: 'Session cookies',
        text: 'HttpOnly and SameSite=Lax, and Secure when the service runs over HTTPS. Every request that changes something must carry a CSRF token tied to the session.'
      },
      {
        label: 'Timeouts',
        text: 'A sign-in ends after 12 idle hours or 24 hours in all; with "Remember me", after 7 idle days or 30 days in all. Admins can set a shorter idle timeout, down to 5 minutes.'
      },
      {
        label: 'Ending sessions',
        text: 'Every request checks the session, so an ended session stops working at once. Reusing an old refresh token ends the whole sign-in. Members can see their signed-in devices and sign any of them out.'
      }
    ]
  },
  {
    // app/core/permissions.py, app/governance (roles, members, invitations), app/governance/policies/enforce.py
    id: 'access-control',
    title: 'Roles, permissions and data rules',
    rows: [
      {
        label: 'Roles',
        text: 'Admin, member, or custom roles built right by right, each of which can be limited to chosen sources, datasets, charts and boards. Screens and API calls a role does not allow are refused, not just hidden.'
      },
      {
        label: 'Members',
        text: "Admins can turn off a member's sign-in or remove them, which also ends their AI connections at once, and can limit invitations to the email domains they trust."
      },
      {
        label: 'Access rules',
        text: 'Row rules and hidden columns are added to the SQL of every query that reads a dataset: charts, boards, filters, exports, public links, embeds, TV screens, PDFs, Ask AI and AI clients.'
      },
      {
        label: 'Fail safe',
        text: 'A rule that can no longer be applied returns no rows, never all of them. Cached answers are keyed on the final SQL, so they are never shared between people under different rules.'
      },
      {
        label: 'No way around',
        text: 'A person covered by a rule on a connection cannot query that connection directly in the SQL editor or the Python editor.'
      },
      {
        label: 'Public links and embeds',
        text: 'Run as the role chosen for them. Links can have a password and an expiry date and can be turned off at any time; embeds only load on sites you list and carry row filters signed for each viewer.'
      }
    ]
  },
  {
    // app/sqllab/checker.py, app/connections/engines.py and guard.py, app/sqllab/guardrails.py, app/pylab/sandbox.py
    id: 'connections',
    title: 'Database connections and code',
    rows: [
      {
        label: 'Read-only by default',
        text: 'Every SQL statement is parsed and checked before it runs, and anything other than reading is refused unless an admin allows writes on that connection. On PostgreSQL, MySQL and MariaDB the database session itself is also set to read-only.'
      },
      {
        label: 'Time and row limits',
        text: 'Queries in the SQL editor stop at the workspace time limit (30 seconds unless an admin changes it), and admins can cap the rows a query returns.'
      },
      {
        label: 'Network guard',
        text: 'Before connecting, the host name is resolved and private, loopback, link-local (including cloud metadata addresses) and other reserved addresses are refused. The connection then goes to the address that was checked.'
      },
      {
        label: 'Python editor',
        text: 'Each run gets its own container with no network, a read-only root file system, a non-root user, every Linux capability dropped, and limits on memory, processes and time.'
      }
    ]
  },
  {
    // app/core/audit.py, app/governance/audit_log.py, app/ai/activity.py
    id: 'audit',
    title: 'Audit trail and AI log',
    rows: [
      {
        label: 'What is recorded',
        text: 'Sign-ins, changes to members, roles, permissions, settings and content, sharing actions and access to data, each with the person, IP address and browser.'
      },
      {
        label: 'Integrity',
        text: 'Entries cannot be edited: the database refuses changes to them. Secret values are masked, and passwords, codes and tokens never enter an entry.'
      },
      {
        label: 'Access and export',
        text: 'People whose role may read the audit trail can search and filter it and export up to 100,000 entries as CSV; the export is itself recorded.'
      },
      {
        label: 'AI log',
        text: 'Every action by Ask AI or a connected AI client is listed in the AI log, with who asked and what happened.'
      }
    ]
  },
  {
    // app/governance/settings.py (retention defaults), the Privacy Policy section 7
    id: 'retention',
    title: 'Retention and deletion',
    rows: [
      {
        label: 'Run history',
        text: '90 days, unless admins choose another period.'
      },
      {
        label: 'Audit trail',
        text: '365 days, unless admins choose another period of at least 30 days.'
      },
      {
        label: 'Workspace content',
        text: 'Kept until the organization deletes it or deletes the workspace. Nothing is deleted when a trial ends or a workspace is locked.'
      },
      {
        label: 'Deleting a workspace',
        text: 'Removes its content, including uploaded files, Ask AI attachments and automation uploads. We keep only a record of who deleted it, when and why.'
      },
      {
        label: 'Account data',
        text: 'Kept for as long as the account exists.'
      }
    ]
  },
  {
    // app/ai/provider_keys.py, app/ai (tools run as the member), app/mcp (oauth.py, keys.py, policy_service.py)
    id: 'ai',
    title: 'AI data handling',
    rows: [
      {
        label: 'Which provider',
        text: `Ask AI runs on the AI provider account your organization connects (${INSIGHT_AI_PROVIDER} in this release), under your organization's own terms with that provider.`
      },
      {
        label: 'What is sent',
        text: 'The question, descriptions of the datasets the person may read, and the rows a query returns when the answer needs them.'
      },
      {
        label: 'Training',
        text: 'We do not use your data or workspace content to train AI models.'
      },
      {
        label: 'Permissions',
        text: 'The AI works as the signed-in member, with their role and their row and column rules. Admins decide which changes must wait for a person to approve them.'
      },
      {
        label: 'AI connectors (MCP)',
        text: 'Off until an admin turns them on. Clients sign in with OAuth 2.1 (PKCE required) or a personal key confirmed by an emailed code; keys expire within 7 to 90 days. Admins choose the tools, scopes, daily cap and actions that need approval.'
      }
    ]
  },
  {
    // the Privacy Policy section 5
    id: 'service-providers',
    title: 'Service providers',
    rows: [
      {
        label: 'Who processes data for us',
        text: 'Hosting and email delivery providers, bound by contract to use the data only to provide their service to us.'
      },
      {
        label: 'Chosen by you',
        text: 'The AI provider your organization connects, and the destinations you set up for alerts and digests (email, Slack, WhatsApp).'
      },
      {
        label: 'The current list',
        text: `Write to ${mail(EMAILS.privacy)}.`
      },
      {
        label: 'Tracking',
        text: 'The website and the app use no analytics, advertising or third-party tracking.'
      }
    ]
  },
  {
    // the security page's report box, public/.well-known/security.txt, the Privacy Policy section 8, the DPA
    id: 'incidents',
    title: 'Incidents and vulnerabilities',
    rows: [
      {
        label: 'Report a vulnerability',
        text: `Email ${mail(EMAILS.security)} privately. Our contact details are also in /.well-known/security.txt.`
      },
      {
        label: 'Personal data breach',
        text: 'If a breach affects personal data, we tell the people affected and the Data Protection Board of India, as the DPDP Act requires. For data in your workspace, the [Data Processing Addendum](/dpa) commits us to tell your organization without undue delay.'
      }
    ]
  }
];
