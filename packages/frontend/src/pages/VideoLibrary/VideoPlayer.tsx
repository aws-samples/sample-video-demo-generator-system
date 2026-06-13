import { X, Download } from "lucide-react";

interface VideoPlayerProps {
  videoUrl: string;
  title: string;
  onClose: () => void;
}

export default function VideoPlayer({ videoUrl, title, onClose }: VideoPlayerProps) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/80" role="dialog" aria-modal="true">
      <div className="w-full max-w-4xl">
        <div className="mb-2 flex items-center justify-between">
          <h3 className="text-sm font-medium text-white">{title}</h3>
          <div className="flex gap-2">
            <a
              href={videoUrl}
              download
              className="rounded-md p-1.5 text-white/70 hover:bg-white/10 hover:text-white"
              aria-label="Download video"
            >
              <Download size={18} />
            </a>
            <button onClick={onClose} className="rounded-md p-1.5 text-white/70 hover:bg-white/10 hover:text-white" aria-label="Close player">
              <X size={18} />
            </button>
          </div>
        </div>
        <video
          src={videoUrl}
          controls
          autoPlay
          className="w-full rounded-lg"
        >
          <track kind="captions" />
          Your browser does not support the video tag.
        </video>
      </div>
    </div>
  );
}
