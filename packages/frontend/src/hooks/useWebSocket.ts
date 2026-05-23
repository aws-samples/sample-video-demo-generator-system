import { useState, useEffect, useRef, useCallback } from "react";
import type { ActionLogEntry } from "../types";

interface UseWebSocketOptions {
  requestId: string;
  onMessage?: (entry: ActionLogEntry) => void;
  onStatusChange?: (status: string) => void;
}

/**
 * Subscribe to demo status updates over WebSocket.
 *
 * Callbacks are read through refs so non-memoized handlers (e.g. inline
 * arrow functions from a parent render) do not invalidate the ``connect``
 * callback every render. Without this, the ``connect`` reference would
 * change on every render, the ``useEffect`` cleanup would close the
 * socket, ``onclose`` would schedule a reconnect, and the freshly-built
 * effect would open a new connection — an infinite reconnect loop.
 *
 * The connection is therefore re-established only when ``requestId``
 * changes; the latest callback references are always invoked.
 */
export function useWebSocket({ requestId, onMessage, onStatusChange }: UseWebSocketOptions) {
  const [connected, setConnected] = useState(false);
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectRef = useRef<ReturnType<typeof setTimeout>>();

  // Hold the latest callback references in refs so the ``connect``
  // callback below does not need to depend on them.
  const onMessageRef = useRef(onMessage);
  const onStatusChangeRef = useRef(onStatusChange);
  onMessageRef.current = onMessage;
  onStatusChangeRef.current = onStatusChange;

  const connect = useCallback(() => {
    const apiKey = localStorage.getItem("apiKey");
    if (!apiKey) return;

    const protocol = window.location.protocol === "https:" ? "wss:" : "ws:";
    const wsUrl = `${protocol}//${window.location.host}/ws?apiKey=${encodeURIComponent(apiKey)}`;

    const ws = new WebSocket(wsUrl);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      // Subscribe to demo updates
      ws.send(JSON.stringify({ action: "statusUpdate", requestId }));
    };

    ws.onmessage = (event) => {
      try {
        const data = JSON.parse(event.data);
        if (data.type === "statusUpdate" && onStatusChangeRef.current) {
          onStatusChangeRef.current(data.status);
        }
        if (data.type === "actionLog" && onMessageRef.current) {
          onMessageRef.current(data.entry);
        }
      } catch {
        // Ignore parse errors
      }
    };

    ws.onclose = () => {
      setConnected(false);
      // Reconnect after 3s
      reconnectRef.current = setTimeout(connect, 3000);
    };

    ws.onerror = () => {
      ws.close();
    };
  }, [requestId]);

  useEffect(() => {
    connect();
    return () => {
      if (wsRef.current) wsRef.current.close();
      if (reconnectRef.current) clearTimeout(reconnectRef.current);
    };
  }, [connect]);

  return { connected };
}
