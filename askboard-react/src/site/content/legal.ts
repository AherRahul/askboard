/**
 * The legal pages (plan 12, 3.29): Privacy Policy, Terms of Service, Cookie Policy and the Data Processing
 * Addendum (DPA, at the end of this file).
 *
 * They are written for a service run from India, with India's Digital Personal Data Protection Act, 2023 (the
 * DPDP Act) and the Information Technology Act, 2000 and its rules in mind. They are still drafts that no lawyer
 * has reviewed: have them checked before the product takes real customers or payments. Who runs the service,
 * the grievance officer, the courts' city and where data is stored come from LEGAL in site-config.ts; until
 * those are filled in, the pages show "[... to be added]" in their place.
 *
 * The facts here follow the code: what sign-up asks for (features/auth/signup-page.tsx), the retention defaults
 * (askboard-server/app/governance/settings.py), the trial and grace days (facts.ts) and the cookies below. The
 * cookie tables list exactly what this build stores: the server's three session cookies
 * (askboard-server/app/config.py, services/sessions.py) and the browser storage the web app uses. The server has
 * no exported cookie inventory yet, so this list mirrors those files by hand.
 */
import { PRODUCT_NAME } from '../../shared/brand';
import { EMAILS, LEGAL } from './site-config';
import { GRACE_DAYS, INSIGHT_AI_PROVIDER, TRIAL_DAYS } from './facts';

export interface ILegalSection {
  id: string;
  title: string;
  /** Paragraphs; inline links allowed. A paragraph starting with "- " is a list item. */
  body: string[];
}

export interface ILegalPage {
  title: string;
  intro: string;
  sections: ILegalSection[];
}

export interface IStoredItem {
  name: string;
  purpose: string;
  kind: 'Essential' | 'Functional';
}

/**
 * A legal detail from site-config, or a visible marker while it is still empty. Exported so the trust center and
 * the security pack show the same marker for the same missing detail.
 */
export function detail(value: string, what: string): string {
  return value || `[${what} to be added]`;
}

const OPERATOR = LEGAL.operator;
const ADDRESS = detail(LEGAL.address, 'registered address');
const PRIVACY_MAIL = `[${EMAILS.privacy}](mailto:${EMAILS.privacy})`;
const SUPPORT_MAIL = `[${EMAILS.support}](mailto:${EMAILS.support})`;

/** The cookies the API sets (all HttpOnly, SameSite=Lax; Secure outside local development). */
export const COOKIES: IStoredItem[] = [
  { name: 'dv_access', purpose: 'Keeps you signed in; replaced every 15 minutes.', kind: 'Essential' },
  {
    name: 'dv_refresh',
    purpose: 'Renews your sign-in while you are active; ends after 12 idle hours, or 7 days with "Remember me".',
    kind: 'Essential'
  },
  {
    name: 'dv_device',
    purpose: 'Recognizes a browser you signed in from before, so a new device can be flagged.',
    kind: 'Essential'
  }
];

/** What the web app keeps in the browser's own storage, in three groups. */
export const LOCAL_STORAGE: IStoredItem[] = [
  {
    name: 'Appearance',
    purpose: "Your workspace's colours and logo, so pages don't flash on load.",
    kind: 'Functional'
  },
  {
    name: 'Layout',
    purpose: 'Whether the sidebar is pinned, list or grid views, and open SQL and Python editor tabs.',
    kind: 'Functional'
  },
  {
    name: 'Unsaved work',
    purpose: "Board drafts and export choices, so a reload doesn't lose them; dismissed banners for this visit.",
    kind: 'Functional'
  }
];

