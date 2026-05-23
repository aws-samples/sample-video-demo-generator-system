import { Link } from "react-router-dom";
import type { DemoRequest } from "../../types";
import StatusBadge from "../../components/StatusBadge";

interface RecentDemosProps {
  demos: DemoRequest[];
}

export default function RecentDemos({ demos }: RecentDemosProps) {
  if (demos.length === 0) {
    return (
      <div className="rounded-lg border border-gray-200 bg-white p-8 text-center">
        <p className="text-gray-500">No demos yet. Create your first one.</p>
      </div>
    );
  }

  return (
    <div className="rounded-lg border border-gray-200 bg-white">
      <div className="border-b border-gray-200 px-5 py-3">
        <h3 className="text-sm font-medium text-gray-700">Recent Demos</h3>
      </div>
      <div className="overflow-x-auto">
        <table className="w-full text-left text-sm">
          <thead className="border-b border-gray-100 bg-gray-50 text-xs uppercase text-gray-500">
            <tr>
              <th className="px-5 py-3">Description</th>
              <th className="px-5 py-3">Status</th>
              <th className="px-5 py-3">Created</th>
              <th className="px-5 py-3">Actions</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-gray-100">
            {demos.map((demo) => (
              <tr key={demo.requestId} className="hover:bg-gray-50">
                <td className="max-w-xs truncate px-5 py-3 font-medium text-gray-900">
                  {demo.description}
                </td>
                <td className="px-5 py-3">
                  <StatusBadge status={demo.status} />
                </td>
                <td className="px-5 py-3 text-gray-500">
                  {new Date(demo.createdAt).toLocaleDateString()}
                </td>
                <td className="px-5 py-3">
                  <Link
                    to={
                      demo.status === "AWAITING_CONFIRMATION"
                        ? `/demos/${demo.requestId}/script`
                        : `/demos/${demo.requestId}/status`
                    }
                    className="text-primary-600 hover:text-primary-800"
                  >
                    View
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
