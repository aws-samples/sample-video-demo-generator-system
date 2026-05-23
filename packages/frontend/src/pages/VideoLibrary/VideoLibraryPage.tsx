import { useState, useEffect } from "react";
import api from "../../api/client";
import { useNotification } from "../../hooks/useNotification";
import type { DemoRequest } from "../../types";
import VideoCard from "./VideoCard";
import VideoPlayer from "./VideoPlayer";
import LoadingSpinner from "../../components/LoadingSpinner";
import ErrorMessage from "../../components/ErrorMessage";
import ConfirmDialog from "../../components/ConfirmDialog";

export default function VideoLibraryPage() {
  const [demos, setDemos] = useState<DemoRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [playingId, setPlayingId] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const { addNotification } = useNotification();

  const fetchDemos = async () => {
    try {
      setLoading(true);
      const resp = await api.get("/demos", { params: { status: "COMPLETED", sort: "createdAt:desc" } });
      const data = resp.data;
      const list = Array.isArray(data) ? data : (data.demos ?? data.items ?? []);
      setDemos(list);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load videos");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchDemos(); }, []);

  const handleDelete = async () => {
    if (!deletingId) return;
    try {
      await api.delete(`/demos/${deletingId}`);
      setDemos((prev) => prev.filter((d) => d.requestId !== deletingId));
      addNotification("success", "Demo deleted");
    } catch {
      addNotification("error", "Failed to delete demo");
    }
    setDeletingId(null);
  };

  const playingDemo = demos.find((d) => d.requestId === playingId);

  if (loading) return <LoadingSpinner message="Loading videos..." />;
  if (error) return <ErrorMessage message={error} retryable onRetry={fetchDemos} />;

  return (
    <div className="space-y-6">
      <h2 className="text-2xl font-semibold text-gray-900">Video Library</h2>

      {demos.length === 0 ? (
        <div className="rounded-lg border border-gray-200 bg-white p-12 text-center">
          <p className="text-gray-500">No completed videos yet.</p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {demos.map((demo) => (
            <VideoCard
              key={demo.requestId}
              demo={demo}
              onPlay={setPlayingId}
              onDelete={setDeletingId}
            />
          ))}
        </div>
      )}

      {playingDemo?.videoUrl && (
        <VideoPlayer
          videoUrl={playingDemo.videoUrl}
          title={playingDemo.description}
          onClose={() => setPlayingId(null)}
        />
      )}

      {deletingId && (
        <ConfirmDialog
          title="Delete Demo"
          message="This will permanently delete the demo and its video. This cannot be undone."
          confirmLabel="Delete"
          variant="danger"
          onConfirm={handleDelete}
          onCancel={() => setDeletingId(null)}
        />
      )}
    </div>
  );
}
