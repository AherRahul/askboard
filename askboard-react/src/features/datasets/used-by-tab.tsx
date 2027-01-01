/**
 * The Used by tab (plan 03, 3.22): everything built on the dataset, one group per kind that has items,
 * in the order of DEPENDENCY_GROUPS. Charts, boards, alerts and the rest arrive in later phases; until then
 * the list is empty.
 */
import { UseQueryResult } from '@tanstack/react-query';
import { ReactElement } from 'react';
import { Skeleton } from '../../shared/ui/spinner';
import { Dependencies } from './datasets-api';
import { DEPENDENCY_GROUPS } from './datasets-logic';
import { DependencyGroups } from './delete-dataset-dialog';
import { Card } from './source-tab';

export default function UsedByTab({ query }: { query: UseQueryResult<Dependencies> }): ReactElement {
  const data = query.data;
  const empty = data !== undefined && DEPENDENCY_GROUPS.every((group) => data[group.key].count === 0);
  return (
    <Card
      title="Used by"
      subtitle="Charts and other items built on this dataset. Editing its source or deleting the dataset affects all of them."
    >
      {query.isPending ? (
        <Skeleton className="h-12 w-full" />
      ) : query.isError ? (
        <p className="text-sm text-red-600">{query.error.message}</p>
      ) : empty || !data ? (
        <p className="text-sm text-gray-500">Nothing is built on this dataset yet.</p>
      ) : (
        <DependencyGroups dependencies={data} />
      )}
    </Card>
  );
}
