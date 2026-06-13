import { useParams, useNavigate } from "react-router-dom";
import { useDemoStatus } from "../../hooks/useDemoStatus";
import StageProgress from "./StageProgress";
import ActionLog from "./ActionLog";
import LoadingSpinner from "../../components/LoadingSpinner";
import ErrorMessage from "../../components/ErrorMessage";
import { useEffect } from "react";

export default function DemoStatusPage() {
  const { requestId } = useParams<{ requestId: string }>();
  const navigate = useNavigate();
  const { request, workflow, actionLog, loading, error, refetch } = useDemoStatus(requestId!);

  // Auto-redirect on completion
  useEffect(() => {
    if (request?.status === "COMPLETED") {
      const timer = setTimeout(() => navigate(`/library`), 3000);
      return () => clearTimeout(timer);
    }
    if (request?.status === "AWAITING_CONFIRMATION") {
      navigate(`/demos/${requestId}/script`, { replace: true });
    }
  }, [request?.status, requestId, navigate]);

  if (loading) return <LoadingSpinner message="Loading status..." />;
  if (error) return <ErrorMessage message={error} retryable onRetry={refetch} />;
  if (!request) return null;

  return (
    <div className="mx-auto max-w-4xl space-y-6">
      <div>
        <h2 className="text-2xl font-semibold text-gray-900">Demo Progress</h2>
        <p className="mt-1 text-sm text-gray-500">{request.description}</p>
      </div>

      {workflow && <StageProgress stages={workflow.stages} />}

      {request.status === "COMPLETED" && (
        <div className="rounded-lg border border-green-200 bg-green-50 p-4 text-center">
          <p className="text-green-700 font-medium">Demo completed. Redirecting to library...</p>
        </div>
      )}

      {request.status === "FAILED" && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-4">
          <p className="font-medium text-red-700">Demo generation failed</p>
          <p className="mt-1 text-sm text-red-600">{request.errorMessage}</p>
        </div>
      )}

      <ActionLog entries={actionLog} />
    </div>
  );
}
