import { describe, expect, it } from 'vitest';
import {
  canTestSlack,
  canTestWhatsapp,
  cardFooter,
  inPlan,
  integrationChanges,
  integrationProblems,
  integrationsDirty,
  isCardConnected,
  ISettingRow,
  savedFrom,
  slackTestBody,
  smtpTestBody,
  summaryLine,
  testLine,
  whatsappTestBody
} from './integrations-logic';

/** A new workspace: the registered keys with their defaults, secrets unset. */
const FRESH: ISettingRow[] = [
  { key: 'smtp.host', value: null, is_secret: false, is_set: false },
  { key: 'smtp.port', value: '587', is_secret: false, is_set: true },
  { key: 'smtp.tls', value: 'true', is_secret: false, is_set: true },
  { key: 'smtp.password', value: null, is_secret: true, is_set: false },
  { key: 'slack.webhook_url', value: null, is_secret: true, is_set: false },
  { key: 'whatsapp.template_language', value: 'en', is_secret: false, is_set: true },
  { key: 'chat_setup_done', value: 'true', is_secret: false, is_set: true }
];

/** Everything connected. */
const CONNECTED: ISettingRow[] = [
  { key: 'smtp.host', value: 'smtp.acme.com', is_secret: false, is_set: true },
  { key: 'smtp.port', value: '465', is_secret: false, is_set: true },
  { key: 'smtp.user', value: 'alerts@acme.com', is_secret: false, is_set: true },
  { key: 'smtp.password', value: null, is_secret: true, is_set: true },
  { key: 'slack.webhook_url', value: null, is_secret: true, is_set: true },
  { key: 'whatsapp.phone_number_id', value: '106540352242922', is_secret: false, is_set: true },
  { key: 'whatsapp.access_token', value: null, is_secret: true, configured: true }
];

describe('the saved values', () => {
  it('fills defaults and never holds a secret', () => {
    const saved = savedFrom(FRESH);
    expect(saved.values['smtp.port']).toBe('587');
    expect(saved.values['smtp.tls']).toBe('true');
    expect(saved.values['whatsapp.template_language']).toBe('en');
    expect(saved.values['smtp.host']).toBe('');
    expect(saved.values['smtp.password']).toBe('');
    expect(saved.secretsSet['smtp.password']).toBe(false);
  });

  it('keeps the defaults when the server sends no rows yet', () => {
    expect(savedFrom(undefined).values['smtp.port']).toBe('587');
    expect(savedFrom([]).values['whatsapp.template_language']).toBe('en');
  });

  it('knows which secrets are set (is_set, or configured when is_set is missing)', () => {
    const saved = savedFrom(CONNECTED);
    expect(saved.secretsSet['smtp.password']).toBe(true);
    expect(saved.secretsSet['whatsapp.access_token']).toBe(true);
    expect(saved.values['slack.webhook_url']).toBe('');
  });
});

describe('staging and Save (3.10)', () => {
  it('has nothing to send until something changes', () => {
    const saved = savedFrom(FRESH);
    expect(integrationChanges(saved, { ...saved.values })).toEqual([]);
    expect(integrationsDirty(saved, { ...saved.values })).toBe(false);
  });

  it('sends the changed keys in one list', () => {
    const saved = savedFrom(FRESH);
    const draft = {
      ...saved.values,
      'smtp.host': ' smtp.acme.com ',
      'smtp.port': '465',
      'smtp.password': 'secret',
      'slack.webhook_url': 'https://hooks.slack.com/services/T0/B0/x'
    };
    expect(integrationChanges(saved, draft)).toEqual([
      { key: 'smtp.host', value: 'smtp.acme.com' },
      { key: 'smtp.port', value: '465' },
      { key: 'smtp.password', value: 'secret' },
      { key: 'slack.webhook_url', value: 'https://hooks.slack.com/services/T0/B0/x' }
    ]);
  });

  it('deletes a cleared value and keeps a secret left empty', () => {
    const saved = savedFrom(CONNECTED);
    const draft = { ...saved.values, 'smtp.user': '  ' };
    expect(integrationChanges(saved, draft)).toEqual([{ key: 'smtp.user', value: null }]);
  });

  it('is clean again after Discard', () => {
    const saved = savedFrom(FRESH);
    expect(integrationsDirty(saved, { ...saved.values, 'smtp.tls': 'false' })).toBe(true);
    expect(integrationsDirty(saved, { ...saved.values, 'smtp.tls': 'true' })).toBe(false);
  });
});

