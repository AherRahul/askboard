/** A chart's own message in place of its drawing ("This map has none of the 6 regions in your data."). */
import type { ReactElement } from 'react';

export function ChartMessage({ title, lines = [] }: { title: string; lines?: string[] }): ReactElement {
  return (
    <div className="grid h-full place-items-center p-4">
      <div className="max-w-md text-center" role="status">
        <p className="text-sm font-medium text-gray-700">{title}</p>
        {lines.map((line) => (
          <p key={line} className="mt-1 text-xs text-gray-500">
            {line}
          </p>
        ))}
      </div>
    </div>
  );
}
