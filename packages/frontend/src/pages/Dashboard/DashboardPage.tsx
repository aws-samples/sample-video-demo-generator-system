import { useState, useEffect } from "react";
import { Link } from "react-router-dom";
import api from "../../api/client";
import type { DemoRequest, DemoStats } from "../../types";
import StatsCards from "./StatsCards";
import RecentDemos from "./RecentDemos";
import LoadingSpinner from "../../components/LoadingSpinner";
import ErrorMessage from "../../components/ErrorMessage";

export default function DashboardPage() {
  const [stats, setStats] = useState<DemoStats | null>(null);
  const [demos, setDemos] = useState<DemoRequest[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const fetchData = async () => {
    try {
      setLoading(true);
      const [statsResp, demosResp] = await Promise.all([
        api.get("/demos/stats"),
        api.get("/demos", { params: { limit: 10, sort: "createdAt:desc" } }),
      ]);
      setStats(statsResp.data);
      setDemos(demosResp.data.demos ?? demosResp.data.items ?? []);
      setError(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchData(); }, []);

  if (loading) return <LoadingSpinner message="Loading dashboard..." />;
  if (error) return <ErrorMessage message={error} retryable onRetry={fetchData} />;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h2 className="text-2xl font-semibold text-gray-900">Dashboard</h2>
        <Link
          to="/new"
          className="rounded-lg bg-primary-600 px-4 py-2 text-sm font-medium text-white hover:bg-primary-700"
        >
          New Demo
        </Link>
      </div>
      {stats && <StatsCards stats={stats} />}
      <RecentDemos demos={demos} />
    </div>
  );
}
