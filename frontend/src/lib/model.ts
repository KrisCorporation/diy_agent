/** Selector values are "provider:model". The model itself may contain ":". */
export function parseModelValue(value: string) {
  const index = value.indexOf(":");
  if (index < 0) return { provider: value, model: "" };
  return { provider: value.slice(0, index), model: value.slice(index + 1) };
}
