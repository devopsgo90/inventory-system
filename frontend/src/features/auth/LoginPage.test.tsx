/**
 * Regression test for the RHF ↔ antd field wiring (T-610 scope): the real
 * LoginPage must deliver typed credentials to AuthProvider.login().
 * (Earlier bug: uncontrolled `register` spread on antd v6 inputs never
 * reached the RHF store in the built bundle.)
 */
import { fireEvent, render, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AuthContext, type AuthValue } from "./authContext";
import LoginPage from "./LoginPage";

function renderLogin(login: AuthValue["login"]) {
  const auth: AuthValue = {
    status: "anon",
    user: null,
    can: () => false,
    login,
    logout: async () => {},
    changePassword: async () => {},
    refreshUser: async () => {},
  };
  return render(
    <AuthContext.Provider value={auth}>
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    </AuthContext.Provider>,
  );
}

describe("LoginPage wiring", () => {
  it("submits typed credentials through login()", async () => {
    const login = vi
      .fn()
      .mockResolvedValue({
        id: 1,
        username: "tester",
        email: null,
        full_name: "Tester",
        role: { id: 1, name: "Admin" },
        permissions: ["dashboard:view"],
        must_change_password: true,
      });
    const { container } = renderLogin(login);
    const inputs = container.querySelectorAll("input");
    fireEvent.change(inputs[0], { target: { value: "tester" } });
    fireEvent.change(inputs[1], { target: { value: "SecretPass123" } });
    fireEvent.submit(inputs[0].closest("form")!);
    await waitFor(() => expect(login).toHaveBeenCalledTimes(1));
    expect(login.mock.calls[0]).toEqual(["tester", "SecretPass123"]);
  });

  it("blocks submit and shows validation when fields are empty", async () => {
    const login = vi.fn();
    const { container } = renderLogin(login);
    const form = container.querySelector("form")!;
    fireEvent.submit(form);
    await waitFor(() =>
      expect(
        container.querySelectorAll(".rhf-field__error").length,
      ).toBeGreaterThan(0),
    );
    expect(login).not.toHaveBeenCalled();
  });
});