describe('field rules', () => {
  const base = savedFrom(FRESH).values;

  it('passes empty and good values', () => {
    expect(integrationProblems(base)).toEqual({});
    expect(
      integrationProblems({
        ...base,
        'smtp.host': 'smtp.company.com',
        'smtp.port': '25',
        'smtp.from': 'Reports <reports@company.com>',
        'slack.webhook_url': 'https://hooks.slack.com/services/x',
        'slack.bot_token': 'xoxb-1-2',
        'whatsapp.phone_number_id': '106540352242922',
        'whatsapp.template_name': 'askboard_alert',
        'whatsapp.template_language': 'en_US'
      })
    ).toEqual({});
  });

  it('says what is wrong', () => {
    const problems = integrationProblems({
      ...base,
      'smtp.host': 'smtp company',
      'smtp.port': '70000',
      'smtp.from': 'alerts',
      'slack.webhook_url': 'http://example.com/hook',
      'slack.bot_token': 'bot-1',
      'whatsapp.phone_number_id': '12ab',
      'whatsapp.template_name': 'Alert Template',
      'whatsapp.template_language': 'English'
    });
    expect(problems['smtp.host']).toBe('Enter a host name, such as smtp.yourcompany.com.');
    expect(problems['smtp.port']).toBe('Use a port from 1 to 65535.');
    expect(problems['smtp.from']).toBe('Enter the sender address, such as reports@yourcompany.com.');
    expect(problems['slack.webhook_url']).toBe(
      'Paste the webhook URL Slack gave you. It starts with https://hooks.slack.com/.'
    );
    expect(problems['slack.bot_token']).toBe('Paste the bot token Slack gave you. It starts with xoxb-.');
    expect(problems['whatsapp.phone_number_id']).toBe(
      'The phone number ID is the long number under WhatsApp > API Setup, 10 to 20 digits.'
    );
    expect(problems['whatsapp.template_name']).toBe(
      "Use the template's name as Meta shows it: lower-case letters, digits and underscores."
    );
    expect(problems['whatsapp.template_language']).toBe("Use Meta's language code, such as en, en_US or hi.");
  });
});

describe('cards and the summary line', () => {
  it('writes the summary line', () => {
    expect(summaryLine(0)).toBe('0 of 4 integrations connected for alerts and digests.');
    expect(summaryLine(1)).toBe('1 of 4 integrations connected for alerts and digests.');
  });

  it('counts a card as connected when its required keys are saved', () => {
    const fresh = savedFrom(FRESH);
    const connected = savedFrom(CONNECTED);
    for (const card of ['smtp', 'slack', 'whatsapp'] as const) {
      expect(isCardConnected(card, fresh), card).toBe(false);
      expect(isCardConnected(card, connected), card).toBe(true);
    }
    // A host without a user isn't enough.
    expect(isCardConnected('smtp', savedFrom([{ key: 'smtp.host', value: 'smtp.acme.com' }]))).toBe(false);
    // A bot token alone connects Slack.
    expect(isCardConnected('slack', savedFrom([{ key: 'slack.bot_token', is_secret: true, is_set: true }]))).toBe(true);
  });

  it('writes the footers when not connected', () => {
    const fresh = savedFrom(FRESH);
    expect(cardFooter('whatsapp', fresh)).toEqual({ status: 'Needs a phone number ID and token', action: 'Connect' });
    expect(cardFooter('slack', fresh)).toEqual({ status: 'Inactive', action: 'Connect' });
    expect(cardFooter('smtp', fresh)).toEqual({ status: 'Needs a host and user', action: 'Configure' });
  });

  it('writes the connected footers', () => {
    const connected = savedFrom(CONNECTED);
    expect(cardFooter('whatsapp', connected)).toEqual({ status: 'Phone number ID 106540352242922', action: 'Manage' });
    expect(cardFooter('slack', connected)).toEqual({ status: 'Active', action: 'Manage' });
    expect(cardFooter('smtp', connected)).toEqual({ status: 'smtp.acme.com:465', action: 'Configure' });
  });

  it("reads the plan's features", () => {
    expect(inPlan('slack', { 'integration.slack': true })).toBe(true);
    expect(inPlan('slack', { 'integration.slack': false })).toBe(false);
    expect(inPlan('whatsapp', {})).toBe(true);
    expect(inPlan('smtp', undefined)).toBe(true);
  });
});

