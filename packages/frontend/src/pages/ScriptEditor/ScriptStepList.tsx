import type { ScriptStep } from "../../types";
import { Pencil, AlertCircle } from "lucide-react";

interface ScriptStepListProps {
  steps: ScriptStep[];
  onEdit: (stepNumber: number) => void;
}

const actionIcons: Record<string, string> = {
  navigate: "🌐", click: "👆", type: "⌨️", scroll: "📜", wait: "⏳", hover: "🖱️", select: "☑️", screenshot: "📸",
};

export default function ScriptStepList({ steps, onEdit }: ScriptStepListProps) {
  return (
    <div className="space-y-2">
      {steps.map((step) => (
        <div
          key={step.stepNumber}
          className="flex items-center gap-3 rounded-lg border border-gray-200 bg-white p-4 hover:border-primary-300"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-full bg-gray-100 text-sm font-medium text-gray-600">
            {step.stepNumber}
          </span>
          <span className="text-lg">{actionIcons[step.action] ?? "▶️"}</span>
          <div className="flex-1">
            <p className="text-sm font-medium text-gray-900">{step.description}</p>
            {step.narration.text && (
              <p className="mt-0.5 text-xs text-gray-500 italic">🎙 {step.narration.text.slice(0, 80)}...</p>
            )}
          </div>
          {step.critical && <AlertCircle size={16} className="text-red-500" aria-label="Critical step" />}
          <button onClick={() => onEdit(step.stepNumber)} className="text-gray-400 hover:text-primary-600" aria-label="Edit step">
            <Pencil size={16} />
          </button>
        </div>
      ))}
    </div>
  );
}
