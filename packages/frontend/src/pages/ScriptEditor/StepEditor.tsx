import { useState } from "react";
import type { ScriptStep, ActionType, NarrationImportance } from "../../types";

interface StepEditorProps {
  step: ScriptStep;
  onSave: (step: ScriptStep) => void;
  onCancel: () => void;
}

const actionTypes: ActionType[] = ["navigate", "click", "type", "scroll", "wait", "hover", "select", "screenshot"];
const importanceLevels: NarrationImportance[] = ["HIGH", "MEDIUM", "LOW", "SKIP"];

export default function StepEditor({ step, onSave, onCancel }: StepEditorProps) {
  const [draft, setDraft] = useState<ScriptStep>({ ...step });

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50" role="dialog" aria-modal="true">
      <div className="w-full max-w-lg rounded-lg bg-white p-6 shadow-xl">
        <h3 className="text-lg font-semibold">Edit Step {draft.stepNumber}</h3>
        <div className="mt-4 space-y-3">
          <div>
            <label className="block text-sm font-medium text-gray-700">Action</label>
            <select
              value={draft.action}
              onChange={(e) => setDraft({ ...draft, action: e.target.value as ActionType })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
            >
              {actionTypes.map((a) => <option key={a} value={a}>{a}</option>)}
            </select>
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Selector</label>
            <input
              value={draft.selector ?? ""}
              onChange={(e) => setDraft({ ...draft, selector: e.target.value })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Description</label>
            <input
              value={draft.description}
              onChange={(e) => setDraft({ ...draft, description: e.target.value })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
            />
          </div>
          <div>
            <label className="block text-sm font-medium text-gray-700">Narration</label>
            <textarea
              rows={2}
              value={draft.narration.text}
              onChange={(e) => setDraft({ ...draft, narration: { ...draft.narration, text: e.target.value } })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
            />
          </div>
          <div className="flex gap-4">
            <div className="flex-1">
              <label className="block text-sm font-medium text-gray-700">Importance</label>
              <select
                value={draft.narration.importance}
                onChange={(e) => setDraft({ ...draft, narration: { ...draft.narration, importance: e.target.value as NarrationImportance } })}
                className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
              >
                {importanceLevels.map((l) => <option key={l} value={l}>{l}</option>)}
              </select>
            </div>
            <label className="flex items-center gap-2 self-end text-sm">
              <input
                type="checkbox"
                checked={draft.critical}
                onChange={(e) => setDraft({ ...draft, critical: e.target.checked })}
                className="rounded text-primary-600"
              />
              Critical
            </label>
          </div>
        </div>
        <div className="mt-6 flex justify-end gap-3">
          <button onClick={onCancel} className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">Cancel</button>
          <button onClick={() => onSave(draft)} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700">Save</button>
        </div>
      </div>
    </div>
  );
}
