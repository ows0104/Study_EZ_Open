# -*- coding: utf-8 -*-
"""편의 족보 조각을 공통 PDF 형식(docs/policies/jokbo-attachments.md)의 첨부 PDF로 묶는다.

    python -m runner.jokbo_pdf 261207_01 261207_02 ...      # 같은 과목의 편들

2026-11-30 생식성장발달 1용 스크립트(docs/changes/2026-11-30-jokbo-pdf-sweep/build_pdfs.py)를 과목을 가리지 않게 옮긴 것이다
(2026-12-07, docs/changes/2026-12-07-block-start-auto). 과목과 원본 족보 PDF는 편의 쓸기 캐시가 가리키는 절단 판의
`cut.json`(`source`·`older_sources`)에서 읽는다.

입력은 쓸기가 이미 고른 편의 족보 조각이다: `runs/<run_id>/bank/jokbo.json`의 `slice`(교수별 .md) 옆의 .json.
그 JSON은 올해 교수(필기 파일명)가 낸 해를 앞에, 나머지를 `reference: true`로 뒤에 둔 순서다 — 순서를 바꾸지 않는다.

문항마다 원본 족보 PDF의 그 쪽에서 「번호. 」 줄부터 같은 단의 다음 문항·연도 머리·강의 머리 앞까지를
잘라 벡터 그대로 옮긴다(그림·표·보기 원모습). 단이 끝나면 다음 단·다음 쪽으로 이어 붙인다.
쪽 번호는 판을 말하지 않으므로 지문 첫머리를 판마다 찾아 가린다.
찾지 못한 문항은 빼지 않고 절단본의 글을 그대로 옮긴 쪽으로 싣고 manifest에 `unlocated`로 적는다(그림·표 없음).

출력(git 밖): runs/_materials/<과목>/jokbo-pdf/<run_id>.pdf · manifest.json
"""
from __future__ import annotations

import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

import fitz

REPO = Path(__file__).resolve().parents[1]
if REPO.parent.name == ".worktrees":          # worktree에서 돌려도 운영 폴더의 runs/
    REPO = REPO.parent.parent
RUNS = REPO / "runs"
SUBJECT = ""
BOOKS: dict[str, Path] = {}


def configure(cut: Path, runs: Path | None = None) -> None:
    """절단 판 폴더 하나로 과목·원본 판·기대 문항 번호를 정한다. 다른 과목으로 넘어갈 때마다 다시 부른다."""
    global RUNS, SUBJECT, BOOKS
    cut = Path(cut)
    if runs is not None:
        RUNS = Path(runs)
    meta = json.loads((cut / "cut.json").read_text(encoding="utf-8"))
    SUBJECT = cut.parent.name
    BOOKS = {}
    for src in [meta["source"], *meta.get("older_sources", [])]:
        path = Path(src["path"])
        year = path.parent.name if re.fullmatch(r"(?:19|20)\d\d", path.parent.name) else path.stem
        BOOKS[f"{year}판"] = path
    EXPECTED.clear()
    load_expected(cut)


def cut_of(run_id: str) -> Path:
    return Path(json.loads((RUNS / run_id / "bank" / "jokbo.json").read_text(encoding="utf-8"))["cut"])


FONT = "C:/Windows/Fonts/malgun.ttf"
FONT_BOLD = "C:/Windows/Fonts/malgunbd.ttf"
TOP, BOTTOM = 50.0, 812.0                       # 머리글·쪽 번호 밖
Q_START = re.compile(r"^\s*(?:주|R)?(\d{1,3})\s*\.(\d)?")
# 「18. 」「1.수정」「14.」는 문항 머리. 「번호.숫자」는 모양만으로 못 가른다 — 표의 「0.42」도, 지문이 숫자로 시작하는
# 「16.18 개월 소아가」「17.8 kg 으로」(절단기가 17번으로 잡음)도 같은 모양이다. 그래서 그 쪽에 그 번호 문항이 절단 JSON에
# 있을 때만 머리로 본다(EXPECTED).
EXPECTED: dict[int, set[str]] = {}


