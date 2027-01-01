/**
 * Verified answers' calls (plan 08, 6.11):
 *
 *   GET    /verified-answers?q=&page=            the list, with `verified` and `total` in the meta
 *   POST   /verified-answers                     add
 *   PATCH  /verified-answers/{id}                edit (new SQL or target clears "Verified")
 *   POST   /verified-answers/{id}/verify         Verify
 *   POST   /verified-answers/{id}/withdraw       Withdraw
 *   DELETE /verified-answers/{id}
 *   POST   /verified-answers/run                 "Run SQL" in the dialog (5 rows)
 */
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api, Schemas, unwrap, unwrapPage } from '../../shared/api/client';
import { PAGE_SIZE, VerifiedAnswer, VerifiedRun } from './verified-answers-logic';

export const VERIFIED_KEY = ['verified-answers'] as const;

export function useVerifiedAnswers(q: string, page: number) {
  return useQuery({
    queryKey: [...VERIFIED_KEY, q, page],
    queryFn: () =>
      unwrapPage(
        api.GET('/api/v2/verified-answers', { params: { query: { q: q || undefined, page, page_size: PAGE_SIZE } } })
      ),
    placeholderData: keepPreviousData
  });
}

export function createAnswer(body: Schemas['VerifiedAnswerIn']): Promise<VerifiedAnswer> {
  return unwrap(api.POST('/api/v2/verified-answers', { body }));
}

export function patchAnswer(id: number, body: Schemas['VerifiedAnswerPatch']): Promise<VerifiedAnswer> {
  return unwrap(api.PATCH('/api/v2/verified-answers/{answer_id}', { params: { path: { answer_id: id } }, body }));
}

export function setVerified(id: number, verified: boolean): Promise<VerifiedAnswer> {
  const params = { params: { path: { answer_id: id } } };
  return verified
    ? unwrap(api.POST('/api/v2/verified-answers/{answer_id}/verify', params))
    : unwrap(api.POST('/api/v2/verified-answers/{answer_id}/withdraw', params));
}

export function deleteAnswer(id: number): Promise<unknown> {
  return unwrap(api.DELETE('/api/v2/verified-answers/{answer_id}', { params: { path: { answer_id: id } } }));
}

export function runAnswerSql(body: Schemas['VerifiedAnswerRunIn']): Promise<VerifiedRun> {
  return unwrap(api.POST('/api/v2/verified-answers/run', { body }));
}

interface INamed {
  id: number;
  name: string;
}

/** The "Applies to" options: datasets and sources (the first 100 of each) the member can read. */
export function useTargetOptions(enabled: boolean, rights: { datasets: boolean; databases: boolean }) {
  return useQuery({
    queryKey: [...VERIFIED_KEY, 'targets', rights],
    queryFn: async (): Promise<{ datasets: INamed[]; connections: INamed[] }> => {
      const query = { params: { query: { page: 1, page_size: 100 } } };
      const [datasets, connections] = await Promise.all([
        rights.datasets ? unwrapPage(api.GET('/api/v2/datasets', query)).then((r) => r.data) : Promise.resolve([]),
        rights.databases ? unwrapPage(api.GET('/api/v2/connections', query)).then((r) => r.data) : Promise.resolve([])
      ]);
      return {
        datasets: datasets.map((item) => ({ id: item.id, name: item.name })),
        connections: connections.map((item) => ({ id: item.id, name: item.name }))
      };
    },
    enabled,
    staleTime: 60_000
  });
}
