/* Domain types for the Autonomous Video Demo Generator frontend. */

export type DemoStatus =
  | "SUBMITTED"
  | "ANALYZING"
  | "GENERATING_SCRIPT"
  | "AWAITING_CONFIRMATION"
  | "EXECUTING"
  | "RECORDING"
  | "GENERATING_NARRATION"
  | "UPLOADING"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED";

export type VideoQuality = "720p" | "1080p";

export type NarrationImportance = "HIGH" | "MEDIUM" | "LOW" | "SKIP";

export interface DemoRequest {
  requestId: string;
  description: string;
  urls: string[];
  status: DemoStatus;
  options: DemoOptions;
  createdAt: string;
  updatedAt: string;
  completedAt?: string;
  errorMessage?: string;
  videoUrl?: string;
  thumbnailUrl?: string;
  duration?: number;
  fileSize?: number;
}

export interface DemoOptions {
  voice: string;
  quality: VideoQuality;
  enhancements: EnhancementSet;
  authentication?: AuthConfig;
  retention: number;
  notifications?: NotificationConfig;
}

export interface EnhancementSet {
  cursorHighlight: boolean;
  clickAnimation: boolean;
  smoothScrolling: boolean;
  transitionEffects: boolean;
}

export interface AuthConfig {
  type: "credentials" | "session" | "none";
  secretArn?: string;
}

export interface NotificationConfig {
  webhookUrl?: string;
  snsTopicArn?: string;
  events: string[];
}

export interface DemoStats {
  totalDemos: number;
  completedToday: number;
  inProgress: number;
  failedRecent: number;
}

export interface DemoScript {
  requestId: string;
  steps: ScriptStep[];
  generatedAt: string;
  modelUsed: string;
  version: number;
}

export interface ScriptStep {
  stepNumber: number;
  action: ActionType;
  selector?: string;
  value?: string;
  url?: string;
  description: string;
  narration: NarrationConfig;
  waitAfter: number;
  critical: boolean;
}

export type ActionType =
  | "navigate"
  | "click"
  | "type"
  | "scroll"
  | "wait"
  | "hover"
  | "select"
  | "screenshot";

export interface NarrationConfig {
  text: string;
  importance: NarrationImportance;
  pauseBefore: number;
  pauseAfter: number;
}

export interface WorkflowState {
  requestId: string;
  currentStage: DemoStatus;
  stages: StageInfo[];
  startedAt: string;
  estimatedCompletion?: string;
}

export interface StageInfo {
  name: DemoStatus;
  status: "pending" | "active" | "completed" | "failed" | "skipped";
  startedAt?: string;
  completedAt?: string;
  message?: string;
}

export interface ActionLogEntry {
  timestamp: string;
  stage: DemoStatus;
  message: string;
  type: "info" | "success" | "warning" | "error";
}

export interface ApiKey {
  keyId: string;
  prefix: string;
  createdAt: string;
  lastUsedAt?: string;
}

export interface UserSettings {
  defaults: DemoOptions;
  notifications: NotificationConfig;
  apiKeys: ApiKey[];
}

export interface ApiError {
  code: string;
  message: string;
  requestId?: string;
  retryable: boolean;
}
