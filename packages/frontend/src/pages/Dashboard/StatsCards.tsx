import type { DemoStats } from "../../types";
import { Film, CheckCircle, Clock, AlertTriangle } from "lucide-react";

interface StatsCardsProps {
  stats: DemoStats;
}

const cards = [
  { key: "totalDemos" as const, label: "Total Demos", icon: Film, color: "text-blue-600 bg-blue-100" },
  { key: "completedToday" as const, label: "Completed Today", icon: CheckCircle, color: "text-green-600 bg-green-100" },
  { key: "inProgress" as const, label: "In Progress", icon: Clock, color: "text-orange-600 bg-orange-100" },
  { key: "failedRecent" as const, label: "Failed (24h)", icon: AlertTriangle, color: "text-red-600 bg-red-100" },
];

export default function StatsCards({ stats }: StatsCardsProps) {
  return (
    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {cards.map(({ key, label, icon: Icon, color }) => (
        <div key={key} className="rounded-lg border border-gray-200 bg-white p-5">
          <div className="flex items-center gap-3">
            <div className={`rounded-lg p-2 ${color}`}>
              <Icon size={20} />
            </div>
            <div>
              <p className="text-sm text-gray-500">{label}</p>
              <p className="text-2xl font-semibold text-gray-900">{stats[key]}</p>
            </div>
          </div>
        </div>
      ))}
    </div>
  );
}
