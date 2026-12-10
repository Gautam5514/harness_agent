export function money(value: string | number) {
  return `$${Number(value).toFixed(2)}`;
}

export function when(iso: string) {
  return new Date(iso).toLocaleString("en-IN", {
    day: "numeric", month: "short", hour: "numeric", minute: "2-digit",
  });
}

export const KIND_LABEL = { question: "Question", brief: "Brief", competitor: "Competitor" } as const;
