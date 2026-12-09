import { hashQuery, initials, insertTag, orderItinerary, timeAgo, verb, visibleTags, whereLine, type Post } from "@/features/home/feed";

const post = (over: Partial<Post> = {}): Post => ({
  id: "p", kind: "story", at: "2026-12-07T00:00:00Z", visibility: "everyone", actor: { id: "u", name: "Paolo Garcia" },
  tags: [], comment_count: 0, ...over,
});

describe("home feed helpers", () => {
  test("initials and verbs", () => {
    expect(initials("Paolo Garcia")).toBe("PG");
    expect(initials(undefined)).toBe("?");
    expect(verb("visit_checkin")).toBe("checked in");
    expect(verb("clock")).toBe("");
  });

  test("where line shows accuracy and flags a vague fix", () => {
    expect(whereLine(null)).toBeNull();
    expect(whereLine({ lat: 14.5, lng: 121, accuracy_m: 28, place: "Ayala Ave, Makati" })).toEqual({ text: "Ayala Ave, Makati · 28 m", vague: false });
    expect(whereLine({ lat: 14.5, lng: 121, accuracy_m: 28, near: "JB Elite office" })?.text).toBe("14.5000, 121.0000 · 28 m");
    expect(whereLine({ lat: 14.5, lng: 121, accuracy_m: 400 })?.vague).toBe(true);
    expect(whereLine({ lat: 14.5, lng: 121 })?.text).toBe("14.5000, 121.0000");
  });

  test("time ago", () => {
    const now = new Date("2026-12-07T02:00:00Z").getTime();
    expect(timeAgo("2026-12-07T01:59:30Z", now)).toBe("just now");
    expect(timeAgo("2026-12-07T01:00:00Z", now)).toBe("1h ago");
    expect(timeAgo("2026-12-05T02:00:00Z", now)).toBe("2d ago");
  });

  test("visible tags put records first and skip tags already in the text", () => {
    const tags = [{ slug: "activity:meeting", type: "activity", label: "Meeting" }, { slug: "company:C1", type: "company", label: "Acme" },
      { slug: "activity:email", type: "activity", label: "email" }];
    expect(visibleTags(post({ body: "Had a #Meeting", tags })).map((t) => t.label)).toEqual(["Acme", "email"]);
  });

  test("hashtag typing and insertion", () => {
    expect(hashQuery("Called #pho")).toBe("pho");
    expect(hashQuery("Called #")).toBe("");
    expect(hashQuery("no tag")).toBeNull();
    expect(insertTag("Called #pho", "phone_call")).toBe("Called #phone_call ");
  });

  test("itinerary shows what is left first", () => {
    expect(orderItinerary([{ id: 1, done: true }, { id: 2, done: false }]).map((i) => i.id)).toEqual([2, 1]);
  });
});