export const PRIVACY: ILegalPage = {
  title: 'Privacy Policy',
  intro: `This policy explains what personal data ${PRODUCT_NAME} collects, why, who receives it, how long it is kept and what you can ask us to do with it. Where Indian law gives you a right, we say so and tell you how to use it.`,
  sections: [
    {
      id: 'who-we-are',
      title: '1. Who we are',
      body: [
        `${PRODUCT_NAME} is run by ${OPERATOR}, ${ADDRESS} ("we", "us"). This policy covers the ${PRODUCT_NAME} website and the ${PRODUCT_NAME} application.`,
        "We handle personal data in line with India's Digital Personal Data Protection Act, 2023 (the DPDP Act) and its rules, and the Information Technology Act, 2000 and the rules made under it."
      ]
    },
    {
      id: 'whose-data',
      title: '2. Your account data and your workspace data',
      body: [
        '- Account data (your name, email address, mobile number and sign-in records) is ours to look after. For this data we decide why and how it is used, so we are responsible for it under the DPDP Act.',
        '- Workspace data (whatever your organization connects, uploads or creates in its workspace) belongs to your organization. Your organization decides what goes in and who may see it, and we process it only on its behalf, to run the service for it.',
        "If a workspace holds personal data about other people, such as customers in a connected database, your organization is responsible for having the right to use that data. Requests about it should go to your organization's admins first; we help them answer."
      ]
    },
    {
      id: 'what-we-collect',
      title: '3. What we collect',
      body: [
        '- When you sign up: first and last name, email address, mobile number, the workspace name, and your password, which we store only as a one-way hash.',
        '- When you use the app: the connections, files, datasets, charts, boards, alerts, digests, automations and settings you create; the questions you put to Ask AI and its answers; team chat messages and comments. Database passwords and API keys are stored encrypted.',
        '- For security: sign-in times, IP addresses, browser details, a cookie that recognizes a device you used before, the audit trail of changes and data access, and run history.',
        '- When you contact us or subscribe to the newsletter: your message, and your email address (the newsletter only after you confirm).',
        'The website and the app use no analytics, advertising or third-party tracking.'
      ]
    },
    {
      id: 'why-we-use-it',
      title: '4. Why we use it',
      body: [
        '- To create your account, sign you in and keep your account secure.',
        '- To provide the features you use: running queries, drawing charts and boards, answering questions, sending the alerts and digests you set up, and running automations.',
        '- To send messages the service needs, such as sign-in codes, invitations, alerts and notices about your account or these policies.',
        '- To find and stop misuse, fix problems, and meet our legal obligations.',
        '- To send the newsletter, only if you asked for it.',
        'We use your data because you agreed to it when you signed up, or for uses the DPDP Act allows without fresh consent, such as data you gave us for a stated purpose or data we must keep by law. We never sell personal data, and we never use your data or your workspace content to train AI models.'
      ]
    },
    {
      id: 'who-receives-it',
      title: '5. Who receives it',
      body: [
        '- Service providers that help us run the service, such as our hosting and email delivery providers. They are bound by contract to use the data only to provide their service to us.',
        `- The AI provider your organization chose: when you use Ask AI, your question and the query results it needs are sent to the provider whose key your organization added (by default ${INSIGHT_AI_PROVIDER}), under your organization's agreement with that provider.`,
        '- The destinations you choose: alerts and digests go to the email addresses, Slack workspaces and WhatsApp numbers set up in your workspace, and AI clients you connect over MCP receive what you ask them to read.',
        "- Your organization's admins, who can see members' account details and the workspace's audit trail.",
        '- Government authorities or courts, only when the law requires it.',
        `To get the current list of our service providers, write to ${PRIVACY_MAIL}.`
      ]
    },
    {
      id: 'where-data-is-stored',
      title: '6. Where data is stored',
      body: [
        `Our servers and database run in ${detail(LEGAL.dataLocation, 'data location')}. Some providers, including AI providers, may process data outside India. We send personal data abroad only to countries the Government of India has not restricted under the DPDP Act.`
      ]
    },
    {
      id: 'how-long-we-keep-it',
      title: '7. How long we keep it',
      body: [
        '- Account data: for as long as your account exists.',
        '- Workspace content: until your organization deletes it or deletes the workspace. Nothing is deleted when a trial ends or a workspace is locked. When a workspace is deleted, we keep only a record of who deleted it, when and why.',
        "- Run history: 90 days, unless your organization's admins choose a different period.",
        "- The audit trail: 365 days, unless your organization's admins choose a different period (at least 30 days).",
        'We may keep a limited record for longer where the law requires it, for example records of a security incident.'
      ]
    },
    {
      id: 'how-we-protect-it',
      title: '8. How we protect it',
      body: [
        'Passwords are hashed, and database passwords and API keys are encrypted. Every member can turn on two-step sign-in using an authenticator app, each organization can only reach its own data, and an audit trail keeps a record of sign-ins, changes to permissions and reads of data. More is on the [security page](/security).',
        'If a breach affects your personal data, we will tell you and the Data Protection Board of India, as the DPDP Act requires.'
      ]
    },
    {
      id: 'your-rights',
      title: '9. Your rights',
      body: [
        'Under the DPDP Act you can:',
        '- ask for a summary of the personal data we hold about you, how we use it and who we have shared it with;',
        '- have it corrected, completed or updated;',
        '- have it erased, unless we must keep it by law;',
        '- withdraw your consent at any time, as easily as you gave it (what we did before stays lawful, and features that need the data stop working);',
        '- name someone to use these rights for you if you die or cannot act yourself;',
        '- have a complaint handled by our Grievance Officer, and then take it to the Data Protection Board of India if you are not satisfied.',
        `You can change your name, password and two-step sign-in yourself in the app. For anything else, write to ${PRIVACY_MAIL}. We may ask you to confirm your identity first. For data inside a workspace, ask your organization's admins.`
      ]
    },
    {
      id: 'children',
      title: '10. Children',
      body: [
        `${PRODUCT_NAME} is a business service for people aged 18 and over. We don't knowingly collect personal data of anyone under 18. If you think a child has given us personal data, write to ${PRIVACY_MAIL} and we will delete it.`
      ]
    },
    {
      id: 'grievance-officer',
      title: '11. Grievance Officer',
      body: [
        `Our Grievance Officer is ${detail(LEGAL.grievanceOfficer, 'name')}, reachable at ${PRIVACY_MAIL} or by post at ${ADDRESS}. We acknowledge a complaint within 24 hours and aim to resolve it within 15 days.`
      ]
    },
    {
      id: 'changes-to-this-policy',
      title: '12. Changes to this policy',
      body: [
        'If we change this policy in a way that matters, we will tell account holders by email or in the app before the change takes effect. The date at the top always shows the current version.'
      ]
    }
  ]
};

