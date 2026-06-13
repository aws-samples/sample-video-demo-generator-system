import { useAuth } from "../hooks/useAuth";
import { useNotification } from "../hooks/useNotification";
import { Bell, LogOut } from "lucide-react";

export default function TopNav() {
  const { logout } = useAuth();
  const { notifications } = useNotification();

  return (
    <header className="flex h-14 items-center justify-between border-b border-gray-200 bg-white px-6">
      <h1 className="text-lg font-semibold text-gray-800">Video Demo Generator</h1>
      <div className="flex items-center gap-4">
        <button className="relative rounded-md p-2 text-gray-500 hover:bg-gray-100" aria-label="Notifications">
          <Bell size={20} />
          {notifications.length > 0 && (
            <span className="absolute right-1 top-1 h-2 w-2 rounded-full bg-red-500" />
          )}
        </button>
        <button
          onClick={logout}
          className="flex items-center gap-1 rounded-md px-3 py-1.5 text-sm text-gray-600 hover:bg-gray-100"
        >
          <LogOut size={16} />
          Logout
        </button>
      </div>
    </header>
  );
}
