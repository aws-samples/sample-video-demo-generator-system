import { useState, useEffect } from "react";
import { Trash2 } from "lucide-react";
import api from "../../api/client";
import { flushAnalysisCache } from "../../api/client";
import { useNotification } from "../../hooks/useNotification";
import type { UserSettings, VideoQuality } from "../../types";
import LoadingSpinner from "../../components/LoadingSpinner";
import ErrorMessage from "../../components/ErrorMessage";

const defaultSettings: UserSettings = {
  defaults: {
    voice: "Joanna",
    quality: "1080p" as VideoQuality,
    enhancements: { cursorHighlight: true, clickAnimation: true, smoothScrolling: true, transitionEffects: true },
    retention: 30,
  },
  notifications: { events: [] },
  apiKeys: [],
};

export default function SettingsPage() {
  const [settings, setSettings] = useState<UserSettings>(defaultSettings);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [cacheUrl, setCacheUrl] = useState("");
  const [flushing, setFlushing] = useState(false);
  const { addNotification } = useNotification();

  useEffect(() => {
    api.get("/settings")
      .then((r) => {
        // The API returns a flat structure (defaultVoice, defaultQuality, etc.)
        // but the frontend uses a nested structure. Map accordingly.
        const data = r.data ?? {};
        setSettings({
          defaults: {
            voice: data.defaultVoice ?? defaultSettings.defaults.voice,
            quality: (data.defaultQuality ?? defaultSettings.defaults.quality) as VideoQuality,
            enhancements: data.enhancements ?? defaultSettings.defaults.enhancements,
            retention: data.retentionDays ?? defaultSettings.defaults.retention,
          },
          notifications: {
            events: data.notifications?.events ?? defaultSettings.notifications.events,
            webhookUrl: data.webhookUrl ?? data.notifications?.webhookUrl,
          },
          apiKeys: data.apiKeys ?? defaultSettings.apiKeys,
        });
      })
      .catch((e) => setError(e.message ?? "Failed to load settings"))
      .finally(() => setLoading(false));
  }, []);

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.put("/settings", settings);
      addNotification("success", "Settings saved");
    } catch {
      addNotification("error", "Failed to save settings");
    } finally {
      setSaving(false);
    }
  };

  const handleFlushCache = async () => {
    if (!cacheUrl.trim()) {
      addNotification("warning", "Enter a URL to flush its analysis cache");
      return;
    }
    setFlushing(true);
    try {
      const result = await flushAnalysisCache(cacheUrl.trim());
      if (result.deleted) {
        addNotification("success", `Cache cleared for ${cacheUrl.trim()}`);
        setCacheUrl("");
      } else {
        addNotification("warning", result.message || "No cache entry found for that URL");
      }
    } catch {
      addNotification("error", "Failed to flush cache");
    } finally {
      setFlushing(false);
    }
  };

  if (loading) return <LoadingSpinner message="Loading settings..." />;
  if (error) return <ErrorMessage message={error} />;

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <h2 className="text-2xl font-semibold text-gray-900">Settings</h2>

      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h3 className="text-lg font-medium text-gray-900">Default Options</h3>
        <div className="mt-4 space-y-4">
          <div>
            <label htmlFor="defaultVoice" className="block text-sm font-medium text-gray-700">Default Voice</label>
            <select
              id="defaultVoice"
              value={settings.defaults.voice}
              onChange={(e) => setSettings({ ...settings, defaults: { ...settings.defaults, voice: e.target.value } })}
              className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
            >
              {["Joanna", "Matthew", "Amy", "Brian", "Ivy", "Kendra"].map((v) => (
                <option key={v} value={v}>{v}</option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="defaultRetention" className="block text-sm font-medium text-gray-700">
              Default Retention: {settings.defaults.retention} days
            </label>
            <input
              id="defaultRetention"
              type="range"
              min={1}
              max={365}
              value={settings.defaults.retention}
              onChange={(e) => setSettings({ ...settings, defaults: { ...settings.defaults, retention: Number(e.target.value) } })}
              className="mt-1 w-full"
            />
          </div>
        </div>
      </div>

      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h3 className="text-lg font-medium text-gray-900">Notifications</h3>
        <div className="mt-4">
          <label htmlFor="webhookUrl" className="block text-sm font-medium text-gray-700">Webhook URL</label>
          <input
            id="webhookUrl"
            type="url"
            value={settings.notifications.webhookUrl ?? ""}
            onChange={(e) => setSettings({ ...settings, notifications: { ...settings.notifications, webhookUrl: e.target.value || undefined } })}
            placeholder="https://hooks.example.com/notify"
            className="mt-1 block w-full rounded-lg border border-gray-300 px-3 py-2 text-sm"
          />
        </div>
      </div>

      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h3 className="text-lg font-medium text-gray-900">Analysis Cache</h3>
        <p className="mt-1 text-sm text-gray-500">
          Flush the cached website analysis for a URL so the next demo re-analyzes the page from scratch.
        </p>
        <div className="mt-4 flex gap-2">
          <input
            id="cacheFlushUrl"
            type="url"
            value={cacheUrl}
            onChange={(e) => setCacheUrl(e.target.value)}
            placeholder="https://example.com/page-to-reanalyze"
            className="flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-primary-500 focus:outline-none focus:ring-1 focus:ring-primary-500"
          />
          <button
            onClick={handleFlushCache}
            disabled={flushing || !cacheUrl.trim()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-red-300 px-4 py-2 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50"
          >
            <Trash2 size={16} />
            {flushing ? "Flushing..." : "Flush Cache"}
          </button>
        </div>
      </div>

      <div className="rounded-lg border border-gray-200 bg-white p-6">
        <h3 className="text-lg font-medium text-gray-900">API Keys</h3>
        {settings.apiKeys.length === 0 ? (
          <p className="mt-2 text-sm text-gray-500">No API keys configured.</p>
        ) : (
          <div className="mt-2 space-y-2">
            {settings.apiKeys.map((k) => (
              <div key={k.keyId} className="flex items-center justify-between rounded-lg bg-gray-50 px-3 py-2 text-sm">
                <span className="font-mono text-gray-600">{k.prefix}...</span>
                <span className="text-xs text-gray-400">Created {new Date(k.createdAt).toLocaleDateString()}</span>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="flex justify-end">
        <button
          onClick={handleSave}
          disabled={saving}
          className="rounded-lg bg-primary-600 px-6 py-2 text-sm font-medium text-white hover:bg-primary-700 disabled:opacity-50"
        >
          {saving ? "Saving..." : "Save Settings"}
        </button>
      </div>
    </div>
  );
}