export const TERMS: ILegalPage = {
  title: 'Terms of Service',
  intro: `These terms are the agreement between you and ${OPERATOR} for using ${PRODUCT_NAME}. They cover your account, your data, the AI features, plans and payment, and what happens if something goes wrong.`,
  sections: [
    {
      id: 'about-these-terms',
      title: '1. About these terms',
      body: [
        `${PRODUCT_NAME} is run by ${OPERATOR}, ${ADDRESS} ("we", "us"). By creating an account or using ${PRODUCT_NAME}, you accept these terms and our [Privacy Policy](/privacy).`,
        'If you accept them for an organization, you confirm that you are allowed to bind that organization, and "you" includes it. You must be 18 or over to use the service.'
      ]
    },
    {
      id: 'your-account',
      title: '2. Your account',
      body: [
        'Give accurate details when you sign up and keep them up to date. Keep your password, recovery codes and API keys to yourself: you are responsible for what is done with your account. Tell us straight away at the support address if you think someone else is using it.',
        "Each workspace belongs to an organization. Its admins decide who joins, what each member may do, and when a member's access ends."
      ]
    },
    {
      id: 'your-data',
      title: '3. Your data',
      body: [
        'Your organization owns the data it connects, uploads and creates. You give us permission to host, copy and process it only as needed to provide the service to you. We do not sell it and we do not use it to train AI models.',
        'You are responsible for having the right to use the data you bring into the service, including any personal data about other people, and for following the law that applies to it.'
      ]
    },
    {
      id: 'ai-features',
      title: '4. AI features',
      body: [
        'Answers from Ask AI, and from AI apps that connect over MCP, can be wrong. Every answer shows the query it ran: check it, and the numbers, before you rely on an answer for a decision.',
        "Ask AI runs on the AI provider account your organization connects, so that provider's terms and charges also apply. AI features act with the rights of the member using them, and actions that need approval wait for a person to approve them. You are responsible for the actions you approve."
      ]
    },
    {
      id: 'acceptable-use',
      title: '5. Acceptable use',
      body: [
        'You may not use the service to:',
        '- break the law, or store or share material you have no right to share;',
        '- send spam or unwanted messages through alerts, digests or invitations;',
        '- attack, overload or probe the service or other systems, except as our [security page](/security) allows for reporting a vulnerability;',
        "- get around plan limits, permissions or row and column rules, or reach another organization's data;",
        '- resell or provide the service to others without our written agreement.',
        'Integrations such as Slack, WhatsApp, email and AI providers also have their own terms, which you must follow when you use them through the service.'
      ]
    },
    {
      id: 'plans-and-payment',
      title: '6. Plans and payment',
      body: [
        `A new organization starts with a ${TRIAL_DAYS}-day free trial. When it ends, the workspace keeps working for ${GRACE_DAYS} more days, then stays locked until a plan starts. Nothing is deleted.`,
        'Paid plans are priced in Indian rupees, plus GST and any other applicable taxes, and billed in advance for each period. You can cancel at any time and keep access until the end of the period you paid for. Amounts already paid are not refunded for a part period, unless the law requires it.',
        'Current prices are on the [pricing page](/pricing). A price change applies from your next billing period, never to a period you have already paid for.'
      ]
    },
    {
      id: 'our-service',
      title: '7. Our service and changes to it',
      body: [
        `The ${PRODUCT_NAME} software, website, name and logo belong to us. These terms give you the right to use the service; they don't transfer any of it to you. If you send us feedback, we may use it freely.`,
        "We work to keep the service available and secure, but we can't promise it will never be interrupted; current status is on the [status page](/status). We improve the service over time and may change or retire features. If a change takes away something you depend on, we will tell you in advance."
      ]
    },
    {
      id: 'suspension-and-closing',
      title: '8. Suspension and closing an account',
      body: [
        "You can stop using the service at any time. Download what you want to keep first, then ask us to delete the workspace, or delete it yourself in the workspace settings once we have enabled that for you. Deleting a workspace destroys its content. Members' own accounts are kept until they ask us to delete them.",
        'We may suspend or close an account or workspace that breaks these terms, puts the service or other customers at risk, stays unpaid, or must be suspended by law. Where it is reasonable, we warn you first and give you a chance to fix the problem.'
      ]
    },
    {
      id: 'disclaimers-and-liability',
      title: '9. Disclaimers and liability',
      body: [
        'The service is provided "as is". To the extent the law allows, we give no promises beyond those in these terms, for example that it will suit a particular purpose.',
        'To the extent the law allows, we are not liable for indirect or consequential losses, such as lost profits or lost data, and our total liability for any claim is limited to the fees your organization paid us for the service in the 12 months before the event that led to the claim. Nothing in these terms limits liability that the law does not allow to be limited.',
        'You will cover our reasonable costs if a third party makes a claim against us because of data you brought into the service or because you broke these terms.'
      ]
    },
    {
      id: 'law-and-disputes',
      title: '10. Law and disputes',
      body: [
        `These terms are governed by the laws of India. The courts at ${detail(LEGAL.city, 'city')} have exclusive jurisdiction over any dispute about them. Before going to court, please write to us so we can try to settle it.`
      ]
    },
    {
      id: 'changes-to-these-terms',
      title: '11. Changes to these terms',
      body: [
        'If we change these terms in a way that matters, we will tell account holders by email or in the app before the change takes effect. If you keep using the service after that, the new terms apply. The date at the top always shows the current version.'
      ]
    },
    {
      id: 'contact-and-grievances',
      title: '12. Contact and grievances',
      body: [
        `Questions about these terms: ${SUPPORT_MAIL}. Complaints about content on the service or about how we handle personal data go to our Grievance Officer, ${detail(LEGAL.grievanceOfficer, 'name')}, at ${PRIVACY_MAIL}.`
      ]
    }
  ]
};

