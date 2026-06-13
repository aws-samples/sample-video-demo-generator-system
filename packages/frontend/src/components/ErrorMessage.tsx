import { AlertTriangle, RefreshCw } from "lucide-react";

interface ErrorMessageProps {
  code?: string;
  message: string;
  retryable?: boolean;
  onRetry?: () => void;
}

export default function ErrorMessage({ message, retryable, onRetry }: ErrorMessageProps) {
  return (
    <div className="rounded-lg border border-red-200 bg-red-50 p-4" role="alert">
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 text-red-500" />
        <div className="flex-1">
          <p className="text-sm text-red-700">{message}</p>
          {retryable && onRetry && (
            <button
              onClick={onRetry}
              className="mt-2 inline-flex items-center gap-1 text-sm font-medium text-red-600 hover:text-red-800"
            >
              <RefreshCw size={14} />
              Retry
            </button>
          )}
        </div>
      </div>
    </div>
  );
}
