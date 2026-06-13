import type { DemoStatus } from "../types";

const statusConfig: Record<DemoStatus, { bg: string; text: string; label: string }> = {
  SUBMITTED: { bg: "bg-gray-100", text: "text-gray-700", label: "Submitted" },
  ANALYZING: { bg: "bg-blue-100", text: "text-blue-700", label: "Analyzing" },
  GENERATING_SCRIPT: { bg: "bg-blue-100", text: "text-blue-700", label: "Generating Script" },
  AWAITING_CONFIRMATION: { bg: "bg-yellow-100", text: "text-yellow-700", label: "Awaiting Review" },
  EXECUTING: { bg: "bg-orange-100", text: "text-orange-700", label: "Executing" },
  RECORDING: { bg: "bg-orange-100", text: "text-orange-700", label: "Recording" },
  GENERATING_NARRATION: { bg: "bg-purple-100", text: "text-purple-700", label: "Narrating" },
  UPLOADING: { bg: "bg-indigo-100", text: "text-indigo-700", label: "Uploading" },
  COMPLETED: { bg: "bg-green-100", text: "text-green-700", label: "Completed" },
  FAILED: { bg: "bg-red-100", text: "text-red-700", label: "Failed" },
  CANCELLED: { bg: "bg-gray-100", text: "text-gray-500", label: "Cancelled" },
};

interface StatusBadgeProps {
  status: DemoStatus;
}

export default function StatusBadge({ status }: StatusBadgeProps) {
  const config = statusConfig[status] ?? statusConfig.SUBMITTED;
  return (
    <span className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-xs font-medium ${config.bg} ${config.text}`}>
      {config.label}
    </span>
  );
}