export const COOKIE_POLICY: ILegalPage = {
  title: 'Cookie Policy',
  intro: `${PRODUCT_NAME} sets three cookies to keep you signed in, and uses your browser's own storage to remember how you left the app. There are no analytics, advertising or third-party cookies.`,
  sections: [
    {
      id: 'what-cookies-we-use',
      title: '1. What we store, and why',
      body: ['Every cookie and stored item the website and the app use:']
    },
    {
      id: 'essential-cookies',
      title: '2. Essential cookies',
      body: [
        "The application sets these cookies when you sign in. Scripts on the page can't read them, and you can't sign in without them, so they can't be switched off."
      ]
    },
    {
      id: 'local-storage',
      title: '3. Browser storage',
      body: [
        'Items in local storage stay in your browser and are never sent to us. They only help the app remember your choices: clearing them loses nothing saved in your workspace.'
      ]
    },
    {
      id: 'managing-cookies',
      title: '4. Clearing cookies and storage',
      body: [
        "Your browser's settings can show and clear cookies and site data. Clearing the cookies signs you out; clearing local storage resets your layout choices."
      ]
    },
    {
      id: 'changes-to-this-policy',
      title: '5. Changes to this policy',
      body: [
        'If we start storing something new, we will add it to the tables above and change the date at the top. We will ask for your consent first if it is not needed to run the service.'
      ]
    },
    {
      id: 'contact',
      title: '6. Contact',
      body: [`Questions about cookies: ${PRIVACY_MAIL}.`]
    }
  ]
};

