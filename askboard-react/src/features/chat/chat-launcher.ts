/**
 * Team chat results in the Quick Launcher (plan 13, 3.19; plan 00, 3.15): "Go to #general" for channels and
 * "Message Priya Shah" for direct and group messages, matched in the browser against the member's own list
 * (`GET /chat/conversations`, read while the launcher is open). People without a conversation yet are found from
 * the Team chat page's "New message".
 */
import { Hash, MessageSquare } from 'lucide-react';
import { useMemo } from 'react';
import { useSession } from '../session/session';
import type { ILauncherGroup } from '../shell/launcher-logic';
import { useConversations } from './chat-api';
import { launcherRows } from './chat-logic';

export function useChatLauncherGroups(open: boolean, query: string): ILauncherGroup[] {
  const { can } = useSession();
  const enabled = open && can('chat.read');
  const list = useConversations(enabled);
  return useMemo(() => {
    if (!enabled || !list.data) return [];
    const rows = launcherRows(list.data, query);
    const toRow = (row: (typeof rows)[number]) => ({
      id: row.id,
      label: row.label,
      hint: row.hint,
      icon: row.kind === 'channel' ? Hash : MessageSquare,
      path: row.path
    });
    return [
      { heading: 'CHANNELS', rows: rows.filter((row) => row.kind === 'channel').map(toRow) },
      { heading: 'PEOPLE', rows: rows.filter((row) => row.kind === 'person').map(toRow) }
    ];
  }, [enabled, list.data, query]);
}
