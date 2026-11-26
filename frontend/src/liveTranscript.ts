/** Các giả thuyết phải cùng điểm bắt đầu; không ghép hai cửa sổ đã trượt. */
export class LiveTranscript {
  private hypotheses: string[] = [];
  private end = -1;
  private committed = "";
  private conflicted = false;

  observe(text: string, endSeconds: number, final = false) {
    const value = text.trim().replace(/\s+/g, " ");
    if (!Number.isFinite(endSeconds) || endSeconds <= this.end) {
      return { delta: "", stable: this.committed, draft: value, conflict: this.conflicted, ignored: true };
    }
    this.end = endSeconds;
    // Output rỗng làm mất bằng chứng ổn định, không xem là khoảng dừng ngữ nghĩa.
    if (!value) this.hypotheses = [];
    else this.hypotheses = [...this.hypotheses, value].slice(-3);
    if (value && this.committed && !value.startsWith(this.committed)) this.conflicted = true;
    let prefix = this.hypotheses[0] || "";
    for (const hypothesis of this.hypotheses.slice(1)) {
      let length = 0;
      while (length < prefix.length && prefix[length] === hypothesis[length]) length++;
      prefix = prefix.slice(0, length);
    }
    // Chỉ phát nguyên từ; giữ đuôi chưa chắc chắn. Chữ/từ lặp được giữ theo vị trí.
    let stable = this.committed;
    if (!this.conflicted && this.hypotheses.length === 3) {
      const safePrefix = prefix.slice(0, Math.max(0, prefix.length - 2));
      const boundary = safePrefix.lastIndexOf(" ");
      if (boundary >= 0) stable = safePrefix.slice(0, boundary + 1);
    }
    if (!this.conflicted && final && value && this.hypotheses.length >= 2 &&
        this.hypotheses.at(-2) === value) stable = value;
    if (stable.length < this.committed.length) stable = this.committed;
    const delta = stable.slice(this.committed.length);
    this.committed = stable;
    return { delta, stable, draft: value.slice(value.startsWith(stable) ? stable.length : 0),
      conflict: this.conflicted, ignored: false };
  }
}
