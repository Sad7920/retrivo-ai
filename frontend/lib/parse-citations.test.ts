import { describe, expect, it } from "vitest";

import { parseCitations } from "./parse-citations";

describe("parseCitations", () => {
  it("splits a single marker out of the surrounding text", () => {
    expect(parseCitations("The rebate is 30% [1].")).toEqual([
      { type: "text", text: "The rebate is 30% " },
      { type: "citation", indexes: [1] },
      { type: "text", text: "." },
    ]);
  });

  it("keeps adjacent markers as separate citation segments", () => {
    expect(parseCitations("Both apply [1][2].")).toEqual([
      { type: "text", text: "Both apply " },
      { type: "citation", indexes: [1] },
      { type: "citation", indexes: [2] },
      { type: "text", text: "." },
    ]);
  });

  it("groups a comma-separated marker into one segment", () => {
    expect(parseCitations("Together [1, 2].")).toEqual([
      { type: "text", text: "Together " },
      { type: "citation", indexes: [1, 2] },
      { type: "text", text: "." },
    ]);
  });

  it("returns one text segment when there are no markers", () => {
    expect(parseCitations("No citations here.")).toEqual([
      { type: "text", text: "No citations here." },
    ]);
  });

  it("returns nothing for an empty string", () => {
    expect(parseCitations("")).toEqual([]);
  });

  it("leaves brackets that are not citation indexes as text", () => {
    expect(parseCitations("See [note] and [1, two].")).toEqual([
      { type: "text", text: "See [note] and [1, two]." },
    ]);
  });
});
