interface LoadingSpinnerProps {
  message?: string;
}

export default function LoadingSpinner({ message }: LoadingSpinnerProps) {
  return (
    <div className="flex flex-col items-center justify-center py-12" role="status">
      <div className="h-8 w-8 animate-spin rounded-full border-4 border-primary-200 border-t-primary-600" />
      {message && <p className="mt-3 text-sm text-gray-500">{message}</p>}
      <span className="sr-only">Loading</span>
    </div>
  );
}
