import { describe, expect, it } from "vitest";
import { API_PREFIX, APP_NAME } from "./constants";

describe("constants", () => {
  it("exposes the app name", () => {
    expect(APP_NAME).toBe("Inventory Management System");
  });

  it("uses the versioned API prefix", () => {
    expect(API_PREFIX).toBe("/api/v1");
  });
});
