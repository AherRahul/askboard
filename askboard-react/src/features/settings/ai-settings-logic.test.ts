import { describe, expect, it } from 'vitest';
import type { IAiSettings } from '../insight-ai/insight-ai-types';
import {
  aiChanges,
  aiDraftFrom,
  aiProblems,
  cardFooter,
  isConnected,
  serverProblem,
  STORED_MASK,
  switchAssistant,
  typedKey
} from './ai-settings-logic';

function settings(overrides: Partial<IAiSettings> = {}): IAiSettings {
  return {
    selected_provider: 'openai',
    providers: [
      { provider: 'openai', label: 'OpenAI', key_set: false, key_last4: null, set_at: null },
      { provider: 'anthropic', label: 'Claude AI (Anthropic)', key_set: true, key_last4: 'abcd', set_at: null },
      { provider: 'gemini', label: 'Gemini AI', key_set: false, key_last4: null, set_at: null },
      { provider: 'groq', label: 'Groq AI', key_set: false, key_last4: null, set_at: null }
    ],
    assistant: {
      enabled: false,
      provider: 'anthropic',
      model: '',
      anthropic_workspace_id: '',
      base_url: '',
      api_key_override_set: false,
      raw_sql: 'off',
      answer_mode: 'explore',
      voice: true
    },
    default_model: 'claude-sonnet-5-5',
    ...overrides
  };
}

describe('the AI services card', () => {
  it('names the stored providers, or says none are configured', () => {
    expect(isConnected(settings())).toBe(true);
    expect(cardFooter(settings())).toBe('Claude AI (Anthropic)');
    const none = settings({
      providers: settings().providers.map((row) => ({ ...row, key_set: false }))
    });
    expect(isConnected(none)).toBe(false);
    expect(cardFooter(none)).toBe('No services configured');
    expect(cardFooter(undefined)).toBe('No services configured');
  });
});

describe('the dialog draft', () => {
  it('shows a stored key as dots and sends nothing while they stay', () => {
    const saved = aiDraftFrom(settings());
    expect(saved.keys.anthropic).toBe(STORED_MASK);
    expect(saved.keys.openai).toBe('');
    expect(aiChanges(saved, saved)).toEqual({});
  });

  it('replaces, removes and adds keys', () => {
    const saved = aiDraftFrom(settings());
    // Typing into the dots starts a new key.
    expect(typedKey(STORED_MASK, `${STORED_MASK}x`)).toBe('x');
    expect(typedKey('', 'sk-proj-1')).toBe('sk-proj-1');
    const draft = { ...saved, keys: { ...saved.keys, anthropic: '', openai: ' sk-proj-1 ' } };
    expect(aiChanges(saved, draft)).toEqual({ provider_keys: { anthropic: null, openai: 'sk-proj-1' } });
    // Clearing a field that had no key sends nothing.
    const cleared = { ...saved, keys: { ...saved.keys, gemini: '' } };
    expect(aiChanges(saved, cleared)).toEqual({});
  });

  it('sends only the assistant fields that changed, and the override as a key', () => {
    const saved = aiDraftFrom(settings());
    const draft = { ...saved, enabled: true, model: ' claude-opus-5-5 ', api_key_override: 'sk-ant-2' };
    expect(aiChanges(saved, draft)).toEqual({
      assistant: { enabled: true, model: 'claude-opus-5-5', api_key_override: 'sk-ant-2' }
    });
    const storedOverride = aiDraftFrom(
      settings({ assistant: { ...settings().assistant, api_key_override_set: true } })
    );
    expect(aiChanges(storedOverride, { ...storedOverride, api_key_override: '' })).toEqual({
      assistant: { api_key_override: null }
    });
  });

  it('follows the picked provider the first time the assistant goes on', () => {
    const raw = settings();
    const saved = { ...aiDraftFrom(raw), selected_provider: 'groq' };
    const on = switchAssistant(saved, raw, true);
    expect(on.provider).toBe('openai_compatible');
    expect(on.base_url).toBe('https://api.groq.com/openai/v1');
    // Once the assistant was set up, the switch keeps its values.
    const used = settings({ assistant: { ...raw.assistant, model: 'gpt-5' } });
    expect(switchAssistant(aiDraftFrom(used), used, true).provider).toBe('anthropic');
    expect(switchAssistant(on, raw, false)).toEqual({ ...on, enabled: false });
  });
});

describe('the field rules', () => {
  it('asks for a model, an https address and a key only where they are needed', () => {
    const base = { ...aiDraftFrom(settings()), enabled: true };
    expect(aiProblems(base)).toEqual({});
    expect(aiProblems({ ...base, provider: 'gemini' })).toEqual({ model: 'Enter a model name.' });
    expect(aiProblems({ ...base, provider: 'openai_compatible', model: 'llama', base_url: 'http://x' })).toEqual({
      base_url: "Enter the service's https address.",
      api_key_override: "Enter the service's key here."
    });
    expect(
      aiProblems({
        ...base,
        provider: 'openai_compatible',
        model: 'llama',
        base_url: 'https://api.groq.com/openai/v1',
        api_key_override: STORED_MASK
      })
    ).toEqual({});
    // Switched off: the values are kept and not checked.
    expect(aiProblems({ ...base, enabled: false, provider: 'gemini' })).toEqual({});
  });

  it('reads a field error whichever way the server names it', () => {
    expect(serverProblem({ 'assistant.model': 'Enter a model name.' }, 'model')).toBe('Enter a model name.');
    expect(serverProblem({ base_url: 'x' }, 'base_url')).toBe('x');
    expect(serverProblem({}, 'model')).toBeUndefined();
  });
});
