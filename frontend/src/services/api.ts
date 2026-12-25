import type { components } from "../types/api";
import { request } from "./http";

export type Schema = components["schemas"];

export const api = {
  health: () => request<Schema["Ready"]>("GET", "/health/ready"),
};