def load_expected(cut: Path) -> None:
    """절단 판의 모든 강의 JSON에서 (쪽 → 문항 번호). 판(2026·2020)은 가리지 않는다."""
    for f in cut.glob("L*.json"):
        for q in json.loads(f.read_text(encoding="utf-8")).get("questions", []):
            if not re.sub(r"\D", "", q["no"]).strip("0"):   # 절단기가 표의 행을 0번으로 잡은 것(「0」·「0-0」) — 표 값 「0.42」「00.0%」를 머리로 만들지 않는다
                continue
            for pno in q.get("pages", [])[:1]:
                EXPECTED.setdefault(pno, set()).add(re.sub(r"\D", "", q["no"]))


def q_start(text: str, pno: int):
    """문항 머리면 번호 match, 아니면 None."""
    m = Q_START.match(text)
    if m and m.group(2) is not None and m.group(1) not in EXPECTED.get(pno, ()):
        return None
    return m
YEAR_HEAD = re.compile(r"^\s*(?:19|20)\d\d(?:-\d)?\s*(?:년)?\s*$")
LECT_HEAD = re.compile(r"^\s*(?:TBL|실습)\s*$")   # 숫자만 있는 줄은 표의 행 번호(9pt)다 — 강의 머리는 글자 크기로
LECT_HEAD_SIZE = 13      # 강의 머리 상자 「12 염색체이상질환」(15pt). 본문 9pt·연도 11pt
GROUP_HEAD = re.compile(r"^\s*\[\s*\d{1,3}\s*[-~]\s*\d{1,3}\s*\]")
CIRCLED = "①②③④⑤⑥⑦⑧⑨"


def norm(text: str) -> str:
    return re.sub(r"[\s\W_]+", "", unicodedata.normalize("NFKC", text or "")).casefold()


