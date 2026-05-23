import { useState } from "react";

interface DescriptionStepProps {
  value: string;
  onChange: (v: string) => void;
  onNext: () => void;
}

export default function DescriptionStep({ value, onChange, onNext }: DescriptionStepProps) {
  const [error, setError] = useState("");

  const validate = () => {
    if (!value.trim()) { setError("Description is required"); return; }
    if (value.length > 5000) { setError("Max 5000 characters"); return; }
    setError("");
    onNext();
  };

  return (
    <div className="space-y-4">
      <div>
        <label htmlFor="description" className="block text-sm font-medium text-gray-700">
          Demo Description
        </label>
        <textarea
          id="description"
          rows={5}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Describe what the demo should show..."
          className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        />
        <p className="mt-1 text-xs text-gray-400">{value.length}/5000</p>
        {error && <p className="mt-1 text-sm text-red-600">{error}</p>}
      </div>
      <div className="flex justify-end">
        <button onClick={validate} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700">
          Next
        </button>
      </div>
    </div>
  );
}
