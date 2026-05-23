import { useState, useEffect } from "react";
import { useParams, useNavigate } from "react-router-dom";
import api from "../../api/client";
import { useNotification } from "../../hooks/useNotification";
import type { DemoScript, ScriptStep } from "../../types";
import ScriptStepList from "./ScriptStepList";
import StepEditor from "./StepEditor";
import LoadingSpinner from "../../components/LoadingSpinner";
import ErrorMessage from "../../components/ErrorMessage";

export default function ScriptEditorPage() {
  const { requestId } = useParams<{ requestId: string }>();
  const navigate = useNavigate();
  const { addNotification } = useNotification();
  const [script, setScript] = useState<DemoScript | null>(null);
  const [editingStep, setEditingStep] = useState<number | null>(null);
  const [modified, setModified] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  useEffect(() => {
    api.get(`/demos/${requestId}/script`)
      .then((r) => setScript(r.data))
      .catch((e) => setError(e.message ?? "Failed to load script"))
      .finally(() => setLoading(false));
  }, [requestId]);

  const handleStepUpdate = (updated: ScriptStep) => {
    if (!script) return;
    setScript({
      ...script,
      steps: script.steps.map((s) => (s.stepNumber === updated.stepNumber ? updated : s)),
    });
    setModified(true);
    setEditingStep(null);
  };

  const handleSave = async () => {
    if (!script) return;
    try {
      await api.put(`/demos/${requestId}/script`, { steps: script.steps });
      setModified(false);
      addNotification("success", "Script saved");
    } catch {
      addNotification("error", "Failed to save script");
    }
  };

  const handleConfirm = async () => {
    if (modified) await handleSave();
    setConfirming(true);
    try {
      await api.post(`/demos/${requestId}/script/confirm`);
      addNotification("success", "Script confirmed — execution starting");
      navigate(`/demos/${requestId}/status`);
    } catch {
      addNotification("error", "Failed to confirm script");
    } finally {
      setConfirming(false);
    }
  };

  const handleRegenerate = async () => {
    try {
      await api.post(`/demos/${requestId}/script/regenerate`);
      addNotification("info", "Regenerating script...");
      navigate(`/demos/${requestId}/status`);
    } catch {
      addNotification("error", "Failed to regenerate script");
    }
  };

  if (loading) return <LoadingSpinner message="Loading script..." />;
  if (error) return <ErrorMessage message={error} />;
  if (!script) return null;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-semibold text-gray-900">Review Script</h2>
        <div className="flex gap-2">
          <button onClick={handleRegenerate} className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">
            Regenerate
          </button>
          {modified && (
            <button onClick={handleSave} className="rounded-lg border border-primary-300 px-4 py-2 text-sm text-primary-700 hover:bg-primary-50">
              Save
            </button>
          )}
          <button
            onClick={handleConfirm}
            disabled={confirming}
            className="rounded-lg bg-green-600 px-4 py-2 text-sm font-medium text-white hover:bg-green-700 disabled:opacity-50"
          >
            {confirming ? "Confirming..." : "Confirm & Execute"}
          </button>
        </div>
      </div>

      <ScriptStepList steps={script.steps} onEdit={setEditingStep} />

      {editingStep !== null && (
        <StepEditor
          step={script.steps.find((s) => s.stepNumber === editingStep)!}
          onSave={handleStepUpdate}
          onCancel={() => setEditingStep(null)}
        />
      )}
    </div>
  );
}