class Book:
    def __init__(self, name: str, path: Path):
        self.name, self.path = name, path
        self.doc = fitz.open(path)
        self.sha = hashlib.sha256(path.read_bytes()).hexdigest()
        self._lines: dict[int, list[dict]] = {}
        self._year_heads: list[tuple[int, int, float, str]] | None = None

    def year_at(self, pno: int, row: dict) -> str:
        """그 줄 위(읽는 순서: 쪽 → 단 → y)의 가장 가까운 연도 머리. 같은 문항이 해마다 반복돼
        같은 쪽에 같은 번호·지문이 둘 있을 때(2021-8·2020-8 「배아접힘」) 연도로 가른다."""
        if self._year_heads is None:
            self._year_heads = []
            for p in range(1, self.doc.page_count + 1):
                for r in self.lines(p):
                    if YEAR_HEAD.match(r["text"]):
                        self._year_heads.append((p, r["col"], r["bbox"][1], r["text"].strip().rstrip("년").strip()))
        key = (pno, row["col"], row["bbox"][1])
        before = [h for h in self._year_heads if h[:3] < key]
        return before[-1][3] if before else ""

    def lines(self, pno: int) -> list[dict]:
        """쪽의 글줄(단·y 순). pno는 1부터."""
        if pno not in self._lines:
            page = self.doc[pno - 1]
            mid = page.rect.width / 2
            rows = []
            for block in page.get_text("dict")["blocks"]:
                for line in block.get("lines", []):
                    text = "".join(span["text"] for span in line["spans"])
                    x0, y0, x1, y1 = line["bbox"]
                    if not text.strip() or y0 < TOP or y1 > BOTTOM:
                        continue
                    rows.append({"text": text, "bbox": (x0, y0, x1, y1), "col": 0 if x0 < mid - 5 else 1,
                                 "size": max(span["size"] for span in line["spans"])})
            rows.sort(key=lambda r: (r["col"], r["bbox"][1]))
            self._lines[pno] = rows
        return self._lines[pno]

    def anchors(self, pno: int) -> list[dict]:
        return [r for r in self.lines(pno)
                if q_start(r["text"], pno) or YEAR_HEAD.match(r["text"]) or LECT_HEAD.match(r["text"])
                or GROUP_HEAD.match(r["text"]) or r["size"] >= LECT_HEAD_SIZE]

    def column_rect(self, pno: int, col: int) -> fitz.Rect:
        w = self.doc[pno - 1].rect.width
        return fitz.Rect(0, TOP, w / 2, BOTTOM) if col == 0 else fitz.Rect(w / 2, TOP, w, BOTTOM)

    def find(self, q: dict) -> tuple[int, dict, dict | None] | None:
        """문항 번호 줄 가운데 지문 첫머리가 맞는 것. 묶음 문항([14-15] 공통 지문)은 그 머리 줄도 돌려준다."""
        want = norm(q["stem"])[:8]
        number = re.sub(r"\D", "", q["no"])
        found = []
        for pno in q["pages"]:
            if not 1 <= pno <= self.doc.page_count:
                continue
            rows = self.lines(pno)
            for i, row in enumerate(rows):
                m = q_start(row["text"], pno)
                if not m or m.group(1) != number:
                    continue
                near = norm("".join(r["text"] for r in rows[i:i + 4] if r["col"] == row["col"]))
                if want and want in near:
                    found.append((pno, row, None))
                    continue
                for back in reversed(rows[max(0, i - 60):i]):       # 위쪽(앞 단 포함)의 묶음 머리
                    if GROUP_HEAD.match(back["text"]):
                        lo, hi = map(int, re.findall(r"\d+", back["text"])[:2])
                        idx = rows.index(back)
                        head = norm("".join(r["text"] for r in rows[idx:idx + 3]))
                        if lo <= int(number) <= hi and want in head:
                            found.append((pno, row, back))
                        break
        if not found:
            return None
        year = re.sub(r"\s+", "", q["year"])
        return next((f for f in found if re.sub(r"\s+", "", self.year_at(f[0], f[1])) == year), found[0])

    def region(self, pno: int, start: dict) -> list[tuple[int, fitz.Rect]]:
        """시작 줄부터 다음 머리 줄 앞까지. 단·쪽을 넘으면 조각을 잇는다."""
        parts = []
        col, y = start["col"], start["bbox"][1] - 2
        while True:
            rect = self.column_rect(pno, col)
            nxt = [a["bbox"][1] for a in self.anchors(pno) if a["col"] == col and a["bbox"][1] > y + 4]
            end = min(nxt) - 2 if nxt else rect.y1
            clip = fitz.Rect(rect.x0, max(y, rect.y0), rect.x1, end)
            clip = self.trim(pno, clip)
            if clip is not None:
                parts.append((pno, clip))
            if nxt:
                return parts
            # 단이 끝났다 — 오른쪽 단, 아니면 다음 쪽 왼쪽 단으로
            if col == 0:
                col = 1
            else:
                col, pno = 0, pno + 1
                if pno > self.doc.page_count:
                    return parts
            y = TOP
            if len(parts) > 4:
                return parts

    def trim(self, pno: int, clip: fitz.Rect) -> fitz.Rect | None:
        """빈 아래쪽을 잘라 낸다. 글·그림·선이 하나도 없으면 None."""
        page = self.doc[pno - 1]
        boxes = [fitz.Rect(r["bbox"]) for r in self.lines(pno) if r["text"].strip()]
        boxes += [fitz.Rect(b["bbox"]) for b in page.get_text("dict")["blocks"] if b.get("type") == 1]
        inside = [b for b in boxes if b.intersects(clip) and b.y0 >= clip.y0 - 1 and b.y1 <= clip.y1 + 1]
        # 선·상자: 다음 머리 바로 위(5pt 안)의 것은 그 머리 상자의 윗변이다 — 앞 문항에 붙이지 않는다
        inside += [d["rect"] for d in page.get_drawings() if d["rect"].height < 600 and d["rect"].intersects(clip)
                   and d["rect"].y0 >= clip.y0 - 1 and d["rect"].y1 <= clip.y1 - 5]
        if not inside:
            return None
        bottom = min(clip.y1, max(b.y1 for b in inside) + 4)
        return fitz.Rect(clip.x0, clip.y0, clip.x1, bottom)


