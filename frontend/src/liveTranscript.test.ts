import { describe, expect, it } from "vitest";
import { LiveTranscript } from "./liveTranscript";

describe("LiveTranscript: bản nháp có cùng điểm bắt đầu", () => {
  it("chốt phần đầu ổn định dù phần cuối đang thay đổi", () => {
    const live = new LiveTranscript();
    live.observe("hello wor", 2);
    live.observe("hello world a", 4);
    expect(live.observe("hello world again", 6)).toMatchObject({ delta: "hello ", draft: "world again" });
    expect(live.observe("hello world again", 8, true).delta).toBe("world again");
  });
  it("giữ nguyên chữ và từ lặp ở vị trí khác nhau", () => {
    const live = new LiveTranscript();
    live.observe("hello hello book", 2);
    live.observe("hello hello book", 4);
    const result = live.observe("hello hello book", 6, true);
    expect(result.stable).toBe("hello hello book");
  });
  it("không tự chốt một giả thuyết cuối duy nhất hoặc response cũ", () => {
    const live = new LiveTranscript();
    expect(live.observe("abc", 4, true).delta).toBe("");
    expect(live.observe("abc", 2, true).ignored).toBe(true);
    expect(live.observe("xyz", 6, true).delta).toBe("");
  });
  it("đóng băng tự chốt khi model sửa phần đã chốt; output rỗng reset bằng chứng", () => {
    const live = new LiveTranscript();
    live.observe("hello world", 2);
    live.observe("hello world", 4);
    live.observe("hello world", 6);
    expect(live.observe("yellow world", 8, true)).toMatchObject({ delta: "", conflict: true });
    const fresh = new LiveTranscript();
    fresh.observe("abc", 2);
    fresh.observe("", 4);
    expect(fresh.observe("abc", 6, true).delta).toBe("");
  });
});
