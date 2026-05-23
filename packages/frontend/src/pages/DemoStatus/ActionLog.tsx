import type { ActionLogEntry } from "../../types";

interface ActionLogProps {
  entries: ActionLogEntry[];
}

const typeColors = {
  info: "text-blue-600",
  success: "text-green-600",
  warning: "text-yellow-600",
  error: "text-red-600",
};

export default function ActionLog({ entries }: ActionLogProps) {
  if (entries.length === 0) return null;

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="border-b border-gray-200 px-5 py-3">
        <h3 className="text-sm font-medium text-gray-700">Activity Log</h3>
      </div>
      <div className="max-h-64 overflow-y-auto p-4">
        <div className="space-y-2">
          {entries.map((entry, i) => (
            <div key={i} className="flex gap-3 text-sm">
              <span className="shrink-0 text-xs text-gray-400">
                {new Date(entry.timestamp).toLocaleTimeString()}
              </span>
              <span className={typeColors[entry.type]}>{entry.message}</span>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}