class Writer:
    W, H, M = 595.0, 842.0, 34.0
    _fallback = None

    def __init__(self):
        self.doc = fitz.open()
        self.page = None
        self.y = self.H

    def new_page(self):
        self.page = self.doc.new_page(width=self.W, height=self.H)
        if Path(FONT).is_file() and Path(FONT_BOLD).is_file():
            self.page.insert_font(fontname="kr", fontfile=FONT)
            self.page.insert_font(fontname="krb", fontfile=FONT_BOLD)
        else:                                   # 맑은 고딕이 없는 기계(검사 서버) — PyMuPDF에 든 한글 글꼴
            if Writer._fallback is None:
                Writer._fallback = fitz.Font("korea").buffer
            self.page.insert_font(fontname="kr", fontbuffer=Writer._fallback)
            self.page.insert_font(fontname="krb", fontbuffer=Writer._fallback)
        self.y = self.M

    def need(self, height: float):
        if self.page is None or self.y + height > self.H - self.M:
            self.new_page()

    def text(self, line: str, size=9.5, bold=False, color=(0, 0, 0)):
        self.need(size + 6)
        self.page.insert_text((self.M, self.y + size), line, fontname="krb" if bold else "kr", fontsize=size, color=color)
        self.y += size + 5

    def rule(self):
        self.need(6)
        self.page.draw_line((self.M, self.y + 2), (self.W - self.M, self.y + 2), color=(0.7, 0.7, 0.7), width=0.5)
        self.y += 6

    def head(self, top: str, heading: str, label: str, footer: str, color):
        """감염과 면역 교수우선 PDF와 같은 쪽 머리(docs/changes/2026-11-01-jokbo-professor-priority/build_materials.py).
        exam-floor/1(`studyez_contracts.roots.generation_v4.own_exam_pages`)이 쪽 글의 첫머리에서
        「연도 | 교수 | N번」과 「참고 기출」을 읽어 올해 교수 쪽을 가른다 — 머리 글을 쪽에 가장 먼저 쓴다."""
        self.new_page()
        self.page.insert_text((42, 40), top, fontname="krb", fontsize=12, color=(0.1, 0.25, 0.55))
        self.page.insert_text((42, 82), heading, fontname="krb", fontsize=15, color=(0.1, 0.25, 0.55))
        self.page.insert_text((42, 110), label, fontname="kr", fontsize=9, color=color)
        self.page.draw_line((42, 121), (553, 121), color=(.78, .82, .86), width=.6)
        self.page.insert_text((42, 818), footer, fontname="kr", fontsize=8, color=(0.4, 0.4, 0.4))
        self.page.insert_text((523, 818), str(self.doc.page_count), fontname="kr", fontsize=9, color=(0.4, 0.4, 0.4))
        self.y = 130

    def question(self, top: str, heading: str, label: str, footer: str, color, book: "Book", parts: list):
        """한 문항이 한 쪽(넘치면 같은 머리를 단 이어지는 쪽). 한 쪽에 안 들어가면 0.75배까지 줄인다."""
        bottom = 800
        width = 553 - 42
        scale = min([1.6] + [width / r.width for _, r in parts])
        total = sum(r.height * scale + 4 for _, r in parts)
        room = bottom - 130
        if total > room:
            scale *= max(0.75, room / total)
        self.head(top, heading, label, footer, color)
        for pno, rect in parts:
            h = rect.height * scale
            if self.y + h > bottom and self.y > 131:
                self.head(top, heading, label + " | 이어서", footer, color)
            if h > room:
                h, s = room, room / rect.height
            else:
                s = scale
            self.page.show_pdf_page(fitz.Rect(42, self.y, 42 + rect.width * s, self.y + h), book.doc, pno - 1, clip=rect)
            self.y += h + 4

    def plain(self, top: str, heading: str, label: str, footer: str, color, body: str):
        """원본 영역 없이 글만 싣는 문항 쪽. 넘치면 같은 머리의 이어지는 쪽."""
        self.head(top, heading, label, footer, color)
        rest = body
        while rest:
            left = self.page.insert_textbox(fitz.Rect(42, 134, 553, 800), rest, fontname="kr", fontsize=10.5, lineheight=1.5)
            if left >= 0:
                return
            # 안 들어갔다 — 절반씩 줄여 들어가는 만큼 싣고 나머지는 다음 쪽
            lines, keep = rest.split("\n"), []
            while lines and self.page.insert_textbox(fitz.Rect(42, 134, 553, 800), "\n".join(keep + [lines[0]]), fontname="kr",
                                                     fontsize=10.5, lineheight=1.5, render_mode=3) >= 0:
                keep.append(lines.pop(0))
            if not keep:                      # 한 줄이 한 쪽보다 길다 — 글자 수로 자른다
                keep, lines = [rest[:1500]], [rest[1500:]]
            self.page.insert_textbox(fitz.Rect(42, 134, 553, 800), "\n".join(keep), fontname="kr", fontsize=10.5, lineheight=1.5)
            rest = "\n".join(lines).strip("\n")
            if rest:
                self.head(top, heading, label + " | 이어서", footer, color)

    def clip(self, book: Book, pno: int, rect: fitz.Rect, scale: float | None = None):
        scale = scale or min(1.6, (self.W - 2 * self.M) / rect.width)
        h = rect.height * scale
        if h > self.H - 2 * self.M:              # 한 쪽보다 길면 줄인다
            scale = (self.H - 2 * self.M) / rect.height
            h = rect.height * scale
        self.need(h + 4)
        target = fitz.Rect(self.M, self.y, self.M + rect.width * scale, self.y + h)
        self.page.show_pdf_page(target, book.doc, pno - 1, clip=rect)
        self.y += h + 4


