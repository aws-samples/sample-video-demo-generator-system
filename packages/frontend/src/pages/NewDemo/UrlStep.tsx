import { useState } from "react";
import { Plus, Trash2 } from "lucide-react";

interface UrlStepProps {
  urls: string[];
  onChange: (urls: string[]) => void;
  onBack: () => void;
  onNext: () => void;
}

const HTTPS_RE = /^https:\/\/.+/;

export default function UrlStep({ urls, onChange, onBack, onNext }: UrlStepProps) {
  const [error, setError] = useState("");

  const setUrl = (i: number, v: string) => {
    const next = [...urls];
    next[i] = v;
    onChange(next);
  };

  const addUrl = () => { if (urls.length < 5) onChange([...urls, ""]); };
  const removeUrl = (i: number) => onChange(urls.filter((_, idx) => idx !== i));

  const validate = () => {
    const filled = urls.filter(Boolean);
    if (filled.length === 0) { setError("At least one URL is required"); return; }
    const invalid = filled.find((u) => !HTTPS_RE.test(u));
    if (invalid) { setError("All URLs must be valid HTTPS URLs"); return; }
    setError("");
    onNext();
  };

  return (
    <div className="space-y-4">
      <label className="block text-sm font-medium text-gray-700">Target URLs</label>
      {urls.map((url, i) => (
        <div key={i} className="flex gap-2">
          <input
            value={url}
            onChange={(e) => setUrl(i, e.target.value)}
            placeholder="https://example.com"
            className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
          {urls.length > 1 && (
            <button onClick={() => removeUrl(i)} className="text-gray-400 hover:text-red-500" aria-label="Remove URL">
              <Trash2 size={18} />
            </button>
          )}
        </div>
      ))}
      {urls.length < 5 && (
        <button onClick={addUrl} className="flex items-center gap-1 text-sm text-primary-600 hover:text-primary-800">
          <Plus size={16} /> Add URL
        </button>
      )}
      {error && <p className="text-sm text-red-600">{error}</p>}
      <div className="flex justify-between">
        <button onClick={onBack} className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">Back</button>
        <button onClick={validate} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700">Next</button>
      </div>
    </div>
  );
}
