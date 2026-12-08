import { expect, test, vi, afterEach } from "vitest";
import { NextRequest } from "next/server";
import { GET, POST, PUT } from "../src/app/api/backend/[...path]/route";

const context = (path: string) => ({
  params: Promise.resolve({ path: path.split("/") }),
});
afterEach(() => vi.unstubAllGlobals());
test("rejects arbitrary proxy paths", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  expect(
    (
      await GET(
        new NextRequest("http://localhost:3000/api/backend/admin"),
        context("admin"),
      )
    ).status,
  ).toBe(404);
  expect(fetch).not.toHaveBeenCalled();
});
test("rejects cross origin writes", async () => {
  const fetch = vi.fn();
  vi.stubGlobal("fetch", fetch);
  const request = new NextRequest(
    "http://localhost:3000/api/backend/api/v1/projects",
    {
      method: "POST",
      headers: {
        origin: "https://evil.example",
        "Content-Type": "application/json",
      },
      body: "{}",
    },
  );
  expect((await POST(request, context("api/v1/projects"))).status).toBe(403);
  expect(fetch).not.toHaveBeenCalled();
});
test("sanitizes upstream failures", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockRejectedValue(new Error("secret connection")),
  );
  const response = await GET(
    new NextRequest("http://localhost:3000/api/backend/health/ready"),
    context("health/ready"),
  );
  expect(response.status).toBe(503);
  expect(await response.text()).not.toContain("secret");
});

test("allows configured browser origin when container hostname differs", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn().mockResolvedValue(new Response("{}", { status: 201 })),
  );
  const request = new NextRequest(
    "http://0.0.0.0:3000/api/backend/api/v1/projects",
    {
      method: "POST",
      headers: {
        origin: "http://127.0.0.1:3000",
        "Content-Type": "application/json",
      },
      body: "{}",
    },
  );
  expect((await POST(request, context("api/v1/projects"))).status).toBe(201);
});

test("allows only the mapped source route for repository writes", async () => {
  const fetch = vi.fn().mockResolvedValue(new Response("{}", { status: 200 }));
  vi.stubGlobal("fetch", fetch);
  const id = "00000000-0000-0000-0000-000000000001";
  const request = (path: string) =>
    new NextRequest(`http://localhost:3000/api/backend/${path}`, {
      method: "PUT",
      headers: {
        origin: "http://localhost:3000",
        "Content-Type": "application/json",
      },
      body: JSON.stringify({ subpath: "repo" }),
    });
  expect(
    (
      await PUT(
        request(`api/v1/repositories/${id}/source`),
        context(`api/v1/repositories/${id}/source`),
      )
    ).status,
  ).toBe(200);
  expect(
    (
      await PUT(
        request(`api/v1/repositories/${id}/delete`),
        context(`api/v1/repositories/${id}/delete`),
      )
    ).status,
  ).toBe(404);
  expect(fetch).toHaveBeenCalledTimes(1);
});