def answer_label(q: dict) -> str:
    a = (q.get("answer") or "").strip()
    if not a:
        return "정답 미상(원본 정답표에 없음)"
    if not re.fullmatch(r"[\d,\s]+", a):
        # 주관식·계산 문항의 정답표 서술형 답(2026-12-09). 쪽 머리는 한 줄이라 길면 줄인다.
        a = re.sub(r"\s+", " ", a)
        return f"정답 {a if len(a) <= 60 else a[:59] + '…'}"
    marks = "".join(CIRCLED[int(c) - 1] if c.isdigit() and 0 < int(c) <= 9 else c for c in re.split(r"[,\s]+", a) if c)
    return f"정답 {marks}"


def build(run_id: str, books: list[Book], slice_md: Path | None = None) -> dict:
    """slice_md를 주면 쓸기 캐시를 읽지 않는다(쓸기가 방금 고른 조각 — 캐시는 그 뒤에 쓰인다)."""
    if slice_md is None:
        slice_md = Path(json.loads((RUNS / run_id / "bank" / "jokbo.json").read_text(encoding="utf-8"))["slice"])
    slice_md = Path(slice_md)
    data = json.loads(slice_md.with_suffix(".json").read_text(encoding="utf-8"))
    stats = data["stats"]
    prof = stats.get("professor_filter", {}).get("professors") or stats.get("professor_2026") or []
    by_year = stats.get("professors_by_year", {})
    if "professor_filter" in stats:
        for ref in stats["professor_filter"].get("reference", []):
            by_year.setdefault(ref["year"][2:], ref["by"])
    out = Writer()
    how = stats.get("professor_filter", {}).get("how", "")
    basis = "우선순위: 올해 필기 파일명" if how == "필기 파일명" else "우선순위: 올해 시간표 기준"
    top = f"{SUBJECT} | {data['title']}"
    rows, unlocated = [], []
    artifacts, merged = [], []
    # 절단기가 문항 안의 번호 목록(「1. Proband: 송o 기 …」 상자)을 따로 떼어 같은 해의 「1번」으로 만들고 원래 문항의 보기를
    # 그쪽에 붙인 경우가 있다(유전상담 2017·2018·2020·2021·2022). 보기 없는 문항 바로 뒤에, 같은 해·더 작은 번호·같은 쪽에서
    # 시작하는 항목이 오면 그 항목은 앞 문항의 이어지는 부분이다 — 한 문항으로 붙이고 정답은 앞 문항(원래 번호)의 것을 쓴다.
    questions, notes = [], []
    for q in data["questions"]:
        if q["stem"].lstrip()[:1] in CIRCLED:
            # 답 구획의 「1. ② FSH = …」 — 절단기가 해설을 문항으로 잡았다. 문항 쪽에서 빼고 뒤의 「원본 해설」로 보존한다.
            notes.append(q)
            continue
        prev = next((x for x in reversed(questions) if x["no"] != "0"), None)
        if q["no"] == "0":                    # 표의 행 — 아래에서 절단 오류로 뺀다
            questions.append(dict(q))
            continue
        if (prev and not prev.get("options") and q["year"] == prev["year"] and q["no"] == "1" and prev["no"].isdigit()
                and int(prev["no"]) > 1 and q["pages"][:1] and q["pages"][0] in prev["pages"]):
            prev.setdefault("_cont", []).append(q)
            merged.append({"year": q["year"], "no": q["no"], "into": prev["no"], "stem": q["stem"][:60]})
            continue
        questions.append(dict(q))
    for q in questions:
        ref = bool(q.get("reference"))
        if q["no"] == "0" or (len(norm(re.sub(r"-\s*\d+\s*-", "", q["stem"]))) < 6 and not q.get("options")):
            # 절단기가 답 구획의 「① - 36 -」이나 표의 행(「42 T-A-T-A-T-T」 → 0번)을 문항으로 잡은 것. 원본 문항이 아니다(manifest에 남긴다).
            artifacts.append({"year": q["year"], "no": q["no"], "pages": q["pages"], "stem": q["stem"]})
            continue
        hit = None
        for book in books:
            found = book.find(q)
            if found:
                hit = (book, *found)
                break
        year_key = q["year"][2:] if q["year"].startswith(("19", "20")) else q["year"]
        # 옛 판에서 온 문항은 **그 문항의 칸(`by`)**이 먼저다(`quizgen.jokbo.question_cell`과 같은 규칙, `[]`은 「모른다」).
        # 섹션의 연도 칸만 보면 흡수된 강의의 문항이 섹션 교수로 찍힌다 — 의학연구 1 연구윤리 조각의 2019년
        # Critical appraisal 19–22번(민경복)이 김옥주로 나왔다(2026-12-08).
        names = q["by"] if q.get("by") is not None else (by_year.get(year_key) or [])   # 칸이 비면 추정하지 않고 미상
        who = "·".join([names] if isinstance(names, str) else names) or "교수 미상"
        status = answer_label(q) + (f" · 이의: {q['objection']}" if q.get("objection") else "")
        if not hit:
            # 원본 영역을 못 찾았다(절단기가 표·계산 문항을 잘못 가른 자리 등). 문항을 빼지 않는다 — 절단본의 글을 그대로 옮기고
            # 쪽에 그렇게 적는다. 그림·표는 없다. 쪽 머리는 같은 모양이라 올해 교수 문항 판정(exam-floor)은 그대로다.
            unlocated.append(f"{q['year']}-{q['no']}")
            first_page = out.doc.page_count + 1
            out.plain(top, f"{q['year']} | {who} | {q['no']}번",
                      ("참고 기출" if ref else "같은 교수 기출 우선") + " | 원본 영역을 찾지 못해 절단본의 글로 옮김(그림·표 없음)",
                      f"{status} | {basis}", (0.45, 0.45, 0.45) if ref else (0.1, 0.25, 0.55),
                      "\n".join([q["stem"], "", *(q.get("options") or [])]))
            rows.append({"year": q["year"], "no": q["no"], "reference": ref, "located": False,
                         "outPages": list(range(first_page, out.doc.page_count + 1))})
            continue
        book, pno, start, group = hit
        parts = (book.region(pno, group) if group else []) + book.region(pno, start)
        for cont in q.get("_cont", []):
            found = book.find(cont)
            if not found:
                unlocated.append(f"{cont['year']}-{cont['no']}(이어지는 부분)")
                continue
            parts += book.region(found[0], found[1])
        pages = sorted({p for p, _ in parts})
        label = ("참고 기출" if ref else "같은 교수 기출 우선") + f" | 원본 {book.path.name} p.{','.join(map(str, pages))}"
        first_page = out.doc.page_count + 1
        out.question(top, f"{q['year']} | {who} | {q['no']}번", label, f"{status} | {basis}",
                     (0.45, 0.45, 0.45) if ref else (0.1, 0.25, 0.55), book, parts)
        rows.append({"year": q["year"], "no": q["no"], "reference": ref, "located": True, "book": book.name,
                     "parts": [{"page": p, "rect": [round(v, 1) for v in rect]} for p, rect in parts],
                     "answer": q.get("answer"), "objection": q.get("objection"),
                     "outPages": list(range(first_page, out.doc.page_count + 1)),
                     "continuations": [c["no"] for c in q.get("_cont", [])]})
    note_rows = []
    for q in notes:
        hit = next(((b, *f) for b in books for f in [b.find(q)] if f), None)
        if not hit:      # 「3. ①」처럼 정답만 있고 해설 글이 없는 줄 — 문항도 해설도 아니다
            artifacts.append({"year": q["year"], "no": q["no"], "pages": q["pages"], "stem": q["stem"]})
            continue
        book, pno, start, _ = hit
        parts = book.region(pno, start)
        first_page = out.doc.page_count + 1
        # 쪽 머리가 「연도 | 교수 | N번」 모양이 아니다 — exam-floor는 이 쪽을 기출로 세지 않는다
        out.question(top, f"원본 해설 — {q['year']}년 {q['no']}번", f"원본 정답표·해설(문항 아님) | 원본 {book.path.name} p.{pno}",
                     "원본 정답표 기준", (0.4, 0.4, 0.4), book, parts)
        note_rows.append({"year": q["year"], "no": q["no"], "book": book.name,
                          "parts": [{"page": p, "rect": [round(v, 1) for v in r]} for p, r in parts],
                          "outPages": list(range(first_page, out.doc.page_count + 1))})
    dest = RUNS / "_materials" / SUBJECT / "jokbo-pdf"
    dest.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"\s+", " ", re.sub(r'[\\/:*?"<>|]', " ", data["title"])).strip()   # 「염색체/microarray/NGS」
    name = f"[{run_id}] 족보 {safe}.pdf"
    pdf = dest / name
    try:
        out.doc.subset_fonts()      # 맑은 고딕 전체(7MB×2)를 싣지 않는다
    except Exception:               # 부분 포함 도구(fontTools)가 없으면 통째로 싣는다 — 크기만 커진다
        pass
    # 같은 입력이면 같은 바이트여야 한다. 서버는 요청 때 자료의 SHA-256을 굳혀 두고 게시 때 다시 대조하므로, 내용이 같아도
    # 다시 만든 PDF의 바이트가 다르면 도는 Main-Quiz의 게시가 「원본 자료가 바뀌었다」로 거절된다(2026-12-08 의학연구 1 세 편).
    # 저장 시각(메타데이터)과 저장마다 새로 뽑는 문서 ID를 고정한다.
    out.doc.set_metadata({"producer": "StudyEZ jokbo_pdf", "creator": "", "creationDate": "", "modDate": ""})
    out.doc.xref_set_key(-1, "ID", "null")
    out.doc.save(pdf, garbage=4, deflate=True, clean=True, no_new_id=True)
    return {"runId": run_id, "file": name, "slice": str(slice_md), "professors": prof,
            "n": len(data["questions"]), "nOwn": sum(1 for q in data["questions"] if not q.get("reference")),
            "unlocated": unlocated, "parseArtifacts": artifacts, "mergedSplits": merged, "answerNotes": note_rows, "sha256": hashlib.sha256(pdf.read_bytes()).hexdigest(),
            "pages": out.doc.page_count, "questions": rows}


