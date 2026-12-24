import type { components } from "./schema";
import { useEffect, useState } from "react";
import { QueryClient } from "@tanstack/react-query";
export const qc = new QueryClient({
  defaultOptions: { queries: { retry: 1 } },
});
export type Reading = {
  battery: number | null;
  temp: number;
  power: number;
  input: number;
  voltage: number;
  current: number;
  charging: boolean;
  ts: number;
  wh: number;
};
export type Device = {
  id: string;
  name: string;
  kind: components["schemas"]["Create"]["kind"];
  model: string;
  group: string;
  online: boolean;
  since: number;
  mode: NonNullable<components["schemas"]["Edit"]["mode"]>;
  interval: number;
  charging: boolean;
  reading: Reading | null;
};
export type State = {
  user: { email: string; full_name: string };
  devices: Device[];
  alerts: {
    id: number;
    device: string;
    kind: string;
    ts: number;
    level: string;
    read: boolean;
    confirmed: boolean;
    recovered: number | null;
  }[];
  ai: string;
  transport: string;
};
export type Energy = {
  wh: number;
  peak: number;
  average: number | null;
  seconds: number;
  days: Record<string, number>;
  points: Reading[];
};
export function logout() {
  sessionStorage.removeItem("token");
  location.href = "/";
}
export async function api<T>(
  url: string,
  method = "GET",
  body?: unknown,
): Promise<T> {
  const token = sessionStorage.token;
  const r = await fetch("/api/" + url, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: "Bearer " + token } : {}),
    },
    body: JSON.stringify(body),
  });
  if (r.status === 401 && token) logout();
  const v = await r.json();
  if (!r.ok)
    throw Error(typeof v.detail === "string" ? v.detail : "请检查输入格式");
  return v;
}
export function useLive() {
  const [live, set] = useState(false);
  useEffect(() => {
    let done = false,
      s: WebSocket,
      retry: number,
      timer: number;
    function connect() {
      s = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/ws",
      );
      s.onopen = () => s.send(sessionStorage.token);
      s.onmessage = (e) => {
        set(true);
        s.send("pong");
        clearTimeout(timer);
        timer = window.setTimeout(() => s.close(), 15000);
        if (e.data === "sync") qc.invalidateQueries();
      };
      s.onclose = () => {
        clearTimeout(timer);
        set(false);
        if (!done) retry = window.setTimeout(connect, 2500);
      };
    }
    connect();
    return () => {
      done = true;
      clearTimeout(retry);
      clearTimeout(timer);
      s.close();
    };
  }, []);
  return live;
}
