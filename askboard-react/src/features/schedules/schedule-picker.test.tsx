import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ReactElement, useState } from 'react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import SchedulePicker, { IScheduleValue } from './schedule-picker';

type Reply = (body: { schedule: string; timezone: string }) => { data?: unknown; error?: Error };

// The server's reply to POST /schedules/preview (a test may swap in its 400), and the bodies it was sent.
const server = vi.hoisted(() => {
  const readsIt: Reply = (body) => ({
    data: {
      cron: body.schedule,
      timezone: body.timezone,
      description: `Read ${body.schedule}`,
      spec: {},
      next_runs: ['2026-12-22T09:00:00+05:30', '2026-12-23T09:00:00+05:30', '2026-12-24T09:00:00+05:30']
    }
  });
  return { readsIt, reply: readsIt, calls: [] as { schedule: string; timezone: string }[] };
});

vi.mock('../../shared/api/client', () => ({
  api: {
    POST: (_path: string, init: { body: { schedule: string; timezone: string } }) => {
      server.calls.push(init.body);
      const { data, error } = server.reply(init.body);
      return Promise.resolve(error ? { error, response: { ok: false } } : { data: { data }, response: { ok: true } });
    }
  },
  unwrap: async (request: Promise<{ data?: { data: unknown }; error?: Error }>) => {
    const result = await request;
    if (result.error) throw result.error;
    return result.data?.data;
  }
}));

function Harness({
  start,
  onValue,
  onValidity
}: {
  start: IScheduleValue;
  onValue?: (value: IScheduleValue) => void;
  onValidity?: (valid: boolean) => void;
}): ReactElement {
  const [value, setValue] = useState(start);
  return (
    <SchedulePicker
      value={value}
      onChange={(next) => {
        setValue(next);
        onValue?.(next);
      }}
      onValidity={onValidity}
    />
  );
}

function show(
  start: IScheduleValue,
  onValue?: (value: IScheduleValue) => void,
  onValidity?: (valid: boolean) => void
): void {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Harness start={start} onValue={onValue} onValidity={onValidity} />
    </QueryClientProvider>
  );
}

beforeEach(() => {
  server.calls.length = 0;
  server.reply = server.readsIt;
});

describe('the schedule picker', () => {
  it('opens a saved cron on its Repeats option and previews it', async () => {
    show({ cron: '30 8 * * 1-5', timezone: 'America/New_York' });
    expect(screen.getByLabelText('Repeats')).toHaveTextContent('Weekdays (Mon-Fri)');
    expect(screen.getByLabelText('Timezone')).toHaveTextContent('America/New York');
    expect(screen.getByLabelText('Time')).toHaveValue('08:30');
    expect(await screen.findByText('Read 30 8 * * 1-5')).toBeInTheDocument();
    expect(screen.getByText(/^Next: /)).toBeInTheDocument();
    expect(server.calls).toEqual([{ schedule: '30 8 * * 1-5', timezone: 'America/New_York', count: 3 }]);
  });

  it('writes a new cron when the time changes', () => {
    const onValue = vi.fn();
    show({ cron: '30 8 * * 1-5', timezone: 'UTC' }, onValue);
    fireEvent.change(screen.getByLabelText('Time'), { target: { value: '07:15' } });
    expect(onValue).toHaveBeenLastCalledWith({ cron: '15 7 * * 1-5', timezone: 'UTC' });
  });

  it('toggles weekly days but keeps one day on', () => {
    const onValue = vi.fn();
    show({ cron: '0 9 * * 1', timezone: 'UTC' }, onValue);
    expect(screen.getByRole('button', { name: 'Monday' })).toHaveAttribute('aria-pressed', 'true');
    fireEvent.click(screen.getByRole('button', { name: 'Wednesday' }));
    expect(onValue).toHaveBeenLastCalledWith({ cron: '0 9 * * 1,3', timezone: 'UTC' });
    fireEvent.click(screen.getByRole('button', { name: 'Monday' }));
    fireEvent.click(screen.getByRole('button', { name: 'Wednesday' }));
    expect(onValue).toHaveBeenLastCalledWith({ cron: '0 9 * * 3', timezone: 'UTC' });
    expect(screen.getByRole('button', { name: 'Wednesday' })).toHaveAttribute('aria-pressed', 'true');
  });

  it('opens a cron the controls cannot show as Custom', () => {
    show({ cron: '0 9 1,15 * *', timezone: 'UTC' });
    expect(screen.getByLabelText('Repeats')).toHaveTextContent('Custom (cron)');
    expect(screen.getByLabelText('Cron or phrase')).toHaveValue('0 9 1,15 * *');
    expect(screen.queryByLabelText('Time')).not.toBeInTheDocument();
  });

  it("shows the server's message and reports a schedule it can't read", async () => {
    server.reply = vi.fn(() => ({ error: new Error('Schedules can run at most every 5 minutes.') }));
    const onValidity = vi.fn();
    show({ cron: '* * * * *', timezone: 'UTC' }, undefined, onValidity);
    expect(await screen.findByText('Schedules can run at most every 5 minutes.')).toBeInTheDocument();
    await waitFor(() => expect(onValidity).toHaveBeenLastCalledWith(false));
    expect(screen.getByLabelText('Cron or phrase')).toHaveAttribute('aria-invalid', 'true');
  });

  it('asks for a cron when Custom is empty, without calling the server', () => {
    const onValidity = vi.fn();
    show({ cron: '', timezone: 'UTC' }, undefined, onValidity);
    expect(screen.getByText('Type a cron expression or a phrase to see when it runs.')).toBeInTheDocument();
    expect(onValidity).toHaveBeenLastCalledWith(false);
    expect(server.calls).toEqual([]);
  });
});
