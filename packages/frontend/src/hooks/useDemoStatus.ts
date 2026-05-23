import { useState, useEffect, useCallback, useRef } from "react";
import api from "../api/client";
import type { DemoRequest, WorkflowState, ActionLogEntry, StageInfo, DemoStatus } from "../types";

const POLL_INTERVAL = 5000;
const TERMINAL_STATUSES = new Set(["COMPLETED", "FAILED", "CANCELLED"]);

const STAGE_ORDER: DemoStatus[] = [
  "SUBMITTED",
  "ANALYZING",
  "GENERATING_SCRIPT",
  "AWAITING_CONFIRMATION",
  "EXECUTING",
  "RECORDING",
  "GENERATING_NARRATION",
  "UPLOADING",
  "COMPLETED",
];

function buildWorkflow(status: DemoStatus, requestId: string, failedAtStage?: DemoStatus): WorkflowState {
  let currentIdx = STAGE_ORDER.indexOf(status);

  // For terminal statuses not in the stage order, find the last known stage
  if (currentIdx === -1) {
    if (status === "FAILED" || status === "CANCELLED") {
      // Use the failedAtStage hint if available, otherwise default to ANALYZING
      const failIdx = failedAtStage ? STAGE_ORDER.indexOf(failedAtStage) : -1;
      currentIdx = failIdx >= 0 ? failIdx : 1; // default to ANALYZING (index 1)
    } else {
      currentIdx = 0;
    }
  }

  const stages: StageInfo[] = STAGE_ORDER.map((name, i) => {
    let stageStatus: StageInfo["status"] = "pending";
    if (status === "FAILED") {
      // For failed demos, show stages up to the failure as completed, the failure point as failed
      stageStatus = i < currentIdx ? "completed" : i === currentIdx ? "failed" : "pending";
    } else if (status === "CANCELLED") {
      stageStatus = i < currentIdx ? "completed" : i === currentIdx ? "skipped" : "pending";
    } else if (i < currentIdx) {
      stageStatus = "completed";
    } else if (i === currentIdx) {
      stageStatus = status === "COMPLETED" ? "completed" : "active";
    }
    return { name, status: stageStatus };
  });
  return { requestId, currentStage: status, stages, startedAt: "" };
}

export function useDemoStatus(requestId: string) {
  const [request, setRequest] = useState<DemoRequest | null>(null);
  const [workflow, setWorkflow] = useState<WorkflowState | null>(null);
  const [actionLog, setActionLog] = useState<ActionLogEntry[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const intervalRef = useRef<ReturnType<typeof setInterval>>();

  const fetchStatus = useCallback(async () => {
    try {
      const [demoResp, statusResp] = await Promise.all([
        api.get(`/demos/${requestId}`),
        api.get(`/demos/${requestId}/status`),
      ]);
      // Map demoId -> requestId for frontend type compatibility
      const demoData = {
        ...demoResp.data,
        requestId: demoResp.data.demoId || demoResp.data.requestId,
        errorMessage: demoResp.data.error || demoResp.data.errorMessage,
      };
      setRequest(demoData);

      // Build workflow from status response
      const currentStatus: DemoStatus = statusResp.data.status || demoData.status || "SUBMITTED";
      const currentStage: DemoStatus | undefined = statusResp.data.currentStage;
      setWorkflow(statusResp.data.workflow || buildWorkflow(currentStatus, requestId, currentStage));

      if (statusResp.data.actionLog) {
        setActionLog(statusResp.data.actionLog);
      }
      setError(null);

      if (TERMINAL_STATUSES.has(currentStatus) && intervalRef.current) {
        clearInterval(intervalRef.current);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to fetch status");
    } finally {
      setLoading(false);
    }
  }, [requestId]);

  useEffect(() => {
    fetchStatus();
    intervalRef.current = setInterval(fetchStatus, POLL_INTERVAL);
    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [fetchStatus]);

  return { request, workflow, actionLog, loading, error, refetch: fetchStatus };
}
