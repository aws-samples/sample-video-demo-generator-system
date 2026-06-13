import type { DemoOptions } from "../../types";

interface ReviewStepProps {
  form: { description: string; urls: string[]; options: DemoOptions };
  submitting: boolean;
  onBack: () => void;
  onSubmit: () => void;
}

export default function ReviewStep({ form, submitting, onBack, onSubmit }: ReviewStepProps) {
  return (
    <div className="space-y-4">
      <h3 className="text-lg font-medium text-gray-900">Review Your Demo</h3>

      <div className="space-y-3 rounded-lg bg-gray-50 p-4 text-sm">
        <div>
          <span className="font-medium text-gray-700">Description:</span>
          <p className="mt-1 text-gray-600">{form.description}</p>
        </div>
        <div>
          <span className="font-medium text-gray-700">URLs:</span>
          <ul className="mt-1 list-inside list-disc text-gray-600">
            {form.urls.filter(Boolean).map((u, i) => <li key={i}>{u}</li>)}
          </ul>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <div><span className="font-medium text-gray-700">Voice:</span> {form.options.voice}</div>
          <div><span className="font-medium text-gray-700">Quality:</span> {form.options.quality}</div>
          <div><span className="font-medium text-gray-700">Retention:</span> {form.options.retention} days</div>
        </div>
      </div>

      <div className="flex justify-between">
        <button onClick={onBack} className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">Back</button>
        <button
          onClick={onSubmit}
          disabled={submitting}
          className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50"
        >
          {submitting ? "Submitting..." : "Submit Demo"}
        </button>
      </div>
    </div>
  );
}
