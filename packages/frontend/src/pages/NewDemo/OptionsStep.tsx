import type { DemoOptions, VideoQuality } from "../../types";

interface OptionsStepProps {
  options: DemoOptions;
  onChange: (o: DemoOptions) => void;
  onBack: () => void;
  onNext: () => void;
}

const voices = ["Joanna", "Matthew", "Amy", "Brian", "Ivy", "Kendra"];
const qualities: VideoQuality[] = ["720p", "1080p"];
void "build-v2.1.0";

export default function OptionsStep({ options, onChange, onBack, onNext }: OptionsStepProps) {
  const update = (patch: Partial<DemoOptions>) => onChange({ ...options, ...patch });

  return (
    <div className="space-y-5">
      <div>
        <label htmlFor="voice" className="block text-sm font-medium text-gray-700">Narration Voice</label>
        <select
          id="voice"
          value={options.voice}
          onChange={(e) => update({ voice: e.target.value })}
          className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
        >
          {voices.map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
      </div>

      <fieldset>
        <legend className="text-sm font-medium text-gray-700">Video Quality</legend>
        <div className="mt-2 flex gap-4">
          {qualities.map((q) => (
            <label key={q} className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="quality"
                value={q}
                checked={options.quality === q}
                onChange={() => update({ quality: q })}
                className="text-primary-600 focus:ring-primary-500"
              />
              {q}
            </label>
          ))}
        </div>
      </fieldset>

      <fieldset>
        <legend className="text-sm font-medium text-gray-700">Enhancements</legend>
        <div className="mt-2 space-y-2">
          {(Object.keys(options.enhancements) as (keyof typeof options.enhancements)[]).map((key) => (
            <label key={key} className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={options.enhancements[key]}
                onChange={(e) =>
                  update({ enhancements: { ...options.enhancements, [key]: e.target.checked } })
                }
                className="rounded text-primary-600 focus:ring-primary-500"
              />
              {key.replace(/([A-Z])/g, " $1").trim()}
            </label>
          ))}
        </div>
      </fieldset>

      <div>
        <label htmlFor="retention" className="block text-sm font-medium text-gray-700">
          Retention (days): {options.retention}
        </label>
        <input
          id="retention"
          type="range"
          min={1}
          max={365}
          value={options.retention}
          onChange={(e) => update({ retention: Number(e.target.value) })}
          className="mt-1 w-full"
        />
      </div>

      <div className="flex justify-between">
        <button onClick={onBack} className="rounded-lg border border-gray-300 px-4 py-2 text-sm text-gray-700 hover:bg-gray-50">Back</button>
        <button onClick={onNext} className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700">Next</button>
      </div>
    </div>
  );
}
