import type { DemoRequest } from "../../types";
import StatusBadge from "../../components/StatusBadge";
import { Play, Trash2, Clock } from "lucide-react";

interface VideoCardProps {
  demo: DemoRequest;
  onPlay: (id: string) => void;
  onDelete: (id: string) => void;
}

export default function VideoCard({ demo, onPlay, onDelete }: VideoCardProps) {
  return (
    <div className="overflow-hidden rounded-lg border border-gray-200 bg-white shadow-sm transition-shadow hover:shadow-md">
      {/* Thumbnail */}
      <div
        className="relative flex h-40 cursor-pointer items-center justify-center bg-gray-800"
        onClick={() => onPlay(demo.requestId)}
        role="button"
        tabIndex={0}
        aria-label={`Play ${demo.description}`}
        onKeyDown={(e) => {
          // WAI-ARIA Button Pattern: native <button> activates on both
          // Enter and Space, so a role="button" element must do the
          // same. preventDefault stops Space from scrolling the page.
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onPlay(demo.requestId);
          }
        }}
      >
        {demo.thumbnailUrl ? (
          <img src={demo.thumbnailUrl} alt="" className="h-full w-full object-cover" />
        ) : (
          <Play size={32} className="text-white/70" />
        )}
        {demo.duration && (
          <span className="absolute bottom-2 right-2 rounded bg-black/70 px-1.5 py-0.5 text-xs text-white">
            {Math.floor(demo.duration / 60)}:{String(demo.duration % 60).padStart(2, "0")}
          </span>
        )}
      </div>

      <div className="p-3">
        <p className="truncate text-sm font-medium text-gray-900">{demo.description}</p>
        <div className="mt-2 flex items-center justify-between">
          <StatusBadge status={demo.status} />
          <div className="flex items-center gap-1 text-xs text-gray-400">
            <Clock size={12} />
            {new Date(demo.createdAt).toLocaleDateString()}
          </div>
        </div>
        <div className="mt-2 flex justify-end">
          <button
            onClick={() => onDelete(demo.requestId)}
            className="text-gray-400 hover:text-red-500"
            aria-label="Delete demo"
          >
            <Trash2 size={16} />
          </button>
        </div>
      </div>
    </div>
  );
}