/**
 * The Data Processing Addendum `/dpa`: how we process the personal data inside a customer organization's
 * workspace on its behalf, under the DPDP Act.
 *
 * A DRAFT THAT NO LAWYER HAS REVIEWED YET, like the documents above: have it checked before it is offered to a
 * customer as a contract. It is kept in step with PRIVACY and TERMS: it repeats their facts (our two roles, where
 * data is stored, transfers abroad, retention, liability) and adds only what a processing addendum has to
 * contain, in modest words ("without undue delay", "reasonable"). The security measures it points to are the
 * ones the security page and the security pack describe.
 */
export const DPA: ILegalPage = {
  title: 'Data Processing Addendum',
  intro: `This addendum sets out how ${OPERATOR} processes the personal data inside your organization's ${PRODUCT_NAME} workspace on your organization's behalf, and what each side is responsible for. It is written in plain English and in line with India's Digital Personal Data Protection Act, 2023.`,
  sections: [
    {
      id: 'parties-and-scope',
      title: '1. Who this addendum is between, and when it applies',
      body: [
        `This addendum is between the organization that uses ${PRODUCT_NAME} ("you", the customer) and ${OPERATOR}, ${ADDRESS} ("we", "us").`,
        `It forms part of our [Terms of Service](/terms) whenever your organization uses ${PRODUCT_NAME} and we process personal data in its workspace on its behalf. You don't need to sign anything extra: it applies for as long as the Terms apply to your organization, and for as long after that as we still hold workspace data.`,
        'It covers workspace data only. Account data (the name, email address, mobile number and sign-in records of each person who uses the service) is ours to look after, and our [Privacy Policy](/privacy) covers it.',
        'If this addendum and the Terms say different things about personal data in your workspace, this addendum applies.'
      ]
    },
    {
      id: 'definitions',
      title: '2. Words we use',
      body: [
        '- "DPDP Act" means the Digital Personal Data Protection Act, 2023 and the rules made under it.',
        '- "Personal data" means data about an individual who can be identified by or in relation to that data.',
        '- "Data Principal" means the individual the personal data is about.',
        '- "Data Fiduciary" means whoever decides, alone or with others, why and how personal data is processed.',
        '- "Personal data breach" means any processing of personal data that was not authorized, or any accidental disclosure, acquisition, sharing, use, change or destruction of it, or loss of access to it, that harms its confidentiality, integrity or availability.',
        '- "Workspace data" means whatever your organization connects, uploads or creates in its workspace, as our Privacy Policy describes it, including any personal data in it.',
        '- "Service providers" means the companies we use to run the service, such as hosting and email delivery providers (sometimes called sub-processors).'
      ]
    },
    {
      id: 'roles',
      title: '3. Our roles',
      body: [
        'For workspace data, your organization is the Data Fiduciary: it decides what goes into the workspace, why, and who may see it. We process that data only on your behalf, to run the service for you.',
        'You are responsible for having the right to use the personal data you bring into the service, including any personal data about other people, such as your customers or staff, and for following the law that applies to it. This is the same responsibility the Terms give you.'
      ]
    },
    {
      id: 'your-instructions',
      title: '4. Processing on your instructions',
      body: [
        'We process workspace data only:',
        '- to provide the service under the Terms, in the way your organization uses and sets it up (its connections, datasets, boards, alerts, digests, automations, AI features and settings);',
        '- on other written instructions from your organization that are consistent with the Terms; and',
        '- where the law requires us to, in which case we tell you first unless the law does not allow it.',
        'If we believe an instruction breaks the DPDP Act or another law, we will tell you and may decline to follow it.',
        'What we process, in short:',
        '- Subject matter and purpose: running the service for your organization.',
        '- Duration: for as long as you use the service, and then until the data is deleted under section 11.',
        '- Nature: storing, querying, displaying, exporting and sending workspace data in the ways your organization sets up, including to the AI provider your organization connects when its members use AI features.',
        '- Kinds of personal data: whatever your organization chooses to connect, upload or create, which may include names, contact details, customer records, staff records and messages.',
        '- Data Principals: the members of your workspace, and the people whose data your organization brings in, such as its customers, staff or suppliers.'
      ]
    },
    {
      id: 'confidentiality',
      title: '5. Confidentiality',
      body: [
        'Our people who can access workspace data are bound to keep it confidential. They access it only when they need to: to run and secure the service, to help when your organization asks for support, or to meet the law.'
      ]
    },
    {
      id: 'security',
      title: '6. Security measures',
      body: [
        'We keep reasonable security safeguards to protect workspace data and to prevent a personal data breach. They include keeping each organization apart from every other, encrypting stored credentials, hashing passwords, two-step sign-in, roles and row and column rules, read-only database connections by default, and an audit trail.',
        'The [security page](/security) describes these measures, and the [security pack](/security/pack) answers a security review in more detail. We may change them over time as the service develops, but not in a way that makes the overall protection of workspace data weaker.',
        "Some safeguards are in your organization's hands: who it invites, the roles and rules it sets, whether it requires two-step sign-in, and what it shares through public links, embeds and exports."
      ]
    },
    {
      id: 'service-providers',
      title: '7. Service providers',
      body: [
        'You allow us to use service providers to help run the service, such as our hosting and email delivery providers. Each is bound by contract to use the data only to provide their service to us, and we remain responsible to you for their part in processing workspace data.',
        `To get the current list of our service providers, write to ${PRIVACY_MAIL}.`,
        "Before a new service provider starts processing workspace data, we will tell your organization's admins by email or in the app. If you have a reasonable objection on data protection grounds, tell us and we will try to address it. If we can't, you may stop using the service, as the Terms allow.",
        "Some recipients are chosen by your organization, not by us, and are not our service providers: the AI provider whose key your organization adds (used under your organization's own agreement with it), the email addresses, Slack workspaces and WhatsApp numbers your alerts and digests go to, and the AI clients your members connect."
      ]
    },
    {
      id: 'data-principal-requests',
      title: '8. Requests from Data Principals',
      body: [
        "If a Data Principal asks us directly to see, correct or erase personal data in your workspace, or to withdraw consent for it, we will pass the request to your organization's admins, or point the person to them, and will not answer it ourselves unless you ask us to or the law requires it.",
        "Most requests can be handled in the workspace itself, where admins can find, change and delete data. Where that isn't enough, we will give your organization reasonable help to answer it."
      ]
    },
    {
      id: 'personal-data-breach',
      title: '9. Personal data breach',
      body: [
        "If we become aware of a personal data breach that affects workspace data, we will tell your organization without undue delay. We will say what we know: what happened, which data and roughly how many Data Principals may be affected, what we have done and will do about it, and who to contact. Where we don't yet know everything, we will send what we have and follow up as we learn more.",
        'We will give your organization the information and reasonable help it needs to meet its own duties to tell the Data Protection Board of India and the people affected.'
      ]
    },
    {
      id: 'transfers',
      title: '10. Where data is processed',
      body: [
        `Our servers and database run in ${detail(LEGAL.dataLocation, 'data location')}. Some providers, including AI providers, may process data outside India. We send personal data abroad only to countries the Government of India has not restricted under the DPDP Act.`
      ]
    },
    {
      id: 'deletion-at-the-end',
      title: '11. Deletion or return at the end',
      body: [
        'Your organization can download its workspace data at any time while it uses the service, for example as CSV and PDF exports, and the Terms ask it to download what it wants to keep before it leaves.',
        "When your organization stops using the service, it can ask us to delete the workspace, or delete it itself in the workspace settings once we have enabled that. Deleting a workspace destroys its content; we keep only a record of who deleted it, when and why. Members' own accounts are kept until they ask us to delete them.",
        'Nothing is deleted just because a trial ends or a workspace is locked. We may keep a limited record for longer where the law requires it.'
      ]
    },
    {
      id: 'information-and-audits',
      title: '12. Information and audits',
      body: [
        'On reasonable request, we will give your organization the information it reasonably needs to check that we meet this addendum, such as the security pack and written answers to a security questionnaire.',
        "If that information is not enough, or a regulator asks your organization for more, we will agree a reasonable review with you in writing: with reasonable notice, at your cost, during business hours, without access to other customers' data, and under a duty of confidentiality."
      ]
    },
    {
      id: 'liability',
      title: '13. Liability',
      body: [
        'Each side\'s liability under this addendum is subject to the limits and exclusions in the "Disclaimers and liability" section of the [Terms of Service](/terms#disclaimers-and-liability). Nothing in this addendum limits liability that the law does not allow to be limited.'
      ]
    },
    {
      id: 'changes-to-this-addendum',
      title: '14. Changes to this addendum',
      body: [
        "If we change this addendum in a way that matters, we will tell your organization's admins by email or in the app before the change takes effect. We will not reduce the protection it gives workspace data unless the law requires it. The date at the top always shows the current version."
      ]
    },
    {
      id: 'contact',
      title: '15. Contact',
      body: [
        `Questions about this addendum, and notices under it: ${PRIVACY_MAIL}. Our Grievance Officer is ${detail(LEGAL.grievanceOfficer, 'name')}, reachable at the same address or by post at ${ADDRESS}.`
      ]
    }
  ]
};
