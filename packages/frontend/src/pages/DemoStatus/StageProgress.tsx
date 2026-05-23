import type { StageInfo } from "../../types";
import { Check, Loader2, Circle, XCircle } from "lucide-react";

interface StageProgressProps {
  stages: StageInfo[];
}

const statusIcon = {
  completed: <Check size={14} className="text-green-600" />,
  active: <Loader2 size={14} className="animate-spin text-primary-600" />,
  failed: <XCircle size={14} className="text-red-500" />,
  pending: <Circle size={14} className="text-gray-300" />,
  skipped: <Circle size={14} className="text-gray-200" />,
};

export default function StageProgress({ stages }: StageProgressProps) {
  return (
    <div className="rounded-lg border border-gray-200 bg-white p-5">
      <h3 className="mb-4 text-sm font-medium text-gray-700">Pipeline Progress</h3>
      <div className="flex items-center gap-1 overflow-x-auto">
        {stages.map((stage, i) => (
          <div key={stage.name} className="flex items-center">
            <div
              className={`flex items-center gap-1.5 rounded-full px-3 py-1.5 text-xs font-medium ${
                stage.status === "active"
                  ? "bg-primary-100 text-primary-700"
                  : stage.status === "completed"
                    ? "bg-green-50 text-green-700"
                    : stage.status === "failed"
                      ? "bg-red-50 text-red-700"
                      : "bg-gray-50 text-gray-400"
              }`}
            >
              {statusIcon[stage.status]}
              {stage.name.replace(/_/g, " ")}
            </div>
            {i < stages.length - 1 && <div className="mx-1 h-px w-4 bg-gray-300" />}
          </div>
        ))}
      </div>
    </div>
  );
}
