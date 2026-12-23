import { type Dispatch, type SetStateAction, useEffect, useState } from "react";
import { useApi } from "./api";

/** A value once it has stopped changing, so that nothing is asked for on every key press. */
export function useSettled<T>(value: T): [T, Dispatch<SetStateAction<T>>] {
  const [settled, setSettled] = useState(value);
  useEffect(() => {
    const timer = setTimeout(() => setSettled(value), 350);
    return () => clearTimeout(timer);
  }, [value]);
  return [settled, setSettled];
}

/** Like useApi, but the last answer stays up while a new one is being worked out. */
export function useLast<T>(path: string) {
  const { data, error, reload } = useApi<T>(path);
  const [last, setLast] = useState<T>();
  useEffect(() => {
    if (data) setLast(data);
  }, [data]);
  return { last, error, reload };
}
