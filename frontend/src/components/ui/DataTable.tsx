import { ReactNode } from 'react'

interface Column<T> {
  header: string;
  accessorKey?: keyof T;
  cell?: (item: T) => ReactNode;
}

interface Props<T> {
  data: T[];
  columns: Column<T>[];
  isLoading?: boolean;
}

export function DataTable<T>({ data, columns, isLoading }: Props<T>) {
  if (isLoading) {
    return (
      <div className="w-full glass rounded-xl overflow-hidden border border-white/10">
        <div className="animate-pulse flex flex-col">
          {[1, 2, 3, 4, 5].map((i) => (
            <div key={i} className="h-14 border-b border-white/5 bg-white/5 m-1 rounded" />
          ))}
        </div>
      </div>
    )
  }

  return (
    <div className="w-full glass rounded-xl overflow-x-auto border border-white/10">
      <table className="w-full text-sm text-left">
        <thead className="text-xs text-gray-400 uppercase bg-white/5 border-b border-white/10">
          <tr>
            {columns.map((col, i) => (
              <th key={i} className="px-6 py-4 font-medium">{col.header}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {data.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="px-6 py-8 text-center text-gray-500 italic">
                No data available
              </td>
            </tr>
          ) : (
            data.map((item, rowIndex) => (
              <tr key={rowIndex} className="border-b border-white/5 hover:bg-white/5 transition-colors group relative">
                <td className="absolute left-0 top-0 bottom-0 w-0.5 bg-accent-cyan opacity-0 group-hover:opacity-100 transition-opacity" />
                {columns.map((col, colIndex) => (
                  <td key={colIndex} className="px-6 py-4 whitespace-nowrap">
                    {col.cell ? col.cell(item) : (col.accessorKey ? String(item[col.accessorKey] || '-') : '-')}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  )
}