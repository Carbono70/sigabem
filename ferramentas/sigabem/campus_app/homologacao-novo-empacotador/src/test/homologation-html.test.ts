import { describe, expect, it } from "vitest";
import { withEarliestHomologationCsp } from "@/lib/homologation-html";

describe("earliest homologation CSP", () => {
  it("is the first non-encoding head tag, precedes assets and is idempotent", () => {
    const input = '<html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width"><link rel="stylesheet" href="/app.css"><meta http-equiv="Content-Security-Policy" content="old"><title>SigaBem</title></head></html>';
    const output = withEarliestHomologationCsp(withEarliestHomologationCsp(input));
    const tags = output.match(/<(?:meta|link|title)\b[^>]*>/g) ?? [];
    expect(tags[0]).toContain('charset="utf-8"');
    expect(tags[1]).toContain('http-equiv="Content-Security-Policy"');
    expect(tags[1]).toContain("connect-src 'self'");
    expect(tags[2]).toContain('name="viewport"');
    expect(output.match(/http-equiv="Content-Security-Policy"/g)).toHaveLength(1);
    expect(output.indexOf("Content-Security-Policy")).toBeLessThan(output.indexOf('rel="stylesheet"'));
  });
});