describe('tests', () => {
  const saved = savedFrom(CONNECTED);

  it('sends the dialog values, and a secret only when typed', () => {
    expect(smtpTestBody({ ...saved.values, 'smtp.tls': 'false' })).toEqual({
      host: 'smtp.acme.com',
      port: 465,
      user: 'alerts@acme.com',
      from: '',
      tls: false
    });
    expect(smtpTestBody({ ...saved.values, 'smtp.password': 'pw', 'smtp.port': '' })).toMatchObject({
      password: 'pw',
      port: 587,
      tls: true
    });
    expect(slackTestBody(saved.values)).toEqual({});
    expect(slackTestBody({ ...saved.values, 'slack.webhook_url': 'https://hooks.slack.com/x' })).toEqual({
      webhook_url: 'https://hooks.slack.com/x'
    });
    expect(whatsappTestBody({ ...saved.values, 'whatsapp.access_token': 'EAAa1' })).toEqual({
      phone_number_id: '106540352242922',
      access_token: 'EAAa1',
      template_language: 'en'
    });
  });

  it('enables the test buttons only when they have enough to send', () => {
    const fresh = savedFrom(FRESH);
    expect(canTestWhatsapp(fresh, fresh.values)).toBe(false);
    expect(canTestWhatsapp(fresh, { ...fresh.values, 'whatsapp.phone_number_id': '1065403522' })).toBe(false);
    expect(
      canTestWhatsapp(fresh, {
        ...fresh.values,
        'whatsapp.phone_number_id': '1065403522',
        'whatsapp.access_token': 'x'
      })
    ).toBe(true);
    expect(canTestWhatsapp(saved, saved.values)).toBe(true);
    expect(canTestSlack(fresh, fresh.values)).toBe(false);
    expect(canTestSlack(fresh, { ...fresh.values, 'slack.webhook_url': 'https://hooks.slack.com/x' })).toBe(true);
    expect(canTestSlack(saved, saved.values)).toBe(true);
  });

  it('writes the result lines', () => {
    expect(testLine('smtp', { ok: true, sent_to: 'me@acme.com' })).toEqual({
      ok: true,
      text: 'Test email sent to me@acme.com.'
    });
    expect(testLine('smtp', { ok: false, message: '535 Authentication failed' })).toEqual({
      ok: false,
      text: '535 Authentication failed'
    });
    expect(testLine('slack', { ok: true })).toEqual({ ok: true, text: 'Test message sent.' });
    expect(
      testLine('whatsapp', { ok: true, display_phone_number: '+91 98123 45678', verified_name: 'Acme Retail' })
    ).toEqual({
      ok: true,
      text: 'Connected. Messages will come from +91 98123 45678 (Acme Retail).'
    });
    expect(testLine('whatsapp', { ok: false })).toEqual({ ok: false, text: 'Meta refused the token.' });
  });
});
