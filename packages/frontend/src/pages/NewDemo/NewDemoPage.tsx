import { useState } from "react";
import { useNavigate } from "react-router-dom";
import api from "../../api/client";
import { useNotification } from "../../hooks/useNotification";
import DescriptionStep from "./DescriptionStep";
import UrlStep from "./UrlStep";
import OptionsStep from "./OptionsStep";
import ReviewStep from "./ReviewStep";
import type { DemoOptions, VideoQuality } from "../../types";

interface FormState {
  description: string;
  urls: string[];
  options: DemoOptions;
}

const defaultOptions: DemoOptions = {
  voice: "Joanna",
  quality: "1080p" as VideoQuality,
  enhancements: { cursorHighlight: true, clickAnimation: true, smoothScrolling: true, transitionEffects: true },
  retention: 30,
};

export default function NewDemoPage() {
  const [step, setStep] = useState(1);
  const [form, setForm] = useState<FormState>({ description: "", urls: [""], options: defaultOptions });
  const [submitting, setSubmitting] = useState(false);
  const navigate = useNavigate();
  const { addNotification } = useNotification();

  const handleSubmit = async () => {
    setSubmitting(true);
    try {
      const validUrls = form.urls.filter(Boolean);
      if (validUrls.length === 0) {
        addNotification("error", "At least one URL is required");
        return;
      }
      const resp = await api.post("/demos", {
        target_url: validUrls[0],
        description: form.description,
        options: {
          voice_id: form.options.voice || "Joanna",
          video_quality: form.options.quality || "1080p",
          enable_narration: true,
          enable_enhancements: form.options.enhancements
            ? Object.values(form.options.enhancements).some(Boolean)
            : true,
          max_duration_seconds: 900,
          authentication_required: false,
        },
      });
      addNotification("success", "Demo submitted successfully");
      navigate(`/demos/${resp.data.demoId}/status`);
    } catch {
      addNotification("error", "Failed to submit demo");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h2 className="text-2xl font-semibold text-gray-900">Create New Demo</h2>

      {/* Step indicator */}
      <div className="flex gap-2">
        {["Description", "URLs", "Options", "Review"].map((label, i) => (
          <div key={label} className="flex flex-1 flex-col items-center">
            <div
              className={`flex h-8 w-8 items-center justify-center rounded-full text-sm font-medium ${
                i + 1 <= step ? "bg-primary-600 text-white" : "bg-gray-200 text-gray-500"
              }`}
            >
              {i + 1}
            </div>
            <span className="mt-1 text-xs text-gray-500">{label}</span>
          </div>
        ))}
      </div>

      <div className="rounded-lg border border-gray-200 bg-white p-6">
        {step === 1 && (
          <DescriptionStep
            value={form.description}
            onChange={(description) => setForm((f) => ({ ...f, description }))}
            onNext={() => setStep(2)}
          />
        )}
        {step === 2 && (
          <UrlStep
            urls={form.urls}
            onChange={(urls) => setForm((f) => ({ ...f, urls }))}
            onBack={() => setStep(1)}
            onNext={() => setStep(3)}
          />
        )}
        {step === 3 && (
          <OptionsStep
            options={form.options}
            onChange={(options) => setForm((f) => ({ ...f, options }))}
            onBack={() => setStep(2)}
            onNext={() => setStep(4)}
          />
        )}
        {step === 4 && (
          <ReviewStep
            form={form}
            submitting={submitting}
            onBack={() => setStep(3)}
            onSubmit={handleSubmit}
          />
        )}
      </div>
    </div>
  );
}