def build_runs(run_ids: list[str], slices: dict[str, Path] | None = None) -> tuple[dict, list[dict]]:
    """같은 절단 판의 편들을 만들고 manifest에 적는다. configure가 먼저다."""
    books = [Book(n, p) for n, p in BOOKS.items()]
    dest = RUNS / "_materials" / SUBJECT / "jokbo-pdf"
    manifest_path = dest / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8")) if manifest_path.is_file() else {}
    manifest["books"] = {b.name: {"path": str(b.path), "sha256": b.sha} for b in books}
    rows = []
    for run_id in run_ids:
        row = build(run_id, books, (slices or {}).get(run_id))
        manifest.setdefault("runs", {})[run_id] = row
        (manifest.get("failed") or {}).pop(run_id, None)
        rows.append(row)
    dest.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    return manifest, rows


def main(argv: list[str]) -> int:
    if not argv:
        print(__doc__)
        return 2
    cuts = {cut_of(r) for r in argv}
    if len(cuts) != 1:
        print("편들이 서로 다른 절단 판을 가리킨다 — 과목·판마다 따로 돌린다: " + ", ".join(sorted(map(str, cuts))))
        return 2
    configure(cuts.pop())
    _, rows = build_runs(argv)
    for row in rows:
        print(f"{row['runId']} {row['file']} — 문항 {row['n']}(우선 {row['nOwn']}) · {row['pages']}쪽 · 못 찾음 {row['unlocated'] or 0} · 절단 오류로 뺀 줄 {len(row['parseArtifacts'])} · 붙인 조각 {len(row['mergedSplits'])} · 원본 해설 {len(row['answerNotes'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
